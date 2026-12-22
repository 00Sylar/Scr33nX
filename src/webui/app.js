/* Scr33nX web UI — full client logic.
   Pull model: poll the Python bridge once a second and diff-render.
   window.pywebview.api → Bridge methods in app_web.py. */

"use strict";

/* ══ helpers ══ */
const $ = (id) => document.getElementById(id);
const esc = (s) => String(s).replace(/[&<>"']/g,
  (c) => ({ "&": "&amp;", "<": "&lt;", ">": "&gt;", '"': "&quot;", "'": "&#39;" }[c]));
const SITE_LABEL = { chaturbate: "CHATURBATE", stripchat: "STRIPCHAT",
                     camsoda: "CAMSODA", myfreecams: "MYFREECAMS" };
const SITE_SHORT = { chaturbate: "CB", stripchat: "SC",
                     camsoda: "CS", myfreecams: "MFC" };
const STATUS_TXT = { recording: "RECORDING", online: "ONLINE", offline: "OFFLINE",
                     private: "PRIVATE / TICKET", checking: "CHECKING…", error: "ERROR" };
const STATUS_W = { recording: 0, online: 1, private: 2, checking: 3, error: 4, offline: 5 };
// Chaturbate models with a live Browser recording show that instead of their
// plain status (filled from the snapshot's `brec` list each tick, before render).
let brecLive = new Map();          // lowercased name → "rec" | "wait" | "paused"
function brecMapUpdate(list) {
  const m = new Map();
  for (const r of list || []) {
    if (r.state === "recording") m.set(String(r.name).toLowerCase(), r.paused ? "paused" : "rec");
    else if (r.state === "opening" || r.state === "loading") m.set(String(r.name).toLowerCase(), "wait");
  }
  brecLive = m;
}
const BREC_ST = { rec: ["brec", "BROWSER REC"], wait: ["brec wait", "BROWSER…"],
                  paused: ["brec paused", "BROWSER PAUSED"] };
function stView(site, name, status) {
  const b = site === "chaturbate" && brecLive.get(String(name).toLowerCase());
  if (b) return { cls: BREC_ST[b][0], txt: BREC_ST[b][1] };
  return { cls: status, txt: STATUS_TXT[status] };
}
function stHtml(site, name, status) {
  const v = stView(site, name, status);
  return `<span class="st ${v.cls}"><span class="dot"></span><span class="st-txt">${v.txt}</span></span>`;
}
// Status filters: a model in a live Browser recording window matches only
// "brec" (not "online"), like the status its row shows.
function sfMatch(sf, site, name, status) {
  if (!sf.size) return true;
  const b = site === "chaturbate" && status !== "recording"
            && brecLive.get(String(name).toLowerCase());
  return sf.has(b ? "brec" : status);
}
const SF_LABEL = { brec: "Browser rec" };
const keySite = (k) => String(k || "").replace(/^saved:/, "").split(":")[0];
const ROW_H = 40;

function parseSize(s) {
  if (!s) return 0;
  const n = parseFloat(s) || 0;
  return s.includes("GB") ? n * 1024 : n;
}
function starsHtml(rank) {
  let h = "";
  for (let i = 1; i <= 5; i++)
    h += `<i data-i="${i}" class="${i <= rank ? "f" : ""}">${i <= rank ? "★" : "☆"}</i>`;
  return h;
}
/* "site:name" → "name · SITE" (links dialog / tooltips) */
function lnkLabel(k) {
  const i = k.indexOf(":");
  return `${k.slice(i + 1)} · ${SITE_LABEL[k.slice(0, i)] || k.slice(0, i)}`;
}
/* Live status of a "site:name" key across the Recorder and the Saved
   scanner (saved_status only ships non-offline models, so a recording
   alias is always resolvable). */
/* O(1) lookup into the Recorder snapshot (rebuilt once per tick — S.models is
   a fresh array every poll). The per-tile/per-row .find() scans were O(N²). */
let _mIdxFor = null, _mIdx = new Map();
function modelByKey(key) {
  const ms = S && S.models;
  if (!ms) return undefined;
  if (_mIdxFor !== ms) { _mIdxFor = ms; _mIdx = new Map(ms.map(m => [m.key, m])); }
  return _mIdx.get(key);
}
function liveStatusOfKey(key) {
  const m = modelByKey(key);
  if (m) return m.status;
  const sv = S && S.saved_status && S.saved_status[`saved:${key}`];
  return sv ? sv[0] : "offline";
}
/* aka list for any tracked model — Recorder row or Saved item. */
function akaOf(name, site) {
  const lower = String(name).toLowerCase();
  const m = modelByKey(`${site}:${lower}`);
  if (m) return m.aka || [];
  const it = savedCache.items.find(x => x.site === site && x.name.toLowerCase() === lower);
  return (it && it.aka) || [];
}
/* Cross-site state of a model's aliases: which are RECORDING right now,
   and which also sit in the Recorder list (same person twice). */
function linkedState(aka) {
  const out = { rec: [], dup: [] };
  for (const k of aka || []) {
    if (liveStatusOfKey(k) === "recording") out.rec.push(k);
    if (modelByKey(k)) out.dup.push(k);
  }
  return out;
}
/* 🔗 marker for a row/tile whose model has linked aliases. Escalates:
   plain 🔗 → amber ⧉ (same person also in the Recorder on another site)
   → red REC chip (a linked alias is recording NOW; ×2 when this row is
   recording too — a true double capture). */
function lnkHtml(aka, selfStatus) {
  if (!aka || !aka.length) return "";
  const ls = linkedState(aka);
  if (ls.rec.length) {
    const both = selfStatus === "recording";
    const sites = ls.rec.map(k => SITE_SHORT[k.slice(0, k.indexOf(":"))] || "?").join("+");
    const tip = (both ? "DOUBLE RECORDING — also recording as " : "Already recording as ")
      + ls.rec.map(lnkLabel).join(", ");
    return `<i class="lnk lnk-rec${both ? " lnk-both" : ""}" title="${esc(tip)}">🔗<b>${both ? "REC ×2" : "REC·" + sites}</b></i>`;
  }
  if (ls.dup.length)
    return `<i class="lnk lnk-dup" title="${esc("Also in Recorder: " + ls.dup.map(lnkLabel).join(", "))}">🔗<b>⧉</b></i>`;
  return `<i class="lnk" title="Linked: ${esc(aka.map(lnkLabel).join(", "))}">🔗</i>`;
}
/* Cross-site heads-up toast when ADDING models a linked alias of which is
   already recording or already listed. Warns only — never blocks the add.
   Keys may carry a "saved:" prefix. */
function warnCrossSiteKeys(keys) {
  const msgs = [];
  for (let k of keys || []) {
    k = String(k).replace(/^saved:/, "");
    const i = k.indexOf(":");
    const site = k.slice(0, i), name = k.slice(i + 1);
    const ls = linkedState(akaOf(name, site));
    if (ls.rec.length)
      msgs.push(`${name} is already recording as ${ls.rec.map(lnkLabel).join(", ")}`);
    else if (ls.dup.length)
      msgs.push(`${name} is already in the Recorder as ${ls.dup.map(lnkLabel).join(", ")}`);
  }
  if (msgs.length)
    toast(`⚠ ${msgs.slice(0, 3).join(" • ")}${msgs.length > 3 ? ` (+${msgs.length - 3} more)` : ""}.`,
          "warn");
}
/* Confirm gate before STARTING a recording when a linked alias of any of
   the models is already being recorded: "Record anyway" runs proceed(),
   Cancel drops the whole batch. No conflict → proceed() immediately. */
function confirmCrossSiteRec(keys, proceed) {
  const msgs = [];
  for (let k of keys || []) {
    k = String(k).replace(/^saved:/, "");
    const i = k.indexOf(":");
    const site = k.slice(0, i), name = k.slice(i + 1);
    const recs = linkedState(akaOf(name, site)).rec;
    if (recs.length)
      msgs.push(`${name} (${SITE_SHORT[site] || site}) is already recording as ${recs.map(lnkLabel).join(", ")}`);
  }
  if (!msgs.length) { proceed(); return; }
  modal("⚠ Already recording", msgs.join("\n")
        + "\n\nThis person is already being recorded on another site. Record anyway?",
        "Record anyway", proceed);
}

/* Every "Remove from Saved" goes through here: asks first, names the models. */
function confirmRemoveSaved(sids) {
  const names = sids.map(k => lnkLabel(String(k).replace(/^saved:/, "")));
  const list = names.slice(0, 8).join("\n")
    + (names.length > 8 ? `\n…and ${names.length - 8} more` : "");
  modal("Remove from Saved Models",
        names.length === 1 ? `Remove ${list} from Saved Models?`
                           : `Remove these ${names.length} models from Saved Models?\n\n${list}`,
        names.length === 1 ? "Remove" : `Remove ${names.length}`,
        () => API.saved_remove(sids));
}

/* ══ global state ══ */
let API = null;
let S = null;                       // last snapshot
let logSeq = 0, pipeSeq = 0;
let fetching = false;
let qualityOpts = [];               // [{label, height}]
const sel = { rec: new Set(), saved: new Set() };      // click-selection
const checked = { rec: new Set(), saved: new Set() };  // checkbox working set
const collapsed = { rec: new Set(), saved: new Set() };
const anchor = { rec: null, saved: null };
const sort = { rec: { col: "name", dir: 1 }, saved: { col: "name", dir: 1 } };
const filter = { rec: "", saved: "" };
const statusFilter = { rec: new Set(), saved: new Set() };   // empty = all
const rankFilter = { rec: 0, saved: 0 };   // 0 = all, 1-5 = "rank ≥ N", -1 = unranked only
// Hide a row if a linked alias (see linkedState) is recording on another
// site right now — independent of the row's own status, so "Online" +
// this still excludes a model who's ONLINE here but REC·CB elsewhere.
const xsiteFilter = { rec: false, saved: false };
// Status/Rank/cross-site filter picks survive page reloads (browser mode
// reloads a backgrounded tab, which used to wipe them). Stored per browser.
const FILTERS_KEY = "sx.filters.v1";
let filtersRestored = null;
try { filtersRestored = JSON.parse(localStorage.getItem(FILTERS_KEY) || "null"); } catch (_) {}
for (const t of ["rec", "saved"]) {
  const f = filtersRestored && filtersRestored[t];
  if (!f) continue;
  if (Array.isArray(f.status)) f.status.forEach(v => statusFilter[t].add(String(v)));
  if (Number.isInteger(f.rank)) rankFilter[t] = f.rank;
  xsiteFilter[t] = !!f.xsite;
}
function saveFilters() {
  const o = {};
  for (const t of ["rec", "saved"])
    o[t] = { status: [...statusFilter[t]], rank: rankFilter[t], xsite: xsiteFilter[t] };
  o.player = { status: [...playerFilter.status], rank: playerFilter.rank };
  try { localStorage.setItem(FILTERS_KEY, JSON.stringify(o)); } catch (_) {}
}

function rankMatch(rank, rf) {
  return !rf || (rf === -1 ? !rank : rank >= rf);
}
let savedCache = { version: -1, items: [] };
let savedDisplay = [];              // flattened (headers + rows) for virtualization
let recVisible = [];                // ordered visible keys (for shift ranges)
const rowEls = new Map();
let settingsLoaded = false;
let suppressClick = false;
let playerMaxTiles = 9;             // cached from settings; see Player tab section

/* ══ boot ══ */
function start() {
  if (API) return;
  if (!(window.pywebview && window.pywebview.api)) return;
  API = window.pywebview.api;
  API.quality_options().then(r => { qualityOpts = r.options || []; });
  tick();
  setInterval(tick, 1000);
}
// Poll cadence: 1 s while the window is shown; ~3 s while hidden/minimized
// (the interval keeps firing at 1 s, tick() just skips until 3 s have passed).
// Becoming visible again polls immediately.
let lastTickAt = 0;
document.addEventListener("visibilitychange", () => {
  if (document.visibilityState === "visible") tick();
});
// Visible tab id ("recorder"/"saved"/"player"/"output"/"log"/"settings").
// Per-tick renders for the other tabs are skipped; the tab-click handler
// paints the tab fresh the moment it becomes active.
let activeTab = "recorder";
// Write only when the value changed (avoids pointless DOM mutations).
function setTxtId(id, v) {
  const el = $(id);
  if (el.textContent !== v) el.textContent = v;
}
window.addEventListener("pywebviewready", start);
document.addEventListener("DOMContentLoaded", () => setTimeout(start, 400));

async function tick() {
  if (!API || fetching) return;
  if (document.visibilityState === "hidden" && Date.now() - lastTickAt < 2900) return;
  lastTickAt = Date.now();
  fetching = true;
  try {
    const s = await API.state(logSeq, pipeSeq);
    S = s;
    brecMapUpdate(s.brec);
    render(s);
    if (window.SX_WEB) webPrompt(s.prompt || "");
    tsBar();
    playerReconcile(s.player);
    renderBrec(s.brec);
  } catch (e) { console.error("[tick] state()/render() failed:", e); }
  fetching = false;
}

/* Header "check engine" light: only shown while recordings are losing
   segments (video jumps). Amber = isolated drops, red = several streams or
   a lot of time lost in the last 2 minutes. Click it for a details panel that
   stays open (and updates live) until you click elsewhere or press Esc. */
let dropPopHtml = "";
function renderDropLight(d) {
  const el = $("drop-light"), pop = $("drop-pop");
  if (!d) { el.hidden = true; pop.hidden = true; return; }
  el.hidden = false;
  el.classList.toggle("red", d.level === "red");
  setTxtId("drop-txt", `${d.lost}s LOST`);
  if (pop.hidden) return;
  const rows = d.top.map(([lbl, sec]) =>
    `<div class="dp-row"><span>${esc(lbl)}</span><b>~${Math.round(sec)}s</b></div>`).join("");
  const hint = d.wide
    ? "Several recordings dropped at once: the connection or the site can't keep up. Stop a few recordings or lower Max quality."
    : "Isolated drops: usually the site's server briefly refusing or stalling. If it keeps happening for one model, lower that model's quality.";
  const html = `<div class="dp-title">Video jumps — last 2 minutes</div>` +
    `<div class="dp-sum">${d.streams} recording(s) · ~${d.lost}s lost · last ${d.ago}s ago</div>` +
    rows + `<div class="dp-hint">${hint}</div>`;
  if (html !== dropPopHtml) { dropPopHtml = html; pop.innerHTML = html; }
}
$("drop-light").addEventListener("click", (e) => {
  e.stopPropagation();
  const pop = $("drop-pop");
  pop.hidden = !pop.hidden;
  dropPopHtml = "";
  if (!pop.hidden && S) renderDropLight(S.drops);
});
document.addEventListener("click", (e) => {
  if (!e.target.closest(".drop-wrap")) $("drop-pop").hidden = true;
});
document.addEventListener("keydown", (e) => {
  if (e.key === "Escape") $("drop-pop").hidden = true;
});

/* ══ top-level render ══ */
function render(s) {
  setTxtId("ver", "v" + s.version);
  const up = $("update-pill");
  if (s.update) { up.hidden = false; setTxtId("update-pill", `● Update available (${s.update})`); }
  $("lowdisk-pill").hidden = !s.low_disk;
  renderDropLight(s.drops);
  setTxtId("m-down", s.meters.down.toFixed(1));
  setTxtId("m-up", s.meters.up.toFixed(1));
  setTxtId("m-down-avg", `avg ${s.meters.down_avg ?? 0}`);
  setTxtId("m-up-avg", `avg ${s.meters.up_avg ?? 0}`);

  const r = s.monitoring.recorder, v = s.monitoring.saved;
  setTxtId("hdr-status", r && v ? "MONITORING (R+S)" : r ? "RECORDER ACTIVE"
                         : v ? "SCANNER ACTIVE" : "IDLE");
  $("hdr-dot").style.background = (r || v) ? "var(--go-bright)" : "var(--text-3)";

  setToggleBtn($("btn-monitor"), r, "▶ Start Monitor", "⏹ Stop Monitor");
  setToggleBtn($("btn-scanner"), v, "▶ Start Scanner", "⏹ Stop Scanner");

  // The dashboard sits in the always-visible sidebar, so it paints every tick.
  // The Recorder table only paints while its tab is showing; the tab-click
  // handler paints it immediately on switch.
  renderDash(s.dash);
  if (activeTab === "recorder") renderRec(s.models);
  renderSaved();
  patchPlayerStatuses();
  patchPreviewControls();
  renderLog(s.log, s.log_seq);
  renderPipe(s.pipe);
  setTxtId("saved-count", `${s.saved_count.toLocaleString()} model(s)`);
  privacyApply(s.privacy, s.privacy_idle);
}

function setToggleBtn(btn, on, offText, onText) {
  const t = on ? onText : offText;
  if (btn.textContent !== t) btn.textContent = t;
  btn.classList.toggle("go", !on);
  btn.classList.toggle("stop", on);
}

function dataSize(b) {
  b = b || 0;
  return b >= 1099511627776 ? (b / 1099511627776).toFixed(2) + " TB"
       : b >= 1073741824 ? (b / 1073741824).toFixed(1) + " GB"
       : (b / 1048576).toFixed(0) + " MB";
}
// "↓ 3.2 GB" next to each site's name in the Recorder list.
function siteData(site) {
  const c = S && S.dash && S.dash.sites[SITE_SHORT[site]];
  return c && c.data ? `↓ ${dataSize(c.data)}` : "";
}
let _dashHtml = "";
function renderDash(d) {
  // LIVE = normal recordings + Browser recording windows.
  setTxtId("dash-live", `${d.all.recording + (d.all.browser || 0)} LIVE`);
  setTxtId("dash-total", `${d.all.total} models`);
  const cells = (c) => {
    const br = c.browser || 0;
    return `
        <span class="c ${c.recording ? "rec" : "dim"}">${c.recording}</span>
        <span class="c ${br ? "br" : "dim"}">${br}</span>
        <span class="c ${c.online ? "on" : "dim"}">${c.online}</span>
        <span class="c off">${c.offline}</span>`;
  };
  const used = (c) => `<span class="dash-data" title="Data downloaded since Scr33nX started">↓ ${dataSize(c.data)}</span>`;
  const w = (n, t) => Math.max(n / t * 100, n ? 6 : 0);
  let html = "";
  for (const [chip, c] of Object.entries(d.sites)) {
    if (!c.total) continue;
    html += `
      <div class="dash-row"><span class="chip">${chip}</span>${cells(c)}</div>
      <div class="dash-bar"><div class="bar"><i class="rec" style="width:${w(c.recording, c.total)}%"></i><i class="br" style="width:${w(c.browser || 0, c.total)}%"></i><i class="on" style="width:${w(c.online, c.total)}%"></i></div>${used(c)}</div>`;
  }
  html += `
    <div class="dash-row all"><span class="chip">ALL</span>${cells(d.all)}</div>
    <div class="dash-bar">${used(d.all)}</div>`;
  if (html !== _dashHtml) { _dashHtml = html; $("dash-rows").innerHTML = html; }
}

/* ══ recorder table ══ */
// Sort by the status the row shows: Browser recordings sit right after normal
// recordings (saving, then paused, then loading), not among ONLINE.
const BREC_W = { rec: 0.25, paused: 0.5, wait: 0.75 };
function statusW(m) {
  const b = keySite(m.key || m.site) === "chaturbate" && brecLive.get(String(m.name).toLowerCase());
  return b && m.status !== "recording" ? BREC_W[b] : (STATUS_W[m.status] ?? 9);
}
function cmpModels(a, b, col, dir) {
  let x, y;
  switch (col) {
    case "rank":   x = a.rank; y = b.rank; break;
    case "status": x = statusW(a); y = statusW(b); break;
    case "size":   x = parseSize(a.size); y = parseSize(b.size); break;
    case "auto":   x = a.auto ? 0 : 1; y = b.auto ? 0 : 1; break;
    case "nonstop": x = a.nonstop ? 0 : 1; y = b.nonstop ? 0 : 1; break;
    case "saved":  x = a.saved ? 0 : 1; y = b.saved ? 0 : 1; break;
    default:       x = a.name; y = b.name;
  }
  if (x < y) return -dir;
  if (x > y) return dir;
  return a.name < b.name ? -1 : 1;
}

function computeRecView(models) {
  const f = filter.rec.toLowerCase();
  const sf = statusFilter.rec;
  const rf = rankFilter.rec;
  const list = models.filter(m =>
    (!f || m.name.includes(f)) && sfMatch(sf, m.site, m.name, m.status)
    && rankMatch(m.rank, rf));
  const bySite = new Map();
  for (const m of list) {
    if (!bySite.has(m.site)) bySite.set(m.site, []);
    bySite.get(m.site).push(m);
  }
  const { col, dir } = sort.rec;
  for (const arr of bySite.values()) arr.sort((a, b) => cmpModels(a, b, col, dir));
  return bySite;
}

function recRowHtml(m) {
  return `
    <span class="cb" data-cb="${esc(m.key)}"></span>
    <span class="name">${esc(m.name)}${lnkHtml(m.aka, m.status)}</span>
    <span class="stars" data-stars="${esc(m.key)}" data-rank="${m.rank}">${starsHtml(m.rank)}</span>
    ${stHtml(keySite(m.key), m.name, m.status)}
    <span class="file">${esc(m.file || "—")}</span>
    <span class="size">${esc(m.size || "—")}</span>
    <span class="switch ${m.auto ? "on" : ""}" data-auto="${esc(m.key)}" title="Auto-record"></span>
    <span class="switch ns ${m.nonstop ? "on" : ""}" data-nonstop="${esc(m.key)}" title="Non-stop: only stopping this model on its own ends its recording"></span>
    <span class="saved-check ${m.saved ? "" : "no"}">${m.saved ? "✓" : "—"}</span>`;
}

function renderRec(models) {
  const bySite = computeRecView(models);
  recVisible = [];
  for (const [site, list] of bySite)
    if (!collapsed.rec.has(site)) recVisible.push(...list.map(m => m.key));

  updateSortArrows("rec-head", sort.rec);
  const container = $("rows");
  const sig = [...bySite.entries()].map(([s, l]) =>
    s + (collapsed.rec.has(s) ? "!" : ":") + l.map(m => m.key).join(",")).join("|");

  // Invariant: with no active filter, a non-empty models[] must produce a
  // non-empty view. If it doesn't, something upstream is inconsistent —
  // warn (so a recurrence leaves a lead) and force the next tick to do a
  // full rebuild instead of trusting a cached sig that may itself be stale.
  if (models.length > 0 && bySite.size === 0 && !filter.rec
      && statusFilter.rec.size === 0 && rankFilter.rec === 0) {
    console.warn("[renderRec] empty view despite non-empty models[] and no active filter — forcing resync.");
    container.dataset.sig = "__forced-resync__";
  } else if (container.dataset.sig !== sig) {
    container.dataset.sig = sig;
    rowEls.clear();
    let html = "";
    for (const [site, list] of bySite) {
      const closed = collapsed.rec.has(site);
      html += `<div class="g-site ${closed ? "closed" : ""}">
        <button class="tog" data-tog="rec:${esc(site)}"></button>
        ${SITE_LABEL[site] || site.toUpperCase()}<small>${list.length} models</small><small class="g-data" data-site="${esc(site)}" title="Data downloaded since Scr33nX started">${siteData(site)}</small></div>
        <div class="site-rows ${closed ? "collapsed" : ""}">`;
      for (const m of list)
        html += `<div class="row gr ${m.status === "recording" ? "recording" : ""}"
                      data-key="${esc(m.key)}" data-tab="rec">${recRowHtml(m)}</div>`;
      html += `</div>`;
    }
    container.innerHTML = html;
    container.querySelectorAll(".row").forEach(el => rowEls.set(el.dataset.key, el));
  }
  container.querySelectorAll(".g-data").forEach(el => {
    const t = siteData(el.dataset.site);
    if (el.textContent !== t) el.textContent = t;
  });
  const byKey = new Map(models.map(m => [m.key, m]));
  for (const [key, el] of rowEls) {
    const m = byKey.get(key);
    if (!m) continue;
    // Per-row signature: untouched rows cost one string compare per tick.
    // (A row's cached sig is dropped by the click handlers that edit the DOM
    // optimistically, so the next tick re-syncs it from the snapshot.)
    const wantLnk = lnkHtml(m.aka, m.status);
    const stv = stView(keySite(key), m.name, m.status);
    const rsig = `${m.status}|${stv.txt}|${m.file}|${m.size}|${m.auto ? 1 : 0}|${m.nonstop ? 1 : 0}|${m.rank}|${m.saved ? 1 : 0}|`
      + `${sel.rec.has(key) ? 1 : 0}|${checked.rec.has(key) ? 1 : 0}|${wantLnk}`;
    if (el._sig === rsig) continue;
    el._sig = rsig;
    el.classList.toggle("recording", m.status === "recording");
    el.classList.toggle("selected", sel.rec.has(key));
    const st = el.querySelector(".st");
    st.className = `st ${stv.cls}`;
    st.querySelector(".st-txt").textContent = stv.txt;
    setText(el, ".file", m.file || "—");
    setText(el, ".size", m.size || "—");
    el.querySelector(".switch[data-auto]").classList.toggle("on", m.auto);
    el.querySelector(".switch.ns").classList.toggle("on", !!m.nonstop);
    el.classList.toggle("nonstop", !!m.nonstop);
    const stars = el.querySelector(".stars");
    if (stars.dataset.rank !== String(m.rank)) {
      stars.dataset.rank = m.rank;
      stars.innerHTML = starsHtml(m.rank);
    }
    // 🔗 marker follows link/status changes without waiting for a rebuild
    const nameEl = el.querySelector(".name");
    if (nameEl.dataset.lnk !== wantLnk) {
      nameEl.dataset.lnk = wantLnk;
      nameEl.innerHTML = `${esc(m.name)}${wantLnk}`;
    }
    const sc = el.querySelector(".saved-check");
    sc.classList.toggle("no", !m.saved);
    sc.textContent = m.saved ? "✓" : "—";
    el.querySelector(".cb").classList.toggle("on", checked.rec.has(key));
  }
  updateSelLabel();
}

function setText(root, selector, value) {
  const el = root.querySelector(selector);
  if (el && el.textContent !== value) el.textContent = value;
}

function updateSelLabel() {
  const n = checked.rec.size;
  $("rec-sel").textContent = n ? `✓ ${n} checked`
    : (sel.rec.size ? `${sel.rec.size} selected` : "0 selected");
}

function updateSortArrows(headId, st) {
  document.querySelectorAll(`#${headId} .sortable`).forEach(el => {
    const on = el.dataset.col === st.col;
    el.classList.toggle("on", on);
    el.querySelector("i").textContent = on ? (st.dir > 0 ? "↑" : "↓") : "↕";
  });
  // Phone toolbar: the Sort chip stands in for the (hidden) column headers.
  const chip = $(headId.replace("-head", "-sort"));
  const cur = document.querySelector(`#${headId} .sortable[data-col="${st.col}"]`);
  if (chip && cur) {
    chip.textContent = `Sort: ${cur.firstChild.textContent.trim()} ${st.dir > 0 ? "↑" : "↓"} ▾`;
  }
}

/* ══ saved table (virtualized) ══ */
async function ensureSavedList() {
  if (!API) return;
  if (S && savedCache.version === S.saved_version) return;
  const r = await API.saved_list();
  savedCache = r;
  rebuildSavedDisplay();
}

function rebuildSavedDisplay() {
  const f = filter.saved.toLowerCase();
  const sf = statusFilter.saved;
  const stMap = (S && S.saved_status) || {};
  const items = [];
  const rf = rankFilter.saved;
  const hideXRec = xsiteFilter.saved;
  for (const it of savedCache.items) {
    const stat = stMap[it.sid];
    const status = stat ? stat[0] : "offline";
    if (f && !it.name.toLowerCase().includes(f)) continue;
    if (!sfMatch(sf, it.site, it.name, status)) continue;
    if (!rankMatch(it.rank, rf)) continue;
    if (hideXRec && it.aka && it.aka.length && linkedState(it.aka).rec.length) continue;
    items.push({ ...it, status, file: stat ? stat[1] : "", size: stat ? stat[2] : "" });
  }
  const bySite = new Map();
  for (const it of items) {
    if (!bySite.has(it.site)) bySite.set(it.site, []);
    bySite.get(it.site).push(it);
  }
  const { col, dir } = sort.saved;
  savedDisplay = [];
  for (const [site, list] of bySite) {
    list.sort((a, b) => cmpModels(a, b, col, dir));
    savedDisplay.push({ head: site, count: list.length });
    if (!collapsed.saved.has(site)) savedDisplay.push(...list);
  }
  const vh = (savedDisplay.length * ROW_H) + "px";
  if ($("saved-viewport").style.height !== vh) $("saved-viewport").style.height = vh;
  renderSavedWindow();
}

function renderSaved() {
  // The list cache is refreshed every tick (other tabs read it for ranks /
  // aliases) but the table itself is only rebuilt while the tab is showing.
  ensureSavedList();
  if (activeTab !== "saved") return;
  rebuildSavedDisplay();      // statuses may have changed this tick
}

function savedRowHtml(it, top) {
  return `<div class="row gr gr-s ${it.status === "recording" ? "recording" : ""}
      ${sel.saved.has(it.sid) ? "selected" : ""}" style="top:${top}px"
      data-key="${esc(it.sid)}" data-tab="saved">
    <span class="cb ${checked.saved.has(it.sid) ? "on" : ""}" data-cb="${esc(it.sid)}"></span>
    <span class="name">${esc(it.name)}${lnkHtml(it.aka, it.status)}</span>
    <span class="stars" data-stars="${esc(it.sid)}" data-rank="${it.rank}">${starsHtml(it.rank)}</span>
    ${stHtml(keySite(it.sid), it.name, it.status)}
    <span class="file">${esc(it.file || "—")}</span>
    <span class="size">${esc(it.size || "—")}</span>
  </div>`;
}

function renderSavedWindow() {
  updateSortArrows("saved-head", sort.saved);
  const wrap = $("saved-wrap");
  const vp = $("saved-viewport");
  const first = Math.max(0, Math.floor(wrap.scrollTop / ROW_H) - 4);
  const last = Math.min(savedDisplay.length,
                        first + Math.ceil(wrap.clientHeight / ROW_H) + 8);
  let html = "";
  for (let i = first; i < last; i++) {
    const it = savedDisplay[i];
    const top = i * ROW_H;
    if (it.head !== undefined) {
      const closed = collapsed.saved.has(it.head);
      html += `<div class="g-site ${closed ? "closed" : ""}" style="top:${top}px">
        <button class="tog" data-tog="saved:${esc(it.head)}"></button>
        ${SITE_LABEL[it.head] || it.head.toUpperCase()}<small>${it.count} models</small></div>`;
    } else {
      html += savedRowHtml(it, top);
    }
  }
  // Identical window → leave the DOM alone (keeps hover/tooltips, no reflow).
  if (html !== vp._lastHtml) { vp._lastHtml = html; vp.innerHTML = html; }
}
$("saved-wrap").addEventListener("scroll", () => requestAnimationFrame(renderSavedWindow));

/* ══ log panes ══ */
function renderLog(entries, seq) {
  appendLog($("logpane"), entries);
  logSeq = seq;
}
function appendLog(pane, entries) {
  if (!entries || !entries.length) return;
  const stick = pane.scrollTop + pane.clientHeight >= pane.scrollHeight - 24;
  for (const e of entries) {
    const div = document.createElement("div");
    div.innerHTML = `<span class="t">[${esc(e.t)}]</span> <span class="k-${esc(e.k)}">${esc(e.m)}</span>`;
    pane.appendChild(div);
  }
  while (pane.childElementCount > 800) pane.firstElementChild.remove();
  if (stick) pane.scrollTop = pane.scrollHeight;
}

/* ══ pipeline ══ */
let _pipeSig = "";
function renderPipe(p) {
  // Log entries are incremental (seq-based) so they always append; the state
  // widgets are only repainted when something in them changed.
  appendLog($("pipe-log"), p.log);
  pipeSeq = p.log_seq;
  const psig = `${p.running}|${p.state}|${p.convert}|${p.upload}|${p.lines.join("\n")}`;
  if (psig === _pipeSig) return;
  _pipeSig = psig;
  const btn = $("b-pipe");
  btn.textContent = p.running ? "⏹ Stop Pipeline" : "▶ Start Pipeline";
  btn.classList.toggle("go", !p.running);
  btn.classList.toggle("stop", p.running);
  const el = $("pipe-state");
  let cls = "offline", txt = "STOPPED";
  if (p.state === "starting") { cls = "checking"; txt = "STARTING"; }
  else if (p.state === "stopping") { cls = "private"; txt = "STOPPING"; }
  else if (p.state === "error") { cls = "error"; txt = "ERROR"; }
  else if (p.running) {
    if (p.convert && p.upload) { cls = "online"; txt = "CONVERTING & UPLOADING"; }
    else if (p.convert) { cls = "online"; txt = "CONVERTING"; }
    else if (p.upload) { cls = "online"; txt = "UPLOADING"; }
    else { cls = "checking"; txt = "STAND BY"; }
  }
  el.className = `st ${cls}`;
  el.innerHTML = `<span class="dot"></span>${txt}`;
  $("stage-convert").classList.toggle("on", p.convert);
  $("stage-upload").classList.toggle("on", p.upload);
  $("pipe-lines").textContent = p.lines.join("\n");
}

let pipeLoaded = false;
async function loadPipeFields() {
  if (pipeLoaded || !API) return;
  pipeLoaded = true;
  const p = await API.pipeline_get();
  $("p-api-id").value = p.api_id || "";
  $("p-api-hash").value = p.api_hash || "";
  $("p-group").value = p.group_id || "";
  $("p-topic").value = p.topic_id || "0";
  $("p-topic-mode").value = p.topic_mode === "per_model" ? "per_model" : "fixed";
  syncTopicMode();
  $("p-conv").value = p.converted_dir || "";
  $("p-sess").value = p.session_dir || "";
}

/* Per-model mode creates topics itself, so the fixed Topic ID is irrelevant. */
function syncTopicMode() {
  $("p-topic-field").hidden = $("p-topic-mode").value === "per_model";
}
// Saves on change: easy to miss the Save button, and the mode is read per
// upload, so a running pipeline switches from its next file.
$("p-topic-mode").addEventListener("change", async () => {
  syncTopicMode();
  const mode = $("p-topic-mode").value;
  await API.pipeline_save({ topic_mode: mode });
  toast(mode === "per_model" ? "Uploads now go to a topic per model."
                             : "Uploads now go to the fixed topic.");
});

$("b-pipe").addEventListener("click", () => API.pipeline_toggle());
$("stage-convert").addEventListener("click", () =>
  API.pipeline_stage(!$("stage-convert").classList.contains("on"), null));
$("stage-upload").addEventListener("click", () =>
  API.pipeline_stage(null, !$("stage-upload").classList.contains("on")));
$("b-pipesave").addEventListener("click", async () => {
  await API.pipeline_save({
    api_id: $("p-api-id").value, api_hash: $("p-api-hash").value,
    group_id: $("p-group").value, topic_id: $("p-topic").value,
    topic_mode: $("p-topic-mode").value,
    converted_dir: $("p-conv").value, session_dir: $("p-sess").value,
  });
  toast("Pipeline settings saved.");
});
$("b-reauth").addEventListener("click", async () => {
  const r = await API.pipeline_reauth(false);
  if (r.confirm) {
    modal("Re-auth", `Delete cached Telegram session in:\n${r.dir}\n\nYou'll need to log in again on next Start.`,
          "Delete session", async () => {
      const r2 = await API.pipeline_reauth(true);
      toast(r2.ok ? r2.msg : r2.error, !r2.ok);
    });
  } else {
    toast(r.msg || r.error, !r.ok);
  }
});

/* Browser mode: the desktop window gets the Telegram prompt pushed via
   evaluate_js; a browser can't be pushed to, so state() carries it instead. */
let webPromptShown = "";
function webPrompt(label) {
  if (!label) { webPromptShown = ""; return; }
  if (label === webPromptShown) return;
  webPromptShown = label;
  UI.pipePrompt(label);
}

/* Telegram OTP / 2FA prompt (called from Python via evaluate_js). */
window.UI = {
  pipePrompt(label) {
    askText("Telegram", label, (v) => API.pipe_prompt_answer(v || ""), true,
            () => API.pipe_prompt_answer(""));
  },
  confirmQuit(n) {
    modal("Quit Scr33nX",
          `${n} recording(s) still active.\n\nQuit anyway? Recordings will be stopped.`,
          "Quit", () => API.quit());
  },
};

/* ══ wizard ══ */
const WIZ_STEPS = [
  { t: "Welcome", body: () => `
      <p>This wizard sets up the Telegram upload pipeline: it converts finished
      .ts recordings to .mp4 and uploads them to a group/topic of yours.</p>
      <p>You'll need Telegram API credentials from
      <b>https://my.telegram.org → API development tools</b>.</p>` },
  { t: "Telegram API credentials", body: () => `
      <div class="field"><label>API ID</label><input id="w-api-id" value="${esc($("p-api-id").value)}"></div>
      <div class="field"><label>API Hash</label><input id="w-api-hash" value="${esc($("p-api-hash").value)}"></div>` },
  { t: "Destination", body: () => `
      <div class="field"><label>Chat / Group ID (e.g. -1001234567890)</label>
        <input id="w-group" value="${esc($("p-group").value)}"></div>
      <div class="field"><label>Upload to</label>
        <select id="w-topic-mode">
          <option value="fixed" ${$("p-topic-mode").value === "fixed" ? "selected" : ""}>One fixed topic (Topic ID)</option>
          <option value="per_model" ${$("p-topic-mode").value === "per_model" ? "selected" : ""}>A topic per model (auto-created)</option>
        </select></div>
      <div class="field"><label>Topic ID (0 if none — ignored for a topic per model)</label>
        <input id="w-topic" value="${esc($("p-topic").value || "0")}"></div>
      <div class="field"><label>Converted .mp4 folder (optional)</label>
        <input id="w-conv" value="${esc($("p-conv").value)}"></div>` },
  { t: "Review & finish", body: () => `
      <p>Settings will be saved to Pipeline/pipeline_settings.json.
      On the first Upload connect you'll be prompted for your phone number
      and login code.</p>
      <label class="toggle-row"><span class="cb on" id="w-startnow"></span>
        Start the pipeline with Upload enabled now</label>` },
];
let wizStep = 0;
const wizData = {};
$("b-wizard").addEventListener("click", () => { wizStep = 0; wizShow(); });
function wizShow() {
  const st = WIZ_STEPS[wizStep];
  $("wiz-title").textContent = `🧙 ${st.t}`;
  $("wiz-stepnum").textContent = `Step ${wizStep + 1} of ${WIZ_STEPS.length}`;
  $("wiz-body").innerHTML = st.body();
  $("wiz-back").style.visibility = wizStep ? "visible" : "hidden";
  $("wiz-next").textContent = wizStep === WIZ_STEPS.length - 1 ? "✓ Save & Finish" : "Next →";
  $("wizard").hidden = false;
}
function wizCollect() {
  for (const [id, k] of [["w-api-id", "api_id"], ["w-api-hash", "api_hash"],
                         ["w-group", "group_id"], ["w-topic", "topic_id"],
                         ["w-topic-mode", "topic_mode"], ["w-conv", "converted_dir"]]) {
    const el = $(id);
    if (el) wizData[k] = el.value;
  }
}
$("wiz-next").addEventListener("click", async () => {
  wizCollect();
  if (wizStep < WIZ_STEPS.length - 1) { wizStep++; wizShow(); return; }
  const startNow = $("w-startnow") && $("w-startnow").classList.contains("on");
  $("wizard").hidden = true;
  await API.pipeline_save(wizData);
  for (const [k, id] of [["api_id", "p-api-id"], ["api_hash", "p-api-hash"],
                         ["group_id", "p-group"], ["topic_id", "p-topic"],
                         ["topic_mode", "p-topic-mode"], ["converted_dir", "p-conv"]])
    if (wizData[k] !== undefined) $(id).value = wizData[k];
  syncTopicMode();
  if (startNow) {
    await API.pipeline_stage(null, true);
    if (!(S && S.pipe.running)) await API.pipeline_toggle();
    toast("Pipeline settings saved — starting with Upload enabled.");
  } else {
    toast("Pipeline settings saved.");
  }
});
$("wiz-back").addEventListener("click", () => { wizCollect(); wizStep--; wizShow(); });
$("wiz-cancel").addEventListener("click", () => { $("wizard").hidden = true; });

/* ══ settings ══ */
async function loadSettings() {
  if (settingsLoaded || !API) return;
  settingsLoaded = true;
  const s = await API.get_settings();
  $("s-output").value = s.output_dir;
  $("s-maxsize").value = s.max_size_mb;
  $("s-interval").value = s.check_interval;
  const q = $("s-quality");
  q.innerHTML = s.quality_options.map(o =>
    `<option value="${o.height}" ${o.height === s.max_quality ? "selected" : ""}>${esc(o.label)}</option>`).join("");
  setSwitch("s-tray", s.minimize_to_tray);
  setSwitch("s-notif", s.notifications_enabled);
  setSwitch("s-gap", s.gap_warnings_enabled);
  setSwitch("s-n-started", s.notify_started);
  setSwitch("s-n-stopped", s.notify_stopped);
  setSwitch("s-n-down", s.notify_downgraded);
  setSwitch("s-n-disk", s.notify_lowdisk);
  setSwitch("s-vip-only", s.notify_vip_only);
  $("s-dur").value = s.notify_toast_secs;
  $("dur-val").textContent = s.notify_toast_secs;
  updateNotifDim();
  setSwitch("s-down", s.auto_downgrade_enabled);
  setSwitch("s-disk", s.low_disk_guard_enabled);
  $("s-disk-stop").value = s.low_disk_stop_gb;
  $("s-disk-resume").value = s.low_disk_resume_gb;
  updateDiskDim();
  setSwitch("s-pw", s.playwright_fallback_enabled);
  setSwitch("s-privacy", s.privacy_mode_enabled);
  $("s-privacy-idle").value = s.privacy_idle_secs || 3;
  const b = await API.browsers();
  const bs = $("s-browser");
  let opts = `<option value="">Ask each time</option><option value="system">System default</option>`;
  for (const br of b.browsers)
    opts += `<option value="${esc(br.path)}">${esc(br.name)}</option>`;
  bs.innerHTML = opts;
  bs.value = [...bs.options].some(o => o.value === s.preferred_browser)
    ? s.preferred_browser : "";
  $("s-pmode").value = s.preview_mode;
  $("s-pengine").value = s.preview_engine;
  $("s-ppath").value = s.preview_player_path;
  $("s-player-max").value = s.max_player_tiles;
  setSwitch("s-gpu", s.gpu_flags);
  $("s-dl-limit").value = s.dl_limit_mbps || 0;
  $("s-ul-limit").value = s.ul_limit_mbps || 0;
  updateLimitHint();
  $("s-api-token").value = s.api_token || "";
  setSwitch("s-web", s.web_ui_enabled);
  setSwitch("s-web-lan", s.web_ui_lan);
  renderWebUrls(s.web_urls || {}, s.web_error || "");
  $("s-proxy-default").value = s.proxy_default || "";
  document.querySelectorAll(".s-proxy-site").forEach(i => {
    i.value = (s.proxies || {})[i.dataset.site] || "";
  });
  setSwitch("s-cbg", s.cb_guard_enabled);
  $("s-cbg-models").value = s.cb_guard_trip_models;
  $("s-cbg-window").value = s.cb_guard_trip_window;
  $("s-cbg-first").value = s.cb_guard_first_pause_min;
  $("s-cbg-max").value = s.cb_guard_max_pause_min;
  $("s-cbg-proxy").value = s.cb_guard_fallback_proxy || "";
  setSwitch("s-cbt", s.cb_throttle_enabled);
  $("s-cbt-rate").value = s.cb_throttle_per_min;
  setSwitch("s-brec-auto", s.brec_autostart !== false);
  setSwitch("s-brec-min", !!s.brec_minimized);
  $("s-brec-dim").value = s.brec_dim || 0;
  $("s-brec-dim-val").textContent = (s.brec_dim || 0) + "%";
  $("s-brec-quality").innerHTML = s.quality_options.map(o =>
    `<option value="${o.height}" ${o.height === (s.brec_quality || 0) ? "selected" : ""}>${esc(o.label)}</option>`).join("");
  const bmb = s.brec_max_mb ?? -1;
  $("s-brec-split").value = bmb < 0 ? "same" : bmb === 0 ? "never" : "own";
  $("s-brec-max-mb").value = bmb > 0 ? bmb : 1024;
  brecSplitUi();
  updateCbgDim();
  refreshCbGuard();
  playerMaxTiles = s.max_player_tiles;
  adoptPlayerQuality(s);
  runSystemCheck();
  loadVip();
}
function setSwitch(id, on) { $(id).classList.toggle("on", !!on); }

/* Settings → Web & phone access: show the links to open. */
function renderWebUrls(u, err) {
  const lnk = (url) => url ? `<a href="${esc(url)}" target="_blank" rel="noopener">${esc(url)}</a>` : "";
  $("web-local").innerHTML = lnk(u.local);
  $("web-phone").innerHTML = u.phone
    ? `${lnk(u.phone_short || u.phone)} &nbsp;·&nbsp; code <b class="web-code">${esc(u.code || "")}</b>
       <br><small>The phone asks for the code once, then remembers it. Or open the
       one-step link: ${lnk(u.phone)}</small>`
    : "<i>Switch on phone access and Save to get the link.</i>";
  $("web-newkey").hidden = !u.phone;
  $("web-code-row").hidden = !u.phone;
  $("web-err").textContent = err ? `⚠ ${err}` : "";
}
$("web-code-set").addEventListener("click", async () => {
  const r = await API.web_set_code($("web-code-input").value);
  if (!r.ok) { toast(r.error, true); return; }
  $("web-code-input").value = "";
  setTimeout(async () => {
    const s = await API.get_settings();
    renderWebUrls(s.web_urls || {}, s.web_error || "");
    toast(`Access code set to ${r.code}. Phones signed in with the old code must enter the new one.`);
  }, 800);
});
$("web-newkey").addEventListener("click", () => {
  modal("New access code", "Make a new access code? Phones signed in with the old code must enter the new one.",
        "Make new code", async () => {
    const r = await API.web_new_key();
    if (r.ok) setTimeout(async () => {
      const s = await API.get_settings();
      renderWebUrls(s.web_urls || {}, s.web_error || "");
      toast("New access code ready.");
    }, 800);
  });
});
function updateNotifDim() {
  $("notif-types").classList.toggle("disabled", !$("s-notif").classList.contains("on"));
}
function updateDiskDim() {
  const on = $("s-disk").classList.contains("on");
  $("disk-thresholds").classList.toggle("disabled", !on);
  $("s-disk-stop").disabled = !on;
  $("s-disk-resume").disabled = !on;
}
$("s-dur").addEventListener("input", (e) => { $("dur-val").textContent = e.target.value; });
// Speed limits are entered in Mbps (matches the header meters); show MB/s too.
function updateLimitHint() {
  const fmt = (id, arrow) => {
    const v = Number($(id).value) || 0;
    return v > 0 ? `${arrow} ${v} Mbps ≈ ${(v / 8).toFixed(v < 8 ? 2 : 1)} MB/s` : `${arrow} unlimited`;
  };
  $("s-limit-hint").textContent = `${fmt("s-dl-limit", "↓")}  ·  ${fmt("s-ul-limit", "↑")}`;
}
$("s-dl-limit").addEventListener("input", updateLimitHint);
$("s-ul-limit").addEventListener("input", updateLimitHint);
// Settings → Chaturbate protection: dim fields of a switched-off part, and
// keep the status line live while the Settings tab is open.
function updateCbgDim() {
  for (const [sw, box] of [["s-cbg", "cbg-fields"], ["s-cbt", "cbt-fields"]]) {
    const on = $(sw).classList.contains("on");
    $(box).classList.toggle("disabled", !on);
    $(box).querySelectorAll("input").forEach(i => { i.disabled = !on; });
  }
}
function showCbGuard(st) {
  const el = $("cbg-status");
  el.textContent = st.text + (st.tripped && st.last ? `  ·  ${st.last}` : "");
  el.className = "cbg-status" + (st.tripped ? " bad" : st.enabled ? "" : " off");
  $("cbg-resume").hidden = !st.tripped;
}
async function refreshCbGuard() {
  if (!API) return;
  try { showCbGuard(await API.cb_guard_status()); } catch (_) {}
}
setInterval(() => {
  const p = document.querySelector('[data-panel="settings"]');
  if (p && p.offsetParent !== null) refreshCbGuard();
}, 5000);
$("cbg-resume").addEventListener("click", async () => {
  if (!API) return;
  showCbGuard(await API.cb_guard_resume());
  toast("Chaturbate resumed — recordings restart gradually.");
});
$("s-cbg").closest(".toggle-row").addEventListener("click", () => setTimeout(updateCbgDim, 0));
$("s-cbt").closest(".toggle-row").addEventListener("click", () => setTimeout(updateCbgDim, 0));
$("s-notif").closest(".toggle-row").addEventListener("click", () => setTimeout(updateNotifDim, 0));
$("s-disk").closest(".toggle-row").addEventListener("click", () => setTimeout(updateDiskDim, 0));

async function loadVip() {
  if (!API) return;
  const r = await API.vip_get();
  $("vip-count").textContent = r.items.length;
  const box = $("vip-list");
  box.innerHTML = r.items.length
    ? r.items.map(it => `<span class="vip-chip">${esc(it.name)} <small>${esc(it.site)}</small>` +
        `<button data-vipdel="${esc(it.key)}" title="Remove from VIP">✕</button></span>`).join("")
    : `<span class="vip-empty">No VIP models yet.</span>`;
}
function vipRefresh(fn) { fn(); setTimeout(loadVip, 150); }
$("vip-list").addEventListener("click", async (e) => {
  const b = e.target.closest("button[data-vipdel]");
  if (!b || !API) return;
  await API.vip_remove([b.dataset.vipdel]);
  setTimeout(loadVip, 120);
});

$("s-pick").addEventListener("click", async () => {
  if (window.SX_WEB) {                          // no PC folder dialog from a browser
    askText("Output folder", "Full folder path on the PC running Scr33nX:",
            (v) => { if (v) $("s-output").value = v; });
    $("prompt-input").value = $("s-output").value;
    return;
  }
  const r = await API.pick_folder($("s-output").value);
  if (r.path) $("s-output").value = r.path;
});
$("s-brec-dim").addEventListener("input", (e) => {
  $("s-brec-dim-val").textContent = e.target.value + "%";
});
// Browser recording file size: the MB box only matters for "own size".
function brecSplitUi() {
  const own = $("s-brec-split").value === "own";
  $("s-brec-max-mb").style.display = own ? "" : "none";
  $("s-brec-max-mb-u").style.display = own ? "" : "none";
}
function brecMaxMb() {
  const mode = $("s-brec-split").value;
  if (mode === "same") return -1;
  if (mode === "never") return 0;
  return Math.max(1, parseInt($("s-brec-max-mb").value, 10) || 1024);
}
$("s-brec-split").addEventListener("change", brecSplitUi);
$("s-save").addEventListener("click", async () => {
  const r = await API.save_settings({
    output_dir: $("s-output").value,
    max_size_mb: $("s-maxsize").value,
    check_interval: $("s-interval").value,
    max_quality: $("s-quality").value,
    minimize_to_tray: $("s-tray").classList.contains("on"),
    notifications_enabled: $("s-notif").classList.contains("on"),
    gap_warnings_enabled: $("s-gap").classList.contains("on"),
    notify_started: $("s-n-started").classList.contains("on"),
    notify_stopped: $("s-n-stopped").classList.contains("on"),
    notify_downgraded: $("s-n-down").classList.contains("on"),
    notify_lowdisk: $("s-n-disk").classList.contains("on"),
    notify_toast_secs: $("s-dur").value,
    notify_vip_only: $("s-vip-only").classList.contains("on"),
    auto_downgrade_enabled: $("s-down").classList.contains("on"),
    low_disk_guard_enabled: $("s-disk").classList.contains("on"),
    low_disk_stop_gb: $("s-disk-stop").value,
    low_disk_resume_gb: $("s-disk-resume").value,
    playwright_fallback_enabled: $("s-pw").classList.contains("on"),
    privacy_mode_enabled: $("s-privacy").classList.contains("on"),
    privacy_idle_secs: $("s-privacy-idle").value,
    preferred_browser: $("s-browser").value,
    preview_mode: $("s-pmode").value,
    preview_engine: $("s-pengine").value,
    preview_player_path: $("s-ppath").value,
    max_player_tiles: $("s-player-max").value,
    gpu_flags: $("s-gpu").classList.contains("on"),
    dl_limit_mbps: $("s-dl-limit").value,
    ul_limit_mbps: $("s-ul-limit").value,
    api_token: $("s-api-token").value,
    web_ui_enabled: $("s-web").classList.contains("on"),
    web_ui_lan: $("s-web-lan").classList.contains("on"),
    proxy_default: $("s-proxy-default").value,
    proxies: Object.fromEntries([...document.querySelectorAll(".s-proxy-site")]
      .map(i => [i.dataset.site, i.value])),
    cb_guard_enabled: $("s-cbg").classList.contains("on"),
    cb_guard_trip_models: $("s-cbg-models").value,
    cb_guard_trip_window: $("s-cbg-window").value,
    cb_guard_first_pause_min: $("s-cbg-first").value,
    cb_guard_max_pause_min: $("s-cbg-max").value,
    cb_guard_fallback_proxy: $("s-cbg-proxy").value,
    cb_throttle_enabled: $("s-cbt").classList.contains("on"),
    cb_throttle_per_min: $("s-cbt-rate").value,
    brec_autostart: $("s-brec-auto").classList.contains("on"),
    brec_minimized: $("s-brec-min").classList.contains("on"),
    brec_dim: $("s-brec-dim").value,
    brec_quality: $("s-brec-quality").value,
    brec_max_mb: brecMaxMb(),
  });
  refreshCbGuard();
  playerMaxTiles = Number($("s-player-max").value) || playerMaxTiles;
  renderPlayerTab();
  toast("✓ Settings saved" + (r.note ? ` — ${r.note}` : ""));
});

// Settings → Proxy → Test: tests what that row would use (its own value, else
// the default; "direct" tests a plain connection). Doesn't need Save first.
document.querySelectorAll("button[data-ptest]").forEach(btn => {
  btn.addEventListener("click", async () => {
    if (!API) return;
    const site = btn.dataset.ptest;
    const res = document.querySelector(`.proxy-res[data-pres="${site}"]`);
    let val = site ? document.querySelector(`.s-proxy-site[data-site="${site}"]`).value.trim() : "";
    if (!val) val = $("s-proxy-default").value.trim();
    if (val.toLowerCase() === "direct") val = "";
    res.className = "proxy-res";
    res.textContent = "Testing…";
    btn.disabled = true;
    try {
      const r = await API.proxy_test(site, val);
      res.className = "proxy-res " + (r.ok ? "ok" : "bad");
      res.textContent = (r.ok ? "✓ " : "✕ ") + r.message;
    } catch (e) {
      res.className = "proxy-res bad";
      res.textContent = "✕ Test failed.";
    }
    btn.disabled = false;
  });
});

// Settings → Performance snapshot: backend samples CPU for ~10 s (blocking),
// then the report is shown in a scrollable modal with a Copy button.
$("s-perf").addEventListener("click", async () => {
  if (!API) return;
  const btn = $("s-perf");
  const label = btn.textContent;
  btn.disabled = true;
  btn.textContent = "Sampling…";
  try {
    const r = await API.perf_snapshot(10);
    if (!r || !r.ok) { toast("✕ " + ((r && r.error) || "Snapshot failed."), "err"); return; }
    modal("Performance snapshot",
          r.path ? `Saved to: ${r.path}` : "", "Copy", () => {}, true);
    const box = $("modal-text");
    const pre = document.createElement("pre");
    pre.textContent = r.text || "";
    pre.style.cssText = "max-height:50vh;overflow:auto;margin:8px 0 0;white-space:pre-wrap;"
      + "font-size:11px;user-select:text;text-align:left";
    box.appendChild(pre);
    const copy = async () => {
      try { await navigator.clipboard.writeText(r.text || ""); }
      catch (_) {
        const ta = document.createElement("textarea");   // clipboard API unavailable
        ta.value = r.text || "";
        document.body.appendChild(ta);
        ta.select();
        try { document.execCommand("copy"); } catch (_e) {}
        ta.remove();
      }
      toast("✓ Copied to clipboard");
    };
    $("modal-cancel").style.display = "";      // keep open on Copy; Close dismisses
    $("modal-cancel").textContent = "Close";
    $("modal-ok").onclick = copy;
  } catch (e) {
    toast("✕ Snapshot failed: " + (e && e.message || e), "err");
  } finally {
    btn.disabled = false;
    btn.textContent = label;
  }
});

async function runSystemCheck() {
  const r = await API.system_check();
  $("syscheck").innerHTML = r.rows.map(row => `
    <div class="sys-row">
      <span class="mark-${row.state}">${{ ok: "✓", warn: "⚠", err: "✕" }[row.state]}</span>
      ${esc(row.label)}<span class="path">${esc(row.detail)}</span>
      ${row.actions.map(a => `<button class="btn mini" data-act="${esc(a.act)}"
        data-arg="${esc(a.arg)}">${esc(a.label)}</button>`).join("")}
    </div>`).join("");
}
$("s-recheck").addEventListener("click", runSystemCheck);
$("syscheck").addEventListener("click", (e) => {
  const b = e.target.closest("button[data-act]");
  if (!b) return;
  API.sys_fix(b.dataset.act, b.dataset.arg);
  toast("Started — check the Activity Log; then Re-check.");
});

/* ══ selection & interactions ══ */
function tabOf(el) { return el.closest('[data-panel="saved"]') ? "saved" : "rec"; }
function workset(tab) {
  return checked[tab].size ? [...checked[tab]] : [...sel[tab]];
}
function visibleOrder(tab) {
  return tab === "rec" ? recVisible
       : savedDisplay.filter(i => i.head === undefined).map(i => i.sid);
}

document.addEventListener("click", (e) => {
  if (suppressClick) { suppressClick = false; return; }
  closeCtx();

  // Settings switches, wizard/browser-picker checkboxes: a plain visual
  // toggle read on Save (they carry no data-* hook of their own).
  const trow = e.target.closest("label.toggle-row");
  if (trow) {
    const t = trow.querySelector(".switch, .cb");
    if (t) t.classList.toggle("on");
    return;
  }

  const tog = e.target.closest("[data-tog]");
  if (tog) {
    const [tab, site] = tog.dataset.tog.split(":");
    if (collapsed[tab].has(site)) collapsed[tab].delete(site);
    else collapsed[tab].add(site);
    if (tab === "rec") {
      $("rows").dataset.sig = "";
      try { renderRec(S.models); } catch (e) { console.error("[data-tog] renderRec failed:", e); }
    } else rebuildSavedDisplay();
    return;
  }

  const cb = e.target.closest(".cb[data-cb]");
  if (cb) {
    const tab = tabOf(cb);
    const key = cb.dataset.cb;
    if (checked[tab].has(key)) checked[tab].delete(key);
    else checked[tab].add(key);
    cb.classList.toggle("on", checked[tab].has(key));
    updateSelLabel();
    tsBar();
    return;
  }

  const sw = e.target.closest(".switch[data-auto]");
  if (sw && API) {
    const on = !sw.classList.contains("on");
    sw.classList.toggle("on", on);
    const swRow = sw.closest(".row");
    if (swRow) swRow._sig = null;       // optimistic flip → re-sync next tick
    const swTile = sw.closest("[data-tile]");
    if (swTile) swTile._ps = null;
    API.set_auto(sw.dataset.auto, on);
    return;
  }

  const ns = e.target.closest(".switch[data-nonstop]");
  if (ns && API) {
    const on = !ns.classList.contains("on");
    ns.classList.toggle("on", on);
    const nsRow = ns.closest(".row");
    if (nsRow) nsRow._sig = null;       // optimistic flip → re-sync next tick
    const nsTile = ns.closest("[data-tile]");
    if (nsTile) nsTile._ps = null;
    API.set_nonstop([ns.dataset.nonstop], on);
    return;
  }

  const star = e.target.closest(".stars[data-stars] i");
  if (star && API) {
    const wrap = star.parentElement;
    const key = wrap.dataset.stars;
    const cur = parseInt(wrap.dataset.rank, 10) || 0;
    const idx = parseInt(star.dataset.i, 10);
    const target = idx === cur ? 0 : idx;
    const saved = key.startsWith("saved:");
    const doIt = () => API.set_rank([key], target, saved);
    if (cur !== 0) {
      const stars = (n) => "★".repeat(n) + "☆".repeat(5 - n);
      modal("Change rank",
            `${target === 0 ? "Clear" : "Change"} the rank?\n\n${stars(cur)}  →  ${stars(target)}`,
            "Yes", doIt);
    } else doIt();
    return;
  }

  const row = e.target.closest(".row[data-key]");
  if (row) {
    const tab = row.dataset.tab === "saved" ? "saved" : "rec";
    const key = row.dataset.key;
    if (isTouchUI() && checked[tab].size) {        // selection mode: tap toggles
      if (checked[tab].has(key)) checked[tab].delete(key); else checked[tab].add(key);
      tsRepaint(tab);
      return;
    }
    const order = visibleOrder(tab);
    if (e.shiftKey && anchor[tab]) {
      const a = order.indexOf(anchor[tab]), b = order.indexOf(key);
      if (a >= 0 && b >= 0) {
        sel[tab].clear();
        for (let i = Math.min(a, b); i <= Math.max(a, b); i++) sel[tab].add(order[i]);
      }
    } else if (e.ctrlKey) {
      if (sel[tab].has(key)) sel[tab].delete(key); else sel[tab].add(key);
      anchor[tab] = key;
    } else {
      sel[tab].clear();
      sel[tab].add(key);
      anchor[tab] = key;
    }
    refreshSelectionClasses(tab);
    return;
  }

  // Click on empty table space clears the current selection.
  const gw = e.target.closest(".grid-wrap");
  if (gw) {
    const tab = gw.closest('[data-panel="saved"]') ? "saved" : "rec";
    if (sel[tab].size) { sel[tab].clear(); anchor[tab] = null; refreshSelectionClasses(tab); }
  }
});

function refreshSelectionClasses(tab) {
  if (tab === "rec") {
    for (const [key, el] of rowEls) el.classList.toggle("selected", sel.rec.has(key));
    updateSelLabel();
  } else {
    renderSavedWindow();
  }
}

/* Ctrl/Cmd+A — select every visible row in the active table tab (respects the
   current filter). Ignored while typing in a field so it still selects text. */
document.addEventListener("keydown", (e) => {
  if (!(e.ctrlKey || e.metaKey) || (e.key !== "a" && e.key !== "A")) return;
  const t = e.target;
  if (t instanceof Element && t.matches("input, textarea, select")) return;
  const panel = document.querySelector(".panel.active");
  const p = panel && panel.dataset.panel;
  const tab = p === "recorder" ? "rec" : p === "saved" ? "saved" : null;
  if (!tab) return;
  e.preventDefault();
  const order = visibleOrder(tab);
  sel[tab].clear();
  for (const k of order) sel[tab].add(k);
  if (order.length) anchor[tab] = order[order.length - 1];
  refreshSelectionClasses(tab);
});

/* marquee drag-selection */
let mq = null, mqStart = null;
document.addEventListener("mousedown", (e) => {
  if (e.button !== 0) return;
  const wrap = e.target.closest(".grid-wrap");
  if (!wrap || !wrap.closest('[data-panel="recorder"], [data-panel="saved"]')) return;
  if (e.target.closest(".cb, .switch, .stars, .tog, button, input, select")) return;
  mqStart = { x: e.clientX, y: e.clientY, wrap, tab: tabOf(wrap) };
});
document.addEventListener("mousemove", (e) => {
  if (!mqStart) return;
  if (!mq) {
    if (Math.abs(e.clientX - mqStart.x) < 5 && Math.abs(e.clientY - mqStart.y) < 5) return;
    mq = document.createElement("div");
    mq.className = "marquee";
    document.body.appendChild(mq);
    sel[mqStart.tab].clear();
  }
  const x1 = Math.min(mqStart.x, e.clientX), y1 = Math.min(mqStart.y, e.clientY);
  const x2 = Math.max(mqStart.x, e.clientX), y2 = Math.max(mqStart.y, e.clientY);
  Object.assign(mq.style, { left: x1 + "px", top: y1 + "px",
                            width: (x2 - x1) + "px", height: (y2 - y1) + "px" });
  const tab = mqStart.tab;
  mqStart.wrap.querySelectorAll(".row").forEach(r => {
    const b = r.getBoundingClientRect();
    const hit = !(b.right < x1 || b.left > x2 || b.bottom < y1 || b.top > y2);
    if (hit) sel[tab].add(r.dataset.key); else sel[tab].delete(r.dataset.key);
    r.classList.toggle("selected", hit);
  });
  if (tab === "rec") updateSelLabel();
  e.preventDefault();
});
document.addEventListener("mouseup", () => {
  if (mq) { mq.remove(); suppressClick = true; }
  mq = null; mqStart = null;
});

/* ══ touch multi-select (Google Photos style) ══════════════════════════════
   Phones/tablets only. Hold a row ~0.35 s to start selecting it, then keep
   your finger down and slide up/down: every row between where you started
   and your finger is selected (slide back to un-select). Near the top/bottom
   edge the list scrolls by itself. Holding a row that's already checked
   un-selects instead. While anything is checked, a plain tap toggles a row.
   Works on the `checked` set, so REC / Stop / Remove / Actions apply to it. */
const isTouchUI = () => matchMedia("(pointer: coarse)").matches;
const TS = { timer: 0, active: false, tab: null, wrap: null, anchor: -1, last: -1,
             target: true, base: null, x: 0, y: 0, sx: 0, sy: 0, raf: 0 };

function tsRowAt(tab, x, y) {
  const el = document.elementFromPoint(x, y);
  const r = el && el.closest(".row[data-key]");
  if (!r || (r.dataset.tab === "saved" ? "saved" : "rec") !== tab) return -1;
  return visibleOrder(tab).indexOf(r.dataset.key);
}
function tsApply(cur) {
  if (cur < 0 || cur === TS.last) return;
  TS.last = cur;
  const order = visibleOrder(TS.tab);
  const set = new Set(TS.base);
  for (let i = Math.min(TS.anchor, cur); i <= Math.max(TS.anchor, cur); i++) {
    if (TS.target) set.add(order[i]); else set.delete(order[i]);
  }
  checked[TS.tab] = set;
  tsRepaint(TS.tab);
}
function tsRepaint(tab) {
  if (tab === "rec") {
    for (const [key, el] of rowEls) {
      const cb = el.querySelector(".cb");
      if (cb) cb.classList.toggle("on", checked.rec.has(key));
      el._sig = null;
    }
    updateSelLabel();
  } else {
    $("saved-viewport")._lastHtml = "";
    renderSavedWindow();
  }
  tsBar();
}
function tsEnd() {
  clearTimeout(TS.timer); TS.timer = 0;
  clearInterval(TS.raf); TS.raf = 0;
  if (TS.active) {
    // Swallow the click some browsers send after the hold — but only briefly,
    // since many don't send one and the flag would eat the next real tap.
    suppressClick = true;
    setTimeout(() => { suppressClick = false; }, 400);
  }
  TS.active = false;
  document.body.classList.remove("ts-selecting");
}
function tsScrollTick() {
  if (!TS.active) return;
  const r = TS.wrap.getBoundingClientRect(), edge = 70;
  let dy = 0;
  if (TS.y < r.top + edge) dy = -Math.ceil((r.top + edge - TS.y) / 4);
  else if (TS.y > r.bottom - edge) dy = Math.ceil((TS.y - (r.bottom - edge)) / 4);
  if (dy) {
    TS.wrap.scrollTop += dy;
    if (TS.tab === "saved") renderSavedWindow();   // virtualized: paint new rows now
    tsApply(tsRowAt(TS.tab, TS.x, Math.min(Math.max(TS.y, r.top + 2), r.bottom - 2)));
  }
}

document.addEventListener("touchstart", (e) => {
  if (e.touches.length !== 1) { tsEnd(); return; }
  const row = e.target.closest(".row[data-key]");
  const wrap = row && row.closest(".grid-wrap");
  if (!wrap || e.target.closest(".switch, .stars, .lnk, button, input, select")) return;
  // Starting on the checkbox column selects right away (no hold): that strip
  // is for selecting, so a drag there selects instead of scrolling.
  const onCb = !!e.target.closest(".cb");
  const t = e.touches[0];
  const tab = row.dataset.tab === "saved" ? "saved" : "rec";
  Object.assign(TS, { tab, wrap, sx: t.clientX, sy: t.clientY, x: t.clientX, y: t.clientY });
  // Listen on the touched element itself: the lists redraw rows while you
  // select, which detaches it — a detached node still gets its own touch
  // events, but they no longer bubble up to document.
  const tgt = e.target;
  const off = () => {
    tgt.removeEventListener("touchmove", tsMove);
    tgt.removeEventListener("touchend", off);
    tgt.removeEventListener("touchcancel", off);
    tsEnd();
  };
  tgt.addEventListener("touchmove", tsMove, { passive: false });
  tgt.addEventListener("touchend", off);
  tgt.addEventListener("touchcancel", off);
  clearTimeout(TS.timer);
  TS.timer = setTimeout(() => {
    TS.timer = 0;
    const idx = visibleOrder(tab).indexOf(row.dataset.key);
    if (idx < 0) return;
    TS.active = true;
    TS.base = new Set(checked[tab]);
    TS.anchor = idx; TS.last = -1;
    TS.target = !checked[tab].has(row.dataset.key);
    document.body.classList.add("ts-selecting");
    if (navigator.vibrate && !onCb) navigator.vibrate(15);
    tsApply(idx);
    TS.raf = setInterval(tsScrollTick, 16);   // edge auto-scroll, ~60 fps
  }, onCb ? 0 : 350);
}, { passive: true });

function tsMove(e) {
  const t = e.touches[0];
  if (!t) return;
  if (TS.timer && Math.hypot(t.clientX - TS.sx, t.clientY - TS.sy) > 10) {
    clearTimeout(TS.timer); TS.timer = 0;          // it's a scroll, not a hold
  }
  if (!TS.active) return;
  e.preventDefault();                               // hold-drag selects, doesn't scroll
  TS.x = t.clientX; TS.y = t.clientY;
  tsApply(tsRowAt(TS.tab, TS.x, TS.y));
}

// The hold that starts a selection must not also open the long-press menu.
document.addEventListener("contextmenu", (e) => {
  if (TS.menu || !isTouchUI() || !e.target.closest(".grid-wrap .row[data-key]")) return;
  e.preventDefault(); e.stopImmediatePropagation();
}, true);

/* Floating bar while rows are checked on a touch screen. */
function tsTab() {
  return activeTab === "recorder" ? "rec" : activeTab === "saved" ? "saved" : null;
}
function tsBar() {
  const tab = tsTab();
  const n = tab ? checked[tab].size : 0;
  const bar = $("ts-bar");
  const show = isTouchUI() && n > 0;
  if (bar.hidden === !show && (!show || bar._n === n)) return;
  bar.hidden = !show;
  bar._n = n;
  if (show) $("ts-count").textContent = `${n} selected`;
}
$("ts-clear").addEventListener("click", () => {
  const tab = tsTab(); if (!tab) return;
  checked[tab].clear(); tsRepaint(tab);
});
$("ts-all").addEventListener("click", () => {
  const tab = tsTab(); if (!tab) return;
  for (const k of visibleOrder(tab)) checked[tab].add(k);
  tsRepaint(tab);
});
$("ts-act").addEventListener("click", (e) => {
  const tab = tsTab(); if (!tab) return;
  // Reuse the row menu (the same one right-click opens) on any visible row:
  // with rows checked it acts on all of them.
  const row = document.querySelector(
    `.panel.active .row[data-key][data-tab="${tab === "saved" ? "saved" : "rec"}"]`);
  if (!row) return;
  const b = e.currentTarget.getBoundingClientRect();
  e.stopPropagation();
  TS.menu = true;                       // let this one past the long-press blocker
  try {
    row.dispatchEvent(new MouseEvent("contextmenu", { bubbles: true, cancelable: true,
      clientX: Math.max(8, b.left - 120), clientY: Math.max(60, b.top - 260) }));
  } finally { TS.menu = false; }
});

/* ══ context menus ══ */
function closeCtx() { const c = $("ctx"); c.hidden = true; c.innerHTML = ""; c.classList.remove("roomy"); }

const menuActions = new Map();
let actSeq = 0;
function showMenu(items, x, y) {
  menuActions.clear();
  actSeq = 0;
  const withIds = (list) => list.map(it => {
    if (it === "hr" || !it) return it;
    const copy = { ...it };
    if (copy.sub) copy.sub = withIds(copy.sub);
    else if (copy.action) { copy.id = String(++actSeq); menuActions.set(copy.id, copy.action); }
    return copy;
  });
  const tagged = withIds(items.filter(Boolean));
  const html = (function build(list) {
    let h = "";
    for (const it of list) {
      if (it === "hr") { h += "<hr>"; continue; }
      const cls = `mi ${it.danger ? "danger" : ""} ${it.disabled ? "disabled" : ""}`;
      if (it.sub) h += `<div class="${cls}">${esc(it.label)}<span class="sub-mark">▸</span><div class="ctx sub">${build(it.sub)}</div></div>`;
      else h += `<div class="${cls}" data-id="${it.id}">${esc(it.label)}</div>`;
    }
    return h;
  })(tagged);
  const c = $("ctx");
  c.classList.remove("roomy");
  c.innerHTML = html;
  c.hidden = false;
  const mw = c.offsetWidth, mh = c.offsetHeight;
  c.style.left = Math.min(x, innerWidth - mw - 8) + "px";
  c.style.top = Math.min(y, innerHeight - mh - 8) + "px";
}
$("ctx").addEventListener("click", (e) => {
  const mi = e.target.closest(".mi[data-id]");
  if (!mi) return;
  const fn = menuActions.get(mi.dataset.id);
  closeCtx();
  if (fn) fn();
  e.stopPropagation();
});
document.addEventListener("mousedown", (e) => {
  if (!$("ctx").hidden && !e.target.closest("#ctx")) closeCtx();
});
document.addEventListener("keydown", (e) => {
  if (e.key === "Escape") {
    closeCtx();
    $("modal").hidden = true;
    // The prompt may have Python blocked on an answer (Telegram OTP/2FA
    // waits up to 5 min) — Escape must CANCEL it, not just hide it, or the
    // pipeline hangs until the timeout. Route through the Cancel handler.
    if (!$("prompt").hidden) {
      const cancel = $("prompt-cancel");
      if (cancel.onclick) cancel.onclick(); else $("prompt").hidden = true;
    }
    $("bpick").hidden = true;
    $("addsaved").hidden = true;
    $("playerpick").hidden = true;
    $("wizard").hidden = true;
  }
});
window.addEventListener("blur", closeCtx);

function rankSub(keys, saved) {
  const sub = [{ label: "☆  Clear rank", action: () => API.set_rank(keys, 0, saved) }];
  for (let r = 1; r <= 5; r++)
    sub.push({ label: "★".repeat(r) + "☆".repeat(5 - r),
               action: () => API.set_rank(keys, r, saved) });
  return sub;
}
function qualitySub(keys, cur) {
  const sub = [{ label: `${cur === 0 ? "●  " : "    "}Default (use global setting)`,
                 action: () => API.set_quality(keys, 0) }];
  for (const o of qualityOpts) {
    if (!o.height) continue;
    sub.push({ label: `${cur === o.height ? "●  " : "    "}${o.label}`,
               action: () => API.set_quality(keys, o.height) });
  }
  return sub;
}
function checkHelpers(tab) {
  return [
    "hr",
    sel[tab].size ? { label: `☑  Check Selected  (${sel[tab].size})`,
      action: () => { for (const k of sel[tab]) checked[tab].add(k); retab(tab); } } : null,
    { label: "☑  Check All Visible",
      action: () => { for (const k of visibleOrder(tab)) checked[tab].add(k); retab(tab); } },
    checked[tab].size ? { label: `☐  Uncheck All  (${checked[tab].size})`,
      action: () => { checked[tab].clear(); retab(tab); } } : null,
  ];
}
function retab(tab) {
  if (tab === "rec") {
    $("rows").dataset.sig = "";
    try { if (S) renderRec(S.models); } catch (e) { console.error("[retab] renderRec failed:", e); }
  } else renderSavedWindow();
  updateSelLabel();
}

// Player-tile right-click menu: same actions as the Recorder/Saved row this
// model actually lives in (Recorder takes priority if it's tracked in both,
// same precedence as statusOfTile/rankInfoFor), plus a Player-only "Close
// Tile". A tile can outlive its source (closing a tile never touches the
// Recorder or Saved Models, and removing a model there never auto-closes an
// open tile) — that orphaned case gets a minimal menu.
// Saved → Recorder with AUTO switched on. Live models also start recording
// right away; offline ones are picked up by AUTO the moment they go live.
function savedRecAutoItems(keys, suffix) {
  const stMap = S.saved_status || {};
  const isLive = k => !!stMap[k] && (stMap[k][0] === "online" || stMap[k][0] === "recording");
  const live = keys.filter(isLive), idle = keys.filter(k => !isLive(k));
  const run = () => {
    if (live.length) API.saved_record(live, true);
    if (idle.length) API.saved_to_recorder(idle, true);
  };
  return [live.length
    ? { label: `▶  Add to Recorder & Start Recording + AUTO ON${suffix}`,
        action: () => confirmCrossSiteRec(keys, run) }
    : { label: `＋  Add to Recorder + AUTO ON${suffix}`,
        action: () => { warnCrossSiteKeys(keys); run(); } }];
}

function tileContextItems(t) {
  const closeItem = { label: "✕  Close Tile (Player only)", action: () => closePlayerTile(t.id) };
  const m = (S && S.models || []).find(x => x.key === t.key.toLowerCase());
  if (m) {
    const keys = [m.key];
    return [
      closeItem, "hr",
      { label: `▶  Start Recording  ${m.name}`,
        action: () => confirmCrossSiteRec(keys, () => recKeys(keys, true)) },
      { label: "⏹  Stop Recording", action: () => recKeys(keys, false) },
      m.site === "chaturbate"
        ? { label: "🎥  Browser Record", action: () => browserRec(keys) } : null,
      { label: `${m.auto ? "☑" : "☐"}  Auto-Record`, action: () => API.toggle_auto(keys) },
      { label: `${m.nonstop ? "☑" : "☐"}  Non-stop`, action: () => toggleNonstop(keys) },
      { label: `🎞  Max Quality  (${m.q ? m.q + "p" : "Default"})`, sub: qualitySub(keys, m.q) },
      "hr",
      m.saved
        ? { label: "✕  Remove from Saved Models", action: () => confirmRemoveSaved([`saved:${m.key}`]) }
        : { label: "⭐  Add to Saved Models", action: () => API.add_saved(keys) },
      { label: "▶  Preview", action: () => doPreview(m.name, m.site) },
      { label: "⭐  Set Rank", sub: rankSub(keys, false) },
      { label: "🔗  Edit Links…", action: () => openLinkEditor(m.key) },
      m.vip ? { label: "🌟  Remove from VIP List", action: () => vipRefresh(() => API.vip_remove(keys)) }
            : { label: "🌟  Add to VIP List", action: () => vipRefresh(() => API.vip_add(keys)) },
      "hr",
      { label: "🔗  Copy Model URL", action: () => API.copy_urls(keys, false, false) },
      { label: "🌐  Open in Browser", action: () => openBrowser(keys, false, false) },
      "hr",
      { label: "✕  Remove Model", danger: true, action: () => API.remove(keys) },
    ];
  }
  const savedIt = savedCache.items.find(x => x.site === t.site && x.name.toLowerCase() === t.name.toLowerCase());
  if (savedIt) {
    const keys = [savedIt.sid];
    const st0 = (S.saved_status || {})[savedIt.sid];
    const liveNow = st0 && (st0[0] === "online" || st0[0] === "recording");
    return [
      closeItem, "hr",
      { label: `＋  Add to Recorder  ${savedIt.name}`,
        action: () => { warnCrossSiteKeys(keys); API.saved_to_recorder(keys); } },
      liveNow ? { label: "▶  Add to Recorder & Start Recording",
                  action: () => confirmCrossSiteRec(keys, () => API.saved_record(keys)) } : null,
      ...savedRecAutoItems(keys, ""),
      { label: "▶  Preview", action: () => doPreview(savedIt.name, savedIt.site) },
      "hr",
      { label: "🔗  Copy Model URL", action: () => API.copy_urls(keys, true, false) },
      { label: "🌐  Open in Browser", action: () => openBrowser(keys, true, false) },
      { label: "⭐  Set Rank", sub: rankSub(keys, true) },
      { label: "🔗  Edit Links…", action: () => openLinkEditor(savedIt.sid) },
      savedIt.vip ? { label: "🌟  Remove from VIP List", action: () => vipRefresh(() => API.vip_remove(keys)) }
                  : { label: "🌟  Add to VIP List", action: () => vipRefresh(() => API.vip_add(keys)) },
      "hr",
      { label: "✕  Remove from Saved Models", danger: true, action: () => confirmRemoveSaved(keys) },
    ];
  }
  // Orphaned tile — its model isn't tracked anywhere anymore.
  return [
    closeItem, "hr",
    { label: "🌐  Open in Browser", action: () => openBrowser([`${t.site}:${t.name}`], false, false) },
  ];
}

document.addEventListener("contextmenu", (e) => {
  const tileEl = e.target.closest(".tile[data-tile]");
  if (tileEl) {
    e.preventDefault();
    const t = findPlayerTile(Number(tileEl.dataset.tile));
    if (t) showMenu(tileContextItems(t), e.clientX, e.clientY);
    return;
  }
  const row = e.target.closest(".row[data-key]");
  if (!row) return;
  e.preventDefault();
  const tab = row.dataset.tab === "saved" ? "saved" : "rec";
  const key = row.dataset.key;
  if (!sel[tab].has(key) && !checked[tab].has(key)) {
    sel[tab].clear();
    sel[tab].add(key);
    anchor[tab] = key;
    refreshSelectionClasses(tab);
  }
  const keys = workset(tab).length ? workset(tab) : [key];
  const n = keys.length;
  const single = n === 1;
  const k0 = keys[0];

  if (tab === "rec") {
    const m = (S.models || []).find(x => x.key === k0);
    const items = single ? [
      { label: `▶  Start Recording  ${m.name}`,
        action: () => confirmCrossSiteRec(keys, () => recKeys(keys, true)) },
      { label: "⏹  Stop Recording", action: () => recKeys(keys, false) },
      m.site === "chaturbate"
        ? { label: "🎥  Browser Record", action: () => browserRec(keys) } : null,
      { label: `${m.auto ? "☑" : "☐"}  Auto-Record`, action: () => API.toggle_auto(keys) },
      { label: `${m.nonstop ? "☑" : "☐"}  Non-stop`, action: () => toggleNonstop(keys) },
      { label: `🎞  Max Quality  (${m.q ? m.q + "p" : "Default"})`, sub: qualitySub(keys, m.q) },
      "hr",
      m.saved
        ? { label: "✕  Remove from Saved Models",
            action: () => confirmRemoveSaved([`saved:${k0}`]) }
        : { label: "⭐  Add to Saved Models", action: () => API.add_saved(keys) },
      { label: "▶  Preview", action: () => doPreview(m.name, m.site) },
      { label: "▶  Add to Player", action: () => addPlayerTile(m.name, m.site) },
      { label: "⭐  Set Rank", sub: rankSub(keys, false) },
      { label: "🔗  Edit Links…", action: () => openLinkEditor(k0) },
      m.vip ? { label: "🌟  Remove from VIP List", action: () => vipRefresh(() => API.vip_remove(keys)) }
            : { label: "🌟  Add to VIP List", action: () => vipRefresh(() => API.vip_add(keys)) },
      "hr",
      { label: "🔗  Copy Model URL", action: () => API.copy_urls(keys, false, false) },
      { label: "🌐  Open in Browser", action: () => openBrowser(keys, false, false) },
      { label: "🌐  Open in Browser (choose…)", action: () => openBrowser(keys, false, true) },
      { label: "📁  Open Output Folder", action: () => API.open_output_folder() },
      "hr",
      { label: "✕  Remove Model", danger: true,
        action: () => API.remove(keys) },
      ...checkHelpers(tab),
    ] : [
      { label: `▶  Start Recording  (${n} selected)`,
        action: () => confirmCrossSiteRec(keys, () => recKeys(keys, true)) },
      { label: `⏹  Stop Recording  (${n} selected)`, action: () => recKeys(keys, false) },
      keys.some(k => k.startsWith("chaturbate:"))
        ? { label: `🎥  Browser Record  (${n} selected)`, action: () => browserRec(keys) } : null,
      { label: `☑  Toggle AUTO  (${n} selected)`, action: () => API.toggle_auto(keys) },
      { label: `∞  Toggle Non-stop  (${n} selected)`, action: () => toggleNonstop(keys) },
      { label: `🎞  Max Quality  (${n} selected)`, sub: qualitySub(keys, null) },
      { label: `⭐  Set Rank  (${n} selected)`, sub: rankSub(keys, false) },
      { label: `🌟  Add to VIP List  (${n})`, action: () => vipRefresh(() => API.vip_add(keys)) },
      { label: `🌟  Remove from VIP List  (${n})`, action: () => vipRefresh(() => API.vip_remove(keys)) },
      { label: `▶  Add to Player  (${n})`, action: () => addPlayerTilesBulk(
          keys.map(k => (S.models || []).find(x => x.key === k))
              .filter(Boolean)
              .map(mm => ({ name: mm.name, site: mm.site }))) },
      "hr",
      { label: `🌐  Open in Browser  (${n})`, action: () => openBrowser(keys, false, false) },
      { label: `🌐  Open in Browser (choose…)  (${n})`, action: () => openBrowser(keys, false, true) },
      { label: `📋  Copy as OneTab List  (${n})`, action: () => API.copy_urls(keys, false, true) },
      { label: "📁  Open Output Folder", action: () => API.open_output_folder() },
      "hr",
      { label: `✕  Remove  (${n})`, danger: true,
        action: () => modal("Remove models", `Remove ${n} model(s) from the Recorder?`,
                            "Remove", () => API.remove(keys)) },
      ...checkHelpers(tab),
    ];
    showMenu(items, e.clientX, e.clientY);
  } else {
    const it = savedCache.items.find(x => x.sid === k0) || { name: "?", site: "?" };
    const st0 = (S.saved_status || {})[k0];
    const liveNow = st0 && (st0[0] === "online" || st0[0] === "recording");
    const items = single ? [
      { label: `＋  Add to Recorder  ${it.name}`,
        action: () => { warnCrossSiteKeys(keys); API.saved_to_recorder(keys); } },
      liveNow ? { label: "▶  Add to Recorder & Start Recording",
                  action: () => confirmCrossSiteRec(keys, () => API.saved_record(keys)) } : null,
      ...savedRecAutoItems(keys, ""),
      { label: "▶  Preview", action: () => doPreview(it.name, it.site) },
      { label: "▶  Add to Player", action: () => addPlayerTile(it.name, it.site) },
      liveNow && it.site === "chaturbate"
        ? { label: "🎥  Browser Record", action: () => browserRec(keys) } : null,
      "hr",
      { label: "🔗  Copy Model URL", action: () => API.copy_urls(keys, true, false) },
      { label: "🌐  Open in Browser", action: () => openBrowser(keys, true, false) },
      { label: "🌐  Open in Browser (choose…)", action: () => openBrowser(keys, true, true) },
      { label: "⭐  Set Rank", sub: rankSub(keys, true) },
      { label: "🔗  Edit Links…", action: () => openLinkEditor(k0) },
      it.vip ? { label: "🌟  Remove from VIP List", action: () => vipRefresh(() => API.vip_remove(keys)) }
             : { label: "🌟  Add to VIP List", action: () => vipRefresh(() => API.vip_add(keys)) },
      "hr",
      { label: "✕  Remove from Saved Models", danger: true,
        action: () => confirmRemoveSaved(keys) },
      ...checkHelpers(tab),
    ] : [
      { label: `＋  Add to Recorder  (${n})`,
        action: () => { warnCrossSiteKeys(keys); API.saved_to_recorder(keys); } },
      ...savedRecAutoItems(keys, `  (${n})`),
      { label: `⭐  Set Rank  (${n})`, sub: rankSub(keys, true) },
      { label: `🌟  Add to VIP List  (${n})`, action: () => vipRefresh(() => API.vip_add(keys)) },
      { label: `🌟  Remove from VIP List  (${n})`, action: () => vipRefresh(() => API.vip_remove(keys)) },
      { label: `▶  Add to Player  (${n})`, action: () => {
          addPlayerTilesBulk(keys.map(k => savedCache.items.find(x => x.sid === k))
            .filter(Boolean)
            .map(it => ({ name: it.name, site: it.site })));
        } },
      keys.some(k => k.startsWith("saved:chaturbate:"))
        ? { label: `🎥  Browser Record  (${n})`, action: () => browserRec(keys) } : null,
      "hr",
      { label: `🌐  Open in Browser  (${n})`, action: () => openBrowser(keys, true, false) },
      { label: `🌐  Open in Browser (choose…)  (${n})`, action: () => openBrowser(keys, true, true) },
      { label: `📋  Copy as OneTab List  (${n})`, action: () => API.copy_urls(keys, true, true) },
      "hr",
      { label: `✕  Remove from Saved  (${n})`, danger: true,
        action: () => confirmRemoveSaved(keys) },
      ...checkHelpers(tab),
    ];
    showMenu(items, e.clientX, e.clientY);
  }
});

/* ══ browser picker ══ */
async function openBrowser(keys, saved, forceChoose) {
  if (keys.length > 10) {
    modal("Open in Browser", `Open ${keys.length} tabs in your browser?`, "Open",
          () => openBrowser2(keys, saved, forceChoose));
    return;
  }
  openBrowser2(keys, saved, forceChoose);
}
async function openBrowser2(keys, saved, forceChoose) {
  if (!forceChoose) {
    const r = await API.open_browser(keys, saved);
    if (!r.choose) return;
  }
  const b = await API.browsers();
  let list = `<label class="toggle-row"><input type="radio" name="bp" value="system" checked> System default</label>`;
  for (const br of b.browsers)
    list += `<label class="toggle-row"><input type="radio" name="bp" value="${esc(br.path)}"> ${esc(br.name)}</label>`;
  $("bpick-list").innerHTML = list;
  $("bpick-remember").classList.remove("on");
  $("bpick").hidden = false;
  $("bpick-ok").onclick = () => {
    const target = document.querySelector('input[name="bp"]:checked').value;
    const remember = $("bpick-remember").classList.contains("on");
    $("bpick").hidden = true;
    // "Remember my choice" is honored in BOTH flows — it used to be
    // silently ignored when the picker was opened via "(choose…)".
    API.open_browser(keys, saved, target, remember);
  };
  $("bpick-cancel").onclick = () => { $("bpick").hidden = true; };
}
// bpick-remember toggles via the shared label.toggle-row handler above.

/* ══ preview ══ */
let hls = null;
let previewModel = null;   // {name, site} while the embedded overlay is open
async function doPreview(name, site) {
  toast(`● Opening preview for ${name} (${site}) — resolving the stream…`);
  const r = await API.preview(name, site);
  if (!r.ok) { toast(r.error || "Preview failed.", true); return; }
  if (r.mode === "external") { toast(`Preview: ${r.player} window opened.`); return; }
  const video = $("player-video");
  $("player-title").textContent = `▶ ${r.title}`;
  previewModel = { name, site };
  patchPreviewControls();
  $("player").hidden = false;
  if (window.Hls && Hls.isSupported()) {
    if (hls) hls.destroy();
    hls = new Hls({ liveDurationInfinity: true });
    hls.loadSource(r.url);
    hls.attachMedia(video);
    hls.on(Hls.Events.ERROR, (_e, data) => {
      if (data.fatal) { toast("Preview playback error.", true); closePlayer(); }
    });
  } else {
    video.src = r.url;   // native HLS fallback (not on Windows, but harmless)
  }
}
function closePlayer() {
  if (hls) { hls.destroy(); hls = null; }
  previewModel = null;
  const v = $("player-video");
  v.pause();
  v.removeAttribute("src");
  v.load();
  $("player").hidden = true;
}
$("player-close").addEventListener("click", closePlayer);

// ── Start/Stop recording from the preview overlay ──
// Start via saved_record (adds the model to the Recorder if it isn't there
// yet, then records); Stop hits the engine directly.
function recControl(name, site, start) {
  if (start) {
    confirmCrossSiteRec([`${site}:${name}`],
                        () => API.saved_record([`saved:${site}:${name}`]));
  } else API.record([`${site}:${name}`], false);
}

// Live status of a model by name/site, checking both the Recorder engine
// and the Saved-Models scanner (same logic tiles use).
function statusOfNameSite(name, site) {
  return statusOfTile({ key: `${site}:${name}`, name, site });
}

// Resolve a model's rank + the key set_rank() should use, checking both the
// Recorder engine (S.models) and Saved Models (savedCache.items) — same
// dual-lookup idiom as statusOfTile, since a previewed/tiled model might
// only be tracked in one of the two. Shared by the preview overlay and
// theater tile star widgets.
function rankInfoFor(name, site) {
  const key = `${site}:${name}`;
  const m = modelByKey(key);
  if (m) return { key, rank: m.rank };
  const it = savedCache.items.find(x =>
    x.site === site && x.name.toLowerCase() === name.toLowerCase());
  return { key: `saved:${site}:${name.toLowerCase()}`, rank: it ? it.rank : 0 };
}

// Called from doPreview and every tick — keeps the overlay's status badge,
// REC/Stop buttons, and rank stars in sync while it's open.
function patchPreviewControls() {
  if (!previewModel) return;
  const st = statusOfNameSite(previewModel.name, previewModel.site);
  const { key: rkey, rank } = rankInfoFor(previewModel.name, previewModel.site);
  const starsEl = $("player-stars");
  starsEl.dataset.stars = rkey;
  if (starsEl.dataset.rank !== String(rank)) {
    starsEl.dataset.rank = rank;
    starsEl.innerHTML = starsHtml(rank);
  }
  const badge = $("player-status");
  badge.hidden = false;
  if (badge._st !== st) {
    badge._st = st;
    badge.className = `st ${st}`;
    badge.querySelector(".st-txt").textContent = STATUS_TXT[st];
  }
  const brecOn = previewModel && previewModel.site === "chaturbate"
                 && brecLive.has(String(previewModel.name).toLowerCase());
  $("player-rec").disabled = st !== "online" || brecOn;
  $("player-stop").disabled = st !== "recording" && !brecOn;
}
$("player-rec").addEventListener("click", () => {
  if (previewModel) recControl(previewModel.name, previewModel.site, true);
});
$("player-stop").addEventListener("click", () => {
  if (previewModel) recControl(previewModel.name, previewModel.site, false);
});

/* ══ Player tab (grid + theater preview) ══
   Every open tile streams live (muted) at once, in either layout — up to
   playerMaxTiles concurrent HLS connections. That's the real bandwidth/CPU
   cost of opening more tiles; the Settings cap exists to bound it.
   Tiles start streaming the moment they're added. Tiles that are not
   visible (other tab, scrolled away, filtered out) pause loading after ~3 s
   and resume at the live edge when shown — the hls instance is kept. */
let playerTiles = [];           // [{id, key, name, site}], insertion order = grid order
let playerHls = new Map();      // tileId -> Hls instance (or {destroy,media} stub)
let playerLayout = "grid";      // "grid" | "theater"
let playerStripPos = "bottom";  // "bottom" | "side"
let playerActiveId = null;      // tileId centered in theater mode
let playerTileSeq = 0;
let playerTabLoaded = false;
let playerPickerList = [];
// Status/Rank filters for the whole Player tab — same semantics as
// statusFilter/rankFilter on the Recorder/Saved tabs. ONE state drives both
// the open tiles (non-matching tiles are hidden, never closed) and the
// "+ Add Tile" picker list, so what you filter is what you see and what you
// can add. Tab-persistent: it survives closing/reopening the picker.
const playerFilter = { status: new Set(), rank: 0 };
if (filtersRestored && filtersRestored.player) {
  const f = filtersRestored.player;
  if (Array.isArray(f.status)) f.status.forEach(v => playerFilter.status.add(String(v)));
  if (Number.isInteger(f.rank)) playerFilter.rank = f.rank;
}
let playerPending = new Set();       // tileIds with an in-flight preview_embedded() call
let playerCooldownUntil = new Map(); // tileId -> ms timestamp; skip auto-retry until then
let playerTileErr = new Map();       // tileId -> short error text shown on the tile

const PLAYER_RETRY_MS = 30000;  // wait between attempts for a tile that failed
const PLAYER_HIDE_PAUSE_MS = 3000;  // not-visible this long → stop loading the tile
const PLAYER_STALE_MS = 20000;      // paused longer than this → stream URL is stale, re-resolve
const PLAYER_START_SLOTS = 4;       // max tiles in the resolve/attach phase at once

// Player tile quality cap (pixel height; 0 = Max). Mirrors the persisted
// server-side `player_quality` setting; recordings are unaffected by it.
let playerQuality = 0;
function playerQualityLabel(q) { return q ? `${q}p` : "Max"; }
function syncPlayerQualityUI() {
  const sel = $("player-quality");
  if (sel) sel.value = String(playerQuality);
}
// Adopt the persisted value from a get_settings() result; if it differs from
// what tiles already started with (settings arrived late), reload them.
function adoptPlayerQuality(s) {
  const q = Number(s && s.player_quality) || 0;
  if (q === playerQuality) return;
  playerQuality = q;
  syncPlayerQualityUI();
  restartPlayerTiles();
}
// Reload every playing tile (through the start gate) so it picks up the
// current playerQuality.
function restartPlayerTiles() {
  const ids = [...playerHls.keys()];
  for (const id of ids) stopTilePlayback(id);
  if (!ids.length) return;
  playerCooldownUntil.clear();
  for (const id of ids) playTile(id, { silent: true });
}

// Start gate: at most PLAYER_START_SLOTS tiles resolve/attach at once, the
// rest queue FIFO. A lone tile acquires a free slot immediately (no delay).
let playerStartActive = 0;
const playerStartQueue = [];
function acquireStartSlot() {
  if (playerStartActive < PLAYER_START_SLOTS) { playerStartActive++; return Promise.resolve(); }
  return new Promise(res => playerStartQueue.push(res));
}
function releaseStartSlot() {
  const next = playerStartQueue.shift();
  if (next) next();            // slot handed straight to the next waiter
  else playerStartActive--;
}

// Visibility pausing: a tile that is off-screen (other tab, scrolled away,
// filtered out, window hidden) stops loading after PLAYER_HIDE_PAUSE_MS and
// resumes at the live edge when shown. The hls instance and element stay.
let playerTileInView = new Map();   // tileId -> last IntersectionObserver verdict
let playerVisTimers = new Map();    // tileId -> pending "pause" timeout
let playerVisPaused = new Map();    // tileId -> ms timestamp it was paused by this mechanism
let playerObserved = new Map();     // tileId -> element currently observed
const playerIO = ("IntersectionObserver" in window)
  ? new IntersectionObserver((entries) => {
      for (const e of entries) {
        const id = Number(e.target.dataset.tile);
        if (!playerHls.has(id)) continue;
        playerTileInView.set(id, e.isIntersecting);
        tileVisCheck(id);
      }
    }, { threshold: 0 })
  : null;

function tileShouldRun(id) {
  return playerTileInView.get(id) !== false && document.visibilityState === "visible";
}
function watchTileVisibility(id) {
  if (!playerIO) return;
  const el = playerTileEls.get(id);
  const old = playerObserved.get(id);
  if (!el || old === el) return;
  if (old) playerIO.unobserve(old);
  playerIO.observe(el);
  playerObserved.set(id, el);
}
function unwatchTileVisibility(id) {
  const old = playerObserved.get(id);
  if (old && playerIO) playerIO.unobserve(old);
  playerObserved.delete(id);
  playerTileInView.delete(id);
  const tm = playerVisTimers.get(id);
  if (tm) clearTimeout(tm);
  playerVisTimers.delete(id);
  playerVisPaused.delete(id);
}
function tileVisCheck(id) {
  if (!playerHls.has(id)) return;
  const timer = playerVisTimers.get(id);
  if (tileShouldRun(id)) {
    if (timer) { clearTimeout(timer); playerVisTimers.delete(id); }
    if (playerVisPaused.has(id)) resumeTileLoad(id);
  } else if (!timer && !playerVisPaused.has(id)) {
    playerVisTimers.set(id, setTimeout(() => {
      playerVisTimers.delete(id);
      if (!tileShouldRun(id)) pauseTileLoad(id);
    }, PLAYER_HIDE_PAUSE_MS));
  }
}
function pauseTileLoad(id) {
  const inst = playerHls.get(id);
  if (!inst || playerVisPaused.has(id)) return;
  const el = document.querySelector(`[data-tile="${id}"] .tile-video`);
  if (inst.stopLoad) { try { inst.stopLoad(); } catch (_) {} }
  if (el) el.pause();
  playerVisPaused.set(id, Date.now());
  const t = findPlayerTile(id);
  plog(`tile ${t ? t.name : id}: paused (not visible)`);
}
function resumeTileLoad(id) {
  const pausedAt = playerVisPaused.get(id);
  playerVisPaused.delete(id);
  const inst = playerHls.get(id);
  if (!inst) return;
  // After a long pause (window minimized / behind another app) the stream's
  // playlist URLs have expired — resuming them only 404s into a fatal error
  // and the 30 s retry cooldown. Re-resolve a fresh stream instead.
  if (pausedAt && Date.now() - pausedAt > PLAYER_STALE_MS) {
    const t = findPlayerTile(id);
    plog(`tile ${t ? t.name : id}: paused too long — reloading stream`);
    stopTilePlayback(id);
    playerCooldownUntil.delete(id);
    playTile(id, { silent: true });
    return;
  }
  const el = document.querySelector(`[data-tile="${id}"] .tile-video`);
  if (inst.startLoad) { try { inst.startLoad(-1); } catch (_) {} }   // -1 = live edge
  const t = findPlayerTile(id);
  if (el) tilePlay(el, t ? t.name : id);
  plog(`tile ${t ? t.name : id}: resumed`);
}
document.addEventListener("visibilitychange", () => {
  // Window shown again → retry failed tiles now (like re-opening the tab),
  // rather than leaving them on "retrying…" until their cooldown runs out.
  if (document.visibilityState === "visible") playerCooldownUntil.clear();
  for (const id of [...playerHls.keys()]) tileVisCheck(id);
});

// Playback diagnostics land in the Activity Log ("[ui] …") — in-page media
// failures are otherwise completely invisible from outside the WebView.
function plog(msg) { try { API.client_log(msg); } catch (_) {} }

// An immediate play() can lose the race against hls.js's own media load
// ("AbortError: interrupted by a new load request") and the video then sits
// paused forever. Try now AND once more when the element reports canplay.
function tilePlay(el, name) {
  const attempt = () => el.play().catch((e) =>
    plog(`tile ${name}: play() rejected — ${e && e.name}: ${e && e.message}`));
  el.addEventListener("canplay", attempt, { once: true });
  attempt();
}

function setTileError(tileId, msg) {
  playerTileErr.set(tileId, msg);
  const el = document.querySelector(`[data-tile="${tileId}"] .tile-err`);
  if (el) { el.textContent = msg; el.hidden = false; }
}
function clearTileError(tileId) {
  playerTileErr.delete(tileId);
  const el = document.querySelector(`[data-tile="${tileId}"] .tile-err`);
  if (el) el.hidden = true;
}

function tileKey(name, site) { return `${site}:${name}`; }
function findPlayerTile(id) { return playerTiles.find(t => t.id === id); }
function statusOfKey(key) {
  const m = modelByKey(key);
  return m ? m.status : "offline";
}

// Like statusOfKey, but also checks Saved Models' live status — needed for
// Player tiles added from Saved Models, which aren't tracked in S.models.
function statusOfTile(t) {
  const st = statusOfKey(t.key);
  if (st !== "offline") return st;
  const sv = S && S.saved_status && S.saved_status[`saved:${t.site}:${t.name.toLowerCase()}`];
  return sv ? sv[0] : "offline";
}

function loadPlayerTab() {
  if (playerTabLoaded) return;
  playerTabLoaded = true;
  plog("player tab opened (diagnostics active)");
  if (!settingsLoaded) API.get_settings().then(s => {
    playerMaxTiles = s.max_player_tiles;
    adoptPlayerQuality(s);
    renderPlayerTab();
  });
}

// REC/Stop buttons are in every tile's markup but only displayed (via CSS)
// on the big theater tile — identical markup lets tiles MOVE between the
// grid / theater containers without being rebuilt, so playback survives.
const nsTip = (am) => am ? "Non-stop: only stopping this model on its own ends its recording"
                         : "Add to Recorder to enable Non-stop";
function tileHtml(t) {
  const st = statusOfTile(t);
  const playing = playerHls.has(t.id);
  const { key: rkey, rank } = rankInfoFor(t.name, t.site);
  // AUTO switch is only live when the model is in the Recorder (set_auto
  // refuses otherwise) — "na" renders it dimmed with a hint instead.
  // Recorder keys are always lowercase; tile keys may keep Saved-list case.
  const am = modelByKey(t.key.toLowerCase());
  return `
    <div class="tile" data-tile="${t.id}">
      <div class="tile-media">
        <video class="tile-video" autoplay muted playsinline></video>
        <div class="tile-poster"${playing ? " hidden" : ""}>${esc((t.name[0] || "?").toUpperCase())}</div>
        <div class="tile-err"${playerTileErr.has(t.id) ? "" : " hidden"}>${esc(playerTileErr.get(t.id) || "")}</div>
        <button class="tile-close" title="Close tile" data-tile-close="${t.id}">✕</button>
      </div>
      <div class="tile-info">
        <span class="tile-name">${esc(t.name)}</span>
        <span class="tile-lnk">${lnkHtml(akaOf(t.name, t.site), st)}</span>
        <span class="tile-star stars" data-stars="${esc(rkey)}" data-rank="${rank}">${starsHtml(rank)}</span>
        <span class="tile-site">${SITE_LABEL[t.site] || t.site}</span>
        <button class="btn rec tile-recbtn" data-tile-rec="${t.id}"${st === "online" ? "" : " disabled"}>▶ REC</button>
        <button class="btn tile-stopbtn" data-tile-stop="${t.id}"${st === "recording" ? "" : " disabled"}>⏹ Stop</button>
        <label class="tile-auto${am ? "" : " na"}" title="${am ? "Auto-record when online" : "Add to Recorder to enable Auto-Record"}"><span class="switch${am && am.auto ? " on" : ""}"${am ? ` data-auto="${esc(t.key.toLowerCase())}"` : ""}></span>AUTO</label>
        <label class="tile-auto tile-ns${am ? "" : " na"}" title="${nsTip(am)}"><span class="switch ns${am && am.nonstop ? " on" : ""}"${am ? ` data-nonstop="${esc(t.key.toLowerCase())}"` : ""}></span><span class="ns-txt">NON-STOP</span></label>
        ${stHtml(t.site, t.name, st)}
      </div>
      <div class="tile-actions" data-phase2-slot></div>
    </div>`;
}

// tileId -> live DOM element; elements are created once and MOVED between
// containers on layout/active changes instead of re-rendered, so <video>
// playback continues without the rebuffer "blackout".
let playerTileEls = new Map();
function ensureTileEl(t) {
  let el = playerTileEls.get(t.id);
  if (!el) {
    const tmp = document.createElement("div");
    tmp.innerHTML = tileHtml(t);
    el = tmp.firstElementChild;
    playerTileEls.set(t.id, el);
  }
  return el;
}

// Text of #player-empty in index.html — restored whenever the Player is
// genuinely empty (the same element doubles as the "filtered out" notice).
const PLAYER_EMPTY_TXT = $("player-empty") ? $("player-empty").textContent : "";

function playerFilterActive() {
  return playerFilter.status.size > 0 || playerFilter.rank !== 0;
}

// Does this tile pass the toolbar Status/Rank filters? Rank comes from
// rankInfoFor (S.models alone misses tiles added from Saved Models).
// `sticky` is used by the per-tick pass: "checking" is a transient poll
// state, so a tile mid-check keeps whatever visibility it already had
// instead of blinking out and back every cycle.
function tileMatchesFilter(t, opts) {
  const sf = playerFilter.status, rf = playerFilter.rank;
  const st = statusOfTile(t);
  if (st === "checking" && sf.size && !sf.has("checking") && opts && opts.sticky) {
    const prev = playerTileEls.get(t.id);
    if (prev) return !prev.classList.contains("is-filtered");
  }
  return sfMatch(sf, t.site, t.name, st)
    && rankMatch(rankInfoFor(t.name, t.site).rank, rf);
}

// Hide/show open tiles to match the filters and refresh the count + empty
// state. Hidden tiles are only display:none — they stay in the DOM and KEEP
// streaming, so clearing the filter brings them back instantly with no
// reload (removing or re-parenting them would pause their <video>).
// Returns the list of tiles currently visible.
function applyPlayerTileFilter(opts) {
  if (!$("player-stage")) return [];
  const vis = [];
  for (const t of playerTiles) {
    const ok = tileMatchesFilter(t, opts);
    const el = playerTileEls.get(t.id);
    if (el) {
      const was = el.classList.contains("is-filtered");
      el.classList.toggle("is-filtered", !ok);
      // A tile un-hidden by this pass alone (e.g. its rank changed while a
      // Rank filter hid it) never goes through reattachPlayerPlayback, and
      // display:none can leave its <video> paused — nudge it. play() on an
      // already-playing element is a no-op.
      if (was && ok && playerHls.has(t.id)) {
        const v = el.querySelector(".tile-video");
        if (v) v.play().catch(() => {});
      }
    }
    if (ok) vis.push(t);
  }
  const act = playerFilterActive();
  setTxtId("player-count", `${playerTiles.length} / ${playerMaxTiles} tiles`
    + (act ? ` · ${vis.length} shown` : ""));
  const empty = $("player-empty");
  setTxtId("player-empty", playerTiles.length === 0
    ? PLAYER_EMPTY_TXT
    : "No open tiles match the Status / Rank filters. Tiles are only hidden — clear the filters to bring them back.");
  empty.hidden = vis.length > 0;
  $("player-stage").hidden = vis.length === 0;
  return vis;
}

function renderPlayerTab() {
  if (!$("player-stage")) return;
  // Reconcile, don't rebuild: each tile has ONE persistent element that is
  // moved into the right container. A tile can only exist in one place, so
  // there are never stale duplicates, and moving keeps videos playing.
  for (const [id, el] of playerTileEls) {
    if (!findPlayerTile(id)) { el.remove(); playerTileEls.delete(id); }
  }
  if (playerLayout === "grid") {
    $("player-grid").hidden = false;
    $("player-theater").hidden = true;
    // appendChild on an element already in place still re-inserts it, which
    // pauses its <video> — skip tiles that are already parented to the grid
    // (tiles are only ever appended in insertion order, so order holds).
    for (const t of playerTiles) {
      const el = ensureTileEl(t);
      if (el.parentElement !== $("player-grid")) $("player-grid").appendChild(el);
    }
  } else {
    $("player-grid").hidden = true;
    $("player-theater").hidden = false;
    // Never centre a tile the filters hide — promote the first visible one.
    const cur = findPlayerTile(playerActiveId);
    const active = (cur && tileMatchesFilter(cur) ? cur : null)
      || playerTiles.find(t => tileMatchesFilter(t)) || playerTiles[0] || null;
    playerActiveId = active ? active.id : null;
    if (active) $("theater-active").appendChild(ensureTileEl(active));
    for (const t of playerTiles) {
      if (!active || t.id !== active.id) $("theater-strip").appendChild(ensureTileEl(t));
    }
  }
  // Native player controls only on the big theater tile.
  for (const [id, el] of playerTileEls) {
    const v = el.querySelector(".tile-video");
    if (v) v.controls = (playerLayout === "theater" && id === playerActiveId);
  }
  applyPlayerTileFilter();
  reattachPlayerPlayback();
}

// Structural re-renders replace tile DOM nodes; re-point any live Hls
// instance at its (possibly new) <video> element instead of restarting it.
// hls.js requires an explicit detach before re-attaching a new element.
function reattachPlayerPlayback() {
  for (const [tileId, inst] of playerHls) {
    const el = document.querySelector(`[data-tile="${tileId}"] .tile-video`);
    if (!el) continue;
    watchTileVisibility(tileId);
    const vp = playerVisPaused.has(tileId);   // visibility-paused: stay paused
    if (inst.media !== el) {
      if (inst.attachMedia) {
        try { inst.detachMedia(); } catch (_) {}
        inst.attachMedia(el);
      } else {
        el.src = inst.media ? inst.media.src : "";
        inst.media = el;
      }
      const t = findPlayerTile(tileId);
      if (!vp) tilePlay(el, t ? t.name : tileId);
    } else if (el.paused && !vp) {
      // Moving an element in the DOM pauses its <video>; just resume.
      el.play().catch(() => {});
    }
    const poster = document.querySelector(`[data-tile="${tileId}"] .tile-poster`);
    if (poster) poster.hidden = true;
  }
}

// Called every tick — patches status badges, and starts/stops per-tile
// playback as models go online/offline. Never touches a <video> element
// that's already correctly playing, so an active stream isn't interrupted.
function patchPlayerStatuses() {
  const showing = activeTab === "player";
  for (const t of playerTiles) {
    const st = statusOfTile(t);
    // DOM patching only while the Player tab is showing (the tab-click handler
    // calls this on switch, so it is fresh immediately); each tile is skipped
    // unless its inputs changed. Playback start/stop below always runs.
    const tel = showing ? playerTileEls.get(t.id) : null;
    if (tel && tel.isConnected) {
      const { key: rkey, rank } = rankInfoFor(t.name, t.site);
      const am = modelByKey(t.key.toLowerCase());
      const want = lnkHtml(akaOf(t.name, t.site), st);
      const stv = stView(t.site, t.name, st);
      const psig = `${st}|${stv.txt}|${rkey}|${rank}|${am ? (am.auto ? 2 : 1) : 0}|${am && am.nonstop ? 1 : 0}|${want}`;
      if (tel._ps !== psig) {
        tel._ps = psig;
        const el = tel.querySelector(".st");
        if (el) {
          el.className = `st ${stv.cls}`;
          el.querySelector(".st-txt").textContent = stv.txt;
        }
        const recBtn = tel.querySelector(`[data-tile-rec="${t.id}"]`);
        if (recBtn) recBtn.disabled = st !== "online";
        const stopBtn = tel.querySelector(`[data-tile-stop="${t.id}"]`);
        if (stopBtn) stopBtn.disabled = st !== "recording";
        const starEl = tel.querySelector(".tile-star");
        if (starEl) {
          starEl.dataset.stars = rkey;
          if (starEl.dataset.rank !== String(rank)) {
            starEl.dataset.rank = rank;
            starEl.innerHTML = starsHtml(rank);
          }
        }
        // 🔗 cross-site marker (dataset caches the last-set html so the node —
        // and any open tooltip — is only replaced when the state changes)
        const lnkEl = tel.querySelector(".tile-lnk");
        if (lnkEl && lnkEl.dataset.h !== want) { lnkEl.dataset.h = want; lnkEl.innerHTML = want; }
        // AUTO switch (theater tile): follows Recorder membership + auto state
        const autoEl = tel.querySelector(".tile-auto");
        if (autoEl) {
          const sw = autoEl.querySelector(".switch");
          sw.classList.toggle("on", !!(am && am.auto));
          autoEl.classList.toggle("na", !am);
          autoEl.title = am ? "Auto-record when online"
                            : "Add to Recorder to enable Auto-Record";
          if (am) sw.dataset.auto = t.key.toLowerCase();
          else delete sw.dataset.auto;
        }
        const nsEl = tel.querySelector(".tile-ns");
        if (nsEl) {
          const sw = nsEl.querySelector(".switch");
          sw.classList.toggle("on", !!(am && am.nonstop));
          nsEl.classList.toggle("na", !am);
          nsEl.title = nsTip(am);
          if (am) sw.dataset.nonstop = t.key.toLowerCase();
          else delete sw.dataset.nonstop;
        }
      }
    }
    // "checking" is a transient recorder-poll state, not a real status change
    // — reacting to it stopped live playback every poll cycle.
    if (st === "checking") continue;
    const live = st === "online" || st === "recording";
    // Auto-(re)start playback even while another tab is in front — tiles
    // stream continuously so returning to the Player never reloads them.
    if (live && !playerHls.has(t.id)) playTile(t.id, { silent: true });
    else if (!live && playerHls.has(t.id)) stopTilePlayback(t.id);
  }
  // Statuses just moved — re-apply the toolbar filters so tiles appear and
  // disappear as models go online/offline (visibility only; nothing is
  // closed and nothing stops streaming).
  const vis = applyPlayerTileFilter({ sticky: true });
  // Structural work only when the centred theater tile itself got hidden.
  if (playerLayout === "theater" && vis.length
      && !vis.some(t => t.id === playerActiveId)) {
    playerActiveId = vis[0].id;
    renderPlayerTab();
  }
}

function stopAllPlayerPlayback() {
  for (const tileId of [...playerHls.keys()]) stopTilePlayback(tileId);
}

// Plays a tile without disturbing any other tile's stream — the Player
// tab runs every open tile live (muted) at once. opts.silent suppresses
// toasts, used for the automatic per-tick play/retry pass so a model
// that's briefly unavailable doesn't spam the user every second.
async function playTile(tileId, opts = {}) {
  const t = findPlayerTile(tileId);
  if (!t || playerHls.has(tileId) || playerPending.has(tileId)) return;
  const cd = playerCooldownUntil.get(tileId);
  if (cd && Date.now() < cd) return;
  playerPending.add(tileId);
  let r, q;
  await acquireStartSlot();   // start gate: ≤ PLAYER_START_SLOTS resolving at once
  try {
    if (!findPlayerTile(tileId)) return;   // tile closed while queued
    q = playerQuality;   // read after the gate so queued tiles use the latest
    // The bridge call can take a while (Stripchat resolution makes several
    // upstream requests); the race keeps a wedged call from pinning the tile
    // in "pending" forever, which would permanently stop retries.
    r = await Promise.race([
      API.preview_embedded(t.name, t.site, q),
      new Promise((_, rej) => setTimeout(() => rej(new Error("timed out")), 60000)),
    ]);
  } catch (e) {
    playerCooldownUntil.set(tileId, Date.now() + PLAYER_RETRY_MS);
    setTileError(tileId, "preview error — retrying…");
    try { API.client_log(`Player tile ${t.name} (${t.site}): bridge call failed — ${e && e.message}`); } catch (_) {}
    return;
  } finally {
    releaseStartSlot();
    playerPending.delete(tileId);
  }
  if (!findPlayerTile(tileId)) return;   // tile closed while awaiting
  // Quality changed while this resolve was in flight — redo at the new one.
  if (r.ok && q !== playerQuality) return playTile(tileId, opts);
  if (!r.ok) {
    // Chaturbate paused by its guard: wait longer (no network is used while
    // paused, so ≤ 60 s keeps "Resume now" responsive) and don't toast —
    // every open tile would.
    const wait = r.paused_ms ? Math.min(Math.max(r.paused_ms, PLAYER_RETRY_MS), 60000) : PLAYER_RETRY_MS;
    playerCooldownUntil.set(tileId, Date.now() + wait);
    setTileError(tileId, r.tile_msg || "no public stream — retrying…");
    if (!opts.silent && !r.paused_ms) toast(r.error || "Preview failed.", true);
    return;
  }
  playerCooldownUntil.delete(tileId);
  clearTileError(tileId);
  if (r.mode === "external") { toast(`Preview: ${r.player} window opened.`); return; }
  const el = document.querySelector(`[data-tile="${tileId}"] .tile-video`);
  if (!el) { plog(`tile ${t.name}: no <video> element found (layout=${playerLayout})`); return; }
  let inst;
  if (window.Hls && Hls.isSupported()) {
    plog(`tile ${t.name}: url ok — attaching hls.js`);
    // Tight retry budget: a stream that doesn't play should fail fast and
    // fall back to the 30 s retry cycle, not grind for a minute in silence.
    inst = new Hls({
      liveDurationInfinity: true,
      // Tiles are tiny — keep buffers shallow so many tiles stay cheap.
      maxBufferLength: 10, maxMaxBufferLength: 15, backBufferLength: 5,
      manifestLoadingMaxRetry: 2, levelLoadingMaxRetry: 2, fragLoadingMaxRetry: 2,
      manifestLoadingRetryDelay: 1000, levelLoadingRetryDelay: 1000, fragLoadingRetryDelay: 1000,
    });
    inst.loadSource(r.url);
    inst.attachMedia(el);
    inst.once(Hls.Events.MANIFEST_PARSED, () => plog(`tile ${t.name}: manifest parsed`));
    inst.once(Hls.Events.FRAG_BUFFERED, () => plog(`tile ${t.name}: first fragment buffered`));
    el.addEventListener("playing", () => {
      plog(`tile ${t.name}: video playing ✓`);
      // 5 s later, report decode + layout facts: separates "not playing"
      // from "playing but not painting" without needing devtools.
      setTimeout(() => {
        const rc = el.getBoundingClientRect();
        plog(`tile ${t.name}: t=${el.currentTime.toFixed(1)}s decoded=${el.videoWidth}x${el.videoHeight} ` +
             `paused=${el.paused} rect=${Math.round(rc.width)}x${Math.round(rc.height)}@${Math.round(rc.x)},${Math.round(rc.y)} ` +
             `inDoc=${document.contains(el)}`);
      }, 5000);
    }, { once: true });
    let errLogged = 0;
    inst.on(Hls.Events.ERROR, (_e, data) => {
      if (errLogged < 3 || data.fatal) {
        errLogged++;
        plog(`tile ${t.name}: hls ${data.fatal ? "FATAL" : "warn"} ${data.type}/${data.details}`);
      }
      if (data.fatal) {
        if (!opts.silent) toast("Player tile playback error.", true);
        stopTilePlayback(tileId);
        playerCooldownUntil.set(tileId, Date.now() + PLAYER_RETRY_MS);
        setTileError(tileId, "playback error — retrying…");
      }
    });
  } else {
    plog(`tile ${t.name}: hls.js unavailable — native <video> fallback`);
    el.src = r.url;   // native HLS fallback
    inst = { media: el, destroy() {} };
  }
  playerHls.set(tileId, inst);
  watchTileVisibility(tileId);   // observer's first callback pauses it if off-screen
  tilePlay(el, t.name);
  // The opaque poster overlays the video; hiding it reveals playback.
  const poster = document.querySelector(`[data-tile="${tileId}"] .tile-poster`);
  if (poster) poster.hidden = true;
}

function stopTilePlayback(tileId) {
  const inst = playerHls.get(tileId);
  if (!inst) return;
  unwatchTileVisibility(tileId);
  inst.destroy();
  playerHls.delete(tileId);
  const el = document.querySelector(`[data-tile="${tileId}"] .tile-video`);
  if (el) { el.pause(); el.removeAttribute("src"); el.load(); }
  const poster = document.querySelector(`[data-tile="${tileId}"] .tile-poster`);
  if (poster) poster.hidden = false;
}

function tileIsLive(t) {
  const st = statusOfTile(t);
  return st === "online" || st === "recording";
}

const PLAYER_CAP_MSG = "Player has the max tiles open — remove one to add a new one, or raise the cap in Settings.";

function _pushPlayerTile(name, site) {
  // returns "added" | "dup" | "cap" — shared by addPlayerTile/addPlayerTilesBulk
  const key = tileKey(name, site);
  if (playerTiles.some(t => t.key === key)) return "dup";
  if (playerTiles.length >= playerMaxTiles) return "cap";
  playerTiles.push({ id: ++playerTileSeq, key, name, site });
  return "added";
}
function addPlayerTile(name, site) {
  const r = _pushPlayerTile(name, site);
  if (r === "dup") { toast("That model already has an open tile.", true); return false; }
  if (r === "cap") { toast(PLAYER_CAP_MSG, true); return false; }
  const t = playerTiles[playerTiles.length - 1];
  renderPlayerTab();
  const live = tileIsLive(t);
  toast(playerFilterActive() && !tileMatchesFilter(t)
    ? `▶ Added ${name} — hidden by the Player's Status/Rank filters.`
    : live ? `▶ Added ${name} to the Player tab.`
           : `▶ Added ${name} to the Player tab — it starts playing when the model goes live.`);
  // Offline tiles wait: patchPlayerStatuses starts them once the model is
  // live (playing now would only error, toast, and arm the retry cooldown).
  if (live) playTile(t.id);
  playerPush();
  return true;
}
function addPlayerTilesBulk(items) {
  let added = 0, cap = false;
  const newIds = [];
  for (const { name, site } of items) {
    const r = _pushPlayerTile(name, site);
    if (r === "added") { added++; newIds.push(playerTiles[playerTiles.length - 1].id); }
    else if (r === "cap") { cap = true; break; }
  }
  if (added) {
    renderPlayerTab();
    const hidden = playerFilterActive()
      ? newIds.filter(id => !tileMatchesFilter(findPlayerTile(id))).length : 0;
    toast(`▶ Added ${added} model(s) to the Player tab.`
      + (hidden ? ` (${hidden} hidden by the Status/Rank filters.)` : ""));
    for (const id of newIds) if (tileIsLive(findPlayerTile(id))) playTile(id);
    playerPush();
  }
  if (cap) toast(PLAYER_CAP_MSG, true);
  else if (!added) toast("Those models already have open tiles.", true);
}

function closePlayerTile(tileId) {
  tileId = Number(tileId);
  stopTilePlayback(tileId);
  playerPending.delete(tileId);
  playerCooldownUntil.delete(tileId);
  playerTileErr.delete(tileId);
  const i = playerTiles.findIndex(t => t.id === tileId);
  if (i === -1) return;
  playerTiles.splice(i, 1);
  if (playerActiveId === tileId) {
    playerActiveId = playerTiles.length ? playerTiles[0].id : null;
    if (playerLayout === "theater" && !playerTiles.length) playerLayout = "grid";
  }
  renderPlayerTab();
  playerPush();
}

function setPlayerLayoutButtons() {
  document.querySelectorAll("#player-layout [data-layout]")
    .forEach(b => b.classList.toggle("active", b.dataset.layout === playerLayout));
  $("player-strip-pos").hidden = playerLayout !== "theater";
}

function enterTheater(tileId) {
  if (!playerTiles.length) return;
  playerLayout = "theater";
  playerActiveId = (tileId != null ? Number(tileId) : playerTiles[0].id);
  setPlayerLayoutButtons();
  renderPlayerTab();
  playTile(playerActiveId);
}

function exitTheater() {
  playerLayout = "grid";
  setPlayerLayoutButtons();
  renderPlayerTab();
}

function setStripPosition(pos) {
  playerStripPos = pos;
  $("player-stage").dataset.stripe = pos;
  document.querySelectorAll("#player-strip-pos [data-stripe]")
    .forEach(b => b.classList.toggle("active", b.dataset.stripe === pos));
}

function openPlayerPicker() {
  const open = new Set(playerTiles.map(t => t.key));
  const seen = new Set();
  const list = [];
  for (const m of (S && S.models) || []) {
    if (seen.has(m.key) || open.has(m.key)) continue;
    seen.add(m.key);
    list.push({ name: m.name, site: m.site, key: m.key, status: m.status, rank: m.rank || 0 });
  }
  const stMap = (S && S.saved_status) || {};
  for (const it of savedCache.items || []) {
    const key = tileKey(it.name, it.site);
    if (seen.has(key) || open.has(key)) continue;
    seen.add(key);
    const st = stMap[it.sid];
    list.push({ name: it.name, site: it.site, key, status: st ? st[0] : "offline", rank: it.rank || 0 });
  }
  list.sort((a, b) => a.name < b.name ? -1 : a.name > b.name ? 1 : 0);
  playerPickerList = list;
  // Status/Rank live in the main toolbar now (Recorder/Saved-style — sticky
  // across opens); only the name search resets, for a fresh text search
  // each time without losing your Status/Rank scope.
  $("playerpick-filter").value = "";
  applyPlayerPickFilters();
  $("playerpick").hidden = false;
  setTimeout(() => $("playerpick-filter").focus(), 60);
}

function renderPlayerPickerList(list) {
  $("playerpick-list").innerHTML = list.length
    ? list.map(it => `
        <div class="playerpick-row" data-pp-name="${esc(it.name)}" data-pp-site="${esc(it.site)}">
          <span class="tile-name">${esc(it.name)}</span>
          <span class="tile-site">${SITE_LABEL[it.site] || it.site}</span>
        </div>`).join("")
    : `<div class="playerpick-empty">No tracked models available — add one to Recorder or Saved Models first.</div>`;
}

// Empties the Player tab only — playback stops and every tile goes away,
// but recordings, the Recorder list, and Saved Models are untouched.
function clearPlayerTiles() {
  stopAllPlayerPlayback();
  playerTiles = [];
  playerPending.clear();
  playerCooldownUntil.clear();
  playerTileErr.clear();
  playerActiveId = null;
  playerLayout = "grid";
  setPlayerLayoutButtons();
  renderPlayerTab();
  playerPush();
  toast("Player cleared.");
}

/* ══ shared Player tiles ══════════════════════════════════════════════════
   The tile list lives in Scr33nX, so the desktop window, a PC browser and a
   phone all show the same tiles. Each screen plays its own video and keeps
   its own layout (Grid/Theater, quality). Local changes are sent with
   player_set; every tick compares the shared version and adds/closes tiles
   to match (quietly — no toasts, no echo back). */
let playerSyncVer = -1;        // shared version this screen has applied
let playerSyncing = false;     // applying a remote change: don't push it back
function playerPush() {
  if (playerSyncing || !API || playerSyncVer < 0) return;
  const items = playerTiles.map(t => ({ name: t.name, site: t.site }));
  Promise.resolve(API.player_set(items))
    .then(r => { if (r && r.ver != null) playerSyncVer = r.ver; })
    .catch(() => {});
}
function playerReconcile(p) {
  if (!p || p.ver === playerSyncVer) return;
  const first = playerSyncVer < 0;
  playerSyncVer = p.ver;
  const want = new Map((p.items || []).map(i => [tileKey(i.name, i.site), i]));
  const hadLocal = playerTiles.length > 0;
  playerSyncing = true;
  try {
    // First sync keeps tiles added before it (union); later syncs mirror.
    if (!first) for (const t of [...playerTiles]) if (!want.has(t.key)) closePlayerTile(t.id);
    const newIds = [];
    for (const [key, i] of want) {
      if (playerTiles.some(t => t.key === key)) continue;
      if (_pushPlayerTile(i.name, i.site) === "added") newIds.push(playerTiles[playerTiles.length - 1].id);
    }
    if (newIds.length) {
      renderPlayerTab();
      for (const id of newIds) if (tileIsLive(findPlayerTile(id))) playTile(id);
    }
  } finally { playerSyncing = false; }
  if (first && hadLocal) playerPush();
}
$("player-quality").addEventListener("change", () => {
  playerQuality = Number($("player-quality").value) || 0;
  try { API.set_player_quality(playerQuality); } catch (_) {}
  toast(`Player tiles → ${playerQualityLabel(playerQuality)}`);
  restartPlayerTiles();
});
$("player-clear").addEventListener("click", () => {
  if (!playerTiles.length) { toast("Player is already empty."); return; }
  modal("Clear Player",
        "Remove ALL tiles from the Player?\n\nOnly the Player empties — recordings, the Recorder, and Saved Models are untouched.",
        "Clear", clearPlayerTiles);
});

// ★ Fill Top Ranked — open tiles for the highest-ranked models that are
// online right now (Recorder + Saved), best rank first, up to the tile cap.
function fillTopRanked() {
  const seen = new Set(playerTiles.map(t => t.key));
  const cands = [];
  for (const m of (S && S.models) || []) {
    if (seen.has(m.key) || !m.rank) continue;
    if (m.status !== "online" && m.status !== "recording") continue;
    seen.add(m.key);
    cands.push({ name: m.name, site: m.site, rank: m.rank });
  }
  const stMap = (S && S.saved_status) || {};
  for (const it of savedCache.items || []) {
    const key = tileKey(it.name, it.site);
    if (seen.has(key) || !it.rank) continue;
    const st = stMap[it.sid];
    if (!st || (st[0] !== "online" && st[0] !== "recording")) continue;
    seen.add(key);
    cands.push({ name: it.name, site: it.site, rank: it.rank });
  }
  if (!cands.length) {
    toast("No ranked models are online right now (or they already have tiles).");
    return;
  }
  const room = playerMaxTiles - playerTiles.length;
  if (room <= 0) { toast(PLAYER_CAP_MSG, true); return; }
  cands.sort((a, b) => b.rank - a.rank || (a.name < b.name ? -1 : 1));
  addPlayerTilesBulk(cands.slice(0, room));
}
$("player-fill").addEventListener("click", fillTopRanked);
$("player-add").addEventListener("click", openPlayerPicker);
$("playerpick-cancel").addEventListener("click", () => { $("playerpick").hidden = true; });
function applyPlayerPickFilters() {
  const f = $("playerpick-filter").value.trim().toLowerCase();
  const sf = playerFilter.status;
  const rf = playerFilter.rank;
  renderPlayerPickerList(playerPickerList.filter(it =>
    (!f || it.name.toLowerCase().includes(f))
    && sfMatch(sf, it.site, it.name, it.status)
    && rankMatch(it.rank, rf)));
}
$("playerpick-filter").addEventListener("input", applyPlayerPickFilters);
function updatePlayerFilterLabels() {
  const sf = playerFilter.status, rf = playerFilter.rank;
  const sBtn = $("player-msf").querySelector(".msf-btn");
  sBtn.classList.toggle("active", sf.size > 0);
  sBtn.textContent = (sf.size === 0 ? "Status: All"
    : sf.size === 1 ? "Status: " + (SF_LABEL[[...sf][0]] || CAP([...sf][0])) : `Status: ${sf.size}`) + " ▾";
  $("player-msf").querySelectorAll(".msf-menu label[data-v]").forEach(l => {
    const cb = l.querySelector(".cb");
    if (cb) cb.classList.toggle("on", sf.has(l.dataset.v));
  });
  const rBtn = $("player-rankf").querySelector(".msf-btn");
  rBtn.classList.toggle("active", rf !== 0);
  rBtn.textContent = (rf === 0 ? "Rank: All"
    : rf === -1 ? "Rank: Unranked" : rf === 5 ? "Rank: ★5" : `Rank: ★${rf}+`) + " ▾";
  $("player-rankf").querySelectorAll(".msf-menu label[data-v]").forEach(l => {
    const cb = l.querySelector(".cb");
    if (cb) cb.classList.toggle("on", Number(l.dataset.v) === rf);
  });
}
$("player-msf").querySelector(".msf-btn").addEventListener("click", (e) => {
  e.stopPropagation();
  const menu = $("player-msf").querySelector(".msf-menu");
  const wasOpen = !menu.hidden;
  document.querySelectorAll(".msf-menu").forEach(m => m.hidden = true);
  menu.hidden = wasOpen;
});
$("player-msf").querySelector(".msf-menu").addEventListener("click", (e) => {
  e.stopPropagation();
  const lab = e.target.closest("label[data-v]");
  if (!lab) return;
  const v = lab.dataset.v;
  if (v === "__clear") playerFilter.status.clear();
  else if (playerFilter.status.has(v)) playerFilter.status.delete(v);
  else playerFilter.status.add(v);
  saveFilters();
  updatePlayerFilterLabels();
  applyPlayerPickFilters();
  renderPlayerTab();
});
$("player-rankf").querySelector(".msf-btn").addEventListener("click", (e) => {
  e.stopPropagation();
  const menu = $("player-rankf").querySelector(".msf-menu");
  const wasOpen = !menu.hidden;
  document.querySelectorAll(".msf-menu").forEach(m => m.hidden = true);
  menu.hidden = wasOpen;
});
$("player-rankf").querySelector(".msf-menu").addEventListener("click", (e) => {
  e.stopPropagation();
  const lab = e.target.closest("label[data-v]");
  if (!lab) return;
  const v = lab.dataset.v === "__clear" ? 0 : Number(lab.dataset.v);
  playerFilter.rank = (playerFilter.rank === v) ? 0 : v;
  saveFilters();
  updatePlayerFilterLabels();
  applyPlayerPickFilters();
  renderPlayerTab();
});
updatePlayerFilterLabels();   // show restored picks
$("playerpick-list").addEventListener("click", (e) => {
  const row = e.target.closest("[data-pp-name]");
  if (!row) return;
  $("playerpick").hidden = true;
  addPlayerTile(row.dataset.ppName, row.dataset.ppSite);
});

$("player-layout").addEventListener("click", (e) => {
  const b = e.target.closest("[data-layout]");
  if (!b) return;
  if (b.dataset.layout === "theater") enterTheater(playerActiveId);
  else exitTheater();
});
$("player-strip-pos").addEventListener("click", (e) => {
  const b = e.target.closest("[data-stripe]");
  if (b) setStripPosition(b.dataset.stripe);
});
// Bottom strip: translate the mouse wheel into horizontal scrolling.
$("theater-strip").addEventListener("wheel", (e) => {
  if (playerStripPos !== "bottom" || !e.deltaY) return;
  e.preventDefault();
  $("theater-strip").scrollLeft += e.deltaY;
}, { passive: false });
$("player-stage").addEventListener("click", (e) => {
  const closeBtn = e.target.closest("[data-tile-close]");
  if (closeBtn) { closePlayerTile(closeBtn.dataset.tileClose); return; }
  const recBtn = e.target.closest("[data-tile-rec]");
  if (recBtn) {
    const t = findPlayerTile(Number(recBtn.dataset.tileRec));
    if (t) recControl(t.name, t.site, true);
    return;
  }
  const stopBtn = e.target.closest("[data-tile-stop]");
  if (stopBtn) {
    const t = findPlayerTile(Number(stopBtn.dataset.tileStop));
    if (t) recControl(t.name, t.site, false);
    return;
  }
  // Rank-star and AUTO-switch clicks are handled by the global click
  // handler — they must not ALSO count as a tile click, which would yank
  // the layout into Theater mode mid-interaction.
  if (e.target.closest(".stars") || e.target.closest(".tile-auto")) return;
  const tileEl = e.target.closest("[data-tile]");
  if (!tileEl) return;
  const tileId = Number(tileEl.dataset.tile);
  if (playerLayout !== "theater" || tileId !== playerActiveId) enterTheater(tileId);
});

/* ══ toolbar wiring ══ */
function needSel(tab) {
  const keys = workset(tab);
  if (!keys.length) { toast("Select or check model(s) first.", true); return null; }
  return keys;
}
// REC / Stop: Chaturbate models go through Browser recording (the app decides).
function recKeys(keys, start) {
  API.record(keys, start).then(r => { if (r && r.message) toast(r.message); }).catch(() => {});
}
// Switches the whole selection one way: on, unless every model already has it.
function toggleNonstop(keys) {
  const set = new Set(keys);
  const on = (S.models || []).some(m => set.has(m.key) && !m.nonstop);
  API.set_nonstop(keys, on);
}
$("b-rec").addEventListener("click", () => { const k = needSel("rec"); if (k) recKeys(k, true); });
$("b-stop").addEventListener("click", () => { const k = needSel("rec"); if (k) recKeys(k, false); });
$("b-auto").addEventListener("click", () => { const k = needSel("rec"); if (k) API.toggle_auto(k); });
$("b-nonstop").addEventListener("click", () => { const k = needSel("rec"); if (k) toggleNonstop(k); });
$("b-remove").addEventListener("click", () => {
  const k = needSel("rec");
  if (k) modal("Remove models", `Remove ${k.length} model(s) from the Recorder?\n(Recording models are skipped.)`,
               "Remove", () => { API.remove(k); checked.rec.clear(); sel.rec.clear(); });
});
$("b-remoff").addEventListener("click", async () => {
  const r = await API.offline_count();
  if (!r.count) { toast("No OFFLINE models to remove."); return; }
  modal("Remove Offline", `Remove every model currently OFFLINE (${r.count})?\nRecording/private/checking rows and Saved Models are untouched.`,
        "Remove", () => API.remove_offline());
});
$("b-addsaved").addEventListener("click", () => { const k = needSel("rec"); if (k) API.add_saved(k); });
$("b-clear").addEventListener("click", () =>
  modal("Clear recorder", "Stop everything and remove ALL models from the Recorder?\n\nNon-stop models are left alone: they stay in the list and keep recording.\n\nThis pauses both monitors, force-stops every active download, stops and saves every browser recording, clears AUTO, and empties the Recorder list. Your Saved list is kept, but the Saved scanner is paused so nothing resumes in the background.",
        "Clear", () => { API.clear_recorder(); checked.rec.clear(); sel.rec.clear(); }));
$("b-stopall").addEventListener("click", () =>
  modal("Stop all downloads", "Force-stop ALL active downloads, stop and save every browser recording, and uncheck AUTO on every model?\n\nNon-stop models keep recording. To stop one, stop it on its own.",
        "Stop all", () => API.stop_all()));
$("btn-monitor").addEventListener("click", async () => {
  await API.set_monitor("recorder", $("btn-monitor").classList.contains("go"));
  tick();
});
$("btn-scanner").addEventListener("click", async () => {
  await API.set_monitor("saved", $("btn-scanner").classList.contains("go"));
  tick();
});

$("b-export").addEventListener("click", async () => {
  const r = await API.saved_export(!!window.SX_WEB);
  if (r.cancelled) return;
  if (r.ok && r.data !== undefined) {           // browser: save as a download
    const a = document.createElement("a");
    a.href = URL.createObjectURL(new Blob([r.data], { type: "application/json" }));
    a.download = r.name || "saved_models.json";
    document.body.appendChild(a); a.click(); a.remove();
    setTimeout(() => URL.revokeObjectURL(a.href), 5000);
    return;
  }
  if (r.ok) modal("Export complete", r.msg, "OK", () => {}, true);
  else toast(r.error, true);
});
$("b-import").addEventListener("click", async () => {
  if (window.SX_WEB) {                          // browser: pick the file here
    const inp = document.createElement("input");
    inp.type = "file"; inp.accept = ".json,application/json";
    inp.onchange = async () => {
      const f = inp.files && inp.files[0];
      if (!f) return;
      const r = await API.saved_import(await f.text());
      if (r.ok) { modal("Import complete", r.msg, "OK", () => {}, true); savedCache.version = -1; }
      else toast(r.error, true);
    };
    inp.click();
    return;
  }
  const r = await API.saved_import();
  if (r.cancelled) return;
  if (r.ok) { modal("Import complete", r.msg, "OK", () => {}, true); savedCache.version = -1; }
  else toast(r.error, true);
});
$("b-savedadd").addEventListener("click", () => {
  $("addsaved-input").value = "";
  $("addsaved").hidden = false;
  setTimeout(() => $("addsaved-input").focus(), 60);
});
$("addsaved-cancel").addEventListener("click", () => { $("addsaved").hidden = true; });
$("addsaved-ok").addEventListener("click", doAddSaved);
$("addsaved-input").addEventListener("keydown", (e) => { if (e.key === "Enter") doAddSaved(); });
async function doAddSaved() {
  const raw = $("addsaved-input").value.trim();
  if (!raw) { toast("Enter a username or link.", true); return; }
  $("addsaved").hidden = true;
  const r = await API.saved_add(raw, $("addsaved-site").value);
  toast(r.ok ? `⭐ Added ${r.name} (${r.site}) to Saved Models` : r.error, !r.ok);
}

/* ══ linked identities dialog ══ */
async function trackedLinkKeys() {
  // Every tracked model as "site:name" — Recorder (from the live snapshot)
  // plus Saved (from the bridge, so it works before the tab was ever opened).
  const seen = new Set();
  for (const m of (S && S.models) || []) seen.add(`${m.site}:${m.name}`.toLowerCase());
  try {
    const r = await API.saved_list();
    for (const it of r.items) seen.add(`${it.site}:${it.name}`.toLowerCase());
  } catch {}
  return [...seen].sort();
}

/* type-ahead cache: [{key: "site:name", label: "name · SITE"}] */
let linkOpts = [];
async function refreshLinkOpts() {
  linkOpts = (await trackedLinkKeys()).map(k => ({ key: k, label: lnkLabel(k) }));
}

/* Attach a type-ahead dropdown to an input. getOpts() → filtered linkOpts
   subset; allowNew adds a "➕ add & link" row for unknown usernames. Picking
   a row stores the model key in input.dataset.key; typing clears it. */
function comboAttach(input, getOpts, allowNew) {
  const list = document.createElement("div");
  list.className = "combo-list";
  list.hidden = true;
  input.parentElement.appendChild(list);
  input.addEventListener("input", () => {
    input.dataset.key = "";
    const q = input.value.trim().toLowerCase();
    if (!q) { list.hidden = true; return; }
    const matches = getOpts().filter(o => o.label.toLowerCase().includes(q)).slice(0, 40);
    let html = matches.map(o =>
      `<div class="combo-it" data-k="${esc(o.key)}">${esc(o.label)}</div>`).join("");
    if (allowNew && /^[a-z0-9_.-]+$/.test(q)
        && !matches.some(o => o.key.split(":").slice(1).join(":") === q))
      html += `<div class="combo-it combo-new" data-new="${esc(q)}">➕ add “${esc(q)}” to Saved &amp; link</div>`;
    list.innerHTML = html || `<div class="combo-none">no match</div>`;
    list.hidden = false;
  });
  list.addEventListener("mousedown", (e) => {
    const it = e.target.closest(".combo-it");
    if (!it) return;
    e.preventDefault();
    if (it.dataset.k) { input.value = it.textContent; input.dataset.key = it.dataset.k; }
    else if (it.dataset.new !== undefined) { input.value = it.dataset.new; input.dataset.key = "__new__"; }
    list.hidden = true;
  });
  input.addEventListener("blur", () => setTimeout(() => { list.hidden = true; }, 150));
}

function applyLinksFilter() {
  const q = $("links-filter").value.trim().toLowerCase();
  for (const row of document.querySelectorAll("#links-groups .lnk-group, #links-suggests .lnk-group"))
    row.style.display = (!q || row.textContent.toLowerCase().includes(q)) ? "" : "none";
}

async function renderLinksDlg() {
  const data = await API.links();
  const groups = $("links-groups");
  groups.innerHTML = data.links.length
    ? data.links.map(g => `<div class="lnk-group">${g.map(k =>
        `<span class="vip-chip">${esc(lnkLabel(k))}
           <button data-unlink="${esc(k)}" title="Unlink this account">✕</button></span>`)
        .join('<span class="lnk-eq">=</span>')}</div>`).join("")
    : `<div class="lnk-empty">No linked models yet — link two accounts below.</div>`;
  const sug = $("links-suggests");
  const n = data.suggestions.length;
  sug.innerHTML = n
    ? `<div class="lnk-subhead">Same username on several sites — same person?
         <button class="btn lnk-linkall" id="links-linkall" data-n="${n}">🔗 Link all ${n}</button></div>` +
      data.suggestions.map(s => `<div class="lnk-group">
          <span class="lnk-sugname">${esc(s.name)}<small> · ${
            s.keys.map(k => SITE_SHORT[k.split(":")[0]] || "?").join(" + ")
          }</small></span>
          <button class="btn" data-sug-link="${esc(s.keys.join("|"))}">🔗 Link</button>
          <button class="btn" data-sug-ign="${esc(s.keys.join("|"))}">Ignore</button>
        </div>`).join("")
    : "";
  await refreshLinkOpts();
  applyLinksFilter();
}

function linksChanged() {
  savedCache.version = -1;            // refresh 🔗 markers in the saved table
  renderLinksDlg();
}

$("b-links").addEventListener("click", () => {
  $("linksdlg").hidden = false;
  renderLinksDlg();
});
$("links-close").addEventListener("click", () => { $("linksdlg").hidden = true; });
/* the list can be long — also close on Esc or a click on the backdrop */
document.addEventListener("keydown", (e) => {
  if (e.key !== "Escape") return;
  if (!$("lnkedit").hidden) { $("lnkedit").hidden = true; return; }
  if (!$("linksdlg").hidden) $("linksdlg").hidden = true;
});
$("linksdlg").addEventListener("mousedown", (e) => {
  if (e.target === $("linksdlg")) $("linksdlg").hidden = true;
});
$("links-filter").addEventListener("input", applyLinksFilter);
comboAttach($("links-a"), () => linkOpts, false);
comboAttach($("links-b"), () => linkOpts, false);
$("links-add").addEventListener("click", async () => {
  const a = $("links-a").dataset.key, b = $("links-b").dataset.key;
  if (!a || !b) { toast("Type and pick two models to link.", true); return; }
  if (a === b) { toast("Pick two different models.", true); return; }
  const r = await API.link_models([a, b]);
  toast(r.ok ? `🔗 Linked ${lnkLabel(a)} = ${lnkLabel(b)}` : r.error, !r.ok);
  if (r.ok) {
    $("links-a").value = ""; $("links-a").dataset.key = "";
    $("links-b").value = ""; $("links-b").dataset.key = "";
    linksChanged();
  }
});
$("linksdlg").addEventListener("click", async (e) => {
  const un = e.target.closest("[data-unlink]");
  if (un) {
    const r = await API.unlink_model(un.dataset.unlink);
    toast(r.ok ? `Unlinked ${lnkLabel(un.dataset.unlink)}` : r.error, !r.ok);
    if (r.ok) linksChanged();
    return;
  }
  const sl = e.target.closest("[data-sug-link]");
  if (sl) {
    const r = await API.link_models(sl.dataset.sugLink.split("|"));
    toast(r.ok ? "🔗 Linked" : r.error, !r.ok);
    if (r.ok) linksChanged();
    return;
  }
  const si = e.target.closest("[data-sug-ign]");
  if (si) {
    await API.link_ignore(si.dataset.sugIgn.split("|"));
    renderLinksDlg();
    return;
  }
  const la = e.target.closest("#links-linkall");
  if (la) {
    const n = la.dataset.n;
    modal("Link all suggestions",
          `Link all ${n} same-username groups as one person each? ` +
          `Ranks sync within each group (highest wins). You can unlink ` +
          `any mistake afterwards.`,
          "Link all", async () => {
      const r = await API.link_all_suggestions();
      toast(r.ok ? `🔗 Linked ${r.linked} group(s)` : (r.error || "Failed"), !r.ok);
      if (r.ok) linksChanged();
    });
  }
});

/* ══ per-model link editor (right-click → Edit Links…) ══ */
const LINK_SITES = ["chaturbate", "stripchat", "camsoda", "myfreecams"];
let lnkeditKey = null;

async function openLinkEditor(rawKey) {
  let k = String(rawKey);
  if (k.startsWith("saved:")) k = k.slice(6);
  k = k.toLowerCase();
  lnkeditKey = k;
  const site = k.split(":")[0];
  const name = k.split(":").slice(1).join(":");
  $("lnkedit-title").textContent = `🔗 ${name} — linked accounts`;
  await refreshLinkOpts();
  let group = [k];
  try {
    const data = await API.links();
    group = data.links.find(g => g.includes(k)) || [k];
  } catch {}
  let html = "";
  for (const s of LINK_SITES) {
    if (s === site) {
      html += `<div class="lnked-row"><span class="lnked-site">${SITE_SHORT[s]}</span>
        <span class="lnked-self">${esc(name)} <small>(this model)</small></span></div>`;
    } else {
      const alias = group.find(g2 => g2.startsWith(s + ":")) || "";
      html += `<div class="lnked-row"><span class="lnked-site">${SITE_SHORT[s]}</span>
        <span class="combo-wrap"><input data-site="${s}"
          value="${esc(alias ? lnkLabel(alias) : "")}" data-key="${esc(alias)}"
          placeholder="type to search…" autocomplete="off" spellcheck="false"></span></div>`;
    }
  }
  $("lnkedit-rows").innerHTML = html;
  $("lnkedit-rows").querySelectorAll("input[data-site]").forEach(inp =>
    comboAttach(inp, () => linkOpts.filter(o => o.key.startsWith(inp.dataset.site + ":")), true));
  $("lnkedit").hidden = false;
}

$("lnkedit-cancel").addEventListener("click", () => { $("lnkedit").hidden = true; });
$("lnkedit").addEventListener("mousedown", (e) => {
  if (e.target === $("lnkedit")) $("lnkedit").hidden = true;
});
$("lnkedit-save").addEventListener("click", async () => {
  const slots = {};
  for (const inp of $("lnkedit-rows").querySelectorAll("input[data-site]")) {
    let v;
    if (inp.dataset.key && inp.dataset.key !== "__new__")
      v = inp.dataset.key.split(":").slice(1).join(":");
    else
      v = inp.value.split("·")[0].trim().toLowerCase();  // raw name → auto-add
    slots[inp.dataset.site] = v;
  }
  const r = await API.apply_link_editor(lnkeditKey, slots);
  if (r.ok) {
    toast(`🔗 Links updated — ${r.group.length} account(s) in the group`);
    $("lnkedit").hidden = true;
    savedCache.version = -1;
  } else toast(r.error || "Failed", true);
});

/* clicking a row's 🔗 marker opens the editor for that model */
document.addEventListener("click", (e) => {
  const l = e.target.closest(".row .lnk");
  if (!l) return;
  const row = l.closest(".row[data-key]");
  if (row) { e.stopPropagation(); openLinkEditor(row.dataset.key); }
});

/* filters + sorting */
$("rec-filter").addEventListener("input", (e) => { filter.rec = e.target.value.trim(); retab("rec"); });
$("saved-filter").addEventListener("input", (e) => { filter.saved = e.target.value.trim(); rebuildSavedDisplay(); });

/* Multi-select status filters (pick any combination, e.g. Online + Recording). */
const CAP = (s) => s.charAt(0).toUpperCase() + s.slice(1);
function updateMsfLabel(tab) {
  const set = statusFilter[tab];
  const root = $(`${tab}-msf`);
  const btn = root.querySelector(".msf-btn");
  btn.classList.toggle("active", set.size > 0 || xsiteFilter[tab]);
  btn.textContent = (set.size === 0 ? "Status: All"
    : set.size === 1 ? "Status: " + (SF_LABEL[[...set][0]] || CAP([...set][0]))
    : `Status: ${set.size}`) + (xsiteFilter[tab] ? " +" : "") + " ▾";
  root.querySelectorAll(".msf-menu label[data-v]").forEach(l => {
    const cb = l.querySelector(".cb");
    if (!cb) return;
    cb.classList.toggle("on", l.dataset.v === "__hidexrec"
      ? xsiteFilter[tab] : set.has(l.dataset.v));
  });
}
for (const tab of ["rec", "saved"]) {
  const root = $(`${tab}-msf`);
  const menu = root.querySelector(".msf-menu");
  root.querySelector(".msf-btn").addEventListener("click", (e) => {
    e.stopPropagation();
    const wasOpen = !menu.hidden;
    document.querySelectorAll(".msf-menu").forEach(m => m.hidden = true);
    menu.hidden = wasOpen;
  });
  menu.addEventListener("click", (e) => {
    e.stopPropagation();
    const lab = e.target.closest("label[data-v]");
    if (!lab) return;
    const v = lab.dataset.v;
    if (v === "__clear") { statusFilter[tab].clear(); xsiteFilter[tab] = false; }
    else if (v === "__hidexrec") xsiteFilter[tab] = !xsiteFilter[tab];
    else if (statusFilter[tab].has(v)) statusFilter[tab].delete(v);
    else statusFilter[tab].add(v);
    saveFilters();
    updateMsfLabel(tab);
    if (tab === "rec") retab("rec"); else rebuildSavedDisplay();
  });
  updateMsfLabel(tab);   // show restored picks
}
/* Rank filter (single-select): show only rows ranked ≥ N stars, or unranked. */
function updateRankfLabel(tab) {
  const rf = rankFilter[tab];
  const root = $(`${tab}-rankf`);
  const btn = root.querySelector(".msf-btn");
  btn.classList.toggle("active", rf !== 0);
  btn.textContent = (rf === 0 ? "Rank: All"
    : rf === -1 ? "Rank: Unranked"
    : rf === 5 ? "Rank: ★5"
    : `Rank: ★${rf}+`) + " ▾";
  root.querySelectorAll(".msf-menu label[data-v]").forEach(l => {
    const cb = l.querySelector(".cb");
    if (cb) cb.classList.toggle("on", Number(l.dataset.v) === rf);
  });
}
for (const tab of ["rec", "saved"]) {
  const root = $(`${tab}-rankf`);
  const menu = root.querySelector(".msf-menu");
  root.querySelector(".msf-btn").addEventListener("click", (e) => {
    e.stopPropagation();
    const wasOpen = !menu.hidden;
    document.querySelectorAll(".msf-menu").forEach(m => m.hidden = true);
    menu.hidden = wasOpen;
  });
  menu.addEventListener("click", (e) => {
    e.stopPropagation();
    const lab = e.target.closest("label[data-v]");
    if (!lab) return;
    const v = lab.dataset.v === "__clear" ? 0 : Number(lab.dataset.v);
    rankFilter[tab] = (rankFilter[tab] === v) ? 0 : v;   // re-click clears
    saveFilters();
    menu.hidden = true;
    updateRankfLabel(tab);
    if (tab === "rec") retab("rec"); else rebuildSavedDisplay();
  });
  updateRankfLabel(tab);   // show restored picks
}

document.addEventListener("click", (e) => {
  if (!e.target.closest(".msf"))
    document.querySelectorAll(".msf-menu").forEach(m => m.hidden = true);
});
function setSort(tab, c) {
  if (sort[tab].col === c) sort[tab].dir = -sort[tab].dir;   // same column again flips it
  else sort[tab] = { col: c, dir: 1 };
  if (tab === "rec") retab("rec"); else rebuildSavedDisplay();
}
for (const [headId, tab] of [["rec-head", "rec"], ["saved-head", "saved"]]) {
  $(headId).addEventListener("click", (e) => {
    const col = e.target.closest(".sortable");
    if (col) setSort(tab, col.dataset.col);
  });
}

/* ══ phone toolbars ══
   Below 760px the column headers and most toolbar buttons are hidden (CSS
   .m-hide). Two chips replace them: Sort lists the sortable columns, and ⋯
   lists the hidden buttons — each entry just clicks the real button, so
   labels (Start/Stop Monitor…) and behaviour can never drift apart. */
function openToolbarMenu(btn, items) {
  if (!items.length) return;
  const r = btn.getBoundingClientRect();
  showMenu(items, Math.max(8, r.left), r.bottom + 4);
  const c = $("ctx");
  c.classList.add("roomy");
  // Re-place now that the rows are taller: right-align to the chip if it
  // would run off the screen, and never past the bottom edge.
  c.style.left = Math.max(8, Math.min(r.left, innerWidth - c.offsetWidth - 8)) + "px";
  c.style.top = Math.max(8, Math.min(r.bottom + 4, innerHeight - c.offsetHeight - 8)) + "px";
}
document.addEventListener("click", (e) => {
  const sortBtn = e.target.closest(".tb-sort");
  if (sortBtn) {
    const tab = sortBtn.dataset.tab;
    const st = sort[tab];
    openToolbarMenu(sortBtn, [...document.querySelectorAll(`#${tab}-head .sortable`)].map(el => {
      const c = el.dataset.col;
      const name = el.firstChild.textContent.trim();
      return { label: c === st.col ? `${name}  ${st.dir > 0 ? "↑" : "↓"}  (tap to flip)` : name,
               action: () => setSort(tab, c) };
    }));
    return;
  }
  const more = e.target.closest(".tb-more");
  if (!more) return;
  const entry = (id) => {
    const el = $(id);
    if (!el || el.hidden) return null;
    return { label: el.textContent.trim(), danger: el.classList.contains("danger"),
             disabled: el.disabled, action: () => el.click() };
  };
  const items = [];
  // Selection actions only while something is selected (same rule the
  // buttons themselves apply), under a small "N selected" caption.
  const tab = tsTab();
  const n = more.dataset.sel && tab ? workset(tab).length : 0;
  if (n) {
    items.push({ label: `${n} selected`, disabled: true });
    items.push(...more.dataset.sel.split(",").map(entry).filter(Boolean), "hr");
  }
  more.dataset.menu.split("|").forEach((grp, i) => {
    if (i) items.push("hr");
    items.push(...grp.split(",").map(entry).filter(Boolean));
  });
  openToolbarMenu(more, items);
});

/* add model / header buttons */
$("btn-add").addEventListener("click", addModel);

/* Phone layout: ☰ opens the sidebar as a drawer; tap outside or add a model
   to close it. */
$("btn-side").addEventListener("click", (e) => {
  e.stopPropagation();
  document.body.classList.toggle("side-open");
});
document.addEventListener("click", (e) => {
  if (!document.body.classList.contains("side-open")) return;
  if (e.target.closest(".sidebar") && !e.target.closest("#btn-add")) return;
  if (e.target.closest("#btn-add")) setTimeout(() => document.body.classList.remove("side-open"), 150);
  else document.body.classList.remove("side-open");
});
$("add-name").addEventListener("keydown", (e) => { if (e.key === "Enter") addModel(); });
async function addModel() {
  if (!API) return;
  const raw = $("add-name").value.trim();
  if (!raw) { toast("Enter a model username or link.", true); return; }
  const res = await API.add_model(raw, $("add-site").value);
  if (res.ok) {
    $("add-name").value = "";
    toast(`Added ${res.name} (${res.site})`);
    warnCrossSiteAdd(res.name, res.site);
    tick();
  } else toast(res.error || "Could not add model.", true);
}
// Add-flow variant of warnCrossSiteKeys: the model isn't in the snapshot
// yet, so its aka group comes from the links payload instead.
async function warnCrossSiteAdd(name, site) {
  try {
    const key = `${site}:${String(name).toLowerCase()}`;
    const r = await API.links();
    const g = (r.links || []).find(x => x.includes(key));
    if (!g) return;
    const ls = linkedState(g.filter(k => k !== key));
    if (ls.rec.length)
      toast(`⚠ ${name} is already recording as ${ls.rec.map(lnkLabel).join(", ")}.`, "warn");
    else if (ls.dup.length)
      toast(`⚠ ${name} is already in the Recorder as ${ls.dup.map(lnkLabel).join(", ")}.`, "warn");
  } catch (_) { /* informational only — never block the add */ }
}
$("btn-term").addEventListener("click", () => {
  const n = (S && S.active_recordings) || 0;
  if (n > 0)
    modal("Terminate Scr33nX",
          `${n} recording(s) still active.\n\nForce-terminate now? Their final segments will be dropped.`,
          "Terminate", () => API.terminate());
  else API.terminate();
});
$("btn-clearlog").addEventListener("click", () => { $("logpane").innerHTML = ""; });
$("update-pill").addEventListener("click", () =>
  API.open_url("https://github.com/00Sylar/Scr33nX/releases/latest"));

/* tabs */
document.querySelectorAll(".tab").forEach(t => t.addEventListener("click", () => {
  document.querySelector(".tab.active").classList.remove("active");
  t.classList.add("active");
  document.querySelector(".panel.active").classList.remove("active");
  document.querySelector(`.panel[data-panel="${t.dataset.tab}"]`).classList.add("active");
  activeTab = t.dataset.tab;
  // Paint the newly visible tab from the latest snapshot right away (the
  // per-tick render skips hidden tabs).
  if (activeTab === "recorder" && S) renderRec(S.models);
  if (t.dataset.tab === "settings") { loadSettings(); loadVip(); }
  if (t.dataset.tab === "output") loadPipeFields();
  if (t.dataset.tab === "saved") { savedCache.version = -1; renderSaved(); }
  if (t.dataset.tab === "player") {
    loadPlayerTab(); renderPlayerTab();
    playerCooldownUntil.clear();   // fresh visit → retry failed tiles now
    patchPlayerStatuses();
  }
  // Leaving the Player tab keeps every tile streaming in the background —
  // switching Recorder ⇄ Player must never restart the streams.
}));

/* ══ privacy mode (idle starfield cover) ══ */
let privacyOn = false, covered = false, lastActivity = Date.now(), starsRAF = 0;
let privacyIdleMs = 3000;                 // Settings → Privacy Mode → seconds idle (1–60)
let lastTouch = 0;
function privacyApply(on, idleSecs) {
  privacyOn = !!on;
  const n = Number(idleSecs);
  if (n >= 1) privacyIdleMs = Math.min(60, n) * 1000;
  if (!privacyOn && covered) uncover();
}
// Anything the user does counts as activity. Capture phase, so a handler that
// stops propagation (menus, dialogs, tiles) can't hide the event from us.
["mousemove", "keydown", "mousedown", "wheel"].forEach(ev =>
  document.addEventListener(ev, () => {
    lastActivity = Date.now();
  }, { passive: true, capture: true }));
// Phones: a finger on the screen fires none of the mouse events above until
// it lifts as a tap, so dragging and scrolling used to look idle.
["touchstart", "touchmove", "touchend", "pointerdown", "pointermove"].forEach(ev =>
  document.addEventListener(ev, () => {
    lastActivity = lastTouch = Date.now();
  }, { passive: true, capture: true }));
// A flick keeps the list gliding after the finger lifts — still "in use".
// Only scrolling that follows a touch counts: the Activity Log scrolls itself.
document.addEventListener("scroll", () => {
  if (Date.now() - lastTouch < 5000) lastActivity = Date.now();
}, { passive: true, capture: true });
setInterval(() => {
  if (privacyOn && !covered && Date.now() - lastActivity > privacyIdleMs) cover();
}, 250);
function cover() {
  covered = true;
  $("privacy").hidden = false;
  $("privacy-exit").hidden = true;
  startStars();
}
function uncover() {
  covered = false;
  $("privacy").hidden = true;
  cancelAnimationFrame(starsRAF);
  lastActivity = Date.now();
}
$("privacy").addEventListener("click", (e) => {
  if (e.target.closest(".privacy-exit")) return;
  $("privacy-exit").hidden = false;
});
$("privacy-stay").addEventListener("click", () => { $("privacy-exit").hidden = true; });
$("privacy-leave").addEventListener("click", uncover);
function startStars() {
  const cv = $("stars");
  const ctx2 = cv.getContext("2d");
  cv.width = innerWidth;
  cv.height = innerHeight;
  const stars = Array.from({ length: 130 }, () => ({
    x: Math.random() * cv.width, y: Math.random() * cv.height,
    r: Math.random() * 1.4 + 0.3, s: Math.random() * 0.25 + 0.05,
    tw: Math.random() * Math.PI * 2,
  }));
  (function frame() {
    if (!covered) return;
    ctx2.fillStyle = "#03030a";
    ctx2.fillRect(0, 0, cv.width, cv.height);
    for (const st of stars) {
      st.y += st.s;
      st.tw += 0.03;
      if (st.y > cv.height) { st.y = -2; st.x = Math.random() * cv.width; }
      ctx2.globalAlpha = 0.5 + 0.5 * Math.sin(st.tw);
      ctx2.fillStyle = "#cfd2e0";
      ctx2.beginPath();
      ctx2.arc(st.x, st.y, st.r, 0, 7);
      ctx2.fill();
    }
    ctx2.globalAlpha = 1;
    starsRAF = requestAnimationFrame(frame);
  })();
}

/* ══ modal / prompt / toast ══ */
function modal(title, text, okLabel, onOk, infoOnly = false) {
  $("modal-cancel").textContent = "Cancel";
  $("modal-title").textContent = title;
  $("modal-text").textContent = text;
  $("modal-ok").textContent = okLabel;
  $("modal-cancel").style.display = infoOnly ? "none" : "";
  $("modal").hidden = false;
  $("modal-ok").onclick = () => { $("modal").hidden = true; onOk(); };
  $("modal-cancel").onclick = () => { $("modal").hidden = true; };
}
function askText(title, text, onOk, password = false, onCancel = null) {
  $("prompt-title").textContent = title;
  $("prompt-text").textContent = text;
  const inp = $("prompt-input");
  inp.type = password ? "password" : "text";
  inp.value = "";
  $("prompt").hidden = false;
  setTimeout(() => inp.focus(), 60);
  const finish = (v) => { $("prompt").hidden = true; if (v === null) { if (onCancel) onCancel(); } else onOk(v); };
  $("prompt-ok").onclick = () => finish(inp.value.trim());
  $("prompt-cancel").onclick = () => finish(null);
  inp.onkeydown = (e) => { if (e.key === "Enter") finish(inp.value.trim()); };
}
/* ══ Browser recording (Chaturbate through real room windows) ══
   The user picks the rooms; each opens in its own window and records until
   the show ends. Nothing opens or reopens by itself. */
function browserRec(keys) {
  API.browser_rec_start(keys).then(r => {
    toast(r.message || "Browser record failed.", r.ok ? false : "warn");
  }).catch(e => toast("Browser record failed: " + (e && e.message), true));
}
const BREC_STATE = { opening: "opening…", loading: "loading room…", recording: "● REC", paused: "❚❚ PAUSED",
                     saving: "saving…", done: "saved", failed: "failed" };
function brecSize(b) {
  if (!b) return "—";
  return b >= 1073741824 ? (b / 1073741824).toFixed(2) + " GB" : (b / 1048576).toFixed(0) + " MB";
}
function brecTime(s) {
  const h = Math.floor(s / 3600), m = Math.floor(s / 60) % 60, x = s % 60;
  return (h ? h + ":" + String(m).padStart(2, "0") : m) + ":" + String(x).padStart(2, "0");
}
let brecHtml = "";
function renderBrec(list) {
  const el = $("brec-strip");
  if (!el) return;
  list = list || [];
  if (!list.length) { el.hidden = true; brecHtml = ""; return; }
  el.hidden = false;
  el.classList.toggle("collapsed", brecCollapsed);
  const rows = list.map(r => {
    const done = r.state === "done" || r.state === "failed";
    const tip = r.error || (r.files || []).join(", ");
    const st = r.state === "recording" && r.paused ? "paused" : r.state;
    return `<div class="brec-row ${esc(st)}" title="${esc(tip)}">
      <span class="brec-name">${esc(r.name)}</span>
      <span class="brec-st">${esc(BREC_STATE[st] || st)}</span>
      <span class="brec-num brec-time">${brecTime(r.elapsed)}</span>
      <span class="brec-num">${brecSize(r.bytes)}</span>
      <span class="brec-num brec-mbps" title="Download speed (last 20 s)">${done || r.state === "saving" ? "" : (r.mbps || 0).toFixed(1) + " Mbps"}</span>
      ${done
        ? `<button class="btn brec-b" data-brec-x="${esc(r.name)}" title="Remove from this list">✕</button>`
        : `<button class="btn brec-b" data-brec-show="${esc(r.name)}" title="Show the window">Show</button>
           <button class="btn brec-b" data-brec-stop="${esc(r.name)}" title="Stop and save">Stop</button>`}
    </div>`;
  }).join("");
  const live = list.filter(r => !(r.state === "done" || r.state === "failed")).length;
  const mbps = list.reduce((a, r) => a + (r.mbps || 0), 0);
  const html = `<div class="brec-title" data-brec-tog title="Show / hide">
      <span class="brec-ttl">Browser recordings</span>
      <span class="brec-count">${live} recording · ${list.length} total${mbps ? ` · ↓ ${mbps.toFixed(mbps < 10 ? 1 : 0)} Mbps` : ""}</span>
      <button class="brec-tog" type="button"><span>▾</span></button>
    </div><div class="brec-list">${rows}</div>`;
  if (html !== brecHtml) {
    brecHtml = html; el.innerHTML = html;
    const t = el.querySelector(".brec-title");    // collapsed height = title bar
    if (t) el.style.setProperty("--brec-peek", (t.offsetTop + t.offsetHeight + 6) + "px");
  }
}
// Collapsed state is remembered across reloads.
let brecCollapsed = localStorage.getItem("sx.brecCollapsed") === "1";
document.addEventListener("click", (e) => {
  if (e.target.closest("[data-brec-tog]") && !e.target.closest("[data-brec-stop],[data-brec-show],[data-brec-x]")) {
    brecCollapsed = !brecCollapsed;
    localStorage.setItem("sx.brecCollapsed", brecCollapsed ? "1" : "0");
    const strip = $("brec-strip");
    if (strip) strip.classList.toggle("collapsed", brecCollapsed);
    return;
  }
  const b = e.target.closest("[data-brec-stop],[data-brec-show],[data-brec-x]");
  if (!b || !API) return;
  if (b.dataset.brecStop) API.browser_rec_stop(b.dataset.brecStop);
  else if (b.dataset.brecShow) API.browser_rec_show(b.dataset.brecShow);
  else if (b.dataset.brecX) API.browser_rec_dismiss(b.dataset.brecX);
});

let toastTimer = null;
function toast(msg, kind = false) {
  const t = $("toast");
  t.textContent = msg;
  t.className = "toast" + (kind === "warn" ? " warn" : kind ? " err" : "");
  t.hidden = false;
  clearTimeout(toastTimer);
  toastTimer = setTimeout(() => { t.hidden = true; }, 3600);
}
