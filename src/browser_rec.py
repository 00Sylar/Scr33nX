"""
browser_rec.py — Browser recording mode (web UI only).

Since 2026-12-12 Chaturbate's video servers refuse clients that aren't a real
browser, so the relay/ffmpeg path gets 403. Browser recording opens the real
room page in its own WebView2 window (a real browser), lets the site's own
player play it, and keeps a copy of the video files that player downloads —
one download, original quality, no re-encode. Nothing here makes a request of
its own to the video servers.

The user starts every batch (Saved list → Browser record, max MAX_ACTIVE at a
time, online models only), or AUTO opens a model it sees online. A recording
finishes when its window is closed, on Stop, or when video stops and the room
is no longer live. Video that stops while the room IS live (busy PC, network
drop) isn't the end: the page is reloaded in the same window, one room at a
time, and the recording goes on in a new part (see _Session._stalled).

Per window:
  * WebResourceRequested blocks what the recording doesn't need (images/GIFs,
    page sounds, known ad/tracker hosts, and the chat websocket — if the player
    doesn't start without it, the page is reloaded once with websockets on).
  * WebResourceResponseReceived: for every 200 from *.mmcdn.com the body is
    read (GetContentAsync). Playlists are parsed to learn which file is which
    (init / segment N / part N.k); media files go to a temp file and are
    appended to the output in playlist order, without duplicates.
  * On finish: `ffmpeg -c copy` → <output>/<model>_CB_<ts>.ts (the standard
    name, _partNNN when the player changed quality mid-show).

All WebView2/pythonnet imports are lazy: importing this module never touches
.NET (the classic Tk app and py_compile don't need WebView2).
"""

import base64
import collections
import json
import logging
import math
import os
import queue
import re
import shutil
import subprocess
import tempfile
import threading
import time
import urllib.parse
from datetime import datetime

logger = logging.getLogger(__name__)

MAX_ACTIVE = 60
MIRROR_SEGS = 6             # Player-tile mirror: whole segments kept in memory
MIRROR_IDLE_SECS = 20       # stop mirroring this long after a tile's last request
AUTO_REOPEN_SECS = 120      # AUTO waits this long after a show ended to reopen
AUTO_RETRY_SECS = 600       # …and this long after a window that got no video
OPEN_STAGGER_SECS = 2.0
STALL_SECS = 30.0          # no new video this long → ended, or frozen? (_stalled)
STALL_RETRY_SECS = 60.0    # still frozen after a reload → look again
STALL_GIVE_UP_SECS = 900.0 # live but no video for this long → finish
RELOAD_GAP_SECS = 6.0      # frozen rooms reload one at a time, this far apart
AUTO_OPEN_GAP_SECS = 10.0  # AUTO opens windows one at a time, this far apart
BUSY_STALLED = 3           # this many rooms frozen at once → the PC or the
                           # connection can't keep up: AUTO opens no more
GAP_SECS = 12.0            # missing file this long → skip it (gap in the file);
                           # leaves time for the page to re-fetch an empty body
NO_VIDEO_RELOAD_SECS = 45  # no video yet → reload once with websockets allowed
DIAG_RESPONSES = 15        # log this many video responses per window (INFO)
DIAG_ERRORS = 10           # and this many hook/body failures
SITE_TAG = "CB"
LOW_DISK_REASON = "low disk space"
SPEED_WINDOW = 20.0         # seconds a room's Mbps is averaged over (video comes in bursts)
BATCH_SAVES = 3             # many stopped at once: recordings being joined at a time

_BLANK = ("<html><body style='background:#0b0b0d;color:#888;font:13px sans-serif'>"
          "Opening room…</body></html>")
_AD_HOSTS = ("doubleclick.net", "googlesyndication.com", "google-analytics.com",
             "googletagmanager.com", "googletagservices.com", "adnxs.com",
             "exoclick.com", "trafficjunky.net", "juicyads.com", "adsco.re",
             "hotjar.com", "scorecardresearch.com", "facebook.net")
_ATTR_URI = re.compile(r'URI="([^"]+)"')

# Injected into every room page before the site's scripts: when the player
# downloads the quality list (an HLS master playlist), keep only one quality
# (the highest, or the best under the Settings cap; __SX_MAXH__ is replaced
# with that height), so "Auto" can never switch mid-show (each switch would
# start a new file). URIs are made absolute because a rewritten fetch()
# Response has no URL of its own to resolve them against.
_TOP_QUALITY_JS = r"""
(() => {
  const isM3u8 = (u) => /\.m3u8(\?|$)/i.test(String(u || ''));
  const top = (text, base) => {
    if (typeof text !== 'string' || text.indexOf('#EXT-X-STREAM-INF') < 0) return text;
    const abs = (u) => { try { return new URL(u, base).href; } catch (e) { return u; } };
    const L = text.split(/\r?\n/), vars = [];
    for (let i = 0; i < L.length; i++) {
      if (L[i].startsWith('#EXT-X-STREAM-INF')) {
        let j = i + 1;
        while (j < L.length && (L[j].trim() === '' || L[j].startsWith('#'))) j++;
        const h = /RESOLUTION=\d+x(\d+)/.exec(L[i]), b = /BANDWIDTH=(\d+)/.exec(L[i]);
        vars.push({ i, j, h: h ? +h[1] : 0, b: b ? +b[1] : 0 });
        i = j;
      }
    }
    if (vars.length < 2) return text;
    // Settings quality cap (0 = highest): best variant at or under it, or
    // the lowest one if every variant is above it.
    const cap = __SX_MAXH__;
    const pick = (list) => list.reduce((a, v) => (v.h > a.h || (v.h === a.h && v.b > a.b)) ? v : a);
    const under = cap > 0 ? vars.filter((v) => v.h && v.h <= cap) : vars;
    const best = under.length ? pick(under)
      : vars.reduce((a, v) => (v.h < a.h || (v.h === a.h && v.b < a.b)) ? v : a);
    const drop = new Set();
    for (const v of vars) if (v !== best) for (let k = v.i; k <= v.j; k++) drop.add(k);
    const out = [];
    L.forEach((ln, k) => {
      if (drop.has(k)) return;
      if (k === best.j) out.push(abs(ln.trim()));
      else if (ln.startsWith('#EXT-X-MEDIA') || ln.startsWith('#EXT-X-I-FRAME'))
        out.push(ln.replace(/URI="([^"]+)"/, (m, u) => 'URI="' + abs(u) + '"'));
      else out.push(ln);
    });
    return out.join('\n');
  };
  const F = window.fetch;
  if (F) window.fetch = async function (input, init) {
    const r = await F.apply(this, arguments);
    try {
      const url = r.url || (input && input.url) || input;
      if (!r.ok || !isM3u8(url)) return r;
      const t = await r.clone().text(), t2 = top(t, url);
      if (t2 === t) return r;
      const nr = new Response(t2, { status: r.status, statusText: r.statusText, headers: r.headers });
      try { Object.defineProperty(nr, 'url', { value: r.url }); } catch (e) {}
      return nr;
    } catch (e) { return r; }
  };
  const X = XMLHttpRequest.prototype, open = X.open;
  const gT = Object.getOwnPropertyDescriptor(X, 'responseText').get;
  const gR = Object.getOwnPropertyDescriptor(X, 'response').get;
  X.open = function (m, url) {
    if (isM3u8(url)) {
      const xhr = this, base = new URL(url, location.href).href;
      Object.defineProperty(xhr, 'responseText', { configurable: true,
        get() { return top(gT.call(xhr), base); } });
      Object.defineProperty(xhr, 'response', { configurable: true,
        get() { const v = gR.call(xhr); return typeof v === 'string' ? top(v, base) : v; } });
    }
    return open.apply(this, arguments);
  };
})();
"""


