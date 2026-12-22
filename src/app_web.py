"""
app_web.py — Scr33nX web UI (redesign) — native window shell.

Hosts the SAME engine as app.py (StreamRecorder, settings persistence, the
port-5200 control API, tray, pipeline, update check) but renders the
interface as HTML/CSS (src/webui/) inside a native pywebview window
(Windows WebView2 — no browser is involved). The classic Tk app stays
untouched and launchable.

Run with:  python src/app_web.py        (add --debug for devtools)
"""

import os
import re
import sys
import json
import time
import queue
import shutil
import ctypes
import threading
import subprocess
import webbrowser
from collections import deque
from concurrent.futures import ThreadPoolExecutor
from datetime import datetime
from typing import Optional

# Importing app reuses its module-level setup (rotating file log, crash
# handler) plus APP_VERSION and the HTTP API handler — so the extension/bot
# API behaves byte-identically. The Tk class is defined but never
# instantiated: no window, no Tk event loop.
import app as classic
from app import (_ApiHandler, _ApiServer, APP_VERSION, GITHUB_REPO, _API_PORT,
                 QUALITY_OPTIONS, _quality_label, _detect_browsers)
import audit
import browser_rec
import links as model_links
import recorder as recorder_mod
import cb_guard
import cb_relay
import urllib.parse
import netproxy
import ratelimit
import settings as settings_mod
from recorder import StreamRecorder, ModelStatus
from settings import load_settings, save_settings, save_pipeline_settings
from notifier import send_notification

import logging
log = logging.getLogger("webui")

_SRC = os.path.dirname(os.path.abspath(__file__))

_STATUS_STR = {
    ModelStatus.OFFLINE:   "offline",
    ModelStatus.ONLINE:    "online",
    ModelStatus.RECORDING: "recording",
    ModelStatus.ERROR:     "error",
    ModelStatus.CHECKING:  "checking",
    ModelStatus.PRIVATE:   "private",
}

_DASH_SITES = [
    ("chaturbate", "CB"),
    ("stripchat",  "SC"),
    ("camsoda",    "CS"),
    ("myfreecams", "MFC"),
]

_SITES = ("chaturbate", "stripchat", "camsoda", "myfreecams")

_SITE_URLS = {
    "chaturbate": "https://chaturbate.com/{}/",
    "stripchat":  "https://stripchat.com/{}/",
    "camsoda":    "https://camsoda.com/{}/",
    "myfreecams": "https://myfreecams.com/#{}",
}


def parse_model_input(raw: str, fallback_site: str) -> tuple[str, str]:
    """Username or URL → (name, site). Same rules as the classic app."""
    raw = (raw or "").strip().lower()
    for prefix in ("https://", "http://", "www."):
        if raw.startswith(prefix):
            raw = raw[len(prefix):]
    if raw.startswith("myfreecams.com"):
        frag = raw.split("#", 1)[1] if "#" in raw else ""
        frag = frag.lstrip("/")
        if frag.startswith("model/"):
            frag = frag[len("model/"):]
        return frag.split("/")[0].split("?")[0].strip("/"), "myfreecams"
    for domain, site in (("chaturbate.com", "chaturbate"),
                         ("stripchat.com",  "stripchat"),
                         ("camsoda.com",    "camsoda")):
        if raw.startswith(domain):
            parts = raw.split("/")
            return (parts[1] if len(parts) > 1 else "").strip("/"), site
    return raw.strip("/"), (fallback_site if fallback_site in _SITES
                            else "chaturbate")


def _fmt_size(n: int) -> str:
    if n >= 1_000_000_000:
        return f"{n / 1_073_741_824:.2f} GB"
    return f"{n / 1_048_576:.1f} MB"


def _set_clipboard(text: str) -> bool:
    """Unicode clipboard write via Win32 (no Tk available here).

    HANDLE/pointer return values MUST be declared as pointer-sized — the ctypes
    default is c_int (32-bit), which truncates the 64-bit GlobalAlloc/GlobalLock
    handles and corrupts the write (the bug that made Copy URL silently fail)."""
    try:
        from ctypes import wintypes
        CF_UNICODETEXT, GMEM_MOVEABLE = 13, 0x0002
        u32, k32 = ctypes.windll.user32, ctypes.windll.kernel32
        k32.GlobalAlloc.restype = wintypes.HGLOBAL
        k32.GlobalAlloc.argtypes = [wintypes.UINT, ctypes.c_size_t]
        k32.GlobalLock.restype = wintypes.LPVOID
        k32.GlobalLock.argtypes = [wintypes.HGLOBAL]
        k32.GlobalUnlock.argtypes = [wintypes.HGLOBAL]
        u32.SetClipboardData.restype = wintypes.HANDLE
        u32.SetClipboardData.argtypes = [wintypes.UINT, wintypes.HANDLE]
        u32.OpenClipboard.argtypes = [wintypes.HWND]
        data = text.encode("utf-16-le") + b"\x00\x00"
        if not u32.OpenClipboard(None):
            return False
        try:
            u32.EmptyClipboard()
            h = k32.GlobalAlloc(GMEM_MOVEABLE, len(data))
            if not h:
                return False
            p = k32.GlobalLock(h)
            if not p:
                return False
            ctypes.memmove(p, data, len(data))
            k32.GlobalUnlock(h)
            if not u32.SetClipboardData(CF_UNICODETEXT, h):
                return False   # ownership NOT transferred — caller keeps h, but
                               # we let the process exit handle it (rare path)
        finally:
            u32.CloseClipboard()
        return True
    except Exception:
        return False