# Injected too: once a <video> is actually playing (so the first-time age
# check stays clickable), hide everything except that video and let it fill
# the window — no chat, menus or ads drawn. F2 toggles the full page back.
# Ancestors lose transform/filter/contain so position:fixed is relative to
# the window, not to a transformed container.
_PLAYER_ONLY_JS = r"""
(() => {
  if (window.top !== window) return;
  let on = true, cur = null, miss = 0;
  const css = document.createElement('style');
  css.textContent =
    '.sx-hide{display:none!important}' +
    '.sx-anc{transform:none!important;filter:none!important;contain:none!important;' +
      'will-change:auto!important;perspective:none!important;backdrop-filter:none!important}' +
    'video.sx-video{position:fixed!important;left:0!important;top:0!important;' +
      'right:auto!important;bottom:auto!important;width:100vw!important;height:100vh!important;' +
      'max-width:none!important;max-height:none!important;margin:0!important;' +
      'object-fit:contain!important;background:#000!important;z-index:2147483645!important}' +
    '#sx-dim{position:fixed;left:0;top:0;width:100vw;height:100vh;background:#000;' +
      'pointer-events:none;z-index:2147483646;opacity:0}' +
    '#sx-ctl input[type=range]{width:150px;accent-color:#ff4d5e;cursor:pointer;margin:0}' +
    'html.sx-on,html.sx-on body{background:#000!important;overflow:hidden!important;' +
      'overscroll-behavior:none!important}' +
    // The controls can't be hidden, moved or covered by the site's own CSS.
    '#sx-ctl{position:fixed!important;left:10px!important;top:10px!important;' +
      'z-index:2147483647!important;display:flex!important;visibility:visible!important;' +
      'transform:none!important;pointer-events:auto!important}';
  const SKIP = new Set(['SCRIPT', 'STYLE', 'LINK', 'HEAD', 'META']);
  const clear = () => {
    document.querySelectorAll('.sx-hide,.sx-anc,.sx-video')
      .forEach((e) => e.classList.remove('sx-hide', 'sx-anc', 'sx-video'));
    document.documentElement.classList.remove('sx-on');
    cur = null;
  };
  const mark = (v) => {
    v.classList.add('sx-video');
    for (let n = v; n && n !== document.documentElement; n = n.parentElement) {
      if (n !== v) n.classList.add('sx-anc');
      const p = n.parentElement;
      if (!p) break;
      for (const s of p.children)
        if (s !== n && !SKIP.has(s.tagName) && s.id !== 'sx-ctl' && s.id !== 'sx-dim')
          s.classList.add('sx-hide');
    }
    document.documentElement.classList.add('sx-on');
  };
  const tick = () => {
    if (!css.isConnected && document.head) document.head.appendChild(css);
    if (!on) return;
    const live = [...document.querySelectorAll('video')]
      .filter((v) => v.readyState >= 2 && !v.paused && v.videoWidth > 0);
    let v = live.length
      ? live.reduce((a, b) => (b.videoWidth * b.videoHeight > a.videoWidth * a.videoHeight ? b : a))
      : (cur && cur.isConnected ? cur : null);
    // The site may rebuild its player for a moment (e.g. after a fast
    // scroll): keep the video-only view through ~4.5 s without a video.
    if (!v) { if (cur && ++miss >= 3) { clear(); miss = 0; } return; }
    miss = 0;
    if (v !== cur) { clear(); cur = v; }
    mark(v);            // re-applied each tick: the site may re-render its DOM
    keep();
  };
  // Our controls / dim layer back on the page if the site removed them.
  const keep = () => {
    if (!ui) return;
    if (!ui.box.isConnected) document.documentElement.appendChild(ui.box);
    if (!ui.dim.isConnected) document.documentElement.appendChild(ui.dim);
  };
  // Video-only view: the page under it never scrolls (wheel / keys / touch),
  // so the site doesn't swap its player around. The dim slider still works.
  const noScroll = (e) => {
    if (!on || !cur) return;
    if (ui && ui.box.contains(e.target)) return;
    e.preventDefault();
  };
  addEventListener('wheel', noScroll, { passive: false, capture: true });
  addEventListener('touchmove', noScroll, { passive: false, capture: true });
  addEventListener('keydown', (e) => {
    if (['PageDown', 'PageUp', 'End', 'Home', ' ', 'ArrowDown', 'ArrowUp'].includes(e.key)) noScroll(e);
  }, true);
  addEventListener('scroll', () => {
    if (on && cur && (scrollX || scrollY)) scrollTo(0, 0);
  }, true);

  // ── Record controls, top-left (shown once the video plays) ──
  // Sent through pywebview's message channel as a "console" message, which
  // pywebview only print()s; Scr33nX answers by calling window.__sxState.
  const post = (c) => {
    try { window.chrome.webview.postMessage(['console', JSON.stringify(c), 0]); } catch (e) {}
  };
  // Scr33nX couldn't copy a piece this page's player downloaded (WebView2
  // gives no body for some streamed responses): fetch it again here — same
  // page, same browser, usually straight from its cache — and hand it over.
  window.__sxRefetch = (url) => {
    fetch(url, { cache: 'force-cache' })
      .then((r) => (r.ok ? r.arrayBuffer() : Promise.reject('HTTP ' + r.status)))
      .then((buf) => {
        const u8 = new Uint8Array(buf);
        let s = '';
        for (let i = 0; i < u8.length; i += 0x8000)
          s += String.fromCharCode.apply(null, u8.subarray(i, i + 0x8000));
        post({ sxfrag: url, b: btoa(s) });
      })
      .catch((e) => post({ sxfrag: url, err: String(e) }));
  };
  let ui = null, st = { paused: false, elapsed: 0 }, t0 = Date.now();
  const fmt = (s) => {
    const h = Math.floor(s / 3600), m = Math.floor(s / 60) % 60, x = s % 60;
    return (h ? h + ':' + String(m).padStart(2, '0') : m) + ':' + String(x).padStart(2, '0');
  };
  const draw = () => {
    if (!ui) return;
    const el = st.elapsed + Math.floor((Date.now() - t0) / 1000);
    ui.lbl.textContent = st.paused ? '❚❚ PAUSED' : '● REC ' + fmt(el);
    ui.lbl.style.color = st.paused ? '#f5b041' : '#ff4d5e';
    ui.btn.textContent = st.paused ? '● Start recording' : '■ Stop recording';
    ui.btn.title = st.paused ? 'Save video again (starts a new part)'
                             : 'Stop saving (the window stays open; Start resumes)';
  };
  // ── Dim: a black layer over the video, 0-100 %. Linked windows share one
  // level (Scr33nX passes it on); 🔗 off = this window keeps its own. ──
  const setDim = (v, linked) => {
    v = Math.max(0, Math.min(100, +v || 0));
    if (!ui) return;
    ui.dim.style.opacity = String(v / 100);
    if (document.activeElement !== ui.rng) ui.rng.value = String(v);
    ui.val.textContent = v + '%';
    if (linked !== undefined) {
      ui.linked = !!linked;
      ui.lnk.textContent = ui.linked ? '🔗 All' : '— This';
      ui.lnk.title = ui.linked ? 'Linked: dimming applies to every linked room window (click to unlink this one)'
                               : 'Unlinked: dimming applies to this window only (click to link it again)';
      ui.lnk.style.borderColor = ui.linked ? '#ff4d5e' : '#555';
    }
  };
  window.__sxDim = (v, linked) => setDim(v, linked);
  window.__sxState = (s) => {
    st = s || st; t0 = Date.now();
    if (ui) ui.btn.disabled = false;
    draw();
    if (s && s.dim !== undefined) setDim(s.dim, s.linked);
  };
  const build = () => {
    const box = document.createElement('div');
    box.id = 'sx-ctl';
    box.style.cssText = 'position:fixed;left:10px;top:10px;z-index:2147483647;display:flex;' +
      'flex-direction:column;gap:8px;padding:7px 9px;border-radius:8px;background:rgba(0,0,0,.65);' +
      'font:600 12px/1 "Segoe UI",system-ui,sans-serif;color:#fff;opacity:.6;transition:opacity .2s';
    const row1 = document.createElement('div');
    row1.style.cssText = 'display:flex;gap:10px;align-items:center';
    const row2 = document.createElement('div');
    row2.style.cssText = 'display:flex;gap:8px;align-items:center';
    const moon = document.createElement('span');
    moon.textContent = '☾';
    moon.title = 'Dim the video';
    const rng = document.createElement('input');
    rng.type = 'range'; rng.min = '0'; rng.max = '100'; rng.step = '1'; rng.value = '0';
    const val = document.createElement('span');
    val.style.cssText = 'width:34px;text-align:right;font-variant-numeric:tabular-nums;opacity:.85';
    val.textContent = '0%';
    const lnk = document.createElement('button');
    lnk.style.cssText = 'all:unset;cursor:pointer;padding:4px 7px;border-radius:6px;' +
      'background:#2a2a2e;border:1px solid #ff4d5e;color:#fff;font-weight:600';
    const dim = document.createElement('div');
    dim.id = 'sx-dim';
    document.documentElement.appendChild(dim);
    let sendT = null;
    const send = () => { sendT = null; post('sx:dim:' + rng.value); };
    rng.addEventListener('input', () => {        // shown here at once; sent ~10×/s
      setDim(rng.value);
      if (!sendT) sendT = setTimeout(send, 100);
    });
    rng.addEventListener('change', () => { clearTimeout(sendT); send(); });
    rng.addEventListener('keydown', (e) => e.stopPropagation());   // arrows stay on the slider
    lnk.addEventListener('click', (e) => {
      e.preventDefault(); e.stopPropagation();
      post('sx:link:' + (ui.linked ? '0' : '1'));   // Scr33nX answers with the level to use
    });
    row2.append(moon, rng, val, lnk);
    box.addEventListener('mouseenter', () => { box.style.opacity = '1'; });
    box.addEventListener('mouseleave', () => { box.style.opacity = '.6'; });
    const lbl = document.createElement('span');
    lbl.style.cssText = 'min-width:84px;font-variant-numeric:tabular-nums';
    const btn = document.createElement('button');
    btn.style.cssText = 'all:unset;cursor:pointer;padding:6px 10px;border-radius:6px;' +
      'background:#2a2a2e;border:1px solid #555;color:#fff';
    btn.addEventListener('click', (e) => {
      e.preventDefault(); e.stopPropagation();
      btn.disabled = true;
      setTimeout(() => { btn.disabled = false; }, 3000);   // no answer → usable again
      post('sx:toggle');
    });
    row1.append(lbl, btn);
    box.append(row1, row2);
    document.documentElement.appendChild(box);
    ui = { box, lbl, btn, rng, val, lnk, dim, linked: true };
    setDim(0, true);
    draw();
    post('sx:hello');
    setInterval(draw, 1000);
  };
  setInterval(() => { if (!ui && cur) build(); }, 1500);
  setInterval(tick, 1500);
  setInterval(keep, 500);
  addEventListener('keydown', (e) => {
    if (e.key !== 'F2') return;
    on = !on;
    if (on) tick(); else clear();
    e.preventDefault();
  }, true);
})();
"""


def room_url(name: str) -> str:
    return f"https://chaturbate.com/{name}/"


def _path(url: str) -> str:
    return urllib.parse.urlparse(url).path


def _host(url: str) -> str:
    return (urllib.parse.urlparse(url).hostname or "").lower()


def parse_master(text: str, base: str) -> set:
    """Paths of the audio-rendition playlists named in a master playlist."""
    audio = set()
    for line in text.splitlines():
        if line.startswith("#EXT-X-MEDIA") and "TYPE=AUDIO" in line:
            m = _ATTR_URI.search(line)
            if m:
                audio.add(_path(urllib.parse.urljoin(base, m.group(1))))
    return audio


def parse_media(text: str, base: str):
    """(init_path, {path: key}, {msn: part_count}) for a media playlist.
    key = ("seg", msn, 0) for a whole segment, ("part", msn, k) for part k."""
    msn = 0
    init = None
    entries, seg_parts = {}, {}
    nparts = 0
    want_uri = False
    for raw in text.splitlines():
        line = raw.strip()
        if not line:
            continue
        if line.startswith("#EXT-X-MEDIA-SEQUENCE:"):
            try:
                msn = int(line.split(":", 1)[1])
            except ValueError:
                pass
        elif line.startswith("#EXT-X-MAP"):
            m = _ATTR_URI.search(line)
            if m:
                init = _path(urllib.parse.urljoin(base, m.group(1)))
        elif line.startswith("#EXT-X-PART:") or (
                line.startswith("#EXT-X-PRELOAD-HINT") and "TYPE=PART" in line):
            m = _ATTR_URI.search(line)
            if m:
                p = _path(urllib.parse.urljoin(base, m.group(1)))
                entries.setdefault(p, ("part", msn, nparts))
                if line.startswith("#EXT-X-PART:"):
                    nparts += 1
        elif line.startswith("#EXTINF"):
            want_uri = True
        elif not line.startswith("#") and want_uri:
            entries[_path(urllib.parse.urljoin(base, line))] = ("seg", msn, 0)
            # Only a segment listed WITH its parts tells how many it has.
            # Older segments are listed whole (no parts): unknown, not 0 —
            # a 0 here made drain() skip a missing segment at once, silently.
            if nparts:
                seg_parts[msn] = nparts
            msn += 1
            nparts = 0
            want_uri = False
    return init, entries, seg_parts


_CTX = None


def _ctx_values():
    """(Image, Media, WebSocket) resource contexts, looked up once. The
    WebSocket member is spelled `Websocket` in the WebView2 SDK (older
    builds may differ) — a wrong name made every request hook fail, so the
    chat socket and ad hosts were never blocked."""
    global _CTX
    if _CTX is None:
        from Microsoft.Web.WebView2.Core import CoreWebView2WebResourceContext as Ctx
        ws = getattr(Ctx, "Websocket", None) or getattr(Ctx, "WebSocket", None)
        _CTX = (Ctx.Image, Ctx.Media, ws)
    return _CTX


def parse_durations(text: str) -> dict:
    """{msn: EXTINF seconds} for a media playlist (for the Player mirror)."""
    out, msn, dur = {}, 0, None
    for raw in text.splitlines():
        line = raw.strip()
        if line.startswith("#EXT-X-MEDIA-SEQUENCE:"):
            try:
                msn = int(line.split(":", 1)[1])
            except ValueError:
                pass
        elif line.startswith("#EXTINF:"):
            try:
                dur = float(line[8:].split(",", 1)[0])
            except ValueError:
                dur = None
        elif line and not line.startswith("#") and dur is not None:
            out[msn] = dur
            msn += 1
            dur = None
    return out


_CODECS = re.compile(r'CODECS="([^"]+)"')