class WebCore:
    """Headless engine host — the same boot/orchestration the Tk app does,
    minus every widget. Duck-types the attributes/methods _ApiHandler uses
    (after, recorder, _rows, _saved_data, _api_* …) so the HTTP API is the
    exact same code path as the classic app."""

    _LAUNCH_POOL_SIZE = 4    # same start-storm throttle as the classic app

    def __init__(self):
        self.settings = load_settings()
        netproxy.configure(self.settings.proxy_default, self.settings.proxies)
        ratelimit.configure(self.settings.dl_limit_mbps, self.settings.ul_limit_mbps)
        cb_guard.set_hooks(on_event=self._cb_guard_event,
                           probe=cb_relay.probe_chaturbate)
        cb_guard.apply_settings(self.settings)
        self.recorder = StreamRecorder()
        self.recorder.output_dir     = self.settings.output_dir
        self.recorder.max_size_mb    = self.settings.max_size_mb
        self.recorder.check_interval = self.settings.check_interval
        self.recorder.on_status_change = self._cb_status
        self.recorder.on_log           = self._cb_log
        self.recorder.on_notification  = self._cb_notif
        self.recorder.gap_warnings_enabled = self.settings.gap_warnings_enabled

        self._rows: dict[str, bool] = {}
        # _rows_lock guards ALL the shared model collections — _rows,
        # _saved_data and _ranks — which are read (snapshot/saved_list/
        # persist) on the pywebview JS-API + task-queue threads while
        # mutated there AND from the HTTP API thread. Without it, a
        # mutation mid-iteration raises "dictionary changed size during
        # iteration" and silently aborts a state()/persist pass. Rule:
        # hold it only for the dict operation itself (copy-then-iterate),
        # never across engine calls or _persist_models().
        self._rows_lock = threading.Lock()
        self._saved_data: dict[str, dict] = {}
        self._auto_rec: dict[str, bool] = {}
        self._model_q: dict[str, int] = {}
        self._ranks: dict[str, int] = {
            k: int(v) for k, v in (self.settings.ranks or {}).items() if v}
        # Cross-site identity links (see links.py) — additive settings keys,
        # guarded by _rows_lock like the other shared model collections.
        self._links: list[list[str]] = model_links.sanitize(
            self.settings.model_links)
        self._link_ignores: list[list[str]] = [
            sorted(x) for x in (self.settings.link_ignores or [])
            if isinstance(x, (list, tuple))]
        self._vip: set = {k.lower() for k in (self.settings.vip_list or [])}
        self.recorder.quality_global = self.settings.max_quality
        self.recorder.quality_overrides = self._model_q
        self.recorder.auto_downgrade_enabled = self.settings.auto_downgrade_enabled
        self.recorder.playwright_fallback_enabled = self.settings.playwright_fallback_enabled
        self.recorder.low_disk_guard_enabled = self.settings.low_disk_guard_enabled
        self.recorder.low_disk_stop_gb = self.settings.low_disk_stop_gb
        self.recorder.low_disk_resume_gb = self.settings.low_disk_resume_gb

        self._monitoring_recorder = False
        self._monitoring_saved    = False
        self.pipeline = None
        self.window = None
        self._tray = None
        self._closing = False
        self._saved_version = 1          # bumped on saved-list/rank changes
        # Browser recording (Chaturbate through a real WebView2 window).
        self.brec_host = None   # --web: hidden window that keeps WebView2 running
        self.brec = browser_rec.BrowserRecorder(
            log=lambda m, k="info": self._log_add(m, k),
            output_dir=lambda: self.recorder.output_dir,
            ffmpeg=self._brec_ffmpeg,
            max_size_mb=self._brec_max_mb,
            dim=getattr(self.settings, "brec_dim", 0),
            autostart=lambda: self.settings.brec_autostart,
            quality=lambda: self.settings.brec_quality,
            minimized=lambda: self.settings.brec_minimized,
            low_disk=self.recorder.check_low_disk,
            nonstop=lambda name: f"chaturbate:{name.lower()}" in self.recorder.nonstop,
            on_window_stop=lambda name: self.after(
                0, lambda: self._brec_window_stopped(name)),
            is_live=lambda name: recorder_mod.chaturbate_lookup(name)[1])
        # Player tiles watch browser recordings through the relay (/b/...).
        cb_relay.set_local_provider(self.brec.serve)

        self._rec_pool = ThreadPoolExecutor(max_workers=self._LAUNCH_POOL_SIZE,
                                            thread_name_prefix="rec-launch")
        self._launching: set[str] = set()
        self._launching_lock = threading.Lock()

        self._log_ring: deque = deque(maxlen=500)
        self._log_seq = 0
        self._log_lock = threading.Lock()
        self._pipe_ring: deque = deque(maxlen=400)
        self._pipe_seq = 0
        self._pipe_state = "stopped"
        self._pipe_lines = {"convert": "Convert:  idle",
                            "upload1": "Upload 1: idle",
                            "upload2": "Upload 2: idle"}
        self._prompt_evt: Optional[threading.Event] = None
        self._prompt_val = ""
        self._prompt_label = ""     # pending Telegram prompt, shown by browser clients
        # Player tiles shared by every open screen (desktop window, PC
        # browser, phone). Each screen plays its own video; only the list is
        # shared. In memory: a restart starts with an empty Player.
        self._player_items: list = []
        self._player_ver = 0
        self.web = None             # webserver.WebServer (set in main)
        self.headless = False       # --web: no desktop window, browser only
        self._last_detail: dict[str, str] = {}
        self._size_cache: dict[str, int] = {}
        self._update_latest = ""
        self._bw_mbps = 0.0
        self._ul_mbps = 0.0
        self._bw_avg = 0.0     # 60 s rolling averages for the header meters
        self._ul_avg = 0.0

        self._tasks: queue.Queue = queue.Queue()
        threading.Thread(target=self._task_loop, daemon=True,
                         name="core-tasks").start()
        threading.Thread(target=self._meter_loop, daemon=True,
                         name="bw-meter").start()
        threading.Thread(target=self._size_loop, daemon=True,
                         name="size-sweep").start()
        threading.Thread(target=self._check_for_updates, daemon=True,
                         name="update-check").start()

        self._restore_models()
        self._start_api_server()
        if settings_mod.LOAD_WARNING:
            self._log_add(settings_mod.LOAD_WARNING, "error")
        audit.log_event("startup", source="ui", app="web",
                        version=APP_VERSION, recorder=len(self._rows),
                        saved=len(self._saved_data), ranked=len(self._ranks))
        if classic._is_cloud_synced(self.settings.output_dir):
            self._log_add("⚠ Output folder is inside a cloud-synced directory "
                          "(OneDrive/Dropbox) — sync uploads compete with "
                          "recording bandwidth and file locks can break "
                          "splitting. A local folder is strongly recommended.",
                          "warn")
        self._log_add(f"Scr33nX v{APP_VERSION} — web UI started "
                      f"({len(self._rows)} recorder model(s), "
                      f"{len(self._saved_data)} saved).", "accent")

    # ── Tk-compat scheduling shim ─────────────────────────────────────────────

    def after(self, delay_ms: int, fn):
        if delay_ms:
            t = threading.Timer(delay_ms / 1000.0, lambda: self._tasks.put(fn))
            t.daemon = True
            t.start()
        else:
            self._tasks.put(fn)

    def _task_loop(self):
        while True:
            fn = self._tasks.get()
            try:
                fn()
            except Exception:
                log.exception("core task failed")

    # ── Recorder callbacks (worker threads) ───────────────────────────────────

    def _cb_status(self, key: str, status: ModelStatus, detail: str):
        self._last_detail[key] = detail or ""
        site, _, name = key.partition(":")
        brec = getattr(self, "brec", None)    # set later in __init__
        if brec and site == "chaturbate" and status == ModelStatus.OFFLINE:
            brec.note_offline(name)
        if (status == ModelStatus.ONLINE and self._monitoring_recorder
                and self._auto_rec.get(key, False)):
            cfg = self.recorder.models.get(key)
            if not (cfg and cfg.session):
                # Chaturbate refuses normal recording now: AUTO opens a
                # Browser recording window instead (when this PC can).
                if (brec and site == "chaturbate"
                        and self._browser_rec_available()):
                    brec.auto_start(name)
                else:
                    self._launch_recording(name, site)

    def _cb_log(self, msg: str):
        self._log_add(msg, "info", echo=False)

    # Notification title → the settings flag that gates it. Titles absent here
    # (e.g. "FFmpeg Missing") always fire — they mean the app itself is broken.
    _NOTIFY_FLAGS = {
        "Recording Started":  "notify_started",
        "Recording Stopped":  "notify_stopped",
        "Dropped segments":   "gap_warnings_enabled",
        "Quality downgraded": "notify_downgraded",
        "Low disk space":     "notify_lowdisk",
    }

    def _cb_notif(self, title: str, msg: str, key: str = None):
        s = self.settings
        if not s.notifications_enabled:
            return
        flag = self._NOTIFY_FLAGS.get(title)
        if flag is not None and not getattr(s, flag, True):
            return
        # VIP filter: per-model events only fire for VIP models when VIP-only is
        # on and the list isn't empty. Global alerts (key=None) always pass.
        if key and s.notify_vip_only and self._vip and key.lower() not in self._vip:
            return
        try:
            send_notification(title, msg,
                              duration_secs=int(s.notify_toast_secs or 5))
        except Exception:
            pass

    def _vip_set(self, keys, add: bool):
        changed = False
        for k in keys:
            kl = str(k).lower()
            if add and kl not in self._vip:
                self._vip.add(kl); changed = True
            elif not add and kl in self._vip:
                self._vip.discard(kl); changed = True
            else:
                continue
            site, _, name = kl.partition(":")
            audit.log_event("vip_add" if add else "vip_remove",
                            name=name, site=site, source="ui")
        if changed:
            self.settings.vip_list = sorted(self._vip)
            self._saved_version += 1     # refresh Saved rows' VIP flags
            self._persist_models()   # rewrites models/saved/ranks + vip together
            self._log_add(("Added to" if add else "Removed from") +
                          f" VIP list: {len(keys)} model(s)",
                          "accent" if add else "warn")

    def _cb_guard_event(self, msg: str, kind: str):
        """Chaturbate guard events → Activity log; trips/resumes also toast."""
        self._log_add(f"[Chaturbate guard] {msg}", kind, echo=False)
        if kind in ("error", "accent"):
            self._cb_notif("Chaturbate paused" if kind == "error"
                           else "Chaturbate resumed", msg)

    def _browser_rec_start(self, sids):
        """Open a Browser recording window for each picked model
        ("saved:<site>:<name>" or "<site>:<name>") that is a Chaturbate
        model online right now (max browser_rec.MAX_ACTIVE). Used by the
        UI bridge and the local API (POST /browser_record)."""
        c = self
        if c.window is None and c.brec_host is None:
            # A real Windows service, or no WebView2: nothing can show windows.
            return {"ok": False, "started": [], "skipped": [],
                    "message": "Browser recording needs WebView2 and this PC's "
                               "desktop (not available when Scr33nX runs as a "
                               "Windows service). Restart Scr33nX to enable it."}
        names, skipped = [], []
        for sid in list(sids or []):
            # Saved ids are "saved:<site>:<name>", Recorder keys "<site>:<name>".
            k = str(sid)
            if k.startswith("saved:"):
                k = k[len("saved:"):]
            try:
                site, name = k.split(":", 1)
            except ValueError:
                continue
            if site != "chaturbate":
                skipped.append(f"{name} (not Chaturbate)")
                continue
            cfg = c.recorder.models.get(f"{site}:{name.lower()}")
            if not cfg or cfg.status not in (ModelStatus.ONLINE, ModelStatus.RECORDING):
                skipped.append(f"{name} (not online)")
                continue
            names.append(name)
        started, more = c.brec.start(names)
        skipped += more
        if started:
            c._log_add(f"Browser rec: opening {len(started)} room window(s): "
                       f"{', '.join(started)}", "accent")
        msg = f"Opening {len(started)} browser recording window(s)."
        if skipped:
            msg += f" Skipped: {', '.join(skipped[:6])}" + ("…" if len(skipped) > 6 else "")
        return {"ok": bool(started), "started": started, "skipped": skipped,
                "message": msg}

    def _start_browser_or_note(self, keys) -> str:
        """REC on Chaturbate models: open Browser recording windows for the
        ones that are online (already-open ones are left alone). Logs what
        was skipped; returns a short message for a toast."""
        brec_names = {s.name.lower() for s in self.brec.active()}
        todo = [k for k in keys if k.split(":", 1)[1].lower() not in brec_names]
        if not todo:
            return "Already browser recording."
        r = self._browser_rec_start(todo)
        if r.get("skipped"):
            self._log_add("Browser rec: skipped " + ", ".join(r["skipped"]), "warn")
        return r.get("message", "")

    def _browser_rec_available(self) -> bool:
        return self.window is not None or self.brec_host is not None

    def _browser_rec_state(self, name: str):
        """State of `name`'s latest browser recording, or None."""
        for st in self.brec.status():
            if st["name"].lower() == (name or "").lower():
                return st["state"]
        return None

    def _brec_max_mb(self):
        """Browser recording split size: its own setting, or Max File Size."""
        own = getattr(self.settings, "brec_max_mb", -1)
        return self.recorder.max_size_mb if own < 0 else own

    def _brec_ffmpeg(self) -> str:
        """ffmpeg for Browser recording's final remux ('' if none)."""
        p = getattr(self.recorder, "ffmpeg_path", "") or ""
        if p:
            return p
        try:
            return recorder_mod.find_ffmpeg()
        except FileNotFoundError:
            return ""

    def _launch_recording(self, name: str, site: str):
        key = f"{site}:{name}"
        with self._launching_lock:
            if key in self._launching:
                return
            self._launching.add(key)

        def _run():
            try:
                self.recorder.start_recording(name, site)
            except Exception as e:
                self._log_add(f"start_recording {key}: {e}", "error")
            finally:
                with self._launching_lock:
                    self._launching.discard(key)
        self._rec_pool.submit(_run)

    # ── Log rings ─────────────────────────────────────────────────────────────

    def _log_add(self, msg: str, kind: str = "info", echo: bool = True):
        with self._log_lock:
            self._log_seq += 1
            self._log_ring.append({"i": self._log_seq,
                                   "t": datetime.now().strftime("%H:%M:%S"),
                                   "m": str(msg), "k": kind})
        if echo:
            log.info("%s", msg)

    def _pipe_log_add(self, msg: str, kind: str = "info"):
        with self._log_lock:
            self._pipe_seq += 1
            self._pipe_ring.append({"i": self._pipe_seq,
                                    "t": datetime.now().strftime("%H:%M:%S"),
                                    "m": str(msg), "k": kind})

    # ── Identity helpers ──────────────────────────────────────────────────────

    @staticmethod
    def _rank_key(name: str, site: str) -> str:
        return f"{site}:{name.lower()}"

    @staticmethod
    def _saved_key(name: str, site: str) -> str:
        return f"saved:{site}:{name.lower()}"

    def _get_rank(self, name: str, site: str) -> int:
        return int(self._ranks.get(self._rank_key(name, site), 0) or 0)

    # ── Persistence (same schema as the classic app) ──────────────────────────

    def _persist_models(self):
        # Snapshot every shared collection under the lock, then build the
        # settings payload from the copies — the comprehensions execute
        # Python per item and are interruptible, so iterating the live dicts
        # here loses a race against the js_api / HTTP API threads.
        with self._rows_lock:
            row_keys = list(self._rows)
            saved_items = [dict(d) for d in self._saved_data.values()]
            saved_sids = set(self._saved_data)
            ranks = dict(self._ranks)
        self.settings.models = [
            {"name": k.split(":")[1], "site": k.split(":")[0],
             "auto_rec": self._auto_rec.get(k, False),
             "max_q": self._model_q.get(k, 0),
             "nonstop": k in self.recorder.nonstop}
            for k in row_keys
        ]
        self.settings.saved_models = [
            {"name": d["name"], "site": d["site"]}
            for d in saved_items
        ]
        row_set = set(row_keys)
        self.settings.ranks = {
            k: v for k, v in ranks.items()
            if v and (k in row_set or f"saved:{k}" in saved_sids)
        }
        # Links are deliberately NOT pruned to tracked models — a Clear
        # Recorder (or a temporary remove) must never dissolve the user's
        # hand-made identity groups.
        with self._rows_lock:
            self.settings.model_links = [list(g) for g in self._links]
            self.settings.link_ignores = [list(p) for p in self._link_ignores]
        save_settings(self.settings)

    def _restore_models(self):
        for m in self.settings.models:
            n, s = m.get("name"), m.get("site")
            if n and s:
                self.recorder.add_model(n, s, "recorder")
                key = f"{s}:{n}"
                self._rows[key] = True
                self._auto_rec[key] = bool(m.get("auto_rec", False))
                if m.get("nonstop"):
                    self.recorder.nonstop.add(key)
                q = int(m.get("max_q", 0) or 0)
                if q:
                    self._model_q[key] = q
        for m in self.settings.saved_models:
            n, s = m.get("name"), m.get("site")
            if n and s:
                self._saved_data[self._saved_key(n, s)] = {"name": n, "site": s}

    # ── Model actions ─────────────────────────────────────────────────────────

    def _add_to_recorder(self, name: str, site: str):
        key = f"{site}:{name.lower()}"
        with self._rows_lock:
            if key in self._rows:
                self._log_add(f"{name} ({site}) is already in the Recorder list.", "warn")
                return
            self._rows[key] = True
        self._finish_add_recorder(name, site)

    def _finish_add_recorder(self, name: str, site: str, source: str = "ui"):
        """Engine/persist side of adding to Recorder. The API path
        (_handle_add) writes the _rows entry synchronously — before this runs
        on the task-queue thread — so a /rank call arriving right after /add
        sees the model as tracked instead of racing the deferred queue."""
        key = f"{site}:{name.lower()}"
        self.recorder.add_model(name, site, "recorder")
        self._auto_rec.setdefault(key, False)
        self._persist_models()
        audit.log_event("recorder_add", name=name, site=site, source=source)
        self._log_add(f"Added to Recorder: {name} ({site})", "accent")
        # Cross-site heads-up (linked identities): warn — never block — when
        # the same person is already recording or listed on another site.
        # _link_aka takes _rows_lock, so snapshot the rows afterwards.
        aka = self._link_aka(name, site)
        if aka:
            with self._rows_lock:
                rows = set(self._rows)
            for k2 in aka:
                n2, s2 = model_links.split_key(k2)
                cfg2 = self.recorder.models.get(k2)
                if cfg2 and _STATUS_STR.get(cfg2.status) == "recording":
                    self._log_add(f"⚠ {name} ({site}) is already recording "
                                  f"as {n2} ({s2})", "warn")
                elif k2 in rows:
                    self._log_add(f"⚠ {name} ({site}) is also in the "
                                  f"Recorder as {n2} ({s2})", "warn")

    def _add_to_saved(self, name: str, site: str):
        sid = self._saved_key(name, site)
        with self._rows_lock:
            if sid in self._saved_data:
                already = True
            else:
                already = False
                self._saved_data[sid] = {"name": name, "site": site}
        if already:
            self._log_add(f"{name} ({site}) is already in Saved Models.", "warn")
            return
        self._finish_add_saved(name, site)

    def _finish_add_saved(self, name: str, site: str, source: str = "ui"):
        """See _finish_add_recorder — same split, same reason."""
        if self._monitoring_saved:
            self.recorder.add_model(name, site, "saved")
        self._saved_version += 1
        self._persist_models()
        audit.log_event("saved_add", name=name, site=site, source=source)
        self._log_add(f"⭐ Added to Saved Models: {name} ({site})", "accent")

    def _remove_saved(self, sid: str, persist: bool = True,
                      source: str = "ui") -> bool:
        """Returns True when the sid was actually removed (so bulk callers
        can report an accurate count)."""
        try:
            _, site, name = sid.split(":", 2)
        except ValueError:
            return False
        with self._rows_lock:
            if sid not in self._saved_data:
                return False
            self._saved_data.pop(sid, None)
            if f"{site}:{name}" not in self._rows:
                self._ranks.pop(self._rank_key(name, site), None)
        audit.log_event("saved_remove", name=name, site=site, source=source)
        self.recorder.remove_model(name, site, "saved")
        self._saved_version += 1
        if persist:
            self._persist_models()
            self._log_add(f"Removed from Saved Models: {name} ({site})", "warn")
        return True

    def _do_remove_from_recorder(self, name: str, site: str,
                                 source: str = "ui", log_audit: bool = True):
        key = f"{site}:{name.lower()}"
        if log_audit:
            audit.log_event("recorder_remove", name=name, site=site,
                            source=source)
        self.recorder.remove_model(name, site, "recorder")
        with self._rows_lock:
            self._rows.pop(key, None)
            if self._saved_key(name, site) not in self._saved_data:
                self._ranks.pop(self._rank_key(name, site), None)
        self._auto_rec.pop(key, None)
        self.recorder.nonstop.discard(key)
        self._model_q.pop(key, None)
        self._size_cache.pop(key, None)
        self._persist_models()
        self._log_add(f"Removed model: {name} ({site})", "warn")

    def _set_auto(self, key: str, val: bool):
        self._auto_rec[key] = val
        self._persist_models()

    def _brec_window_stopped(self, name: str):
        """■ Stop in a room window also turns AUTO off, so the next check
        doesn't start the model again."""
        key = f"chaturbate:{name.lower()}"
        if self._auto_rec.get(key):
            self._set_auto(key, False)
            self._log_add(f"AUTO off: {name} (stopped in its window)", "warn")

    def _set_nonstop(self, keys: list, val: bool):
        # Replaced, never mutated in place: worker threads read the set.
        cur = set(self.recorder.nonstop)
        self.recorder.nonstop = (cur | set(keys)) if val else (cur - set(keys))
        self._persist_models()
        names = ", ".join(k.split(":", 1)[1] for k in keys)
        self._log_add(f"Non-stop {'on' if val else 'off'}: {names}", "accent")

    def _nonstop_live(self) -> int:
        """Non-stop models recording right now (normal or browser)."""
        ns = self.recorder.nonstop
        live = {k for k, c in list(self.recorder.models.items())
                if k in ns and c.session}
        live |= {k for k in (f"chaturbate:{s.name.lower()}"
                             for s in self.brec.active()) if k in ns}
        return len(live)

    @staticmethod
    def _stars(rank: int) -> str:
        r = max(0, min(5, int(rank or 0)))
        return "★" * r + "☆" * (5 - r)

    def _set_rank_many(self, items, rank: int, source: str = "ui") -> int:
        rank = max(0, min(5, int(rank)))
        items = self._expand_linked(items)
        changed = 0
        skipped_untracked = 0
        first_old = None
        events = []   # audit lines are file I/O — emit them after the lock
        with self._rows_lock:
            for name, site in items:
                k = self._rank_key(name, site)
                # A rank must belong to a model that's on a list (same rule as
                # the /rank API) — e.g. a Player tile whose model was just
                # removed would otherwise store an orphan in-memory rank that
                # silently vanishes on the next persist. Clearing is always OK.
                if rank and k not in self._rows and \
                        f"saved:{k}" not in self._saved_data:
                    skipped_untracked += 1
                    continue
                old = int(self._ranks.get(k, 0) or 0)
                if old != rank:
                    changed += 1
                    if first_old is None:
                        first_old = old
                    events.append((name, site, old))
                if rank:
                    self._ranks[k] = rank
                else:
                    self._ranks.pop(k, None)
        for name, site, old in events:
            audit.log_event("rank_change", name=name, site=site,
                            source=source, old=old, new=rank)
        if changed:
            if len(items) == 1:
                n0, s0 = items[0]
                self._log_add(f"⭐ Rank {self._stars(first_old)} → "
                              f"{self._stars(rank)}: {n0} ({s0})", "accent")
            else:
                self._log_add(f"⭐ Rank → {self._stars(rank)} for {changed} "
                              f"model(s)", "accent")
            self._saved_version += 1
            self._persist_models()
        if skipped_untracked:
            self._log_add(f"Rank not saved for {skipped_untracked} model(s) — "
                          f"add them to Saved Models or the Recorder first.",
                          "warn")
        return changed

    # ── Cross-site identity links (aka groups) ────────────────────────────────
    # Same semantics as the classic app: a group of "site:name" keys is one
    # person; ranks stay per-model in storage, linking only makes rank changes
    # propagate. All group reads/writes take _rows_lock (never call these
    # while already holding it — the lock is not reentrant).

    def _expand_linked(self, items):
        """(name, site) list → same list plus every linked alias, deduped."""
        with self._rows_lock:
            links_copy = [list(g) for g in self._links]
        out, seen = [], set()
        for name, site in items:
            key = model_links.norm_key(name, site)
            for k in [key] + model_links.aka(links_copy, key):
                if k not in seen:
                    seen.add(k)
                    n, s = model_links.split_key(k)
                    out.append((n, s))
        return out

    def _link_aka(self, name: str, site: str) -> list:
        key = model_links.norm_key(name, site)
        with self._rows_lock:
            return list(model_links.aka(self._links, key))

    def _tracked_link_keys(self):
        with self._rows_lock:
            keys = set(k.lower() for k in self._rows)
            keys.update(sid.split(":", 1)[1].lower() for sid in self._saved_data)
        return keys

    def _links_payload(self) -> dict:
        tracked = self._tracked_link_keys()
        with self._rows_lock:
            groups = [list(g) for g in self._links]
            ignores = [list(p) for p in self._link_ignores]
        return {"ok": True, "links": groups,
                "suggestions": model_links.suggestions(groups, tracked, ignores)}

    def _finish_link(self, key_a: str, key_b: str, source: str = "api"):
        """Post-link bookkeeping: highest rank in the group wins everywhere,
        persist + audit + log. Membership was merged by the caller."""
        with self._rows_lock:
            group = list(model_links.find_group(self._links, key_a)
                         or [key_a, key_b])
        pairs = [model_links.split_key(k) for k in group]
        top = max((self._get_rank(n, s) for n, s in pairs), default=0)
        if top:
            self._set_rank_many([pairs[0]], top, source=source)  # persists
        else:
            self._persist_models()
        self._saved_version += 1        # aka markers in the tables changed
        na, sa = model_links.split_key(key_a)
        audit.log_event("link_add", name=na, site=sa, source=source,
                        other=key_b, group=group)
        self._log_add(f"🔗 Linked {key_a} ↔ {key_b}"
                      f"{f' (rank ★{top} applied to all)' if top else ''}",
                      "accent")

    def _finish_unlink(self, key: str, source: str = "api"):
        self._persist_models()
        self._saved_version += 1
        n, s = model_links.split_key(key)
        audit.log_event("link_remove", name=n, site=s, source=source)
        self._log_add(f"🔗 Unlinked {key}", "accent")

    def _apply_link_edit(self, key: str, slots: dict, source: str = "ui") -> dict:
        """Link-editor Save: `slots` maps each OTHER site → the alias username
        on that site ("" = no account there). Computes the diff against the
        current group, unlinks dropped aliases, links new ones (auto-adding
        untracked names to Saved Models first), then does the usual finish
        (highest rank wins, persist, audit) once."""
        added, removed, auto_added = [], [], []
        with self._rows_lock:
            group = model_links.find_group(self._links, key) or [key]
            cur_by_site: dict = {}
            for k in group:
                if k == key:
                    continue
                n, s = model_links.split_key(k)
                cur_by_site.setdefault(s, []).append(k)
            for s, want_name in slots.items():
                want = model_links.norm_key(want_name, s) if want_name else None
                for c in cur_by_site.get(s, []):
                    if c != want:                     # dropped or replaced
                        model_links.unlink(self._links, c)
                        removed.append(c)
                if want and want not in cur_by_site.get(s, []):
                    if want != key:
                        if (want not in self._rows
                                and f"saved:{want}" not in self._saved_data):
                            self._saved_data[f"saved:{want}"] = {
                                "name": want_name, "site": s}
                            auto_added.append((want_name, s))
                        model_links.link(self._links, key, want)
                        added.append(want)
            final = list(model_links.find_group(self._links, key) or [key])

        def _finish():
            for n, s in auto_added:
                self._finish_add_saved(n, s, source="link")
            pairs = [model_links.split_key(k) for k in final]
            top = max((self._get_rank(n, s) for n, s in pairs), default=0)
            if top and len(final) > 1:
                self._set_rank_many([pairs[0]], top, source=source)  # persists
            else:
                self._persist_models()
            self._saved_version += 1
            n0, s0 = model_links.split_key(key)
            audit.log_event("link_edit", name=n0, site=s0, source=source,
                            group=final, added=added, removed=removed)
            self._log_add(f"🔗 Links updated for {key}: "
                          f"{len(final)} account(s) in the group", "accent")
        self.after(0, _finish)
        return {"ok": True, "group": final,
                "added": added, "removed": removed,
                "auto_added": [f"{s}:{n}" for n, s in auto_added]}

    def _finish_link_bulk(self, first_keys: list, source: str = "ui"):
        """Post-bulk-link bookkeeping: per group, highest rank wins (written
        directly — one persist at the end instead of one per group)."""
        rank_events = []
        with self._rows_lock:
            for key in first_keys:
                group = model_links.find_group(self._links, key)
                if not group:
                    continue
                ranks = {k: int(self._ranks.get(k, 0) or 0) for k in group}
                top = max(ranks.values(), default=0)
                if not top:
                    continue
                for k, old in ranks.items():
                    if old != top:
                        self._ranks[k] = top
                        n, s = model_links.split_key(k)
                        rank_events.append((n, s, old, top))
        for n, s, old, new in rank_events:
            audit.log_event("rank_change", name=n, site=s, source="link",
                            old=old, new=new)
        audit.log_event("link_bulk", source=source, count=len(first_keys))
        self._persist_models()
        self._saved_version += 1
        self._log_add(f"🔗 Linked {len(first_keys)} same-username group(s)"
                      f"{f' · {len(rank_events)} rank(s) synced' if rank_events else ''}",
                      "accent")

    def _set_quality(self, keys: list, height: int):
        for key in keys:
            if height:
                self._model_q[key] = height
            else:
                self._model_q.pop(key, None)
        self._persist_models()
        names = ", ".join(k.split(":", 1)[1] for k in keys)
        lbl = _quality_label(height) if height else "Default"
        self._log_add(f"Max quality → {lbl}: {names} "
                      f"(applies on next recording start)", "accent")

    def _api_stop_all(self):
        with self._rows_lock:
            row_keys = list(self._rows)
        for key in row_keys:
            if key not in self.recorder.nonstop:
                self._auto_rec[key] = False
        self._persist_models()
        kept = self._nonstop_live()
        self._log_add("Stopping all downloads…"
                      + (f" ({kept} Non-stop keep recording)" if kept else ""),
                      "warn")
        threading.Thread(target=self.recorder.stop_all_recordings,
                         daemon=True, name="stop-all-dl").start()
        n = self.brec.stop_everything()
        if n:
            self._log_add(f"Stopping and saving {n} browser recording(s)…", "warn")

    def _do_clear_recorder(self, via_api: bool = False):
        # "Stop everything": halt BOTH monitors before we tear down. The saved
        # scanner has to stop too — otherwise a model that is also Saved gets
        # re-recorded moments after we kill it, so the download "keeps working
        # in the background" after the list clears. It is left paused (its UI
        # toggle reflects this) so nothing resumes; the Saved list is kept.
        if self._monitoring_recorder:
            self._toggle_monitor_recorder()
        if self._monitoring_saved:
            self._toggle_monitor_saved()
        # Non-stop models stay in the list, still recording.
        nonstop = set(self.recorder.nonstop)
        with self._rows_lock:
            row_keys = [k for k in self._rows if k not in nonstop]
        for key in row_keys:
            self._auto_rec[key] = False
        self._persist_models()
        self._log_add("Clearing recorder — force-stopping all downloads…", "warn")
        n_brec = self.brec.stop_everything()     # saved in the background
        if n_brec:
            self._log_add(f"Stopping and saving {n_brec} browser recording(s)…", "warn")

        def _worker():
            # Force-stop EVERY active download and wait for the processes to die
            # BEFORE removing the models. Stopping first (instead of racing a
            # fire-and-forget thread against the removal loop) guarantees no
            # ffmpeg session is left recording once the list is empty.
            stopped = self.recorder.stop_all_recordings()

            def _finish():
                for key in row_keys:
                    site, name = key.split(":", 1)
                    self._do_remove_from_recorder(name, site, log_audit=False)
                audit.log_event("clear_recorder",
                                source="api" if via_api else "ui",
                                count=len(row_keys), stopped=stopped,
                                browser_stopped=n_brec,
                                models=sorted(row_keys))
                self._log_add(
                    "Recorder cleared%s — %d download(s) stopped."
                    % (" (via API)" if via_api else "", stopped), "warn")

            self.after(0, _finish)

        threading.Thread(target=_worker, daemon=True,
                         name="clear-recorder").start()

    def _toggle_monitor_recorder(self):
        if self._monitoring_recorder:
            self.recorder.stop_monitor("recorder")
            self._monitoring_recorder = False
            self._log_add("Recorder monitor stopped.", "warn")
        else:
            if self.recorder.start_monitor("recorder"):
                self._monitoring_recorder = True
                self._log_add(f"Recorder monitor started — polling "
                              f"{len(self._rows)} model(s) every "
                              f"{self.recorder.check_interval} s.", "accent")

    def _toggle_monitor_saved(self):
        if self._monitoring_saved:
            self.recorder.stop_monitor("saved")
            self._monitoring_saved = False
            self._log_add("Saved scanner stopped.", "warn")
        else:
            with self._rows_lock:
                saved_items = list(self._saved_data.values())
            for d in saved_items:
                self.recorder.add_model(d["name"], d["site"], "saved", quiet=True)
            if self.recorder.start_monitor("saved"):
                self._monitoring_saved = True
                self._log_add(f"Saved scanner started — "
                              f"{len(self._saved_data)} model(s).", "accent")

    def _api_set_monitor(self, which: str, enabled: bool):
        current = (self._monitoring_recorder if which == "recorder"
                   else self._monitoring_saved)
        if enabled == current:
            return
        if which == "recorder":
            self._toggle_monitor_recorder()
        else:
            self._toggle_monitor_saved()

    # ── Pipeline (Telegram convert + upload) ──────────────────────────────────

    def _build_pipeline_config(self):
        from pipeline_worker import PipelineConfig
        cfg = PipelineConfig()
        s = self.settings
        try:
            cfg.api_id = int((s.telegram_api_id or "0").strip() or "0")
        except ValueError:
            cfg.api_id = 0
        cfg.api_hash = (s.telegram_api_hash or "").strip()
        cfg.phone = ""
        try:
            cfg.chat_id = int((s.telegram_group_id or "0").strip() or "0")
        except ValueError:
            cfg.chat_id = 0
        try:
            cfg.topic_id = int((s.telegram_topic_id or "0").strip() or "0")
        except ValueError:
            cfg.topic_id = 0
        cfg.do_convert = s.pipeline_do_convert
        cfg.do_upload = s.pipeline_do_upload
        cfg.watch_folder = s.output_dir
        cfg.output_folder = ((s.pipeline_converted_dir or "").strip()
                             or os.path.join(s.output_dir, "converted"))
        cfg.tdlib_dir = ((s.telegram_session_dir or "").strip()
                         or os.path.join(os.path.dirname(_SRC), "Pipeline", ".tdlib"))
        cfg.uploaded_log = os.path.join(cfg.tdlib_dir, "uploaded.txt")
        cfg.topic_mode = ("per_model" if self.settings.telegram_topic_mode
                          == "per_model" else "fixed")
        cfg.topics_file = os.path.join(cfg.tdlib_dir, "topics.json")
        cfg.ffmpeg_path = self.recorder.ffmpeg_path or "ffmpeg"
        cfg.ffprobe_path = "ffprobe"
        from pipeline_worker import TELEGRAM_MAX_BYTES
        user_cap = (s.max_size_mb * 1024 * 1024) if s.max_size_mb else None
        if s.pipeline_do_upload:
            cfg.max_bytes = min(user_cap, TELEGRAM_MAX_BYTES) if user_cap else TELEGRAM_MAX_BYTES
        else:
            cfg.max_bytes = user_cap if user_cap else float("inf")
        return cfg

    def _toggle_pipeline(self, silent: bool = False):
        from pipeline_worker import PipelineWorker
        if self.pipeline and self.pipeline.running:
            self.pipeline.stop()
            self._pipe_state = "stopping"
            return
        cfg = self._build_pipeline_config()
        os.makedirs(cfg.output_folder, exist_ok=True)
        os.makedirs(cfg.tdlib_dir, exist_ok=True)
        self.pipeline = PipelineWorker(
            cfg,
            on_log=lambda line: self._pipe_log_add(line),
            on_state=lambda st: self.after(0, lambda: self._pipeline_state_changed(st)),
            on_progress=lambda k, n, p, s=0.0: self._pipeline_progress(k, n, p, s),
            prompt_cb=self._pipeline_prompt,
        )
        self.settings.pipeline_do_convert = cfg.do_convert
        self.settings.pipeline_do_upload  = cfg.do_upload
        save_pipeline_settings(self.settings)
        self.pipeline.start()
        self._pipe_state = "starting"
        self._pipe_log_add("Starting pipeline...", "accent")

    def _api_set_pipeline(self, enabled: bool):
        running = bool(self.pipeline and self.pipeline.running)
        if enabled == running:
            return
        self._toggle_pipeline(silent=True)

    def _api_set_pipeline_stage(self, convert=None, upload=None):
        if convert is not None:
            self.settings.pipeline_do_convert = bool(convert)
        if upload is not None:
            self.settings.pipeline_do_upload = bool(upload)
        save_pipeline_settings(self.settings)
        if self.pipeline and self.pipeline.running:
            cfg = self.pipeline.cfg
            if self.settings.pipeline_do_upload and not cfg.do_upload:
                fresh = self._build_pipeline_config()
                cfg.api_id, cfg.api_hash = fresh.api_id, fresh.api_hash
                cfg.chat_id, cfg.topic_id = fresh.chat_id, fresh.topic_id
                cfg.topic_mode = fresh.topic_mode
            cfg.do_convert = self.settings.pipeline_do_convert
            cfg.do_upload = self.settings.pipeline_do_upload
            self._pipe_log_add(
                f"Stages updated live — convert: "
                f"{'on' if cfg.do_convert else 'off'}, "
                f"upload: {'on' if cfg.do_upload else 'off'}.", "accent")

    def _pipeline_state_changed(self, state: str):
        self._pipe_state = state
        if state in ("stopped", "error"):
            self._pipe_lines = {"convert": "Convert:  idle",
                                "upload1": "Upload 1: idle",
                                "upload2": "Upload 2: idle"}

    @staticmethod
    def _fmt_speed(bps: float) -> str:
        if bps <= 0:
            return ""
        if bps >= 1_048_576:
            return f"  {bps/1_048_576:.1f} MB/s"
        return f"  {bps/1024:.0f} KB/s"

    def _pipeline_progress(self, kind, name, pct, speed=0.0):
        bar_len = 22
        filled = int(round(bar_len * pct / 100.0))
        bar = "█" * filled + "░" * (bar_len - filled)
        short = name[:34]
        spd = self._fmt_speed(speed)
        if kind == "convert":
            idle = pct >= 100.0 and not name
            self._pipe_lines["convert"] = ("Convert:  idle" if idle
                else f"Convert:  [{bar}] {pct:5.1f}%  {short}")
        elif kind.startswith("upload"):
            slot = int(kind.replace("upload", "") or "1")
            slot = max(1, min(slot, 2))
            idle = pct >= 100.0 and not name
            self._pipe_lines[f"upload{slot}"] = (f"Upload {slot}: idle" if idle
                else f"Upload {slot}: [{bar}] {pct:5.1f}%{spd}  {short}")

    def _pipeline_prompt(self, label: str) -> str:
        """Worker thread — block until the page answers (or 5 min timeout)."""
        self._prompt_val = ""
        self._prompt_evt = threading.Event()
        # Browser clients pick the prompt up from state(); the desktop window
        # (if any) is also told directly.
        self._prompt_label = label
        if self.window is not None:
            try:
                self.window.evaluate_js(f"UI.pipePrompt({json.dumps(label)})")
            except Exception:
                pass
        try:
            self._prompt_evt.wait(timeout=300)
        finally:
            self._prompt_label = ""
        return self._prompt_val

    def _pipeline_reauth(self, confirmed: bool) -> dict:
        d = ((self.settings.telegram_session_dir or "").strip()
             or os.path.join(os.path.dirname(_SRC), "Pipeline", ".tdlib"))
        if not os.path.isdir(d):
            return {"ok": True, "existed": False,
                    "msg": "No TDLib session folder found — next Start will "
                           "begin a fresh login."}
        if not confirmed:
            return {"ok": True, "confirm": True, "dir": d}
        try:
            shutil.rmtree(d)
            self._pipe_log_add(f"Cleared session at {d}.", "warn")
            return {"ok": True, "existed": True, "msg": "Session cleared — "
                    "you'll log in again on next Start."}
        except Exception as e:
            return {"ok": False, "error": str(e)}

    # ── Preview ───────────────────────────────────────────────────────────────

    def _detect_player(self, kind: str):
        override = (self.settings.preview_player_path or "").strip()
        if override and os.path.isfile(override) and kind in os.path.basename(override).lower():
            return override
        if kind == "mpv":
            return shutil.which("mpv")
        if kind == "vlc":
            p = shutil.which("vlc")
            if p:
                return p
            for c in (r"%ProgramFiles%\VideoLAN\VLC\vlc.exe",
                      r"%ProgramFiles(x86)%\VideoLAN\VLC\vlc.exe"):
                c = os.path.expandvars(c)
                if os.path.isfile(c):
                    return c
            return None
        if kind == "ffplay":
            ff = getattr(self.recorder, "ffmpeg_path", "") or ""
            if ff:
                cand = os.path.join(os.path.dirname(ff), "ffplay.exe")
                if os.path.isfile(cand):
                    return cand
            return shutil.which("ffplay")
        return None

    def _find_preview_player(self):
        engine = (self.settings.preview_engine or "auto").lower()
        if engine == "vlc":
            order = ["vlc", "mpv", "ffplay"]
        else:
            order = ["mpv", "vlc", "ffplay"]
        for kind in order:
            p = self._detect_player(kind)
            if p:
                return p, kind
        return None, None

    # Short, friendly text shown to the user; the real reason is logged.
    _PREVIEW_SHORT = "Preview is not available for this model at the moment."

    def _preview_unavailable(self, detail: str) -> dict:
        """Log the true reason (for later analysis) but return a short message."""
        self._log_add(detail, "warn")
        return {"ok": False, "error": self._PREVIEW_SHORT}

    def preview_resolve(self, name: str, site: str, force_embedded: bool = False,
                        quality: int = 0, untracked: bool = False) -> dict:
        """Blocking (called on a js_api thread): resolve upstream, wrap in the
        relay. External mode spawns the player; embedded returns the localhost
        URL for the in-page hls.js player. force_embedded is used by the
        Player tab, which always needs the in-page URL regardless of the
        general Preview mode setting (that setting only governs the
        right-click Preview action). `quality` is the Player tile's variant
        height cap in px (0 = Max); it only applies with force_embedded and
        never touches the recording of the same model. `untracked` (the
        extension's "Preview any model") lets a model the engine doesn't poll
        through the status gate; it is then resolved fresh."""
        key = f"{site}:{name.lower()}"
        tile_cap = max(0, int(quality or 0)) if force_embedded else None
        if site == "chaturbate" and force_embedded and self._browser_rec_available():
            # Chaturbate refuses the direct stream: tiles (and the extension's
            # mini player) watch what a Browser recording window downloads.
            if self.brec.watchable(name.lower()):
                return {"ok": True, "mode": "embedded", "title": f"{name} ({site})",
                        "url": cb_relay.local_url(
                            f"/b/{urllib.parse.quote(name.lower())}/master.m3u8")}
            return {"ok": False, "paused_ms": 30000,
                    "tile_msg": "Browser Record this model to watch it here",
                    "error": f"{name}: Chaturbate only plays in a Browser recording "
                             "window now — start one (right-click → 🎥 Browser Record) "
                             "and this tile plays it."}
        cfg = self.recorder.models.get(key)
        status = cfg.status if cfg else None
        fresh = untracked and cfg is None
        if not fresh and status not in (ModelStatus.ONLINE, ModelStatus.RECORDING):
            return self._preview_unavailable(
                f"Preview: {name} ({site}) is not online "
                f"(status={_STATUS_STR.get(status, 'offline')}) — preview only "
                "works for online or recording models.")
        if site == "chaturbate":
            wait = cb_guard.paused_for()
            if wait:
                # No log line: every open tile asks again each retry cycle.
                mins = max(1, round(wait / 60))
                return {"ok": False, "paused_ms": int(wait * 1000),
                        "tile_msg": f"Chaturbate paused — check in ~{mins}m",
                        "error": "Chaturbate is paused (it refused this "
                                 "connection) — see Settings → Chaturbate protection."}
        title = f"{name} ({site})"
        self._log_add(f"Preview: resolving {title}…")
        try:
            # The status gate above already guarantees a recent check, so both
            # paths may reuse a URL of that same age instead of re-resolving.
            # For Chaturbate that also skips the global 1.5 s API gate, which
            # a background room-list sweep can otherwise hold for seconds.
            # An untracked model has no such check, so it goes to the network
            # (and through the normal Chaturbate pacing).
            max_age = 0.0 if fresh else recorder_mod.PREVIEW_URL_MAX_AGE
            if site == "stripchat":
                import stripchat_native
                upstream = stripchat_native.resolve(
                    name, max_age=max_age, max_height=tile_cap or 0)
            else:
                upstream = recorder_mod.get_stream_url(site, name, max_age=max_age)
        except Exception as e:
            return self._preview_unavailable(f"Preview failed for {title}: {e}")
        if not upstream:
            return self._preview_unavailable(
                f"Preview: couldn't resolve {title} "
                + ("(Stripchat private/needs browser path?)"
                   if site == "stripchat" else "(offline?)"))
        try:
            # Player tiles get their own label namespace ("tile@<cap>:…"): the
            # relay then picks their variant from the label and keeps their
            # gap accounting / quality auto-downgrade apart from recordings.
            label = (f"tile@{tile_cap}:{site}:{name}" if tile_cap is not None
                     else f"{site}:{name}")
            url = cb_relay.wrap(upstream, recorder_mod.USER_AGENT, mode=site,
                                label=label)
        except Exception as e:
            return self._preview_unavailable(f"Preview relay error: {e}")
        mode = "embedded" if force_embedded else (self.settings.preview_mode or "external").lower()
        if mode == "embedded":
            return {"ok": True, "mode": "embedded", "url": url, "title": title}
        return self._preview_launch_external(url, title)

    def _preview_launch_external(self, url: str, title: str) -> dict:
        exe, kind = self._find_preview_player()
        if not exe:
            return {"ok": False, "error":
                    "Preview: no player found. Install mpv (https://mpv.io) or "
                    "VLC (https://videolan.org), or set a player path in "
                    "Settings. Or switch preview to Embedded (built-in)."}
        wtitle = f"Preview — {title}"
        if kind == "mpv":
            cmd = [exe, "--profile=low-latency", "--force-window=yes",
                   "--keep-open=no", f"--title={wtitle}", url]
        elif kind == "vlc":
            cmd = [exe, "--no-video-title-show", "--network-caching=1500",
                   f"--meta-title={wtitle}", url]
        else:
            cmd = [exe, "-autoexit", "-window_title", wtitle, url]
        try:
            subprocess.Popen(cmd,
                creationflags=getattr(subprocess, "CREATE_NO_WINDOW", 0))
        except Exception as e:
            return {"ok": False, "error": f"Preview launch failed: {e}"}
        threading.Thread(target=self._focus_external_window, args=(wtitle,),
                         daemon=True).start()
        self._log_add(f"Preview: {kind} window opened for {title}.")
        return {"ok": True, "mode": "external", "player": kind, "title": title}

    @staticmethod
    def _focus_external_window(title: str, timeout: float = 6.0):
        try:
            user32 = ctypes.windll.user32
        except Exception:
            return
        deadline = time.time() + timeout
        hwnd = 0
        while time.time() < deadline:
            hwnd = user32.FindWindowW(None, title)
            if hwnd:
                break
            time.sleep(0.25)
        if hwnd:
            try:
                user32.ShowWindow(hwnd, 9)
                user32.SetForegroundWindow(hwnd)
            except Exception:
                pass

    # ── Browser / clipboard / folder helpers ──────────────────────────────────

    def launch_urls(self, items: list, target: str):
        opened = 0
        for url in items:
            try:
                if not target or target == "system":
                    webbrowser.open(url)
                else:
                    subprocess.Popen([target, url])
                opened += 1
            except Exception:
                try:
                    webbrowser.open(url)
                    opened += 1
                except Exception as e:
                    self._log_add(f"Browser open failed ({e}).", "warn")
            time.sleep(0.12)
        self._log_add(f"Opened {opened} model page(s) in browser")

    # ── System check ──────────────────────────────────────────────────────────

    def _module_ok(self, name: str) -> bool:
        try:
            import importlib
            importlib.import_module(name)
            return True
        except Exception:
            return False

    def _find_installed_dir(self, kind: str):
        exe = {"mpv": "mpv.exe", "vlc": "vlc.exe"}.get(kind)
        dirs = {
            "mpv": [r"%ProgramFiles%\MPV Player", r"%ProgramFiles%\mpv",
                    r"%ProgramFiles(x86)%\mpv", r"%LOCALAPPDATA%\Programs\mpv"],
            "vlc": [r"%ProgramFiles%\VideoLAN\VLC", r"%ProgramFiles(x86)%\VideoLAN\VLC"],
        }.get(kind, [])
        for d in dirs:
            d = os.path.expandvars(d)
            if exe and os.path.isfile(os.path.join(d, exe)):
                return d
        return None

    def _playwright_chromium_ok(self) -> bool:
        base = os.path.join(os.environ.get("LOCALAPPDATA", ""), "ms-playwright")
        try:
            return os.path.isdir(base) and any(
                n.startswith("chromium-") for n in os.listdir(base))
        except Exception:
            return False

    def system_check(self) -> list:
        """Dependency rows for the Settings tab. Actions are serialized as
        {act, arg} and executed by Bridge.sys_fix."""
        out = []
        ff = (getattr(self.recorder, "ffmpeg_path", "") or "") or (shutil.which("ffmpeg") or "")
        out.append({"label": "ffmpeg (recording)", "state": "ok" if ff else "err",
                    "detail": ff or "NOT FOUND — recording won't work", "actions": []})
        fp = self._detect_player("ffplay")
        out.append({"label": "ffplay (external preview)", "state": "ok" if fp else "warn",
                    "detail": fp or "not found", "actions": []})
        wmpv = shutil.which("mpv")
        if wmpv:
            out.append({"label": "mpv (preview)", "state": "ok", "detail": wmpv,
                        "actions": []})
        else:
            loc = self._find_installed_dir("mpv")
            if loc:
                out.append({"label": "mpv (preview)", "state": "warn",
                            "detail": f"installed at {loc} but not on PATH",
                            "actions": [{"label": "Add to PATH",
                                         "act": "path", "arg": loc}]})
            else:
                out.append({"label": "mpv (preview)", "state": "warn",
                            "detail": "not installed (optional — VLC/ffplay cover preview)",
                            "actions": []})
        vlc_exe = self._detect_player("vlc")
        out.append({"label": "VLC (external preview)", "state": "ok" if vlc_exe else "warn",
                    "detail": vlc_exe or "not installed (optional)", "actions": []})
        out.append({"label": "Embedded preview (built-in player)", "state": "ok",
                    "detail": "hls.js in-app player — no install needed", "actions": []})
        td = self._module_ok("tdjson")
        out.append({"label": "tdjson (Telegram pipeline)", "state": "ok" if td else "warn",
                    "detail": "installed" if td else "missing",
                    "actions": [] if td else [{"label": "Install",
                                               "act": "pip", "arg": "tdjson"}]})
        pc = self._playwright_chromium_ok()
        out.append({"label": "Playwright Chromium (Stripchat fallback)",
                    "state": "ok" if pc else "warn",
                    "detail": "installed" if pc else "missing",
                    "actions": [] if pc else [{"label": "Install",
                                               "act": "chromium", "arg": ""}]})
        return out

    def fix_add_to_path(self, d: str):
        try:
            import winreg
            key = winreg.OpenKey(winreg.HKEY_CURRENT_USER, "Environment", 0,
                                 winreg.KEY_READ | winreg.KEY_WRITE)
            try:
                cur, _ = winreg.QueryValueEx(key, "Path")
            except FileNotFoundError:
                cur = ""
            parts = [p for p in (cur or "").split(";") if p]
            if d not in parts:
                parts.append(d)
                winreg.SetValueEx(key, "Path", 0, winreg.REG_EXPAND_SZ, ";".join(parts))
                ctypes.windll.user32.SendMessageTimeoutW(
                    0xFFFF, 0x1A, 0, "Environment", 0x2, 5000, None)
            winreg.CloseKey(key)
            if d not in os.environ.get("PATH", "").split(os.pathsep):
                os.environ["PATH"] = os.environ.get("PATH", "") + os.pathsep + d
            self._log_add(f"Added to PATH: {d}", "success")
        except Exception as e:
            self._log_add(f"Could not modify PATH: {e}", "error")

    def bg_command(self, cmd, desc):
        self._log_add(f"{desc}… (one-time, needs internet)")

        def _do():
            ok, detail = False, ""
            try:
                r = subprocess.run(cmd, capture_output=True, text=True,
                                   creationflags=getattr(subprocess, "CREATE_NO_WINDOW", 0))
                ok = (r.returncode == 0)
                if not ok:
                    lines = (r.stderr or r.stdout or "").strip().splitlines()
                    detail = lines[-1] if lines else "failed"
            except Exception as e:
                detail = str(e)
            self._log_add(f"{desc}: {'done' if ok else 'failed — ' + detail}",
                          "success" if ok else "error")
        threading.Thread(target=_do, daemon=True, name="bg-cmd").start()

    # ── Shutdown / terminate ──────────────────────────────────────────────────

    def _active_recording_count(self) -> int:
        try:
            return sum(1 for cfg in self.recorder.models.values()
                       if getattr(cfg, "status", None) == ModelStatus.RECORDING)
        except Exception:
            return 0

    def _api_quit(self):
        if self._closing:
            return
        self._closing = True
        self._rec_pool.shutdown(wait=False, cancel_futures=True)
        self._stop_api_server()
        if self.web is not None:
            self.web.stop()
        self._remove_tray()
        self._persist_models()

        def _shutdown():
            try:
                self.brec.stop_all()     # saves each open browser recording
            except Exception:
                pass
            try:
                self.recorder.stop_monitor(force=True)
            except Exception:
                pass
            try:
                if self.pipeline:
                    self.pipeline.stop()
            except Exception:
                pass
            try:
                if self.window is not None:
                    self.window.destroy()
            except Exception:
                os._exit(0)
        threading.Thread(target=_shutdown, daemon=True, name="shutdown").start()

    def _force_terminate(self):
        try:
            subprocess.Popen(
                ["taskkill", "/F", "/T", "/PID", str(os.getpid())],
                creationflags=getattr(subprocess, "CREATE_NO_WINDOW", 0))
        except Exception:
            os._exit(1)

    # ── Local control API (port 5200) ─────────────────────────────────────────

    def _start_api_server(self):
        _ApiHandler._app = self
        try:
            self._api_server = _ApiServer(("127.0.0.1", _API_PORT), _ApiHandler)
            threading.Thread(target=self._api_server.serve_forever,
                             daemon=True, name="api-server").start()
        except OSError as e:
            self._api_server = None
            log.warning("API port %s busy (%s) — another Scr33nX is running.",
                        _API_PORT, e)
            if "--service" in sys.argv:
                # A service manager shows the console, not a message box.
                print(f"Scr33nX is already running (port {_API_PORT} in use) — "
                      f"close the other copy first.", flush=True)
                os._exit(1)
            try:
                ctypes.windll.user32.MessageBoxW(
                    None,
                    "You can only open one instance of this app.\n\n"
                    f"Another Scr33nX is already running (the control port "
                    f"{_API_PORT} is in use — check the system tray or "
                    f"taskbar).",
                    "Scr33nX is already running", 0x10)
            except Exception:
                pass
            os._exit(0)

    def _stop_api_server(self):
        srv = getattr(self, "_api_server", None)
        if srv is not None:
            try:
                threading.Thread(target=srv.shutdown, daemon=True).start()
            except Exception:
                pass
            self._api_server = None

    # ── Tray ──────────────────────────────────────────────────────────────────

    def _ensure_tray(self):
        if self._tray is not None or classic.WinTray is None:
            return
        tray = classic.WinTray(
            "Scr33nX",
            on_show=lambda: self.after(0, self._restore_from_tray),
            on_quit=lambda: self.after(0, self._api_quit),
            on_terminate=lambda: self.after(0, self._force_terminate))
        # WinTray only creates the icon once .add() runs (async, on its own
        # thread). Wait briefly for it to report ready/failed so we never hide
        # the window when there's no tray icon to bring it back.
        tray.add()
        ready = getattr(tray, "_ready", None)
        if ready is not None:
            ready.wait(timeout=2.0)
        if tray.failed():
            self._log_add("Tray icon could not be created.", "warn")
            try:
                tray.remove()
            except Exception:
                pass
            return
        self._tray = tray

    # ── Browser access (webserver.py) ─────────────────────────────────────────

    def _web_urls(self) -> dict:
        import webserver
        s = self.settings
        local = f"http://127.0.0.1:{webserver.WEB_PORT}/"
        if s.api_token and s.web_ui_key:     # token set → this PC needs the key too
            local += f"?k={s.web_ui_key}"
        phone_short = (f"http://{webserver.lan_ip()}:{webserver.WEB_PORT}"
                       if s.web_ui_lan and s.web_ui_key else "")
        phone = f"{phone_short}/?k={s.web_ui_key}" if phone_short else ""
        return {"local": local, "phone": phone, "phone_short": phone_short,
                "code": s.web_ui_key if phone_short else ""}

    def _apply_web_access(self):
        """(Re)start or stop the browser server to match the settings."""
        if self.web is None:
            return
        s = self.settings
        if not (s.web_ui_enabled or self.headless):
            self.web.stop()
            return
        if (s.web_ui_lan or s.api_token) and not s.web_ui_key:
            import webserver
            s.web_ui_key = webserver.new_key()
            save_settings(s)
        if self.web.start(s.web_ui_lan, s.web_ui_key, local_key=bool(s.api_token)):
            u = self._web_urls()
            self._log_add(f"Browser access: {u['local']}"
                          + ("  ·  phone access ON (see Settings)" if u["phone"] else ""),
                          "accent")
        else:
            self._log_add(f"Browser access unavailable: {self.web.error}", "warn")

    def _restore_from_tray(self):
        if self.window is None and self.headless:
            webbrowser.open(self._web_urls()["local"])
            return
        if self.window is not None:
            for op in ("show", "restore"):   # un-hide, then un-minimize
                try:
                    getattr(self.window, op)()
                except Exception:
                    pass
        self._remove_tray()

    def _remove_tray(self):
        if self._tray is not None:
            try:
                self._tray.remove()
            except Exception:
                pass
            self._tray = None

    def _on_minimized(self):
        if self.settings.minimize_to_tray and self.window is not None:
            self._ensure_tray()
            if self._tray is not None:
                try:
                    self.window.hide()
                except Exception:
                    pass

    # ── Background loops ──────────────────────────────────────────────────────

    _METER_AVG_WINDOW = 60.0

    def _meter_loop(self):
        bw_prev = ul_prev = None
        hist: list = []   # (t, down_total, up_total) over the last minute
        while True:
            try:
                # Browser recordings download in their own windows, not
                # through the relay.
                brec = getattr(self, "brec", None)
                total = (cb_relay.bytes_downloaded()
                         + (brec.bytes_downloaded() if brec else 0))
            except Exception:
                total = 0
            now = time.monotonic()
            if bw_prev is not None:
                t0, b0 = bw_prev
                cur = (total - b0) * 8 / max(now - t0, 0.001) / 1_000_000
                self._bw_mbps = 0.6 * self._bw_mbps + 0.4 * cur
            bw_prev = (now, total)
            try:
                ul_total = self.pipeline.bytes_uploaded() if self.pipeline else 0
            except Exception:
                ul_total = 0
            if ul_prev is not None:
                t0, b0 = ul_prev
                cur = max(0.0, (ul_total - b0) * 8 / max(now - t0, 0.001) / 1_000_000)
                if cur <= 500.0:
                    self._ul_mbps = 0.6 * self._ul_mbps + 0.4 * cur
            ul_prev = (now, ul_total)
            # The 1 s meters swing a lot: each recording downloads a whole
            # ~2 s segment in one burst, so a second catches more or fewer
            # bursts. The minute average is the steady figure.
            hist.append((now, total, ul_total))
            while hist and now - hist[0][0] > self._METER_AVG_WINDOW:
                hist.pop(0)
            if len(hist) >= 2:
                t0, d0, u0 = hist[0]
                dt = max(now - t0, 0.001)
                self._bw_avg = max(0.0, (total - d0) * 8 / dt / 1_000_000)
                self._ul_avg = max(0.0, (ul_total - u0) * 8 / dt / 1_000_000)
            time.sleep(1.0)

    def _size_loop(self):
        while True:
            for key, cfg in list(self.recorder.models.items()):
                session = getattr(cfg, "session", None)
                f = getattr(session, "current_file", None) if session else None
                if f:
                    try:
                        self._size_cache[key] = os.path.getsize(f)
                    except OSError:
                        pass
                else:
                    self._size_cache.pop(key, None)
            time.sleep(2.0)

    def _check_for_updates(self):
        """Re-checks every 24 h so a long-running app still learns about a
        release (a single startup check never fires again)."""
        import urllib.request
        url = f"https://api.github.com/repos/{GITHUB_REPO}/releases/latest"
        while True:
            try:
                req = urllib.request.Request(
                    url, headers={"Accept": "application/vnd.github+json",
                                  "User-Agent": f"Scr33nX/{APP_VERSION}"})
                with urllib.request.urlopen(req, timeout=8) as resp:
                    data = json.loads(resp.read().decode("utf-8"))
                latest = str(data.get("tag_name") or "").strip()
                cur = classic.StreamRecorderApp._parse_ver(APP_VERSION)
                new = classic.StreamRecorderApp._parse_ver(latest)
                if new and new > cur:
                    self._update_latest = latest
                    return   # pill is up — no need to keep polling
            except Exception:
                pass
            time.sleep(86400)

    # ── Dashboard / snapshot ──────────────────────────────────────────────────

    def _dashboard_counts(self):
        # [total, recording, online, offline, browser] — "browser" = Chaturbate
        # models with a live Browser recording window (saving, paused or
        # loading); they're counted there instead of online/offline.
        tally = {s: [0, 0, 0, 0, 0] for s, _l in _DASH_SITES}
        with self._rows_lock:
            row_keys = list(self._rows)
        brec_names = set()
        brec = getattr(self, "brec", None)
        if brec is not None:
            try:
                brec_names = {st["name"].lower() for st in brec.status()
                              if st.get("state") in ("opening", "loading", "recording")}
            except Exception:
                pass
        for k in row_keys:
            site, _, name = k.partition(":")
            t = tally.get(site)
            if t is None:
                continue
            t[0] += 1
            cfg = self.recorder.models.get(k)
            st = cfg.status if cfg else None
            if site == "chaturbate" and name.lower() in brec_names \
                    and st != ModelStatus.RECORDING:
                t[4] += 1
            elif st == ModelStatus.RECORDING:
                t[1] += 1
            elif st == ModelStatus.ONLINE:
                t[2] += 1
            else:
                t[3] += 1
        total = [0, 0, 0, 0, 0]
        for c in tally.values():
            for i in range(5):
                total[i] += c[i]
        return tally, total

    def _api_dashboard(self) -> dict:
        tally, total = self._dashboard_counts()
        keys = ("total", "recording", "online", "offline", "browser")
        sites = {lbl: dict(zip(keys, tally[s])) for s, lbl in _DASH_SITES}
        # Bytes downloaded per site since the app started. Browser recordings
        # download in their own windows, not through the relay.
        used = cb_relay.bytes_by_site()
        used["chaturbate"] = (used.get("chaturbate", 0)
                              + self.brec.bytes_downloaded())
        for s, lbl in _DASH_SITES:
            sites[lbl]["data"] = used.get(s, 0)
        return {"ok": True, "sites": sites,
                "all": {**dict(zip(keys, total)), "data": sum(used.values())}}

    def snapshot(self, log_after: int = 0, pipe_after: int = 0) -> dict:
        models = []
        with self._rows_lock:
            row_keys = sorted(self._rows)
            links_copy = [list(g) for g in self._links]
        for key in row_keys:
            site, name = key.split(":", 1)
            cfg = self.recorder.models.get(key)
            status = _STATUS_STR.get(cfg.status, "offline") if cfg else "offline"
            fname = ""
            size = ""
            session = cfg.session if cfg else None
            if session and getattr(session, "current_file", None):
                fname = os.path.basename(session.current_file)
                b = self._size_cache.get(key)
                if b:
                    size = _fmt_size(b)
            elif status == "error":
                fname = (self._last_detail.get(key) or "error")[:60]
            models.append({
                "key": key, "name": name, "site": site, "status": status,
                "file": fname, "size": size,
                "auto": self._auto_rec.get(key, False),
                "nonstop": key in self.recorder.nonstop,
                "rank": self._get_rank(name, site),
                "saved": self._saved_key(name, site) in self._saved_data,
                "q": self._model_q.get(key, 0),
                "vip": key.lower() in self._vip,
                "aka": model_links.aka(links_copy, key.lower()) if links_copy else [],
            })
        # Saved statuses: only non-offline models are sent; absence = offline.
        # Walk only the (few) non-offline recorder entries and look each one up
        # in the saved list — sids are always "saved:<site>:<name.lower()>",
        # so this is the same result as scanning every saved model per tick.
        saved_status = {}
        live = [(k, c) for k, c in list(self.recorder.models.items())
                if c and c.status != ModelStatus.OFFLINE]
        saved_snapshot = []
        if live:
            with self._rows_lock:
                for k, c in live:
                    sid = f"saved:{k}"
                    d = self._saved_data.get(sid)
                    if d and f"{d['site']}:{d['name'].lower()}" == k:
                        saved_snapshot.append((sid, d, k, c))
        for sid, d, key, cfg in saved_snapshot:
            st = _STATUS_STR.get(cfg.status, "offline")
            fname = ""
            size = ""
            session = cfg.session
            if session and getattr(session, "current_file", None):
                fname = os.path.basename(session.current_file)
                b = self._size_cache.get(key)
                if b:
                    size = _fmt_size(b)
            saved_status[sid] = [st, fname, size]
        with self._log_lock:
            log_new = [e for e in self._log_ring if e["i"] > int(log_after or 0)]
            pipe_new = [e for e in self._pipe_ring if e["i"] > int(pipe_after or 0)]
        pipe_running = bool(self.pipeline and self.pipeline.running)
        return {
            "version": APP_VERSION,
            "update": self._update_latest,
            "monitoring": {"recorder": self._monitoring_recorder,
                           "saved": self._monitoring_saved},
            "meters": {"down": round(self._bw_mbps, 1) if self._bw_mbps >= 0.05 else 0.0,
                       "up": round(self._ul_mbps, 1) if self._ul_mbps >= 0.05 else 0.0,
                       "down_avg": round(self._bw_avg),
                       "up_avg": round(self._ul_avg)},
            "dash": self._api_dashboard(),
            "models": models,
            "saved_count": len(self._saved_data),
            "saved_version": self._saved_version,
            "saved_status": saved_status,
            "active_recordings": self._active_recording_count(),
            "low_disk": self.recorder.low_disk_blocked() is not None,
            "drops": self.recorder.drop_status(),
            "privacy": self.settings.privacy_mode_enabled,
            "privacy_idle": self.settings.privacy_idle_secs,
            "prompt": self._prompt_label,
            "player": {"ver": self._player_ver, "items": self._player_items},
            "brec": self.brec.status(),
            "log": log_new, "log_seq": self._log_seq,
            "pipe": {"running": pipe_running, "state": self._pipe_state,
                     "convert": self.settings.pipeline_do_convert,
                     "upload": self.settings.pipeline_do_upload,
                     "lines": [self._pipe_lines["convert"],
                               self._pipe_lines["upload1"],
                               self._pipe_lines["upload2"]],
                     "log": pipe_new, "log_seq": self._pipe_seq},
        }