class _Track:
    """One rendition kind ('video' or 'audio'): maps files to playlist
    positions and appends them to the current piece in order."""

    def __init__(self, sess, kind):
        self.sess, self.kind = sess, kind
        self.entries = {}       # path → key
        self.seg_parts = {}     # msn → number of parts
        self.init_path = None
        self.init_data = {}     # init path → bytes
        self.pending = {}       # key → (tmp file, arrival ts)
        self.unknown = {}       # path → (tmp file, ts) — not in a playlist yet
        self.next = None        # (msn, part) to write next
        self.out = None         # open piece file
        self.out_piece = 0
        self.wrote_init = None
        self.wait_seg = False       # after a resume: skip to a segment start
        # Mirror for Player tiles: the last few whole segments, in memory,
        # only while a tile asked recently (see _Session.serve).
        self.durs = {}              # msn → EXTINF seconds
        self.mirror = collections.deque(maxlen=MIRROR_SEGS)   # (seq, init, dur, bytes)
        self.m_msn = None           # segment being collected
        self.m_init = None
        self.m_buf = []
        self.m_seq = 0              # our own gap-free sequence number

    def _mirror_add(self, data, complete):
        msn = self.next[0] if self.next else -1
        if self.m_msn is not None and msn != self.m_msn:
            self._mirror_flush()
        if self.m_msn is None:
            self.m_msn, self.m_init = msn, self.init_path
        self.m_buf.append(data)
        if complete:
            self._mirror_flush()

    def _mirror_flush(self):
        if self.m_buf and self.m_init in self.init_data:
            dur = self.durs.get(self.m_msn) or 2.0
            self.mirror.append((self.m_seq, self.m_init, dur, b"".join(self.m_buf)))
            self.m_seq += 1
        self.m_msn, self.m_init, self.m_buf = None, None, []

    def _mirror_reset(self):
        self.mirror.clear()
        self.m_msn, self.m_init, self.m_buf = None, None, []

    # all methods run under sess.lock
    def playlist(self, init, entries, seg_parts):
        if init and init != self.init_path:
            if self.init_path is not None:
                self.sess._roll_piece()       # quality switch → new piece
            self.init_path = init
        self.entries.update(entries)
        for m, n in seg_parts.items():        # a segment's part count never changes
            self.seg_parts.setdefault(m, n)
        if len(self.entries) > 4000:          # keep the maps small on long shows
            for p in list(self.entries)[:2000]:
                del self.entries[p]
        if len(self.seg_parts) > 4000:
            for m in sorted(self.seg_parts)[:2000]:
                del self.seg_parts[m]
        for p in [p for p in self.unknown if p in self.entries]:
            tmp, ts = self.unknown.pop(p)
            self._add(self.entries[p], tmp, ts)
        self.drain()

    def media(self, path, tmp):
        now = time.monotonic()
        if path in self.init_data or path == self.init_path:
            try:
                with open(tmp, "rb") as f:
                    self.init_data[path] = f.read()
            finally:
                _rm(tmp)
            self.drain()
            return
        key = self.entries.get(path)
        if key is None:
            self.unknown[path] = (tmp, now)
        else:
            self._add(key, tmp, now)
        for p, (t, ts) in list(self.unknown.items()):   # never identified
            if now - ts > 60:
                del self.unknown[p]
                _rm(t)
        self.drain()

    def _add(self, key, tmp, ts):
        if key in self.pending or (self.next and _pos(key) < self.next):
            _rm(tmp)                          # duplicate / already past it
            return
        self.pending[key] = (tmp, ts)

    def drain(self):
        while self.pending:
            if self.init_path is None or self.init_path not in self.init_data:
                return                        # wait for the init section
            if self.next is None:
                self.next = min(_pos(k) for k in self.pending)
            msn, part = self.next
            seg = ("seg", msn, 0)
            if seg in self.pending:
                tmp, _ = self.pending.pop(seg)
                if part == 0:
                    self._write(tmp, complete=True)
                else:
                    _rm(tmp)                  # its parts are already written
                self.next = (msn + 1, 0)
                self._maybe_split()
                continue
            pk = ("part", msn, part)
            if pk in self.pending:
                tmp, _ = self.pending.pop(pk)
                n = self.seg_parts.get(msn)
                self._write(tmp, complete=n is not None and part + 1 >= n)
                self.next = (msn + 1, 0) if n is not None and part + 1 >= n else (msn, part + 1)
                self._maybe_split()
                continue
            n = self.seg_parts.get(msn)
            if n is not None and part >= n:
                self.next = (msn + 1, 0)
                self._maybe_split()
                continue
            oldest = min(ts for _, ts in self.pending.values())
            if time.monotonic() - oldest < GAP_SECS:
                return
            later = sorted(_pos(k) for k in self.pending if _pos(k) > self.next)
            if not later:
                return
            self.sess.gaps += 1
            logger.info("[browser rec] %s %s: gap at %s, skipping to %s",
                        self.sess.name, self.kind, self.next, later[0])
            self.next = later[0]
            for k in [k for k in self.pending if _pos(k) < self.next]:
                _rm(self.pending.pop(k)[0])

    def _maybe_split(self):
        """Max File Size: start a new piece at a whole-segment boundary."""
        s = self.sess
        limit = s.mgr.max_bytes()
        if (self.kind == "video" and limit and self.next and self.next[1] == 0
                and s.piece_bytes >= limit):
            logger.info("[browser rec] %s: max file size reached, new part", s.name)
            s._roll_piece()

    def _write(self, tmp, complete=False):
        """`complete`: this file ends its segment (mirror flushes it)."""
        s = self.sess
        try:
            # Player tiles watching this room: keep a copy for the mirror
            # (also while paused — pausing only stops saving).
            if s.mirror_on():
                try:
                    with open(tmp, "rb") as f:
                        self._mirror_add(f.read(), complete)
                except OSError:
                    pass
            elif self.mirror or self.m_buf:
                self._mirror_reset()
            # Paused from the window's ■ Stop button: video still arrives (the
            # "show ended" timer keeps working) but isn't saved. After ● Start,
            # each track waits for a whole-segment start so the new part
            # begins cleanly.
            if s.paused or (self.wait_seg and self.next and self.next[1] != 0):
                s.last_video = time.monotonic()
                return
            self.wait_seg = False
            if self.out is None or self.out_piece != s.piece:
                self.close()
                self.out_piece = s.piece
                path = os.path.join(s.tmpdir, f"{self.kind}_{s.piece:03d}.mp4")
                if not os.path.exists(path):
                    self.wrote_init = None    # new file → it needs the init
                self.out = open(path, "ab")
                s.pieces.setdefault(s.piece, {})[self.kind] = path
            if self.wrote_init != self.init_path:
                self.out.write(self.init_data[self.init_path])
                self.wrote_init = self.init_path
            with open(tmp, "rb") as f:
                shutil.copyfileobj(f, self.out, 1 << 20)
            size = os.path.getsize(tmp)
            s.bytes += size
            s.piece_bytes += size
            s.last_video = time.monotonic()
        except OSError as e:
            s.error = f"write failed: {e}"
            logger.warning("[browser rec] %s: %s", s.name, s.error)
        finally:
            _rm(tmp)

    def reset_order(self):
        self.next = None

    def restart(self):
        """The page is being reloaded: drop files that never found their
        place, and start the next part at a whole segment."""
        for tmp, _ in list(self.pending.values()) + list(self.unknown.values()):
            _rm(tmp)
        self.pending.clear()
        self.unknown.clear()
        self.wait_seg = True

    def close(self):
        if self.out:
            try:
                self.out.close()
            except OSError:
                pass
            self.out = None


def _pos(key):
    return (key[1], key[2])


def _rm(path):
    try:
        os.remove(path)
    except OSError:
        pass


class _Session:
    def __init__(self, mgr, name):
        self.mgr, self.name = mgr, name
        self.lock = threading.RLock()
        self.state = "opening"      # opening/age gate?/recording/saving/done/failed/stopped
        self.reason = ""            # why it finished (finish(reason))
        self.batch = False          # stopped with others (_stop_batch): saving takes turns
        self.paused = False         # window's ■ Stop: video not saved until ● Start
        self.dim_linked = True      # dim slider follows the shared level
        self.dim_own = mgr.dim      # this window's level while unlinked
        self.core = None            # CoreWebView2, set in _attach
        self.mirror_until = 0.0     # Player tiles asked recently → keep a mirror
        self.codecs = ""            # CODECS of the room's quality list
        self._init_ids = {}         # init path → small id for mirror URLs
        self.ended = 0.0            # when saving finished (time.time())
        self.stopped = 0.0          # when recording stopped (time.time()); freezes the panel's time
        self.error = ""
        self.window = None
        self.started = time.time()
        self.opened_mono = time.monotonic()
        self.last_video = 0.0
        self.reopen_secs = AUTO_REOPEN_SECS
        self.stall_next = 0.0       # frozen room: when to look again
        self.stall_check = False    # a live check is running
        self.reloads = 0
        self.bytes = 0
        self._down_lock = threading.Lock()
        self._down = collections.deque()    # (arrival, bytes) over SPEED_WINDOW, for speed()
        self._down_t0 = 0.0                 # first download, so a new room isn't under-read
        self.gaps = 0
        self.body_misses = 0
        self.refetch_asked = 0       # empty bodies re-fetched by the page
        self.refetch_ok = 0
        self._refetched = set()
        self.blocked = 0
        self.non200 = 0
        self.diag = 0
        self.diag_errs = 0
        self.piece_bytes = 0
        self.q = queue.Queue()
        self.worker = None
        self.ui_sched = None
        self.piece = 1
        self.pieces = {}            # piece → {kind: path}
        self.audio_paths = set()
        self.tracks = {"video": _Track(self, "video"), "audio": _Track(self, "audio")}
        self.allow_ws = mgr.allow_ws
        self.reloaded = False
        self._finishing = False
        self.finished = threading.Event()
        self.base_name = (f"{name}_{SITE_TAG}_"
                          f"{datetime.now().strftime('%Y%m%d_%H%M%S')}")
        root = os.path.join(mgr.output_dir(), ".browser_rec_tmp")
        os.makedirs(root, exist_ok=True)
        self.tmpdir = tempfile.mkdtemp(prefix=f"{name}_", dir=root)
        self.result = []            # finished file paths

    # ── window + hooks ──
    def open(self):
        import webview
        self.window = webview.create_window(
            f"Browser rec · {self.name}", html=_BLANK,
            width=640, height=420, background_color="#0b0b0d",
            minimized=self.mgr.start_minimized())
        self.window.events.loaded += self._on_first_load
        self.window.events.closed += self._on_closed
        self.worker = threading.Thread(target=self._worker, daemon=True,
                                       name=f"browser-rec-{self.name}")
        self.worker.start()

    def _on_first_load(self):
        self.window.events.loaded -= self._on_first_load
        try:
            self._ui(self._attach)
        except Exception as e:
            logger.exception("[browser rec] %s: hook failed", self.name)
            self._fail(f"couldn't hook the browser window: {e}")
            return
        logger.info("[browser rec] %s: hooks attached, loading the room", self.name)
        self.window.load_url(room_url(self.name))
        self.state = "loading"

    def _ui(self, fn):
        """Run fn on the window's UI thread (WebView2 objects live there)."""
        from System import Func, Type
        form = self.window.native

        def _call():
            fn()
            return None
        form.Invoke(Func[Type](_call))

    def _attach(self):
        browser = self.window.native.browser
        core = browser.webview.CoreWebView2
        self.core = core
        # pywebview's own scheduler for the window's UI thread: response
        # bodies are WebView2 COM objects and are read on that thread.
        self.ui_sched = browser.syncContextTaskScheduler
        core.WebResourceRequested += self._on_request
        core.WebResourceResponseReceived += self._on_response
        core.WebMessageReceived += self._on_msg
        # Lock the player to the highest quality (runs in every page before
        # the site's own scripts; must be added before the room URL loads).
        try:
            try:
                cap = max(0, int(self.mgr.quality() or 0))
            except Exception:
                cap = 0
            core.AddScriptToExecuteOnDocumentCreatedAsync(
                _TOP_QUALITY_JS.replace("__SX_MAXH__", str(cap)))
            core.AddScriptToExecuteOnDocumentCreatedAsync(_PLAYER_ONLY_JS)
        except Exception as e:
            self.mgr.log(f"[browser rec] {self.name}: page scripts not added ({e})", "warn")

    def _on_request(self, sender, args):
        try:
            uri = str(args.Request.Uri)
            host = _host(uri)
            if host.endswith("mmcdn.com"):
                return                         # video / player files always pass
            img, media, ws = _ctx_values()
            ctx = args.ResourceContext
            block = (ctx == img or ctx == media
                     or (ws is not None and ctx == ws and not self.allow_ws)
                     or any(host == h or host.endswith("." + h) for h in _AD_HOSTS))
            if block:
                args.Response = self.core.Environment.CreateWebResourceResponse(
                    None, 204, "No Content", "")
                self.blocked += 1
        except Exception as e:
            self._diag_err("request hook", e)

    def _on_response(self, sender, args):
        try:
            uri = str(args.Request.Uri)
            if not _host(uri).endswith("mmcdn.com") or self.finished.is_set():
                return
            status = int(args.Response.StatusCode)
            if self.diag < DIAG_RESPONSES:
                self.diag += 1
                try:
                    clen = args.Response.Headers.GetHeader("Content-Length")
                except Exception:
                    clen = "?"
                logger.info("[browser rec] %s: video response %s → %s (length %s)",
                            self.name, _path(uri).rsplit("/", 1)[-1], status, clen)
            if status != 200:
                self.non200 += 1
                return
            from System import Action
            from System.IO import Stream
            from System.Threading.Tasks import Task
            task = args.Response.GetContentAsync()
            task.ContinueWith(Action[Task[Stream]](lambda t: self._got(uri, t)),
                              self.ui_sched)
        except Exception as e:
            self._diag_err("response hook", e)

    def _got(self, uri, t):
        """On the UI thread: copy the body out (.NET side only), queue it."""
        try:
            if t.IsFaulted or t.IsCanceled or t.Result is None:
                self.body_misses += 1
                why = (str(t.Exception.InnerException.Message)
                       if t.IsFaulted and t.Exception is not None else
                       "cancelled" if t.IsCanceled else "no body")
                self._diag_err(f"body of {_path(uri).rsplit('/', 1)[-1]}", why)
                self._refetch(uri)
                return
            stream = t.Result
            path = _path(uri)
            if path.endswith(".m3u8"):
                from System.IO import StreamReader
                text = str(StreamReader(stream).ReadToEnd())
                self._count_down(len(text))
                self.q.put(("pl", uri, text))
                return
            from System.IO import FileStream, FileMode
            fd, tmp = tempfile.mkstemp(suffix=".frag", dir=self.tmpdir)
            os.close(fd)
            fs = FileStream(tmp, FileMode.Create)
            try:
                stream.CopyTo(fs)
                self._count_down(int(fs.Length))
            finally:
                fs.Close()
            self.q.put(("media", path, tmp))
        except Exception as e:
            self.body_misses += 1
            self._diag_err("reading a response", e)
            self._refetch(uri)

    def _count_down(self, n):
        """n bytes of video/playlist arrived (saved or not: a paused room
        still downloads). Feeds the header's ↓ meter and speed()."""
        now = time.monotonic()
        self.mgr.count_down(n)
        with self._down_lock:
            self._down_t0 = self._down_t0 or now
            self._down.append((now, n))
            while now - self._down[0][0] > SPEED_WINDOW:
                self._down.popleft()

    def speed(self) -> float:
        """This room's download speed now, in Mbps (0 once it has ended)."""
        if self.finished.is_set():
            return 0.0
        now = time.monotonic()
        with self._down_lock:
            n = sum(b for t, b in self._down if now - t <= SPEED_WINDOW)
            secs = min(SPEED_WINDOW, max(3.0, now - self._down_t0))
        return n * 8 / secs / 1e6

    def _refetch(self, uri):
        """UI thread: have the room page fetch `uri` again and post the bytes
        back (sx frag message). Once per URL; video/audio/init files only."""
        if _path(uri).endswith(".m3u8") or uri in self._refetched or self.core is None:
            return
        if len(self._refetched) > 3000:
            self._refetched.clear()
        self._refetched.add(uri)
        self.refetch_asked += 1
        try:
            self.core.ExecuteScriptAsync(
                "window.__sxRefetch && window.__sxRefetch(%s)" % json.dumps(uri))
        except Exception as e:
            self._diag_err("refetch", e)

    def _frag(self, cmd):
        """Bytes of a re-fetched piece from the room page → the normal queue."""
        url = str(cmd.get("sxfrag") or "")
        if "b" not in cmd:
            self._diag_err(f"refetch of {_path(url).rsplit('/', 1)[-1]}", cmd.get("err"))
            return
        data = base64.b64decode(cmd["b"])
        fd, tmp = tempfile.mkstemp(suffix=".frag", dir=self.tmpdir)
        with os.fdopen(fd, "wb") as f:
            f.write(data)
        self.refetch_ok += 1
        self._count_down(len(data))      # its first download had no body to count
        self.q.put(("media", _path(url), tmp))

    def _diag_err(self, what, err):
        """INFO-level for the first few failures, so a failed test is readable."""
        self.diag_errs += 1
        if self.diag_errs <= DIAG_ERRORS:
            logger.info("[browser rec] %s: %s failed: %s", self.name, what, err)

    def _worker(self):
        """Parses playlists and appends media off the UI thread."""
        while True:
            item = self.q.get()
            if item is None:
                return
            try:
                if item[0] == "pl":
                    self._playlist(item[1], item[2])
                else:
                    self._media(item[1], item[2])
            except Exception:
                logger.exception("[browser rec] %s: processing failed", self.name)

    # ── data ──
    def _playlist(self, uri, text):
        with self.lock:
            if self.finished.is_set():
                return
            if "#EXT-X-STREAM-INF" in text:
                self.audio_paths |= parse_master(text, uri)
                m = _CODECS.search(text)      # for the Player mirror's master
                if m:
                    self.codecs = m.group(1)
                return
            init, entries, seg_parts = parse_media(text, uri)
            kind = "audio" if _path(uri) in self.audio_paths else "video"
            tr = self.tracks[kind]
            tr.durs.update(parse_durations(text))
            if len(tr.durs) > 400:
                for k in sorted(tr.durs)[:200]:
                    del tr.durs[k]
            tr.playlist(init, entries, seg_parts)

    def _media(self, path, tmp):
        with self.lock:
            if self.finished.is_set():
                _rm(tmp)
                return
            for tr in self.tracks.values():
                if path == tr.init_path or path in tr.entries or path in tr.init_data:
                    tr.media(path, tmp)
                    break
            else:
                # Not in any playlist yet (preload hint / race): park it on
                # video; audio files are always named in their playlist first.
                self.tracks["video"].media(path, tmp)
            # last_video also moves while paused (opened paused: no bytes yet)
            if (self.bytes or self.last_video) and self.state in ("loading", "opening"):
                self.state = "recording"
                self.mgr.log(f"Browser rec: {self.name} " +
                             ("ready, paused — press ● Start recording in its window"
                              if self.paused else "recording"), "accent")

    # ── Player mirror (served by the relay at /b/<name>/...) ──
    def mirror_on(self) -> bool:
        return time.monotonic() < self.mirror_until

    def _wait_segs(self, track, n, secs=10.0):
        end = time.monotonic() + secs
        while len(track.mirror) < n and time.monotonic() < end and not self.finished.is_set():
            time.sleep(0.25)

    def serve(self, sub: str):
        """One mirror request → (status, content type, body). A plain (not
        low-latency) live HLS stream of the last MIRROR_SEGS segments, built
        from the files this window's player already downloaded."""
        self.mirror_until = time.monotonic() + MIRROR_IDLE_SECS
        video, audio = self.tracks["video"], self.tracks["audio"]
        has_audio = bool(self.audio_paths)
        if sub == "master.m3u8":
            self._wait_segs(video, 1)
            if not video.mirror:
                return 503, "text/plain", b"no video yet"
            inf = "#EXT-X-STREAM-INF:BANDWIDTH=6000000"
            if self.codecs:
                inf += f',CODECS="{self.codecs}"'
            lines = ["#EXTM3U", "#EXT-X-VERSION:7", "#EXT-X-INDEPENDENT-SEGMENTS"]
            if has_audio:
                lines.append('#EXT-X-MEDIA:TYPE=AUDIO,GROUP-ID="a",NAME="audio",'
                             'DEFAULT=YES,AUTOSELECT=YES,URI="a.m3u8"')
                inf += ',AUDIO="a"'
            lines += [inf, "v.m3u8", ""]
            return 200, "application/vnd.apple.mpegurl", "\n".join(lines).encode()
        kind = {"v": "video", "a": "audio"}.get(sub[:1])
        tr = self.tracks.get(kind) if kind else None
        if tr is None:
            return 404, "text/plain", b"not found"
        if sub in ("v.m3u8", "a.m3u8"):
            self._wait_segs(tr, 2)
            with self.lock:
                items = [(q, i, d) for q, i, d, _ in tr.mirror]
            if not items:
                return 503, "text/plain", b"no segments yet"
            out = ["#EXTM3U", "#EXT-X-VERSION:7",
                   f"#EXT-X-TARGETDURATION:{max(1, math.ceil(max(d for _, _, d in items)))}",
                   f"#EXT-X-MEDIA-SEQUENCE:{items[0][0]}"]
            prev = None
            for q, i, d in items:
                if i != prev:
                    if prev is not None:
                        out.append("#EXT-X-DISCONTINUITY")
                    iid = self._init_ids.setdefault(i, len(self._init_ids) + 1)
                    out.append(f'#EXT-X-MAP:URI="{sub[0]}_init_{iid}.mp4"')
                    prev = i
                out += [f"#EXTINF:{d:.3f},", f"{sub[0]}_{q}.m4s"]
            out.append("")
            return 200, "application/vnd.apple.mpegurl", "\n".join(out).encode()
        m = re.fullmatch(r"[va]_init_(\d+)\.mp4", sub)
        if m:
            iid = int(m.group(1))
            path = next((p for p, n in self._init_ids.items() if n == iid), None)
            data = tr.init_data.get(path) if path else None
            if data is None:
                return 404, "text/plain", b"no init"
            return 200, "video/mp4", data
        m = re.fullmatch(r"[va]_(\d+)\.m4s", sub)
        if m:
            q = int(m.group(1))
            with self.lock:
                hit = next((b for s2, _, _, b in tr.mirror if s2 == q), None)
            if hit is None:
                return 404, "text/plain", b"gone"
            return 200, "video/mp4", hit
        return 404, "text/plain", b"not found"

    def set_paused(self, paused: bool) -> bool:
        """The window's Stop/Start buttons. Stop closes the current part (the
        next Start writes a new `_partNNN`); everything is saved when the
        recording ends. Only while recording. Returns the new paused state."""
        with self.lock:
            if self.finished.is_set() or self.state != "recording" or paused == self.paused:
                return self.paused
            self.paused = paused
            if paused:
                self._roll_piece()
            else:
                for tr in self.tracks.values():
                    tr.wait_seg = True
        self.mgr.log(f"Browser rec: {self.name} " +
                     ("paused (not saving)" if paused else "recording again (new part)"),
                     "warn" if paused else "accent")
        if paused:
            self.mgr.on_window_stop(self.name)
        return paused

    def _ui_state(self):
        return {"paused": self.paused, "state": self.state,
                "elapsed": int(time.time() - self.started), "bytes": self.bytes,
                "dim": self.dim_level(), "linked": self.dim_linked}

    def dim_level(self) -> int:
        return self.mgr.dim if self.dim_linked else self.dim_own

    def push_dim(self):
        """Send this window its current dim level (another window changed it)."""
        core, win = self.core, self.window
        if core is None or win is None:
            return
        js = "window.__sxDim && window.__sxDim(%d, %s)" % (
            self.dim_level(), "true" if self.dim_linked else "false")
        try:
            # BeginInvoke (async): called from another window's UI handler,
            # so never wait on this window's thread.
            from System import Action
            win.native.BeginInvoke(Action(lambda: core.ExecuteScriptAsync(js)))
        except Exception:
            pass

    def _on_msg(self, sender, args):
        """Room-window buttons talk to us through pywebview's message channel:
        ["console", "\\"sx:toggle\\"", 0] — pywebview just print()s a
        "console" message (a no-op under pythonw), so nothing else reacts."""
        try:
            msg = json.loads(args.WebMessageAsJson)
            if not (isinstance(msg, list) and len(msg) == 3 and msg[0] == "console"):
                return
            cmd = json.loads(msg[1])
            if isinstance(cmd, dict) and "sxfrag" in cmd:
                if not self.finished.is_set():
                    self._frag(cmd)
                return
            if not isinstance(cmd, str):
                return
            if cmd.startswith("sx:dim:"):            # slider moved (already shown here)
                v = max(0, min(100, int(cmd[7:])))
                if self.dim_linked:
                    self.mgr.set_dim(v, source=self)
                else:
                    self.dim_own = v
                return
            if cmd.startswith("sx:link:"):           # 🔗 toggled in this window
                self.dim_linked = cmd.endswith("1")
                if not self.dim_linked:
                    self.dim_own = self.mgr.dim      # unlink keeps the current level
            elif cmd == "sx:toggle":
                self.set_paused(not self.paused)
            elif cmd != "sx:hello":
                return
            sender.ExecuteScriptAsync(
                "window.__sxState && window.__sxState(%s)" % json.dumps(self._ui_state()))
        except Exception:
            pass

    def _roll_piece(self):
        for tr in self.tracks.values():
            tr.close()
            tr.reset_order()
        if self.pieces.get(self.piece):
            self.piece += 1
            self.piece_bytes = 0

    # ── lifecycle ──
    def tick(self):
        """Called every few seconds by the manager."""
        if self.finished.is_set():
            return
        now = time.monotonic()
        if self.state in ("opening", "loading"):
            if (not self.reloaded and not self.allow_ws
                    and now - self.opened_mono > NO_VIDEO_RELOAD_SECS):
                # The player may need the page's websocket — allow it for this
                # and later windows, reload this one once.
                self.reloaded = True
                self.allow_ws = self.mgr.allow_ws = True
                self.mgr.log(f"Browser rec: {self.name} — no video yet, reloading "
                             "with chat connection allowed", "warn")
                try:
                    self.window.load_url(room_url(self.name))
                except Exception:
                    pass
                self.opened_mono = now
            elif now - self.opened_mono > 180 and not self.bytes:
                if self.body_misses:
                    hint = (f" (the page's video couldn't be read — "
                            f"{self.body_misses} unreadable responses; see the log)")
                elif self.non200 and not self.diag_errs:
                    hint = (f" (the player only made partial requests — "
                            f"{self.non200} non-200 video responses; see the log)")
                else:
                    hint = (" — if the page shows an age check, click it once "
                            "and start again")
                self.finish(f"no video after 3 minutes{hint}", close=False)
            return
        if (self.stalled(now) and now >= self.stall_next and not self.stall_check
                and self.mgr.reload_turn(now)):
            self.stall_check = True
            threading.Thread(target=self._stalled, daemon=True,
                             name=f"browser-rec-stall-{self.name}").start()

    def stalled(self, now=None) -> bool:
        """Recording, but no new video for STALL_SECS."""
        return (self.state == "recording" and not self._finishing
                and (now or time.monotonic()) - self.last_video > STALL_SECS)

    def _stalled(self):
        """Video stopped: finish if the room isn't live any more, else reload
        the page in this window and keep recording."""
        try:
            try:
                live = self.mgr.is_live(self.name)
            except Exception:
                logger.exception("[browser rec] %s: live check failed", self.name)
                live = None                 # unknown: treat as still live
            if self._finishing or not self.stalled():
                return                      # stopped, or video came back
            if live is False:
                self.finish("show ended")
                return
            quiet = time.monotonic() - self.last_video
            if quiet > STALL_GIVE_UP_SECS:
                self.finish(f"show ended (no new video for {quiet / 60:.0f} min)")
                return
            with self.lock:
                for tr in self.tracks.values():
                    tr.restart()
                self._roll_piece()          # the page starts again: new part
            self.reloads += 1
            self.stall_next = time.monotonic() + STALL_RETRY_SECS
            self.mgr.log(f"Browser rec: {self.name} — video froze but the room is "
                         "still live, reloading it", "warn")
            win = self.window
            if win is not None:
                win.load_url(room_url(self.name))
        except Exception:
            logger.exception("[browser rec] %s: reload failed", self.name)
            self.stall_next = time.monotonic() + STALL_RETRY_SECS
        finally:
            self.stall_check = False

    def _on_closed(self):
        if not self.finished.is_set():
            self.window = None
            threading.Thread(target=self.finish, args=("window closed",),
                             daemon=True).start()

    def _fail(self, msg):
        self.error = msg
        self.finish(msg, close=False)

    def finish(self, reason="stopped", close=True):
        with self.lock:
            if self._finishing:
                return
            self._finishing = True
        self.reason = reason
        # The panel's time stops here; a show that ended stops at its last
        # video, not 60 s later when the stall timer noticed.
        stop = time.time()
        if reason.startswith("show ended") and self.last_video:
            stop -= max(0.0, time.monotonic() - self.last_video)
        self.stopped = stop
        # Let the worker append what's already queued, then stop it.
        if self.worker is not None:
            self.q.put(None)
            self.worker.join(timeout=15)
        logger.info("[browser rec] %s: finishing (%s) — %d bytes, %d gaps, "
                    "%d blocked requests, %d unreadable (%d re-fetched by the page, "
                    "%d recovered), %d non-200, %d reloads",
                    self.name, reason, self.bytes, self.gaps, self.blocked,
                    self.body_misses, self.refetch_asked, self.refetch_ok, self.non200, self.reloads)
        with self.lock:
            self.finished.set()
            for tr in self.tracks.values():
                tr.drain()
                tr.close()
            for tr in self.tracks.values():
                for tmp, _ in list(tr.pending.values()) + list(tr.unknown.values()):
                    _rm(tmp)
        self.state = "saving"
        win, self.window = self.window, None
        if close and win is not None:
            try:
                win.destroy()
            except Exception:
                pass
        try:
            if self.batch:
                # Every window is stopped at once, but only a few recordings
                # are joined at a time: each needs room for a copy of a part.
                with self.mgr.batch_saves:
                    self._save()
            else:
                self._save()
        except Exception as e:
            logger.exception("[browser rec] %s: save failed", self.name)
            self.error = f"save failed: {e}"
        self.ended = time.time()
        # You stopped/closed it, or it failed: AUTO leaves this model alone
        # until it's been seen offline. No video at all (age check, busy PC):
        # AUTO tries again after AUTO_RETRY_SECS.
        if reason.startswith("no video"):
            self.reopen_secs = AUTO_RETRY_SECS
        elif reason in ("stopped", "window closed") or not self.result:
            # (A low-disk stop isn't the model's fault: AUTO may reopen it.)
            if reason not in ("app closing", LOW_DISK_REASON):
                self.mgr._hold.add(self.name)
        if self.result:
            self.state = "done"
            self.mgr.log(f"Browser rec: {self.name} saved "
                         f"{', '.join(os.path.basename(p) for p in self.result)} "
                         f"— {reason}", "accent")
        else:
            self.state = "failed"
            self.error = self.error or reason
            self.mgr.log(f"Browser rec: {self.name} — nothing saved ({self.error})", "warn")

    def _save(self):
        pieces = [(i, p) for i, p in sorted(self.pieces.items()) if p.get("video") or p.get("audio")]
        if not pieces:
            shutil.rmtree(self.tmpdir, ignore_errors=True)
            return
        out_dir = self.mgr.output_dir()
        ffmpeg = self.mgr.ffmpeg()
        multi = len(pieces) > 1
        keep_tmp = False
        for n, (_, files) in enumerate(pieces, 1):
            tag = f"_part{n:03d}" if multi else ""
            dest = os.path.join(out_dir, f"{self.base_name}{tag}.ts")
            inputs = [files[k] for k in ("video", "audio") if files.get(k)]
            cmd = [ffmpeg, "-hide_banner", "-loglevel", "error", "-y"]
            for f in inputs:
                cmd += ["-i", f]
            for i in range(len(inputs)):
                cmd += ["-map", str(i)]
            # Written under a name the pipeline ignores (*.ts only), then
            # renamed, so a long remux is never picked up half-written.
            partial = dest + ".partial"
            cmd += ["-c", "copy", "-f", "mpegts", partial]
            ok = False
            # Two tries: a remux that failed while several rooms were saving
            # at once (12 Dec: 7 at the same instant, no ffmpeg message)
            # worked fine when run again. A failure leaves raw _video/_audio
            # MP4s that the pipeline never picks up.
            for attempt in (1, 2):
                if not ffmpeg or ok:
                    break
                if attempt > 1:
                    time.sleep(5)
                try:
                    r = subprocess.run(cmd, capture_output=True, timeout=1800,
                                       creationflags=getattr(subprocess, "CREATE_NO_WINDOW", 0))
                    if (r.returncode == 0 and os.path.isfile(partial)
                            and os.path.getsize(partial) > 0):
                        os.replace(partial, dest)
                        ok = True
                    else:
                        _rm(partial)
                        logger.warning("[browser rec] %s: ffmpeg remux failed (attempt %d, "
                                       "exit %s, %s): %s", self.name, attempt, r.returncode,
                                       os.path.basename(dest),
                                       r.stderr.decode("utf-8", "replace")[-400:])
                except (OSError, subprocess.SubprocessError) as e:
                    _rm(partial)
                    logger.warning("[browser rec] %s: ffmpeg failed (attempt %d): %s",
                                   self.name, attempt, e)
            if ok:
                self.result.append(dest)
                # Free this part's temp files now, so saving a long recording
                # needs extra room for one part, not for the whole show.
                for f in inputs:
                    _rm(f)
            else:
                # Keep the raw MP4s next to where the .ts would be.
                for k, f in files.items():
                    raw = os.path.join(out_dir, f"{self.base_name}{tag}_{k}.mp4")
                    try:
                        shutil.move(f, raw)
                        self.result.append(raw)
                    except OSError:
                        keep_tmp = True
        if not keep_tmp:
            shutil.rmtree(self.tmpdir, ignore_errors=True)

    def status(self):
        el = int(max(0, (self.stopped or time.time()) - self.started))
        return {"name": self.name, "state": self.state, "elapsed": el, "paused": self.paused,
                "bytes": self.bytes, "mbps": round(self.speed(), 1),
                "gaps": self.gaps, "error": self.error,
                "files": [os.path.basename(p) for p in self.result]}