class Bridge:
    """The js_api surface exposed to the page (window.pywebview.api)."""

    def __init__(self, core: WebCore):
        self._core = core

    # ── state ──
    def state(self, log_after=0, pipe_after=0):
        return self._core.snapshot(int(log_after or 0), int(pipe_after or 0))

    def saved_list(self):
        c = self._core
        with c._rows_lock:
            snapshot = sorted(c._saved_data.items())
            links_copy = [list(g) for g in c._links]
        items = [{"sid": sid, "name": d["name"], "site": d["site"],
                  "rank": c._get_rank(d["name"], d["site"]),
                  "vip": f"{d['site']}:{d['name']}".lower() in c._vip,
                  "aka": model_links.aka(
                      links_copy, f"{d['site']}:{d['name']}".lower())}
                 for sid, d in snapshot]
        return {"version": c._saved_version, "items": items}

    # ── Cross-site identity links ──
    def links(self):
        return self._core._links_payload()

    def link_models(self, keys):
        """Link 2+ tracked models ("site:name" or "saved:site:name" keys) into
        one group — used by the Links dialog (manual pair or a same-name
        suggestion's whole key set)."""
        ks = [self._norm_key(k) for k in (keys or [])]
        ks = list(dict.fromkeys(ks))          # dedupe, keep order
        if len(ks) < 2:
            return {"ok": False, "error": "pick at least two models"}
        c = self._core
        with c._rows_lock:
            for a, b in zip(ks, ks[1:]):
                model_links.link(c._links, a, b)
        c.after(0, lambda: c._finish_link(ks[0], ks[1], source="ui"))
        return {"ok": True, "group": ks}

    def unlink_model(self, key):
        k = self._norm_key(key)
        c = self._core
        with c._rows_lock:
            found = model_links.unlink(c._links, k)
        if not found:
            return {"ok": False, "error": "model is not linked"}
        c.after(0, lambda: c._finish_unlink(k, source="ui"))
        return {"ok": True}

    def link_ignore(self, keys):
        """Dismiss a same-name suggestion (hidden until its members change)."""
        ks = sorted({self._norm_key(k) for k in (keys or [])})
        if len(ks) < 2:
            return {"ok": False, "error": "nothing to ignore"}
        c = self._core
        with c._rows_lock:
            if ks not in c._link_ignores:
                c._link_ignores.append(ks)
        c.after(0, c._persist_models)
        return {"ok": True}

    _LINK_SITES = ("chaturbate", "stripchat", "camsoda", "myfreecams")

    def apply_link_editor(self, key, slots):
        """Link-editor Save. `slots` = {site: username or ""} for the sites
        other than the model's own; unknown usernames are auto-added to
        Saved Models and linked in one step."""
        k = self._norm_key(key)
        name, site = k.split(":", 1)[1], k.split(":", 1)[0]
        clean: dict = {}
        for s, v in (slots or {}).items():
            s = str(s).strip().lower()
            if s not in self._LINK_SITES or s == site:
                continue
            v = str(v or "").strip().lower()
            if v and not re.fullmatch(r"[a-z0-9_.-]+", v):
                return {"ok": False, "error": f"invalid username: {v}"}
            clean[s] = v
        return self._core._apply_link_edit(k, clean, source="ui")

    def link_all_suggestions(self):
        """Bulk-link every same-username suggestion (the editor's 'Link all'
        button). Returns how many groups were linked."""
        c = self._core
        payload = c._links_payload()
        firsts = []
        with c._rows_lock:
            for sug in payload["suggestions"]:
                ks = sug["keys"]
                for a, b in zip(ks, ks[1:]):
                    model_links.link(c._links, a, b)
                firsts.append(ks[0])
        if not firsts:
            return {"ok": True, "linked": 0}
        c.after(0, lambda: c._finish_link_bulk(firsts, source="ui"))
        return {"ok": True, "linked": len(firsts)}

    @staticmethod
    def _norm_key(k):
        """Menu row keys → VIP identity 'site:name' (drops the saved: prefix)."""
        k = str(k)
        if k.startswith("saved:"):
            k = k[len("saved:"):]
        return k.lower()

    def vip_add(self, keys):
        ks = [self._norm_key(k) for k in (keys or [])]
        self._core.after(0, lambda: self._core._vip_set(ks, True))
        return {"ok": True}

    def vip_remove(self, keys):
        ks = [self._norm_key(k) for k in (keys or [])]
        self._core.after(0, lambda: self._core._vip_set(ks, False))
        return {"ok": True}

    def vip_get(self):
        items = []
        for k in sorted(self._core._vip):
            site, _, name = k.partition(":")
            items.append({"key": k, "name": name, "site": site})
        return {"items": items}

    # ── add / monitor ──
    def add_model(self, raw, site):
        name, site = parse_model_input(str(raw or ""), str(site or ""))
        if not name:
            return {"ok": False, "error": "Could not extract a username from the input."}
        key = f"{site}:{name}"
        with self._core._rows_lock:
            if key in self._core._rows:
                return {"ok": False, "error": f"{name} ({site}) is already in the list."}
            # Write synchronously so a set_rank() call right behind this one
            # doesn't race the deferred _finish_add_recorder — see _handle_add.
            self._core._rows[key] = True
        self._core.after(0, lambda: self._core._finish_add_recorder(name, site))
        return {"ok": True, "name": name, "site": site}

    def set_monitor(self, target, enabled):
        if target not in ("recorder", "saved"):
            return {"ok": False, "error": "bad target"}
        self._core.after(0, lambda: self._core._api_set_monitor(target, bool(enabled)))
        return {"ok": True}

    # ── recorder row actions (keys = ["site:name", ...]) ──
    @staticmethod
    def _split_keys(keys):
        out = []
        for k in list(keys or []):
            site, name = str(k).split(":", 1)
            out.append((name, site))
        return out

    def record(self, keys, start):
        """REC / Stop (toolbar, row menus, Player). Chaturbate refuses normal
        recording, so where Browser recording can run, REC opens a room
        window for Chaturbate models and Stop closes (saves) it. Stopping a
        selection of several models leaves Non-stop ones recording; stopping
        one model on its own always stops it."""
        c = self._core
        brec_ok = c._browser_rec_available()
        cb, msg = [], ""
        keys = list(keys or [])
        if not bool(start) and len(keys) > 1:
            kept = [k for k in keys if k in c.recorder.nonstop]
            if kept:
                keys = [k for k in keys if k not in c.recorder.nonstop]
                msg = (f"{len(kept)} Non-stop model(s) not stopped. "
                       "Stop each one on its own.")
                c._log_add(msg, "warn")
        for name, site in self._split_keys(keys):
            if bool(start):
                if site == "chaturbate" and brec_ok:
                    cb.append(f"{site}:{name}")
                else:
                    c._launch_recording(name, site)
            else:
                if site == "chaturbate":
                    c.brec.stop(name.lower())
                threading.Thread(target=c.recorder.stop_recording,
                                 args=(name, site), daemon=True).start()
        if cb:
            msg = c._start_browser_or_note(cb)
        return {"ok": True, "message": msg}

    def set_auto(self, key, enabled):
        key = str(key or "")
        with self._core._rows_lock:
            in_rows = key in self._core._rows
        if not in_rows:
            return {"ok": False, "error": "not in recorder"}
        self._core.after(0, lambda: self._core._set_auto(key, bool(enabled)))
        return {"ok": True}

    def toggle_auto(self, keys):
        c = self._core
        with c._rows_lock:
            row_set = set(c._rows)
        ks = [k for k in (keys or []) if k in row_set]
        # Same semantics as classic bulk toggle: flip each row individually.
        def _do():
            for k in ks:
                c._auto_rec[k] = not c._auto_rec.get(k, False)
            c._persist_models()
        c.after(0, _do)
        return {"ok": True}

    def set_nonstop(self, keys, enabled):
        c = self._core
        with c._rows_lock:
            ks = [str(k) for k in (keys or []) if k in c._rows]
        if not ks:
            return {"ok": False, "error": "not in recorder"}
        c.after(0, lambda: c._set_nonstop(ks, bool(enabled)))
        return {"ok": True}

    def remove(self, keys):
        c = self._core
        skipped = 0
        def _do():
            nonlocal skipped
            for name, site in self._split_keys(keys):
                key = f"{site}:{name}"
                cfg = c.recorder.models.get(key)
                if cfg and cfg.status == ModelStatus.RECORDING:
                    skipped += 1
                    continue
                c._do_remove_from_recorder(name, site)
            if skipped:
                c._log_add(f"{skipped} recording model(s) not removed — stop "
                           "them first.", "warn")
        c.after(0, _do)
        return {"ok": True}

    def remove_offline(self):
        c = self._core
        def _do():
            removed = 0
            with c._rows_lock:
                row_keys = list(c._rows)
            for key in row_keys:
                cfg = c.recorder.models.get(key)
                if cfg is None or cfg.status == ModelStatus.OFFLINE:
                    site, name = key.split(":", 1)
                    c._do_remove_from_recorder(name, site)
                    removed += 1
            c._log_add(f"Removed {removed} offline model(s).", "warn")
        c.after(0, _do)
        return {"ok": True}

    def offline_count(self):
        c = self._core
        with c._rows_lock:
            row_keys = list(c._rows)
        n = 0
        for key in row_keys:
            cfg = c.recorder.models.get(key)
            if cfg is None or cfg.status == ModelStatus.OFFLINE:
                n += 1
        return {"count": n}

    def add_saved(self, keys):
        c = self._core
        def _do():
            for name, site in self._split_keys(keys):
                if c._saved_key(name, site) not in c._saved_data:
                    c._add_to_saved(name, site)
        c.after(0, _do)
        return {"ok": True}

    def stop_all(self):
        self._core.after(0, self._core._api_stop_all)
        return {"ok": True}

    def clear_recorder(self):
        self._core.after(0, self._core._do_clear_recorder)
        return {"ok": True}

    def set_rank(self, keys, rank, saved=False):
        items = []
        for k in list(keys or []):
            if saved:
                _, site, name = str(k).split(":", 2)
            else:
                site, name = str(k).split(":", 1)
            items.append((name, site))
        self._core.after(0, lambda: self._core._set_rank_many(items, int(rank)))
        return {"ok": True}

    def get_rank(self, name, site):
        return {"rank": self._core._get_rank(str(name), str(site))}

    def set_quality(self, keys, height):
        ks = [str(k) for k in (keys or [])]
        self._core.after(0, lambda: self._core._set_quality(ks, int(height or 0)))
        return {"ok": True}

    def quality_options(self):
        return {"options": [{"label": l, "height": h}
                            for l, h in QUALITY_OPTIONS.items()]}

    # ── clipboard / browser / folders ──
    def copy_urls(self, keys, saved=False, onetab=False):
        items = []
        for k in list(keys or []):
            if saved:
                _, site, name = str(k).split(":", 2)
            else:
                site, name = str(k).split(":", 1)
            url = _SITE_URLS.get(site, "https://{}/").format(name)
            items.append((name, site, url))
        if onetab:
            text = "\n".join(f"{url} | {name} ({site})" for name, site, url in items)
            msg = f"Copied {len(items)} model(s) as OneTab list"
        else:
            text = "\n".join(url for _n, _s, url in items)
            msg = f"Copied URL{'s' if len(items) > 1 else ''}: " + \
                  (items[0][2] if len(items) == 1 else f"{len(items)} models")
        ok = _set_clipboard(text)
        if ok:
            self._core._log_add(msg)
        return {"ok": ok}

    def browsers(self):
        return {"browsers": [{"name": n, "path": p} for n, p in _detect_browsers()],
                "preferred": self._core.settings.preferred_browser}

    def open_browser(self, keys, saved=False, target=None, remember=False):
        c = self._core
        items = []
        for k in list(keys or []):
            if saved:
                _, site, name = str(k).split(":", 2)
            else:
                site, name = str(k).split(":", 1)
            items.append(_SITE_URLS.get(site, "https://{}/").format(name))
        if not items:
            return {"ok": False}
        if target is None:
            target = c.settings.preferred_browser
            if not target:
                return {"ok": False, "choose": True}   # page shows the picker
        else:
            target = str(target)
            if remember:
                c.settings.preferred_browser = target
                save_settings(c.settings)
        threading.Thread(target=c.launch_urls, args=(items, target),
                         daemon=True, name="open-in-browser").start()
        return {"ok": True}

    def open_output_folder(self):
        try:
            os.makedirs(self._core.settings.output_dir, exist_ok=True)
            os.startfile(self._core.settings.output_dir)
            return {"ok": True}
        except Exception as e:
            return {"ok": False, "error": str(e)}

    # ── preview ──
    def preview(self, name, site):
        return self._core.preview_resolve(str(name), str(site))

    def preview_embedded(self, name, site, quality=0):
        # Player tab tiles: always embedded in-page, regardless of the
        # general Preview mode setting (which only governs right-click Preview).
        # `quality`: tile video height cap in px, 0 = Max.
        try:
            q = max(0, int(quality or 0))
        except (TypeError, ValueError):
            q = 0
        return self._core.preview_resolve(str(name), str(site),
                                          force_embedded=True, quality=q)

    def set_player_quality(self, height=0):
        """Player toolbar quality dropdown — remembered across runs."""
        try:
            h = int(height or 0)
        except (TypeError, ValueError):
            h = 0
        if h not in (0, 720, 480, 360):
            h = 0
        c = self._core
        c.settings.player_quality = h
        c._persist_models()
        return {"ok": True, "player_quality": h}

    def client_log(self, msg):
        # In-page playback errors (hls.js etc.) are invisible from Python —
        # let the JS side surface them in the Activity Log for debugging.
        self._core._log_add(f"[ui] {str(msg)[:300]}", "warn")
        return {"ok": True}

    # ── saved models ──
    def saved_add(self, raw, site):
        name, site = parse_model_input(str(raw or ""), str(site or ""))
        if not name:
            return {"ok": False, "error": "Could not parse a username."}
        sid = self._core._saved_key(name, site)
        # Write synchronously (under the lock) so a set_rank() call right
        # behind this one doesn't race the deferred _finish_add_saved — see
        # _handle_add.
        with self._core._rows_lock:
            if sid in self._core._saved_data:
                return {"ok": False, "error": f"{name} ({site}) is already in Saved Models."}
            self._core._saved_data[sid] = {"name": name, "site": site}
        self._core.after(0, lambda: self._core._finish_add_saved(name, site))
        return {"ok": True, "name": name, "site": site}

    def saved_remove(self, sids):
        c = self._core
        def _do():
            removed = sum(1 for sid in list(sids or [])
                          if c._remove_saved(str(sid), persist=False))
            c._persist_models()
            c._log_add(f"Removed {removed} model(s) from Saved Models", "warn")
        c.after(0, _do)
        return {"ok": True}

    def saved_to_recorder(self, sids, auto=False):
        """Add saved models to the Recorder; auto=True also switches AUTO on
        (including for models already in the Recorder)."""
        c = self._core
        def _do():
            added = 0
            for sid in list(sids or []):
                _, site, name = str(sid).split(":", 2)
                key = f"{site}:{name}"
                with c._rows_lock:
                    is_new = key not in c._rows
                    if is_new:
                        c._rows[key] = True
                if auto:
                    c._auto_rec[key] = True
                if not is_new:
                    continue
                c.recorder.add_model(name, site, "recorder", quiet=True)
                c._auto_rec.setdefault(key, False)
                audit.log_event("recorder_add", name=name, site=site,
                                source="ui")
                added += 1
            if added or auto:
                c._persist_models()
            if added:
                c._log_add(f"Added {added} model(s) to Recorder"
                           + (" (AUTO on)" if auto else ""), "accent")
        c.after(0, _do)
        return {"ok": True}

    def saved_record(self, sids, auto=False):
        """Add each saved model to the Recorder and immediately start recording
        (right-click → Add to Recorder & Start Recording, for live models).
        auto=True also switches AUTO on (… & Start Recording + AUTO ON)."""
        c = self._core
        def _do():
            n = 0
            for sid in list(sids or []):
                _, site, name = str(sid).split(":", 2)
                key = f"{site}:{name}"
                with c._rows_lock:
                    is_new = key not in c._rows
                    if is_new:
                        c._rows[key] = True
                if is_new:
                    c.recorder.add_model(name, site, "recorder", quiet=True)
                    c._auto_rec.setdefault(key, False)
                    audit.log_event("recorder_add", name=name, site=site,
                                    source="ui")
                if auto:
                    c._auto_rec[key] = True
                if site == "chaturbate" and c._browser_rec_available():
                    c._start_browser_or_note([key])   # Chaturbate → room window
                else:
                    c._launch_recording(name, site)
                n += 1
            if n:
                c._persist_models()
                c._log_add(f"Added + started recording {n} model(s)"
                           + (" (AUTO on)" if auto else ""), "accent")
        c.after(0, _do)
        return {"ok": True}

    # ── Browser recording (Chaturbate, real WebView2 windows) ──
    def browser_rec_start(self, sids):
        return self._core._browser_rec_start(sids)

    def browser_rec_stop(self, name):
        return {"ok": self._core.brec.stop(str(name))}

    def browser_rec_show(self, name):
        return {"ok": self._core.brec.show(str(name))}

    def browser_rec_dismiss(self, name):
        self._core.brec.dismiss(str(name))
        return {"ok": True}

    def saved_export(self, to_browser=False):
        c = self._core
        if not c._saved_data:
            return {"ok": False, "error": "Saved Models list is empty."}
        if to_browser or c.window is None:
            # Browser: hand the file to the page to download.
            with c._rows_lock:
                saved_items = [dict(d) for d in c._saved_data.values()]
            items = [{"name": d["name"], "site": d["site"],
                      "rank": c._get_rank(d["name"], d["site"])}
                     for d in saved_items]
            audit.log_event("export", source="web", count=len(items))
            return {"ok": True, "name": "saved_models.json",
                    "data": json.dumps({"version": 2, "saved_models": items},
                                       indent=2)}
        import webview
        res = c.window.create_file_dialog(
            webview.SAVE_DIALOG, save_filename="saved_models.json",
            file_types=("JSON (*.json)",))
        path = res[0] if isinstance(res, (list, tuple)) and res else res
        if not path:
            return {"ok": False, "cancelled": True}
        merged: dict = {}
        existing = 0
        if os.path.exists(path):
            try:
                with open(path, "r", encoding="utf-8") as f:
                    prev = json.load(f)
                for m in (prev.get("saved_models") if isinstance(prev, dict)
                          else []) or []:
                    if not isinstance(m, dict):
                        continue
                    n = (m.get("name") or "").strip()
                    s = (m.get("site") or "").strip()
                    if n and s:
                        merged[f"{s.lower()}:{n.lower()}"] = {
                            "name": n, "site": s,
                            "rank": int(m.get("rank", 0) or 0)}
                existing = len(merged)
            except Exception:
                pass
        updated = 0
        with c._rows_lock:
            saved_items = [dict(d) for d in c._saved_data.values()]
        for d in saved_items:
            k = f"{d['site'].lower()}:{d['name'].lower()}"
            if k in merged:
                updated += 1
            merged[k] = {"name": d["name"], "site": d["site"],
                         "rank": c._get_rank(d["name"], d["site"])}
        items = list(merged.values())
        try:
            with open(path, "w", encoding="utf-8") as f:
                json.dump({"version": 2, "saved_models": items}, f, indent=2)
        except Exception as e:
            return {"ok": False, "error": str(e)}
        kept = existing - updated
        audit.log_event("export", source="ui", count=len(items), path=path)
        c._log_add(f"Exported {len(items)} saved model(s) → {path}", "success")
        msg = f"Wrote {len(items)} model(s) to:\n{path}"
        if existing:
            msg += f"\n\nMerged with existing file: {kept} kept, {updated} updated."
        return {"ok": True, "msg": msg}

    def saved_import(self, content=None):
        c = self._core
        if content is not None:
            # Browser: the page read the chosen file and sent its text.
            path = "(uploaded in the browser)"
            try:
                data = json.loads(str(content))
            except Exception as e:
                return {"ok": False, "error": f"Could not read file:\n{e}"}
        else:
            if c.window is None:
                return {"ok": False, "error": "No desktop window — choose the file in the browser."}
            import webview
            res = c.window.create_file_dialog(
                webview.OPEN_DIALOG, file_types=("JSON (*.json)", "All files (*.*)"))
            path = res[0] if isinstance(res, (list, tuple)) and res else res
            if not path:
                return {"ok": False, "cancelled": True}
            try:
                with open(path, "r", encoding="utf-8") as f:
                    data = json.load(f)
            except Exception as e:
                return {"ok": False, "error": f"Could not read file:\n{e}"}
        items = data.get("saved_models") if isinstance(data, dict) else None
        if not isinstance(items, list):
            return {"ok": False, "error": "File is not a valid saved-models export."}
        added = skipped = invalid = ranked = 0
        for m in items:
            if not isinstance(m, dict):
                invalid += 1
                continue
            n = (m.get("name") or "").strip().lower()
            s = (m.get("site") or "").strip().lower()
            if not n or not s:
                invalid += 1
                continue
            rank = max(0, min(5, int(m.get("rank", 0) or 0)))
            sid = c._saved_key(n, s)
            rkey = c._rank_key(n, s)
            with c._rows_lock:
                if sid in c._saved_data:
                    if rank and int(c._ranks.get(rkey, 0) or 0) == 0:
                        c._ranks[rkey] = rank
                        was = "ranked"
                    else:
                        was = "skipped"
                else:
                    c._saved_data[sid] = {"name": n, "site": s}
                    if rank:
                        c._ranks[rkey] = rank
                    was = "added"
            if was == "ranked":
                audit.log_event("rank_change", name=n, site=s,
                                source="import", old=0, new=rank)
                ranked += 1
            elif was == "skipped":
                skipped += 1
            else:
                audit.log_event("saved_add", name=n, site=s, source="import",
                                rank=rank or None)
                if c._monitoring_saved:
                    c.recorder.add_model(n, s, "saved", quiet=True)
                added += 1
        if added or ranked:
            c._saved_version += 1
            c._persist_models()
        audit.log_event("import", source="ui", path=path, added=added,
                        ranked=ranked, skipped=skipped, invalid=invalid)
        c._log_add(f"Import: added {added}, ranked {ranked}, "
                   f"skipped {skipped} duplicate(s)" +
                   (f", {invalid} invalid" if invalid else ""),
                   "success" if (added or ranked) else "warn")
        msg = (f"Added: {added}\nRanks applied to existing: {ranked}\n"
               f"Skipped (already present): {skipped}")
        if invalid:
            msg += f"\nInvalid entries: {invalid}"
        return {"ok": True, "msg": msg}

    # ── pipeline ──
    def pipeline_toggle(self):
        self._core.after(0, self._core._toggle_pipeline)
        return {"ok": True}

    def pipeline_stage(self, convert=None, upload=None):
        c = None if convert is None else bool(convert)
        u = None if upload is None else bool(upload)
        self._core.after(0, lambda: self._core._api_set_pipeline_stage(c, u))
        return {"ok": True}

    def pipeline_save(self, fields):
        s = self._core.settings
        f = fields or {}
        s.telegram_api_id       = str(f.get("api_id", s.telegram_api_id)).strip()
        s.telegram_api_hash     = str(f.get("api_hash", s.telegram_api_hash)).strip()
        s.telegram_group_id     = str(f.get("group_id", s.telegram_group_id)).strip()
        s.telegram_topic_id     = str(f.get("topic_id", s.telegram_topic_id)).strip()
        if "topic_mode" in f:
            s.telegram_topic_mode = ("per_model" if f.get("topic_mode") == "per_model"
                                     else "fixed")
        s.pipeline_converted_dir = str(f.get("converted_dir", s.pipeline_converted_dir)).strip()
        s.telegram_session_dir  = str(f.get("session_dir", s.telegram_session_dir)).strip()
        save_pipeline_settings(s)
        # Topic routing is read per upload, so a running pipeline picks the
        # new mode/topic up from its next file.
        pl = self._core.pipeline
        if pl and pl.running:
            fresh = self._core._build_pipeline_config()
            pl.cfg.topic_id, pl.cfg.topic_mode = fresh.topic_id, fresh.topic_mode
        self._core._pipe_log_add(
            "Pipeline settings saved — uploads go to "
            + ("one topic per model." if s.telegram_topic_mode == "per_model"
               else "the fixed topic."), "accent")
        return {"ok": True}

    def pipeline_get(self):
        s = self._core.settings
        return {"api_id": s.telegram_api_id, "api_hash": s.telegram_api_hash,
                "group_id": s.telegram_group_id, "topic_id": s.telegram_topic_id,
                "topic_mode": s.telegram_topic_mode,
                "converted_dir": s.pipeline_converted_dir,
                "session_dir": s.telegram_session_dir,
                "convert": s.pipeline_do_convert, "upload": s.pipeline_do_upload}

    def pipeline_reauth(self, confirmed=False):
        return self._core._pipeline_reauth(bool(confirmed))

    def pipe_prompt_answer(self, value):
        self._core._prompt_val = str(value or "")
        if self._core._prompt_evt:
            self._core._prompt_evt.set()
        return {"ok": True}

    # ── settings ──
    def get_settings(self):
        c = self._core
        s = c.settings
        return {
            "output_dir": s.output_dir,
            "max_size_mb": s.max_size_mb if s.max_size_mb else "",
            "check_interval": s.check_interval,
            "max_quality": s.max_quality,
            "minimize_to_tray": s.minimize_to_tray,
            "notifications_enabled": s.notifications_enabled,
            "gap_warnings_enabled": s.gap_warnings_enabled,
            "notify_started": s.notify_started,
            "notify_stopped": s.notify_stopped,
            "notify_downgraded": s.notify_downgraded,
            "notify_lowdisk": s.notify_lowdisk,
            "notify_toast_secs": s.notify_toast_secs,
            "notify_vip_only": s.notify_vip_only,
            "auto_downgrade_enabled": s.auto_downgrade_enabled,
            "low_disk_guard_enabled": s.low_disk_guard_enabled,
            "low_disk_stop_gb": s.low_disk_stop_gb,
            "low_disk_resume_gb": s.low_disk_resume_gb,
            "playwright_fallback_enabled": s.playwright_fallback_enabled,
            "privacy_mode_enabled": s.privacy_mode_enabled,
            "privacy_idle_secs": s.privacy_idle_secs,
            "preferred_browser": s.preferred_browser,
            "preview_mode": s.preview_mode,
            "preview_engine": s.preview_engine,
            "preview_player_path": s.preview_player_path,
            "max_player_tiles": s.max_player_tiles,
            "player_quality": s.player_quality,
            "dl_limit_mbps": s.dl_limit_mbps,
            "ul_limit_mbps": s.ul_limit_mbps,
            "gpu_flags": s.gpu_flags,
            "api_token": s.api_token,
            "web_ui_enabled": s.web_ui_enabled,
            "web_ui_lan": s.web_ui_lan,
            "web_urls": c._web_urls(),
            "web_error": (c.web.error if c.web is not None else ""),
            "proxy_default": s.proxy_default,
            "proxies": {site: s.proxies.get(site, "") for site in netproxy.SITES},
            "cb_guard_enabled": s.cb_guard_enabled,
            "cb_guard_trip_models": s.cb_guard_trip_models,
            "cb_guard_trip_window": s.cb_guard_trip_window,
            "cb_guard_first_pause_min": s.cb_guard_first_pause_min,
            "cb_guard_max_pause_min": s.cb_guard_max_pause_min,
            "cb_guard_fallback_proxy": s.cb_guard_fallback_proxy,
            "cb_throttle_enabled": s.cb_throttle_enabled,
            "cb_throttle_per_min": s.cb_throttle_per_min,
            "brec_autostart": s.brec_autostart,
            "brec_dim": s.brec_dim,
            "brec_quality": s.brec_quality,
            "brec_max_mb": s.brec_max_mb,
            "brec_minimized": s.brec_minimized,
            "quality_options": [{"label": l, "height": h}
                                for l, h in QUALITY_OPTIONS.items()],
        }

    def save_settings(self, payload):
        c = self._core
        s = c.settings
        p = payload or {}

        def _int(v, default=None):
            try:
                v = str(v).strip()
                return int(v) if v else default
            except (ValueError, TypeError):
                return default

        def _float(v, default=None):
            try:
                v = str(v).strip()
                return float(v) if v else default
            except (ValueError, TypeError):
                return default
        s.output_dir            = str(p.get("output_dir", s.output_dir)).strip() or s.output_dir
        s.max_size_mb           = _int(p.get("max_size_mb"), None)
        s.check_interval        = _int(p.get("check_interval"), 30) or 30
        s.max_quality           = _int(p.get("max_quality"), 0) or 0
        s.minimize_to_tray      = bool(p.get("minimize_to_tray"))
        s.notifications_enabled = bool(p.get("notifications_enabled"))
        s.gap_warnings_enabled  = bool(p.get("gap_warnings_enabled"))
        s.notify_started        = bool(p.get("notify_started"))
        s.notify_stopped        = bool(p.get("notify_stopped"))
        s.notify_downgraded     = bool(p.get("notify_downgraded"))
        s.notify_lowdisk        = bool(p.get("notify_lowdisk"))
        s.notify_toast_secs     = max(1, min(5, _int(p.get("notify_toast_secs"), 5) or 5))
        s.notify_vip_only       = bool(p.get("notify_vip_only"))
        s.auto_downgrade_enabled = bool(p.get("auto_downgrade_enabled"))
        s.low_disk_guard_enabled = bool(p.get("low_disk_guard_enabled"))
        s.low_disk_stop_gb       = max(1.0, _float(p.get("low_disk_stop_gb"), s.low_disk_stop_gb) or s.low_disk_stop_gb)
        s.low_disk_resume_gb     = _float(p.get("low_disk_resume_gb"), s.low_disk_resume_gb) or s.low_disk_resume_gb
        if s.low_disk_resume_gb <= s.low_disk_stop_gb:
            s.low_disk_resume_gb = s.low_disk_stop_gb + 1
        s.playwright_fallback_enabled = bool(p.get("playwright_fallback_enabled"))
        s.privacy_mode_enabled  = bool(p.get("privacy_mode_enabled"))
        if "brec_autostart" in p:
            s.brec_autostart = bool(p.get("brec_autostart"))
        if "brec_quality" in p:
            s.brec_quality = max(0, _int(p.get("brec_quality"), 0) or 0)
        if "brec_minimized" in p:
            s.brec_minimized = bool(p.get("brec_minimized"))
        if "brec_max_mb" in p:
            s.brec_max_mb = max(-1, _int(p.get("brec_max_mb"), -1))
        if "brec_dim" in p:
            dim = max(0, min(100, _int(p.get("brec_dim"), s.brec_dim) or 0))
            if dim != s.brec_dim:
                s.brec_dim = dim
                c.brec.set_dim(dim)     # linked open windows follow the new default
        s.privacy_idle_secs     = max(1, min(60, _int(p.get("privacy_idle_secs"), s.privacy_idle_secs) or s.privacy_idle_secs))
        s.preferred_browser     = str(p.get("preferred_browser", s.preferred_browser))
        s.preview_mode          = str(p.get("preview_mode", s.preview_mode))
        s.preview_engine        = str(p.get("preview_engine", s.preview_engine))
        s.preview_player_path   = str(p.get("preview_player_path", "")).strip()
        s.max_player_tiles      = max(1, min(100, _int(p.get("max_player_tiles"), s.max_player_tiles) or s.max_player_tiles))
        s.gpu_flags             = bool(p.get("gpu_flags", s.gpu_flags))
        s.dl_limit_mbps         = max(0.0, _float(p.get("dl_limit_mbps"), 0.0) or 0.0)
        s.ul_limit_mbps         = max(0.0, _float(p.get("ul_limit_mbps"), 0.0) or 0.0)
        ul_was_on = ratelimit.UPLOAD.active
        ratelimit.configure(s.dl_limit_mbps, s.ul_limit_mbps)
        # Upload cap switched on/off: re-route connected Telegram clients
        # (a changed value applies live without that).
        if ratelimit.UPLOAD.active != ul_was_on and getattr(c, "pipeline", None):
            c.pipeline.apply_upload_limit()
        token_before = s.api_token
        s.api_token             = str(p.get("api_token", s.api_token)).strip()
        web_before = (s.web_ui_enabled, s.web_ui_lan, bool(token_before))
        if "web_ui_enabled" in p:
            s.web_ui_enabled = bool(p.get("web_ui_enabled"))
        if "web_ui_lan" in p:
            s.web_ui_lan = bool(p.get("web_ui_lan"))
        if (s.web_ui_enabled, s.web_ui_lan, bool(s.api_token)) != web_before:
            c.after(300, c._apply_web_access)   # after this reply is sent
        # Proxies: a bad address keeps the previous value and is reported in
        # the saved note — never a dialog, never a crash.
        proxy_errs = []
        if "proxy_default" in p:
            norm, err = netproxy.validate(p.get("proxy_default"))
            if err or norm == netproxy.DIRECT:
                proxy_errs.append(f"default proxy: {err or 'use a real address'}")
            else:
                s.proxy_default = norm
        if isinstance(p.get("proxies"), dict):
            for site in netproxy.SITES:
                if site not in p["proxies"]:
                    continue
                norm, err = netproxy.validate(p["proxies"].get(site))
                if err:
                    proxy_errs.append(f"{site} proxy: {err}")
                elif norm:
                    s.proxies[site] = norm
                else:
                    s.proxies.pop(site, None)
        netproxy.configure(s.proxy_default, s.proxies)
        # Chaturbate protection. Older pages don't send these keys — keep the
        # current values then (bool(None) would silently switch it off).
        if "cb_guard_enabled" in p:
            s.cb_guard_enabled = bool(p.get("cb_guard_enabled"))
            s.cb_throttle_enabled = bool(p.get("cb_throttle_enabled"))
            s.cb_guard_trip_models = max(2, min(50, _int(p.get("cb_guard_trip_models"), s.cb_guard_trip_models) or 2))
            s.cb_guard_trip_window = max(10, min(3600, _int(p.get("cb_guard_trip_window"), s.cb_guard_trip_window) or 10))
            s.cb_guard_first_pause_min = max(0.5, min(240.0, _float(p.get("cb_guard_first_pause_min"), s.cb_guard_first_pause_min) or 0.5))
            s.cb_guard_max_pause_min = max(s.cb_guard_first_pause_min, min(1440.0, _float(p.get("cb_guard_max_pause_min"), s.cb_guard_max_pause_min) or 0.5))
            s.cb_throttle_per_min = max(1, min(600, _int(p.get("cb_throttle_per_min"), s.cb_throttle_per_min) or 1))
            norm, err = netproxy.validate(p.get("cb_guard_fallback_proxy"))
            if err or norm == netproxy.DIRECT:
                proxy_errs.append(f"fallback proxy: {err or 'use a real address'}")
            else:
                s.cb_guard_fallback_proxy = norm
            cb_guard.apply_settings(s)
        c.recorder.quality_global = s.max_quality
        c.recorder.auto_downgrade_enabled = s.auto_downgrade_enabled
        c.recorder.playwright_fallback_enabled = s.playwright_fallback_enabled
        c.recorder.low_disk_guard_enabled = s.low_disk_guard_enabled
        c.recorder.low_disk_stop_gb = s.low_disk_stop_gb
        c.recorder.low_disk_resume_gb = s.low_disk_resume_gb
        c.recorder.gap_warnings_enabled = s.gap_warnings_enabled
        c.recorder.output_dir = s.output_dir
        c.recorder.max_size_mb = s.max_size_mb
        c.recorder.check_interval = s.check_interval
        c._persist_models()
        try:
            os.makedirs(s.output_dir, exist_ok=True)
        except OSError:
            pass
        note = ""
        if _is := classic._is_cloud_synced(s.output_dir):
            c._log_add("⚠ Output folder is inside a cloud-synced directory "
                       "(OneDrive/Dropbox) — a local folder is strongly "
                       "recommended.", "warn")
        if proxy_errs:
            note = "Proxy not changed — " + "; ".join(proxy_errs)
        eng = (s.preview_engine or "auto").lower()
        if note:
            pass
        elif eng == "mpv" and not c._detect_player("mpv"):
            note = "mpv isn't installed — preview falls back to VLC/ffplay."
        elif eng == "vlc" and not c._detect_player("vlc"):
            note = "VLC isn't installed — preview falls back to another engine."
        c._log_add("Settings saved." + (f" ({note})" if note else ""), "success")
        return {"ok": True, "note": note}

    def perf_snapshot(self, seconds=10):
        """Settings → Performance snapshot. Blocks for `seconds` on the
        JS-API thread; no dialogs. Report is also saved next to the logs."""
        try:
            import perfprobe
            text = perfprobe.capture(seconds)
        except Exception as e:
            return {"ok": False, "error": str(e), "text": "", "path": ""}
        path = ""
        try:
            d = os.path.join(os.environ.get("LOCALAPPDATA") or os.path.expanduser("~"),
                             "Scr33nX")
            os.makedirs(d, exist_ok=True)
            path = os.path.join(d, time.strftime("perf_snapshot_%Y%m%d_%H%M%S.txt"))
            with open(path, "w", encoding="utf-8") as f:
                f.write(text + "\n")
        except OSError:
            path = ""
        self._core._log_add("Performance snapshot captured"
                            + (f" → {path}" if path else "."))
        return {"ok": True, "text": text, "path": path}

    def cb_guard_status(self):
        """Settings → Chaturbate protection: live status line."""
        return cb_guard.status()

    def cb_guard_resume(self):
        """Settings → Chaturbate protection → Resume now."""
        return cb_guard.resume_now()

    def proxy_test(self, site="", proxy=""):
        """Settings → Proxy → Test. Runs on the JS-API thread; no dialogs."""
        return netproxy.test(str(proxy or ""), str(site or ""))

    def pick_folder(self, initial=""):
        if self._core.window is None:
            return {"path": "", "unsupported": True}
        import webview
        res = self._core.window.create_file_dialog(
            webview.FOLDER_DIALOG, directory=str(initial or ""))
        path = res[0] if isinstance(res, (list, tuple)) and res else res
        return {"path": path or ""}

    def system_check(self):
        return {"rows": self._core.system_check()}

    def sys_fix(self, act, arg=""):
        c = self._core
        act = str(act)
        if act == "path":
            c.after(0, lambda: c.fix_add_to_path(str(arg)))
        elif act == "pip":
            c.bg_command([sys.executable, "-m", "pip", "install", str(arg)],
                         f"Installing {arg}")
        elif act == "chromium":
            c.bg_command([sys.executable, "-m", "playwright", "install", "chromium"],
                         "Installing Playwright Chromium")
        else:
            return {"ok": False}
        return {"ok": True}

    # ── misc ──
    def active_recordings(self):
        return {"count": self._core._active_recording_count()}

    def terminate(self):
        self._core._force_terminate()
        return {"ok": True}

    def quit(self):
        self._core.after(0, self._core._api_quit)
        return {"ok": True}

    def player_set(self, items=None):
        """A screen changed its Player tiles → becomes the shared list."""
        c = self._core
        clean, seen = [], set()
        for it in (items or [])[:100]:
            if not isinstance(it, dict):
                continue
            name = str(it.get("name") or "").strip()
            site = str(it.get("site") or "").strip().lower()
            k = f"{site}:{name.lower()}"
            if name and site and k not in seen:
                seen.add(k)
                clean.append({"name": name, "site": site})
        c._player_items = clean
        c._player_ver += 1
        return {"ok": True, "ver": c._player_ver}

    def web_set_code(self, code=""):
        """Settings → Web & phone access → Set code (a code the user picks)."""
        import webserver
        c = self._core
        norm = webserver._norm(code)
        if len(norm) < 4:
            return {"ok": False, "error": "Use at least 4 letters or numbers."}
        if len(norm) > 32:
            return {"ok": False, "error": "Use 32 characters or fewer."}
        c.settings.web_ui_key = norm
        save_settings(c.settings)
        c.after(300, c._apply_web_access)
        return {"ok": True, "code": norm}

    def web_new_key(self):
        """Settings → Web & phone access → New link (old phone links stop working)."""
        import webserver
        c = self._core
        c.settings.web_ui_key = webserver.new_key()
        save_settings(c.settings)
        c.after(300, c._apply_web_access)
        return {"ok": True, "urls": c._web_urls()}

    def open_url(self, url):
        url = str(url or "")
        if url.startswith("https://github.com/"):
            webbrowser.open(url)
            return {"ok": True}
        return {"ok": False}


def _apply_window_icon(title: str):
    """WM_SETICON with devil.ico — pywebview has no icon param on Windows."""
    try:
        from ctypes import wintypes
        u32 = ctypes.windll.user32
        u32.FindWindowW.restype = wintypes.HWND
        u32.FindWindowW.argtypes = [wintypes.LPCWSTR, wintypes.LPCWSTR]
        u32.LoadImageW.restype = wintypes.HANDLE
        u32.LoadImageW.argtypes = [wintypes.HINSTANCE, wintypes.LPCWSTR,
                                   wintypes.UINT, ctypes.c_int, ctypes.c_int,
                                   wintypes.UINT]
        u32.SendMessageW.argtypes = [wintypes.HWND, wintypes.UINT,
                                     wintypes.WPARAM, wintypes.LPARAM]
        hwnd = u32.FindWindowW(None, title)
        if not hwnd:
            return
        ico = os.path.join(_SRC, "icons", "devil.ico")
        IMAGE_ICON, LR_LOADFROMFILE, LR_DEFAULTSIZE = 1, 0x10, 0x40
        WM_SETICON, ICON_SMALL, ICON_BIG = 0x0080, 0, 1
        big = u32.LoadImageW(None, ico, IMAGE_ICON, 0, 0,
                             LR_LOADFROMFILE | LR_DEFAULTSIZE)
        small = u32.LoadImageW(None, ico, IMAGE_ICON, 16, 16, LR_LOADFROMFILE)
        if big:
            u32.SendMessageW(hwnd, WM_SETICON, ICON_BIG, big)
        if small:
            u32.SendMessageW(hwnd, WM_SETICON, ICON_SMALL, small)
    except Exception:
        pass