class BrowserRecorder:
    """Owns the browser-recording windows. `log(msg, kind)` reports to the app
    log; `output_dir()` / `ffmpeg()` are read when needed."""

    def __init__(self, log, output_dir, ffmpeg, max_size_mb=lambda: 0,
                 dim=0, autostart=lambda: True, quality=lambda: 0,
                 minimized=lambda: False, low_disk=lambda: None,
                 nonstop=lambda name: False, on_window_stop=lambda name: None,
                 is_live=lambda name: None):
        self.log, self.output_dir, self.ffmpeg = log, output_dir, ffmpeg
        self._max_size_mb = max_size_mb
        self.minimized = minimized      # open new room windows minimized
        self._low_disk = low_disk       # low-disk guard: free GB while it blocks, else None
        self.nonstop = nonstop         # nonstop(name): Stop All / low disk don't stop it
        self.on_window_stop = on_window_stop   # ■ Stop pressed in a room window
        self.is_live = is_live         # is_live(name): True / False / None (unknown)
        self._next_reload = 0.0
        self._next_auto = 0.0
        self._busy_noted = False       # "PC can't keep up" logged for this spell
        self.batch_saves = threading.Semaphore(BATCH_SAVES)
        # Dim slider in the room windows: one shared level for every linked
        # window, starting at the Settings default (moving a slider doesn't
        # change the default); unlinked windows keep their own.
        self.dim = max(0, min(100, int(dim or 0)))
        self.autostart = autostart   # Settings: save as soon as a window opens?
        self.quality = quality       # Settings: max video height, 0 = highest
        self.allow_ws = False
        self._down_lock = threading.Lock()
        self._down_total = 0
        self._lock = threading.Lock()
        self._sessions = {}          # name → _Session (active and finished)
        self._thread = None
        # AUTO: models not to open again until they've been seen offline
        # (you stopped/closed it, or it failed), and limit notes already logged.
        self._hold = set()
        self._limit_noted = set()

    # ── AUTO (Chaturbate models with AUTO on, see WebCore._cb_status) ──
    def auto_start(self, name) -> bool:
        """Open `name` because AUTO saw it online — unless it's already open,
        on hold, or its last recording ended under AUTO_REOPEN_SECS ago.
        Called on every online check, so it must be cheap and quiet."""
        with self._lock:
            if name in self._hold:
                return False
            s = self._sessions.get(name)
            if s is not None:
                if not s.finished.is_set() or s.state == "saving":
                    return False
                if time.time() - s.ended < s.reopen_secs:
                    return False
        if not self.nonstop(name) and self.low_disk() is not None:
            return False                 # the guard logged it; try again next check
        now = time.monotonic()
        if not self.nonstop(name) and self.overloaded(now):
            return False
        with self._lock:                 # one window at a time; the rest wait
            if now < self._next_auto:    # for their next online check
                return False
            self._next_auto = now + AUTO_OPEN_GAP_SECS
        self.dismiss(name)
        started, skipped = self.start([name], auto=True)
        if started:
            self._limit_noted.discard(name)
            self.log(f"AUTO → Browser rec: opening {name}", "accent")
            return True
        if skipped and name not in self._limit_noted:
            self._limit_noted.add(name)
            self.log(f"AUTO → Browser rec: {name} not opened — {skipped[0]}", "warn")
        return False

    def overloaded(self, now=None) -> bool:
        """Several rooms frozen at once: opening more would freeze more."""
        n = sum(s.stalled(now) for s in self.active())
        busy = n >= BUSY_STALLED
        if busy and not self._busy_noted:
            self.log(f"⚠ {n} browser recordings froze at once: this PC or the "
                     "connection can't keep up. AUTO won't open more windows "
                     "until they recover.", "warn")
        self._busy_noted = busy
        return busy

    def reload_turn(self, now) -> bool:
        """Frozen rooms take turns (called from the manager's loop only)."""
        if now < self._next_reload:
            return False
        self._next_reload = now + RELOAD_GAP_SECS
        return True

    def note_offline(self, name):
        """The model went offline: AUTO may open it again next time."""
        self._hold.discard(name)
        self._limit_noted.discard(name)

    def active(self):
        with self._lock:
            return [s for s in self._sessions.values() if not s.finished.is_set()]

    def count_down(self, n):
        with self._down_lock:
            self._down_total += n

    def bytes_downloaded(self) -> int:
        """Video bytes all room windows downloaded since the app started. They
        don't pass through the relay, so the ↓ meter adds them itself."""
        with self._down_lock:
            return self._down_total

    def busy(self) -> bool:
        """Any recording still open or still saving (app exit waits for it)."""
        with self._lock:
            return any(s.state in ("opening", "loading", "recording", "saving")
                       for s in self._sessions.values())

    def start(self, names, auto=False):
        """Open windows for `names` (already filtered to online Chaturbate
        models by the caller). Returns (started, skipped_reasons)."""
        started, skipped = [], []
        free = self.low_disk()
        if free is not None:
            # Non-stop models may start anyway.
            skipped = [f"{n} (low disk space: {free:.1f} GB free)"
                       for n in names if not self.nonstop(n)]
            names = [n for n in names if self.nonstop(n)]
            if not names:
                return [], skipped
        if not auto:                     # you asked for it: lift any AUTO hold
            for n in names:
                self._hold.discard(n)
        with self._lock:
            busy = {n for n, s in self._sessions.items() if not s.finished.is_set()}
            room = MAX_ACTIVE - len(busy)
            todo = []
            for n in names:
                if n in busy:
                    skipped.append(f"{n} (already open)")
                elif room <= 0:
                    skipped.append(f"{n} (limit {MAX_ACTIVE})")
                else:
                    todo.append(n)
                    room -= 1
            # Auto record off (Settings): windows you open start paused until
            # you press ● Start in them. AUTO-opened windows always record.
            try:
                paused = not auto and not self.autostart()
            except Exception:
                paused = False
            for n in todo:
                self._sessions[n] = _Session(self, n)
                self._sessions[n].paused = paused
        started = todo
        if todo:
            threading.Thread(target=self._open_staggered, args=(todo,),
                             daemon=True, name="browser-rec-open").start()
            self._ensure_thread()
        return started, skipped

    def _open_staggered(self, names):
        for i, n in enumerate(names):
            if i:
                time.sleep(OPEN_STAGGER_SECS)
            s = self._sessions.get(n)
            if not s or s.finished.is_set():
                continue
            try:
                s.open()
                self.log(f"Browser rec: opened {n}", "info")
            except Exception as e:
                logger.exception("[browser rec] open %s failed", n)
                s._fail(f"couldn't open a window: {e}")

    def stop(self, name):
        s = self._sessions.get(name)
        if s and not s.finished.is_set():
            threading.Thread(target=s.finish, args=("stopped",), daemon=True).start()
            return True
        return False

    def low_disk(self):
        """Free GB while the low-disk guard blocks recording, else None."""
        try:
            return self._low_disk()
        except Exception:
            logger.exception("[browser rec] low-disk check failed")
            return None                  # never block on a failed check

    def _low_disk_stop(self):
        """Low-disk guard tripped: stop and save every open recording
        (except Non-stop ones)."""
        if not any(not s._finishing and not self.nonstop(s.name)
                   for s in self.active()):
            return
        free = self.low_disk()
        if free is None:
            return
        n = self._stop_batch(LOW_DISK_REASON)
        self.log(f"⛔ Low disk space ({free:.1f} GB free): stopping and saving "
                 f"{n} browser recording(s)", "warn")

    def stop_everything(self) -> int:
        """Stop All: stop and save every open recording without waiting.
        Same as pressing Stop on each, but Non-stop ones keep going.
        Returns how many were stopped."""
        return self._stop_batch("stopped")

    def _stop_batch(self, reason) -> int:
        """Each finish() gets its own thread, so all stop writing now."""
        todo = [s for s in self.active()
                if not s._finishing and not self.nonstop(s.name)]
        for s in todo:
            s.batch = True
            threading.Thread(target=s.finish, args=(reason,), daemon=True).start()
        return len(todo)

    def stop_all(self):
        for s in self.active():
            s.finish("app closing")

    def start_minimized(self) -> bool:
        try:
            return bool(self.minimized())
        except Exception:
            return False

    def show(self, name):
        s = self._sessions.get(name)
        if s and s.window is not None:
            try:
                s.window.restore()
                s.window.show()
            except Exception:
                pass
            return True
        return False

    def max_bytes(self) -> int:
        """Max File Size setting in bytes (0 = no splitting)."""
        try:
            return max(0, int(float(self._max_size_mb() or 0) * 1048576))
        except (TypeError, ValueError):
            return 0

    def dismiss(self, name):
        with self._lock:
            s = self._sessions.get(name)
            if not (s and s.finished.is_set()):
                return
            del self._sessions[name]
        win, s.window = s.window, None   # failed session left its window open
        if win is not None:
            try:
                win.destroy()
            except Exception:
                pass

    def status(self):
        with self._lock:
            items = list(self._sessions.values())
        return [s.status() for s in items]

    def _ensure_thread(self):
        if self._thread is None:
            self._thread = threading.Thread(target=self._loop, daemon=True,
                                            name="browser-rec")
            self._thread.start()

    # ── Player tiles: mirror of what the room windows download ──
    def watchable(self, name) -> bool:
        """A live (not finished) browser recording exists for `name`."""
        s = self._sessions.get(name)
        return bool(s and not s.finished.is_set()
                    and s.state in ("opening", "loading", "recording"))

    def serve(self, path: str):
        """Relay callback for /b/<name>/<file>."""
        parts = path.split("/")          # ["", "b", name, file]
        if len(parts) != 4:
            return 404, "text/plain", b"not found"
        name = urllib.parse.unquote(parts[2]).lower()
        s = self._sessions.get(name)
        if not s or s.finished.is_set():
            return 404, "text/plain", b"no browser recording"
        return s.serve(parts[3])

    def set_dim(self, value, source=None):
        """A linked window moved its slider: every other linked window follows."""
        self.dim = max(0, min(100, int(value)))
        for s in self.active():
            if s is not source and s.dim_linked:
                s.push_dim()

    def _loop(self):
        while True:
            time.sleep(3)
            try:
                self._low_disk_stop()
            except Exception:
                logger.exception("[browser rec] low-disk stop failed")
            # Longest-waiting first, so every frozen room gets its reload turn.
            for s in sorted(self.active(), key=lambda s: s.stall_next):
                try:
                    s.tick()
                except Exception:
                    logger.exception("[browser rec] tick failed")