# WebView2 Runtime's Client ID (Evergreen), used to detect an install via the
# same registry keys the Edge updater itself writes to.
_WEBVIEW2_CLIENT_ID = "{F3017226-FE2A-4295-8BDF-00C3A9A7E4C5}"
_WEBVIEW2_DOWNLOAD_URL = "https://go.microsoft.com/fwlink/p/?LinkId=2124703"


def _webview2_installed() -> Optional[bool]:
    """Best-effort check for the WebView2 Runtime via the registry keys the
    Edge updater maintains. Returns True/False when it can tell, or None if
    the check itself is inconclusive (in which case callers should NOT block
    — false negatives here are worse than skipping the check, since Windows
    11 ships the runtime out of the box under paths that can vary)."""
    try:
        import winreg
    except ImportError:
        return None
    candidates = [
        (winreg.HKEY_LOCAL_MACHINE, r"SOFTWARE\WOW6432Node\Microsoft\EdgeUpdate\Clients\%s" % _WEBVIEW2_CLIENT_ID),
        (winreg.HKEY_LOCAL_MACHINE, r"SOFTWARE\Microsoft\EdgeUpdate\Clients\%s" % _WEBVIEW2_CLIENT_ID),
        (winreg.HKEY_CURRENT_USER, r"SOFTWARE\Microsoft\EdgeUpdate\Clients\%s" % _WEBVIEW2_CLIENT_ID),
    ]
    found_any_answer = False
    for hive, path in candidates:
        try:
            key = winreg.OpenKey(hive, path)
            try:
                pv, _ = winreg.QueryValueEx(key, "pv")
                if pv:
                    return True
            finally:
                winreg.CloseKey(key)
            found_any_answer = True
        except FileNotFoundError:
            continue
        except OSError:
            continue
    return False if found_any_answer else None


def _warn_webview2_missing():
    """Friendly native message box (no engine running yet) with a link to the
    WebView2 Runtime download page, instead of a raw pywebview/COM traceback."""
    try:
        msg = ("Scr33nX's new interface needs the Microsoft Edge WebView2 "
               "Runtime, which wasn't detected on this PC.\n\n"
               "Windows 11 includes it automatically; on Windows 10 it's "
               "usually installed via Edge auto-update. If it's missing, "
               "install it from:\n" + _WEBVIEW2_DOWNLOAD_URL + "\n\n"
               "Click OK to open that page now, or run "
               "\"Scr33nX-Classic.bat\" to use the classic interface instead "
               "(no WebView2 needed).")
        MB_OKCANCEL, IDOK = 0x1, 1
        choice = ctypes.windll.user32.MessageBoxW(
            None, msg, "Scr33nX — WebView2 Runtime not found",
            MB_OKCANCEL | 0x30)  # MB_ICONWARNING
        if choice == IDOK:
            webbrowser.open(_WEBVIEW2_DOWNLOAD_URL)
    except Exception:
        pass


def _service_console():
    """--service: mirror the log to the console a service manager (e.g.
    MicroTerminal Manager) shows. UTF-8 so emoji in log lines can't crash a
    cp1252 console."""
    for stream in (sys.stdout, sys.stderr):
        try:
            stream.reconfigure(encoding="utf-8", errors="replace", line_buffering=True)
        except Exception:
            pass
    h = logging.StreamHandler(sys.stdout)
    h.setFormatter(logging.Formatter("%(asctime)s %(levelname)-7s %(message)s",
                                     "%H:%M:%S"))
    logging.getLogger().addHandler(h)


# Browser recording windows must keep playing while covered or minimized, so
# WebView2 background throttling is always off (Settings → GPU flags add more).
_BG_FLAGS = ("--disable-background-timer-throttling "
             "--disable-backgrounding-occluded-windows "
             "--disable-renderer-backgrounding "
             # also covered by the GPU flags' own --disable-features list
             "--disable-features=CalculateNativeWinOcclusion")


def _add_webview2_flags(flags: str):
    """WebView2 reads this variable when its environment is created (inside
    webview.start), so call before start()."""
    prev = os.environ.get("WEBVIEW2_ADDITIONAL_BROWSER_ARGUMENTS", "")
    os.environ["WEBVIEW2_ADDITIONAL_BROWSER_ARGUMENTS"] = (prev + " " + flags).strip()


def _webview_storage() -> str:
    """Persistent WebView2 profile (pywebview defaults to private mode):
    Browser recording windows keep the site's age-check / cookie choice and
    the UI's saved filters survive a restart."""
    return os.path.join(os.environ.get("LOCALAPPDATA") or os.path.expanduser("~"),
                        "Scr33nX", "webview")


def _has_desktop() -> bool:
    """True when this process runs in an interactive Windows session (a
    console/tray launcher like MicroTerminal Manager), False in session 0
    (a real Windows service — no desktop to show windows on)."""
    try:
        sid = ctypes.c_ulong(0)
        k32 = ctypes.windll.kernel32
        if k32.ProcessIdToSessionId(k32.GetCurrentProcessId(), ctypes.byref(sid)):
            return sid.value != 0
    except Exception:
        pass
    return False


def _run_web_host(core) -> bool:
    """--web / --service: run the WebView2 GUI loop on the main thread with
    one hidden host window, so Browser recording can open room windows
    although there is no app window. Blocks until the app quits; returns
    False (without blocking) if WebView2 / pywebview isn't usable or there is
    no desktop — the caller then keeps its plain loop and Browser recording
    stays unavailable."""
    if not _has_desktop():
        log.info("No desktop session — Browser recording unavailable")
        return False
    try:
        import webview
    except ImportError:
        log.info("Browser recording host: pywebview not installed — Browser recording unavailable")
        return False
    if _webview2_installed() is False:
        log.info("Browser recording host: WebView2 Runtime missing — Browser recording unavailable")
        return False
    log.info("Browser recording host: starting WebView2 (hidden window)")
    try:
        host = webview.create_window("Scr33nX (browser recording host)",
                                     html="<html><body></body></html>",
                                     hidden=True, width=200, height=120)
    except Exception as e:
        log.warning("Browser recording host: couldn't create the window: %s", e)
        return False
    core.brec_host = host

    def _watch():
        while not core._closing:
            time.sleep(0.5)
        time.sleep(1.5)                  # the shutdown thread stops the rest
        t0 = time.time()
        while core.brec.busy() and time.time() - t0 < 600:
            time.sleep(0.5)              # let open browser recordings save
        try:
            host.destroy()               # ends webview.start() below
        except Exception:
            os._exit(0)

    threading.Thread(target=_watch, daemon=True, name="web-host-watch").start()
    _add_webview2_flags(_BG_FLAGS)
    try:
        webview.start(gui="edgechromium", private_mode=False,
                      storage_path=_webview_storage())
    except Exception as e:
        log.warning("Browser recording host: WebView2 failed to start (%s) — Browser recording "
                    "unavailable", e)
        core.brec_host = None
        return False
    return True


def main():
    service = "--service" in sys.argv     # run under a service manager
    headless = service or "--web" in sys.argv
    if service:
        _service_console()
    try:
        ctypes.windll.shell32.SetCurrentProcessExplicitAppUserModelID("Scr33nX.App")
    except Exception:
        pass
    if not headless:
        try:
            import webview
        except ImportError:
            print("pywebview is required for the web UI:  pip install pywebview")
            sys.exit(1)

        # Fail fast with a friendly message rather than a cryptic COM/pywebview
        # traceback — but only on a confirmed "missing" (None = inconclusive,
        # don't block; the try/except around webview.start below is the backstop).
        if _webview2_installed() is False:
            _warn_webview2_missing()
            sys.exit(1)

    import webserver
    core = WebCore()
    bridge = Bridge(core)
    core.web = webserver.WebServer(bridge, relay_port=lambda: cb_relay._port)
    core.headless = headless
    core._apply_web_access()

    if core.headless:
        # Browser-only mode: no desktop window.
        #   --web      opens the browser; the tray icon's "Show" reopens it and
        #              its Quit (or the web UI) stops the app.
        #   --service  no browser, no tray: a service manager owns the process
        #              and shows the log; Stop / Ctrl+C shuts down cleanly.
        if not core.web.running:
            log.error("browser server failed to start (%s)", core.web.error)
            core._api_quit()
            time.sleep(0.5)
            os._exit(1)
        urls = core._web_urls()
        if service:
            import signal

            def _stop(*_):
                log.info("Stop requested — shutting down…")
                core._api_quit()
            for sig in ("SIGINT", "SIGTERM", "SIGBREAK"):
                if hasattr(signal, sig):
                    try:
                        signal.signal(getattr(signal, sig), _stop)
                    except (ValueError, OSError):
                        pass
            print(f"\n  Scr33nX v{APP_VERSION} running as a service (no window)\n"
                  f"  ->  This PC:  {urls['local']}\n"
                  + (f"  ->  Phone:    {urls['phone_short']}   (code {urls['code']})\n"
                     if urls["phone"]
                     else "  ->  Phone:    off (Settings -> Web & phone access)\n"),
                  flush=True)
        else:
            core.after(0, core._ensure_tray)
            webbrowser.open(urls["local"])
        # WebView2 keeps running behind a hidden window so Browser recording
        # works without the app window; this blocks until the app quits.
        if _run_web_host(core):
            if not core._closing:       # GUI loop ended on its own (Ctrl+C)
                core._api_quit()
            t0 = time.time()
            time.sleep(1.5)
            while core.brec.busy() and time.time() - t0 < 600:
                time.sleep(0.5)
            os._exit(0)
        try:
            while not core._closing:
                time.sleep(0.5)
        except KeyboardInterrupt:
            core._api_quit()
        time.sleep(1.5)
        os._exit(0)

    try:
        window = webview.create_window(
            "Scr33nX", os.path.join(_SRC, "webui", "index.html"),
            js_api=bridge, width=1280, height=800, min_size=(980, 560),
            background_color="#0b0b0d")
    except Exception as e:
        log.error("Failed to create the WebView2 window: %s", e)
        _warn_webview2_missing()
        core._api_quit()
        sys.exit(1)
    core.window = window

    def on_closing():
        if core._closing:
            return True
        n = core._active_recording_count() + len(core.brec.active())
        if n > 0:
            try:
                window.evaluate_js(f"UI.confirmQuit({n})")
            except Exception:
                return True
            return False
        core._api_quit()
        return False

    window.events.closing += on_closing
    try:
        window.events.minimized += core._on_minimized
    except Exception:
        pass
    window.events.shown += lambda: threading.Timer(
        0.4, _apply_window_icon, args=("Scr33nX",)).start()

    _add_webview2_flags(_BG_FLAGS)
    if core.settings.gpu_flags:
        # Experimental (Settings → GPU / rendering flags). WebView2 reads this
        # variable when it creates its environment, i.e. inside start().
        flags = ("--ignore-gpu-blocklist --enable-gpu-rasterization "
                 "--enable-zero-copy --disable-renderer-backgrounding "
                 "--disable-background-timer-throttling "
                 "--disable-backgrounding-occluded-windows "
                 "--disable-features=CalculateNativeWinOcclusion,ElasticOverscroll")
        prev = os.environ.get("WEBVIEW2_ADDITIONAL_BROWSER_ARGUMENTS", "")
        os.environ["WEBVIEW2_ADDITIONAL_BROWSER_ARGUMENTS"] = (prev + " " + flags).strip()
        log.info("WebView2 experimental GPU/rendering flags enabled")
    try:
        webview.start(gui="edgechromium", debug=("--debug" in sys.argv),
                      private_mode=False, storage_path=_webview_storage())
    except Exception as e:
        # The EdgeChromium backend is initialized lazily inside .start(), so a
        # missing/broken WebView2 Runtime often only surfaces here rather than
        # in create_window() above.
        log.error("WebView2 backend failed to start: %s", e)
        _warn_webview2_missing()
    if not core._closing:
        core._api_quit()
    time.sleep(0.5)
    os._exit(0)


if __name__ == "__main__":
    main()
