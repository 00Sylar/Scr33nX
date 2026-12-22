# Scr33nX

> **Final release — V3.0 (November 2026).** This is the last public version; no further updates are planned. Scr33nX was made for **educational purposes** (learning how HLS recording, local relays and desktop UIs work) and still works as of this release. Sites change without notice, so it may stop working in the future. Use it only where you have the right to record, and respect each site's terms and the law.

A lightweight Windows desktop app for automatically recording live streams from **Chaturbate**, **Stripchat**, **Camsoda**, and **MyFreeCams** — at the **highest available quality** by default, with optional global and per-model quality caps for heavy multi-model sessions.

Recordings are pulled through a local smart relay that prefetches HLS segments in parallel, so dozens of simultaneous recordings stay smooth instead of dropping segments when bandwidth gets tight.

---

## Features

### Recording
- ✅ Auto-detects when a model goes online and starts recording immediately
- ✅ Record multiple models simultaneously across Chaturbate, Stripchat, Camsoda, and MyFreeCams
- ✅ **Highest-quality pinning** — the relay locks ffmpeg to the top-bitrate variant so it can never silently fall back to a lower resolution
- ✅ **Quality caps** — a global "Max Quality" setting (Unlimited / 1080p / 720p / 480p) plus per-model overrides (right-click a model) for fitting many simultaneous recordings into your bandwidth; per-model beats global
- ✅ **Auto-downgrade (optional)** — when enabled, a stream that persistently loses segments is restarted one quality step lower (720p → 480p → 240p) without touching the other recordings; resets when that model's session ends. Models with a manual quality override are never auto-downgraded
- ✅ **Parallel segment prefetching** — segments are downloaded ahead of ffmpeg in parallel (64 shared workers); slow streams catch up instead of skipping 1–2 s chunks — built for dozens of concurrent recordings
- ✅ **File splitting** — automatically starts a new file when the recording reaches your defined max size (e.g. 3070 MB)
- ✅ Stripchat records browserless (native MOUFLON path) when possible, with automatic Playwright/Chromium fallback
- ✅ **Chaturbate protection** — if Chaturbate starts refusing your IP (403 on every stream), Scr33nX pauses Chaturbate instead of hammering it and keeping the block alive. It tests one stream after each pause, and resumes recordings gradually or pauses longer. It can optionally switch to a fallback proxy during the pause. Recordings also start at most N per minute (**⚙ Settings → 🛡️ Chaturbate protection**)
- ✅ **Non-stop mode** — a per-model switch next to AUTO (Recorder, Player's big tile, right-click). Stop All, Clear Recorder, Stop Monitor and the low-disk guard leave Non-stop models recording; only stopping that one model on its own (or closing the app) ends it. With the low-disk guard on, Non-stop recordings can still fill the drive
- ✅ **Browser recording (Chaturbate)** — since December 2026 Chaturbate's video servers only serve real browsers, so normal Chaturbate recording is refused. Pick up to 60 online Chaturbate models on the **Recorder** or **Saved Models** tab → right-click → **🎥 Browser Record**: each room opens in its own browser window (the real page, with images, page sounds, ads and the chat connection blocked) and Scr33nX saves a copy of the video that page's player downloads, at the player's quality, with no re-encoding and nothing downloaded twice. Each recording ends when the show does and is saved as a normal `.ts` file in your output folder. Rooms never open or reopen by themselves
- ✅ **Per-site proxy (optional)** — if a site's video servers refuse your network (e.g. Chaturbate answering **403** to every request), route just that site's traffic through a SOCKS5/HTTP proxy such as Cloudflare WARP in proxy mode; one default proxy or one per site, with a **Test** button (**⚙ Settings → 🌐 Proxy**)

### Monitoring & UI
- ✅ Modern black & red UI — a native window (Windows WebView2, no browser involved) with smooth animations, shadows, drag-rectangle multi-select, and collapsible per-site groups. The previous Tk interface is still available (see *Two interfaces* below)
- ✅ **Version number** shown in the header next to the logo (e.g. `v3.0`) so you always know which build you're running
- ✅ **Update check** — Scr33nX quietly asks GitHub for the latest release (on startup, then re-checks every 24 h while running); if a newer one exists, a clickable `● Update available` indicator appears in the header and opens the releases page. Runs in the background and fails silently when offline
- ✅ **Live bandwidth meter** in the header (`↓ X.X Mbps` download / `↑` Telegram upload) showing Scr33nX's total traffic, browser recordings included — your indicator for when you're approaching your internet connection's limit
- ✅ **Data used per site** — each site's heading in the Recorder list and its row in the live panel show how much was downloaded from it since the app started (Playwright-fallback Stripchat recordings aren't counted)
- ✅ **Beta log file** — everything (Activity Log, ffmpeg stderr, relay warnings, crash tracebacks) is also written to `%LOCALAPPDATA%\Scr33nX\streamrecorder.log` (rotating, 5 MB × 3)
- ✅ **Dropped-segment warnings** — get notified when a stream is losing segments because bandwidth can't keep up (toggle in Settings)
- ✅ **Drop warning light** — a small **⚠ Ns LOST** pill appears left of the ↓ meter in the header only while recordings are losing segments (video jumps) in the last 2 minutes: amber for isolated drops, red when many streams drop at once. Click it for a details panel (which models, how much, what to do) that stays open until you click elsewhere (web UI)
- ✅ **▶ Stream preview** — right-click a model → **Preview** to watch its live stream. Opens in a standalone **mpv / VLC / ffplay** window by default (own process, minimal impact on recording), or an optional **embedded in-app** player (mpv or VLC) with play/pause/mute/volume. Pick the engine in Settings; plays through the same local relay the recorder uses
- ✅ **▶ Player tab** *(default UI only)* — open several models as tiles picked from Recorder/Saved. Every open tile streams live and **muted** at once in a **Grid** wall so you can monitor several cams visually without the noise; click a tile to switch to **Theater** mode (that tile large + a thumbnail strip, still all playing, toggle strip Bottom/Side). The big Theater tile has player controls plus **▶ REC / ⏹ Stop** buttons to start/stop recording the model you're watching (same buttons in the embedded preview overlay, next to a live status badge), and an **AUTO** toggle to flip Auto-Record without leaving the Player (dimmed until the model is in the Recorder; Theater tile only, grid tiles stay clean). Tiles of live models start streaming the moment you add them (offline ones start by themselves when the model goes live) and keep streaming while you're on other tabs, so switching back to the Player never reloads them; the Grid scrolls when tiles overflow the window, **★ Fill Top Ranked** opens tiles for your highest-ranked models that are online right now (best rank first, up to the cap), and **🧹 Clear Player** removes every tile in one click (recordings and the other tabs are untouched). More open tiles means more concurrent streams, so the count is capped in Settings (**Max Player tiles**, default 9). A **Status ▾** / **Rank ▾** filter pair in the toolbar (left of **★ Fill Top Ranked**) scopes **both the open tiles and what ＋ Add Tile's picker offers** — exactly like the Recorder/Saved filters, so **Status: Online** leaves a wall of just the models that are up right now, and narrowing thousands of tracked models down to e.g. only ★4+ online ones is as fast as on those tabs (the picker also has its own name search, the only part that resets each time it opens). Filtered-out tiles are **hidden, never closed** — they keep streaming in the background and come straight back when you clear the filter, and the tile counter shows a **· N shown** suffix while a filter is active. **Right-click a tile** for the same context menu you'd get on that model's row in the Recorder or Saved Models tab — start/stop recording, set rank, edit links, VIP, copy URL, open in browser — plus a Player-only **✕ Close Tile** that removes just the tile, leaving the Recorder/Saved entry untouched
- ✅ **▶ Add to Player from anywhere** — right-click any model in the Recorder or Saved Models tab (one row or a selection) → **Add to Player**, whatever its status. An offline model's tile waits on its poster and starts playing by itself the moment the model goes live
- ✅ **Add to Recorder & Start Recording + AUTO ON** — on Saved Models (and Player tiles of saved models), one right-click entry adds the model to the Recorder, starts recording if it's live, and switches **AUTO** on so it keeps recording whenever it comes back online. For an offline model it reads **＋ Add to Recorder + AUTO ON** (AUTO starts the recording when it goes live)
- ✅ **🚦 Speed limits** — cap Scr33nX's total **download** (recordings + Player tiles; not Browser recordings, which download in their own windows) and/or **upload** (all Telegram upload workers combined) in Mbps, the same unit as the header meters (**⚙ Settings → 🚦 Speed limits**, 0 = unlimited)
- ✅ **✕ Remove Offline** — one-click toolbar button that removes every model currently showing **OFFLINE** from the Recorder (asks first; recording/private/checking rows and Saved Models are untouched)
- ✅ **Saved Models** tab — view-only watchlist with online/offline status. Removing one or several models always asks first and lists them
- ✅ **⭐ 1–5 star ranks** — rate any model on the Recorder or Saved Models tab (click a star, click it again to clear; or right-click → **Set Rank** for one row or a whole selection at once). Sortable **RANK** column, shared per-model across both tabs, and saved between sessions. The rank also shows (and is clickable) next to the model's name in the embedded preview overlay, below the name on Player-tab grid tiles, and next to the name in the big Theater tile *(default UI only)*
- ✅ **Rank filter** *(default UI only)* — a **Rank: All ▾** dropdown next to the status filter on both the Recorder and Saved Models tabs shows only models ranked ★N-and-up (or only unranked ones); combines with the name and status filters
- ✅ **Hide cross-site recording** *(default UI, Saved Models tab)* — a checkbox at the bottom of the **Status ▾** dropdown hides any row whose linked identity (🔗) is recording on another site right now, regardless of that row's own status. Combine with **Status: Online** to see only models that are online *and* not already being captured under a different account elsewhere. "Clear filter" resets it along with the status checkboxes. Status, Rank and this checkbox are remembered per browser, so they survive a page reload
- ✅ **Model audit log** — every add/remove (Recorder and Saved), every rank change (old → new), VIP changes, imports/exports and Clear Recorder are appended as one JSON line each to `%LOCALAPPDATA%\Scr33nX\models_audit.log` (rotating, 2 MB × 3), tagged with the source (`ui` / `api` / `import`) — so you can always reconstruct when a model appeared, vanished, or changed rank. Rank changes now also show in the Activity Log
- ✅ **Config backups** — the settings file (models, Saved list, ranks) keeps 3 rotating backups; if it's ever corrupt/unreadable at startup, Scr33nX restores the newest good backup automatically instead of starting empty (the broken file is kept beside it as `.corrupt-<timestamp>`)
- ✅ Windows desktop notifications (recording started/stopped/split/dropped segments)
- ✅ Minimize to system tray
- ✅ **⛔ Force Quit / Terminate** — a header button (and tray-menu item) that hard-kills Scr33nX and all its child processes (ffmpeg, relay, Chromium) instantly, like Task Manager's *End Task*; confirms first only if a recording is active
- ✅ 🔒 Privacy Mode — idle screen cover
- ✅ Activity log with timestamps
- ✅ Settings saved between sessions (models, output folder, max size, etc.)

### Integrations
- ✅ Browser extension (Chromium **and** Firefox) — one-click add from a model's page, plus 1–5 star rating right from the popup (for models already in Saved Models or Recorder); local API, port 5200. Supports the optional API token (⚙ **API token…** link at the bottom of the popup)
- ✅ Extension live badges — dynamic toolbar badge (REC / ON / OFF / ★ on model pages, active-recording count elsewhere), status badges on model thumbnails while browsing the cam sites, and a right-click **Add to Recorder / Saved Models** menu on model links
- ✅ Linked identities — 🔗 link the accounts one model has on different sites (same or different usernames): her star rank stays identical everywhere, and the extension shows an **amber REC** badge + "already recording on …" warning when you open (or scroll past) her other account while one is recording — no more double-recording the same person. Managed in the web UI (**🔗 Links** on the Saved tab, with same-username suggestions), by the bot, or via the API
- ✅ Cross-site warnings in the app — the 🔗 marker on Recorder / Saved rows and Player tiles escalates live: amber **🔗⧉** = same person also in the Recorder on another site, red **REC·site** = a linked account is recording right now, **REC ×2** = both are (double capture). Hover it for the exact accounts. Starting a recording on a model whose linked account is already being recorded asks **"Record anyway?"** first (in the app *and* in the extension popup's inline Yes/Cancel confirm) — Cancel aborts, Yes proceeds. Adding without starting just shows an amber heads-up toast plus an Activity-log warning
- ✅ Telegram upload pipeline (optional) — converts finished recordings and uploads them to a Telegram group/topic
- ✅ **Chat-bot / agent control (OpenClaw)** — drive Scr33nX from your phone over Telegram/WhatsApp: text a link to record, stop one or all, add/remove from Saved, toggle the monitors/scanner/pipeline, and even open or close the app. Everything runs through the same local API. Full setup: **[OPENCLAW-HOWTO.md](docs/OPENCLAW-HOWTO.md)**.

---

> 📜 See **[CHANGELOG.md](docs/CHANGELOG.md)** for a running history of changes, **[RecordingLogics.md](docs/RecordingLogics.md)** for the deep technical recording reference, and **[CONTRIBUTING.md](docs/CONTRIBUTING.md)** for the documentation/release workflow.

---

## Requirements

- **Windows 10/11**
- **WebView2 Runtime** — required by the default UI, built into Windows 11; on Windows 10 it's normally installed already via Edge auto-update. If missing, the app tells you and links the installer (or use `Scr33nX-Classic.bat`, which doesn't need it — see *Two interfaces* below)
- **Python 3.10+** — https://python.org (check "Add Python to PATH" during install)
- **ffmpeg** — https://ffmpeg.org/download.html (its **ffplay** is used for the default external preview if mpv isn't installed)
- **Playwright Chromium** — only needed as the Stripchat fallback recorder
- **A proxy / VPN** *(optional)* — only if a site refuses your network (see **Proxy** in Settings below). `PySocks` (in `requirements.txt`) lets Scr33nX talk to SOCKS proxies
- **Preview player** — choose the engine in **⚙ Settings → Preview engine** (Auto / mpv / VLC):
  - *External preview* works out of the box with **ffplay** (bundled with ffmpeg). Install **mpv** (https://mpv.io) or **VLC** (https://videolan.org) for nicer windows.
  - *Embedded (in-app) preview*: the default UI has a **built-in player** — no extra install needed. The classic UI (`--classic`) uses **VLC** by default — install **VLC** (https://videolan.org); the `python-vlc` bridge is in `requirements.txt` and auto-finds your VLC (no DLL/PATH step; if the bridge is somehow missing, the classic UI offers a one-click install).
  - *mpv as the classic UI's embedded engine (alternative):* `pip install python-mpv` **and** drop the 64-bit **`libmpv-2.dll`** (from an *mpv-dev* build, e.g. https://sourceforge.net/projects/mpv-player-windows/files/libmpv/) into the Scr33nX **`src/`** folder — the app adds that folder to its DLL search path automatically.

---

## Installation

### 1. Install Python
Download from https://python.org. During install, **check "Add Python to PATH"**.

### 2. Install ffmpeg
Pick one:
- `winget install Gyan.FFmpeg` (easiest — the app finds the WinGet install automatically), **or**
- Download `ffmpeg-release-essentials.zip` from https://www.gyan.dev/ffmpeg/builds/, extract it, and place `ffmpeg.exe` in the Scr33nX folder, **or**
- Add ffmpeg to your system PATH.

### 3. Install Python dependencies
From the Scr33nX folder:
```
pip install -r requirements.txt
playwright install chromium
```
(`playwright install chromium` is only required for the Stripchat browser fallback — skip it if you don't record Stripchat.)

### 4. Run the app
Double-click **`Scr33nX.bat`** (launches the GUI with no console window).

### Two interfaces

Scr33nX ships with two interfaces on the same recording engine, same
settings, and same config files — pick whichever you prefer:

| | Launcher | Notes |
|---|---|---|
| **Default (recommended)** | `Scr33nX.bat` (or `Scr33nX-WebUI.bat`) | Modern native window (Windows WebView2) — smooth animations, drag-select, built-in preview player |
| **Classic** | `Scr33nX-Classic.bat` (or `Scr33nX.bat --classic`) | The original Tk interface, unchanged |
| **Service (no window)** | `python app_web.py --service` from `src\` | For a service manager such as MicroTerminal Manager: no window, no tray, no browser tab. The log and the browser/phone links print to the console, and Ctrl+C (the manager's **Stop**) shuts down cleanly. See [Running as a service](#running-as-a-service) |
| **Browser only** | `Scr33nX.bat --web` | The default UI in your normal browser at http://127.0.0.1:5250, with no app window. The tray icon's *Show* reopens the browser and its *Quit* stops Scr33nX |

While the default UI runs, it is **also** available in any browser at
**http://127.0.0.1:5250**, and on your phone if you allow it. See
[Browser & phone access](#browser--phone-access).

Only run **one instance at a time** — both share the same control port
(5200), and starting a second one closes itself with a warning.

### 5. Install the browser extension (optional)

The extension adds models to Scr33nX with one click while you're on their page, and lets you set a 1–5 star rank from the popup once the model is in Saved Models or the Recorder. The app must be running (it listens on `http://localhost:5200`).

It also shows live status without opening the popup:
- **Dynamic toolbar badge** — on a model's page the icon shows **BREC** (red: a Browser recording is saving; amber: paused; dark red **BR…**: its window is loading), **REC** (red, recording), **amber REC** (a linked account of this model is recording on another site), **ON** (green, online in your Recorder), **OFF** (grey, in Recorder but idle) or **★** (blue, in Saved Models). On every other tab it shows the **number of active recordings**. The popup lists the model's linked accounts with their live state and warns before you start a duplicate recording.
- **Listing badges** — on Chaturbate / Stripchat / Camsoda / MFC browse pages, thumbnails of tracked models get a corner badge (a large glowing **● REC** or **● BROWSER REC**, amber **❚❚ BROWSER REC** when paused, **BROWSER…** while its window loads, **ON** / **OFF**, or the model's **★ star rank** for Saved Models), so you can see who's already being recorded — and how you ranked them — while scrolling.
- **Highlight filter** — in the add-on popup, pick one or more of **● REC / ● Browser REC / Online / ★5 / ★4 / ★3 / ★2 / ★1 / No rank**; on browse pages every thumbnail that matches none of them goes dark (still visible, back to full brightness on hover), so the ones you care about stand out. Ranks match exactly. **clear** turns it off.
- **Dim filter** — same popup, under **Dim thumbnails**: the opposite of Highlight. Every thumbnail that matches any of your picks (**● REC / ● Browser REC / Online / Saved / ★5–★1 / No rank**) goes dark on the browse pages, back to full brightness on hover. **Saved** plus all five stars leaves only models you haven't saved or ranked bright. Models Scr33nX doesn't know are never dimmed by it, and nothing is dimmed while the app is closed.
- **Record on another site** — on a model's page, the popup has a button per linked account that's in Saved Models (**⏺ Record on Stripchat**, or **⇄ Move recording to Stripchat** while you're recording here). Moving starts the other recording first and stops this one only once video arrives; if it fails, this one keeps going. AUTO and Non-stop move along
- **Hover mini player** — rest the mouse on the thumbnail of a model that's online or recording in your Recorder and a small live player opens next to it (click it to toggle sound); it closes when you move away or scroll. Move the mouse onto the player for its control bar: **● REC / ■ STOP** (REC adds the model to the Recorder first if needed), **AUTO**, **＋ Recorder**, **☆ Saved**, plus the model's **★ rank** in the bottom bar (click a star to set it, the current one to clear). On the Small size the buttons show icons only. Turn on **Preview any model** to also preview Saved-only and untracked models (slower to start, and each preview is one extra lookup on the cam site). Popup → **⚙ Mini player** sets on/off, preview any model, size, hover delay (0.5–3 s), quality and start-muted. Needs the default (web) UI.
- **Right-click add** — right-click any model link/thumbnail → **Add to Scr33nX Recorder** or **Add to Scr33nX Saved Models**, without opening the model's page.

> **Firefox note:** MV3 host permissions are opt-in — after loading the add-on, open `about:addons` → Scr33nX → **Permissions** and grant access to the cam sites, or the listing badges won't appear. Also grant `127.0.0.1` there for the hover mini player.

**Chromium browsers (Chrome / Brave / Opera / Edge):**
1. Open `chrome://extensions` (or `brave://extensions`, `opera://extensions`, `edge://extensions`)
2. Enable **Developer mode** (toggle in the corner)
3. Click **Load unpacked** and select the `extension/Chromium` folder

**Firefox:**
1. Open `about:debugging#/runtime/this-firefox`
2. Click **Load Temporary Add-on…**
3. Select `extension/Firefox/manifest.json`

> Firefox removes temporary add-ons on restart; reload it after restarting, or package it as a signed add-on for a permanent install.

---

## Usage

*The steps below apply to both interfaces — the new default UI and the classic one (`--classic`) behave the same way; only the look differs.*

1. **Add models** using the left panel — enter the username (or paste a full model URL; the site is auto-detected) and select the site: `chaturbate`, `stripchat`, `camsoda`, or `myfreecams`
2. Click **▶ START MONITOR** — the app polls each model at the configured interval
3. When a model goes live, recording starts automatically and you'll get a notification
4. When the model goes offline, the recording stops automatically
5. If you set a **Max File Size**, the recording splits into numbered parts (`_part001`, `_part002`, …) automatically; a recording that never reaches the limit keeps a single, unsuffixed file
6. Watch the **↓ Mbps** meter in the header (the small red **avg** next to it is the last minute's average — the big number swings because every recording downloads its video in bursts) while recording several models — if your streams start dropping segments the **⚠ LOST** light lights up next to it (and you'll also get a warning notification)
7. **Rate models** — give any model 1–5 stars on the Recorder or Saved Models tab (click a star in the **RANK** column, or right-click → **Set Rank** to rate a whole selection), then click the `RANK` header to sort by it, or use the **Rank: All ▾** filter next to the status filter to show only ★N-and-up (or unranked) models. You can also rate from the browser-extension popup. Ranks stay with the model across both tabs and persist between sessions; every change is logged (Activity Log + `models_audit.log`)
8. **Preview a stream** — right-click an **online (or recording)** model on the **Recorder or Saved Models** tab → **Preview** to watch it live. (Offline models are skipped with a note — a dead stream can crash an embedded player.) It opens in an external mpv/VLC/ffplay window by default; choose the engine (Auto/mpv/VLC) and switch to an embedded in-app player under **⚙ Settings → Stream preview**
9. **Browser recording (Chaturbate, default UI only)** — on the **Recorder** or **Saved Models** tab (or a Player tile), tick up to 60 Chaturbate models that are online, right-click → **🎥 Browser Record**. One window per room opens, 2 s apart. The first time, click the site's age check / cookie banner in one window yourself (it's remembered after that). Windows can sit behind others or be minimized; the **Browser recordings** panel (bottom-right) shows each one's time, size and download speed (and the total speed in its title), with **Show** and **Stop**. The header's ↓ meter includes them; the download **speed limit** doesn't apply to them. A recording finishes when the show is over, when you close its window, or on **Stop**, and is saved as `<model>_CB_<date>_<time>.ts` (`_partNNN` when it reaches your **Max File Size**). Each room window is locked to the stream's **highest quality** (the player's quality menu only offers that one), so "Auto" can't drop quality mid-show. Once the video plays, the window shows **only the video** (no chat, menus or ads); press **F2** in the window to bring the full page back (and again to hide it). Top-left in the window, **■ Stop recording** pauses saving (the window stays open) and **● Start recording** resumes into a new `_partNNN` file. Everything is saved when the recording ends. Below them, the **☾ dim slider** darkens the video from 0 to 100% (recording isn't affected). With **🔗 All** (the default) the level is shared by every linked room window; it starts at the **Default dim** from Settings. Click it to switch that window to **— This** and dim it on its own; click again to link it back to the shared level. While a model is browser-recorded, its status on the Recorder / Saved Models tabs and Player tiles reads **BROWSER REC** (or **BROWSER…** while opening, **BROWSER PAUSED** when paused). The **▾** arrow (or a click on its title) slides the Browser recordings panel down to just its title bar and back up; the panel remembers this. **Watch in the Player:** a Chaturbate **Player tile** (and the extension's hover mini player) plays a model that's being browser-recorded straight from what its room window already downloads. Nothing is downloaded twice, and it's about 6–10 s behind the window. It keeps playing while the recording is paused and stops when the recording ends. For a Chaturbate model without a browser recording, the tile shows "Browser Record this model to watch it here". **REC / Stop:** on Chaturbate models the toolbar **▶ REC** / **⏹ Stop**, the right-click Start/Stop Recording and the Player's REC/Stop open or close Browser recording windows (one model or a selection). The **Status ▾** filter has a **Browser rec** choice. To record the next show, start it again, or turn on **AUTO**: a Chaturbate model with AUTO on gets a Browser recording window by itself when it comes online (instead of the normal recording, which Chaturbate refuses). AUTO opens windows one at a time, about 10 s apart, and reopens a room 2 minutes after a show ended if the model is online again. It waits until the model has gone offline and come back if you pressed **Stop**, closed the window, or the recording failed (if the room just showed no video, it tries again after 10 minutes). **Frozen video:** if the video stops for 30 s but the model is still live, the room is reloaded in its window and the recording goes on in a new `_partNNN` file. If 3 or more rooms are frozen at once, your PC or connection can't keep up, so AUTO opens no more windows until they recover (except for Non-stop models); the Activity Log says so. **Stop All Downloads** and **Clear Recorder** stop and save every open browser recording too. **Low disk:** with **⛔ Stop All on Low Disk Space** on, open browser recordings are stopped and saved when space runs low, and none can open until it recovers. Each window is a full browser page (very roughly 150–300 MB of memory), so many at once need a lot of RAM. **From the browser extension:** add the model to the Recorder from its room page; once it's online the popup shows **🎥 Browser Record** (and **Stop Browser Recording** while it runs). Works in the normal app, with `--web`, and with `--service` when started from your desktop (e.g. by a launcher/tray tool); the room windows always open on this PC's desktop. Not available when Scr33nX runs as a real Windows service (no desktop)

### Settings (⚙ Settings tab)

- **🎥 Browser recording** card:
  - **Auto record:** on (default) = a window saves video as soon as the stream plays. Off = windows you open start paused until you press **● Start recording** in them. Windows opened by a model's **AUTO** always record.
  - **Open new windows minimized:** room windows open on the taskbar and record from there (the Browser recordings panel's **Show** brings one up). Open one the first time to click the site's age check.
  - **Default dim:** the level every linked window's dim slider starts at. Saving a new value also moves the linked windows that are open.
  - **File size:** when a browser recording splits into `_partNNN` files: **Same as Max File Size** (default), **Never split** (one file per show), or **Split at my own size** (MB, browser recordings only). A change applies from the next part of recordings already running.
  - **Quality:** the best quality at or under your choice ("Unlimited" = highest), or the room's lowest if all are above it. Applies to windows opened after saving.

All settings live in the **⚙ Settings** tab (the left panel now holds just **Add Model** and the live status panel). Change anything there and click **Save Settings**.

The Settings tab also has a **🔍 System Check** panel that shows whether each external tool/package is found (ffmpeg, ffplay, mpv, VLC, python-vlc, python-mpv, tdjson, Playwright Chromium), and offers one-click fixes — **Add to PATH** for tools that are installed but not on your PATH, and **Install** for the optional Python packages / the Stripchat browser.

| Setting | What it does |
|---|---|
| Output Folder | Where recordings are saved |
| Max File Size (MB) | Split recordings into parts at this size (empty = unlimited) |
| Check Interval (sec) | How often each model's status is polled (default 30) |
| Max Quality (all models) | Global stream-quality cap: Unlimited / 1080p / 720p / 480p. Applied when a recording (re)starts. Right-click a model for a per-model override that beats this |
| Minimize to SysTray | Hide to the tray instead of the taskbar |
| Notifications | Master toggle for Windows toast notifications. *In the new web UI* this lives in its own **Notifications** box with per-type toggles (Recording started/stopped, Dropped segments, Quality downgraded, Low disk space), a toast-duration slider (1–5 s), and a **🌟 VIP List** — add models by right-clicking them, then enable **VIP only** to be notified for just those models |
| ⚠ Dropped-Segment Warnings | Toast when a recording is losing segments due to saturated bandwidth (always logged to the Activity Log regardless). A model simply going offline no longer triggers a false warning |
| ⛔ Stop All on Low Disk Space | Low-disk guard (off by default) with two configurable thresholds: **Stop below (GB free)** (default 20) and **Resume at (GB free)** (default 40). When the drive holding the output folder drops below the stop threshold, every active recording is stopped and no new recording can start (manual REC, auto-rec, restarts and file splits are all blocked) until free space climbs back up to the resume threshold or you uncheck this option. The gap between the two thresholds is deliberate — resuming right at the stop line would let a restarted recording immediately re-trip the guard. Blocked models show `Low disk` as their error; recovery is automatic. **Browser recordings are covered too:** open ones are stopped and saved, new ones (yours or AUTO's) are refused until space recovers, and AUTO then reopens its models that are still online. **Non-stop models are exempt:** they keep recording, and can start, below the threshold |
| ⬇ Auto-Downgrade Quality | Restart a stream one quality step lower when it keeps losing segments (≥10 s lost within 60 s). Only that stream is touched; manual per-model quality choices are respected. Not available for Stripchat |
| 🎭 Stripchat Browser Fallback | When Stripchat's browserless native path can't resolve a stream, fall back to the Playwright browser recorder. Enabled by default. Uncheck to record native-only — if native fails the stream is skipped and the browser never launches |
| 🔒 Privacy Mode | Idle screen cover. **Cover the screen after** sets how long the app must sit untouched first: 1–60 seconds (default 3). Touching or scrolling on a phone counts as activity |
| Open links with | Which browser **Open in Browser** uses: *Ask each time*, *System default*, or a specific installed browser. You're prompted the first time (with a *Remember my choice* option); change or reset it here anytime. Right-click → **Open in Browser (choose…)** picks a one-off browser without changing this default |
| Stream preview | How right-click → **Preview** plays a stream. **Mode:** *External window* (standalone player, lowest impact — default) or *Embedded (in-app)*. **Preview engine:** *Auto* / *mpv* / *VLC* (Auto uses whatever's installed; external also falls back to ffplay). Optional **Player path** points at a specific `mpv.exe`/`vlc.exe` |
| Max Player tiles | *(default UI only)* Caps how many tiles you can have open at once in the **▶ Player** tab (1–100, default 9). Every open tile streams live (muted), so this is also a bandwidth/CPU cap — lower it if opening many tiles strains your connection |
| Player tile quality | *(default UI only)* The **Quality** dropdown in the Player tab toolbar (*Max / 720p / 480p / 360p*, default **Max**) sets how much video tiles pull. Lower = far less bandwidth, so recordings are never starved; it doesn't change what recordings capture. Remembered between runs. Tiles that are off-screen, filtered out, or on another tab pause automatically and resume when shown |
| 🚦 Speed limits | *(default UI)* **Download limit** caps every byte Scr33nX pulls from the sites' video servers — all recordings and Player tiles together (not Browser recordings, which download in their own windows). **Upload limit** caps the Telegram upload workers combined. Both in **Mbps** (8 Mbps ≈ 1 MB/s; the hint under the fields shows the MB/s equivalent), **0 = unlimited** (default), applied as soon as you Save. ⚠ Live streams can't be slowed down — a download cap below what your active recordings need (≈5–6 Mbps per 1080p stream) makes them drop segments; pair it with **Max Quality** / the Player **Quality** dropdown instead of starving recordings. The classic UI honours the saved values but has no field for them — edit `dl_limit_mbps` / `ul_limit_mbps` in the config file |
| GPU / rendering flags | *(default UI only, experimental, off by default)* Passes extra Chromium rendering flags (GPU rasterization, zero-copy video, no background/occlusion throttling) to the web view. Takes effect after restarting Scr33nX |
| Performance snapshot | *(default UI only)* **Capture (10 s)** samples where the app spends CPU — per thread group, the functions involved, and relay cache/queue numbers — and shows a copyable report (also saved as `perf_snapshot_*.txt` next to the logs). Run it while the lag is happening. Nothing is sent anywhere |
| 🌐 Proxy | *(default UI)* Send Scr33nX's traffic for a site through a **SOCKS5/HTTP proxy** — for when a site's video servers refuse your network (e.g. Chaturbate answering **403** to your whole network, while it works through a VPN). **Default proxy** applies to every site without its own; each site (Chaturbate, Stripchat, Camsoda, MyFreeCams) can have its own, or `direct` to never use the default. Empty = connect directly. Each row has a **Test** button that shows the proxy's exit IP and, for Chaturbate, whether the video servers accept it. Chaturbate's room lookups stay direct (only its video servers are gated); every other site's lookups and video use the proxy. Local traffic (the relay, the control API) and the rest of your PC are never proxied. Free option: install **Cloudflare WARP** (1.1.1.1), run `warp-cli mode proxy` + `warp-cli connect`, and enter WARP's proxy address (port 40000 on the same computer). Applies on Save to new requests (a recording already running keeps its route until it restarts). Stripchat's browser fallback supports proxies without a username/password. The classic UI applies the setting but has no field for it — edit `proxy_default` / `proxies` in the config file |
| 🛡️ Chaturbate protection | *(default UI; on by default)* **Auto-pause:** after **N** different Chaturbate models are refused (403) within **X seconds**, Chaturbate pauses for the **first pause** (default 2 min). During the pause no recordings start and Player tiles wait. Recordings already running keep going. One stream is then tested: if it plays, recordings come back gradually; if not, the pause doubles, up to the **longest pause** (default 30 min). An optional **fallback proxy** carries Chaturbate video during a pause instead. The live status line shows the state, and **Resume now** ends a pause. **Start gradually:** at most **N** Chaturbate recording starts per minute (default 10). This always applies for 5 minutes after a pause, even when switched off. |
| 📱 Web & phone access | *(default UI; on by default for this PC only)* **Open Scr33nX in a browser on this PC** serves the UI at `http://127.0.0.1:5250`. **Allow phone access** also lets devices on your network in. On the phone, open the short address shown in this card (`http://<PC-IP>:5250`) and type the 6-character **access code** shown next to it, once; the phone then remembers it. You can also type your own code (letters/numbers, at least 4) and click **Set code**. **🔄 New code** makes a random one. Either way, phones must enter the new code. Applies on Save. See [Browser & phone access](#browser--phone-access) |
| API token (Local API) | *(default UI; optional, empty by default)* Shared secret for the port-5200 control API. When set, every request must send it in the `X-Api-Token` header or get **401** — blocks other local apps/webpages from controlling Scr33nX. Give the same token to the browser extension (**⚙ API token…** in its popup) and to the OpenClaw bot (`SCR33NX_TOKEN` env var; the bundled `scr33nx_ctl.py` also reads it from the config file automatically). It also covers the browser page: with a token set, `http://127.0.0.1:5250` needs the key too, so open it with the link shown under **📱 Web & phone access**. Applies immediately on Save |

---

## Output Files

Files are saved to the configured output folder (default: `~/Videos/StreamRecorder`).

**Filename format:**
```
modelname_CB_20240515_143022.ts            ← single file (no split)
modelname_ST_20240515_143022.ts
modelname_CS_20240515_143022_part001.ts    ← split into parts
modelname_CS_20240515_143022_part002.ts
```

- A recording that never hits the **Max File Size** limit is one unsuffixed file. When it splits, every part of that recording shares the same timestamp and is numbered `_part001`, `_part002`, … (3-digit). The same `_partNNN` scheme is used by the Telegram pipeline when it splits a `.mp4` for upload.
- `CB` = Chaturbate, `ST` = Stripchat, `CS` = Camsoda, `MFC` = MyFreeCams
- `.ts` container — plays in VLC, MPV, or any player that supports MPEG-TS
- Convert to `.mp4` with: `ffmpeg -i input.ts -c copy output.mp4`

---

## File Splitting

Set **Max File Size (MB)** in the settings panel. When the current recording file reaches that size, the recorder:
1. Stops the current ffmpeg (or Playwright) process gracefully so the `.ts` trailer flushes
2. Re-fetches the stream URL
3. Starts a new file with the next part number
4. Sends a notification

This keeps individual files manageable while never missing a moment of the stream.

---

## Telegram Upload Pipeline (optional)

The **Output / Upload** tab can convert finished `.ts` recordings to `.mp4` and upload them to a Telegram group/topic automatically.

The pipeline has **two independent stages** you can run alone or together, via the **Stages** checkboxes at the top of the tab:

- **① Convert .ts → .mp4** — converts (and size-splits) finished recordings into `.mp4` files in the converted folder, and *keeps* them. Use this on its own to get `.mp4` files without uploading anywhere. No Telegram setup needed. The split size follows the same **Max File Size** setting as the recorder; if Upload (②) is also enabled, it's additionally capped at Telegram's own ~3.8 GB per-file upload limit, whichever is smaller.
- **② Upload .mp4 to Telegram** — uploads `.mp4` files from the converted folder to your Telegram group/topic. Run it together with ① for the full convert-then-upload flow, or on its own to upload `.mp4` files you already have.

**Stand-by model:** the pipeline starts even with *no* stage checked — it simply sits in **● STAND BY** doing nothing. Tick stages at any time and they take effect immediately; the header shows **● CONVERTING**, **● UPLOADING**, or **● CONVERTING & UPLOADING** accordingly. Unchecking a stage stops it after its current task finishes (a conversion or an upload in progress is never interrupted). No stop/restart is ever needed to change stages — including turning Upload on for the first time (it connects to Telegram on demand, reusing your saved session).

Telegram credentials are only required once you enable **②**; if they're missing, the pipeline log says so and Upload stays idle until you fill them in, save, and re-tick Upload.

**First time? Use the wizard.** Click **🧙 Setup Wizard** at the top of the Output / Upload tab for a guided, step-by-step setup — it walks you through the API ID/Hash, the destination group/topic, and optional folders, saves everything, and can start the pipeline for you (you'll be prompted for your phone number and login code on first connect).

To set it up manually instead:

1. Get your `api_id` / `api_hash` from https://my.telegram.org
2. Fill in the **Telegram / Pipeline settings** in the Output / Upload tab (group ID, and how to pick the topic, below)
3. Start the pipeline and tick the stages you want, whenever you want

**Where videos go — Upload to:**
- **One fixed topic (Topic ID):** every video goes to the **Topic ID** you
  enter. Use 0 (or 1 for *General*) if the group has no topics.
- **A topic per model (auto-created):** each model gets their own topic, named
  after the model. The first upload for a model reuses a topic with that name
  if one exists; otherwise it creates one. The mapping is remembered in
  `topics.json` inside the TDLib session folder. If you delete a model's topic
  in Telegram, the next upload creates a new one. This needs a group with
  **Topics** turned on, and your account must be allowed to create topics
  (an admin with *Manage topics*, or a group where members may create them).

You can switch modes at any time; the choice saves as soon as you pick it (the
Setup Wizard asks too). A running pipeline uses the new choice from its next
upload. The classic UI follows the saved choice but has no switch for
it.

To keep uploads from saturating your connection, set an **Upload limit** under **⚙ Settings → 🚦 Speed limits** (Mbps, shared by all upload workers).

Settings (including the stage choices) are stored in `Pipeline/pipeline_settings.json`. The Upload stage requires the `tdjson` package (installed via `requirements.txt`); the Convert-only stage does not.

---

## Browser & phone access

The default UI isn't tied to its window. While Scr33nX runs, open
**http://127.0.0.1:5250** in any browser on the same PC and you get the same
app, live. To skip the window entirely, start `Scr33nX.bat --web`.

**On your phone (same Wi-Fi):**
1. **⚙ Settings → 📱 Web & phone access** → switch on **Allow phone access** → **Save**.
2. On the phone, open the address shown there, e.g. `http://10.0.0.14:5250`.
   It asks for the 6-character **access code** shown next to it (upper/lower
   case and spaces don't matter). Enter it once and the phone remembers it for
   a year, so bookmark the page. The card also has a one-step link with the
   code built in (`…/?k=CODE`) if you'd rather send yourself a link.
3. The first time, Windows may ask whether Python may accept connections on
   private networks. Allow it.

On a phone, **☰** opens Add Model and the live dashboard. Rows show as cards,
and the Player streams through Scr33nX itself.

**Phone toolbars:** each tab has two short rows so the list gets the screen.
The first row is the search box and a **⋯** button; the second is **Sort**,
**Status** and **Rank**.
- **Sort** replaces the column headers: pick Model, Rank, Status, Size, Auto
  or Saved. Tap the same one again to flip the order.
- **⋯** holds the rest of the buttons: Start/Stop Monitor, Remove Offline,
  Clear Recorder and Stop All Downloads in Recorder; Add Model, Start/Stop
  Scanner, Links, Export and Import in Saved Models; Fill Top Ranked and
  Clear Player in Player. When rows are selected, REC, Stop, Toggle AUTO,
  Remove and Add to Saved appear at the top of the Recorder's **⋯** menu.
- **Player:** Grid / Theater, the tile count and **＋ Add Tile** share the
  first row. Theater has one phone layout (big video, thumbnails in a row
  underneath), so the Strip: Bottom / Side switch is hidden.

**Selecting many models on a phone:** hold a row, then slide your finger up or
down to select every row you pass, like Google Photos. Start the slide on
the checkbox column to skip the hold. Checked rows are tinted. At the screen edge the
list scrolls by itself, and sliding back un-selects. While rows are selected,
tap to add or remove one. The bar at the bottom has **All**, **Actions** (the
row menu, applied to every selected row) and **✕**.

**One Player for every screen:** the Player's tile list is shared. Tiles you
add or close on the phone appear or disappear in the PC browser and the app
window too. Each screen plays its own video and keeps its own Grid/Theater
layout, and screens not showing the Player tab don't stream. The list resets
when Scr33nX restarts.

A few things work differently in a browser:
- **Browse…** for the output folder asks you to type the path on the PC.
- **Export** downloads the file.
- **Import** opens the browser's file picker.
- The Telegram login code prompt appears in whichever window or browser is
  open.

**Safety:** this PC's address only answers this PC. Other devices need the
access code, so don't share it. After 8 wrong codes, a device must wait 10
minutes, and after 40 wrong codes from all devices, everyone does. Use
**🔄 New code** if the code leaked.
Access is only granted to devices on your network: don't forward port 5250 on
your router.

---

### Running as a service

To keep Scr33nX running in the background under a service manager (e.g.
MicroTerminal Manager) and use it only from the browser or your phone, add a
service that runs:

| Field | Value |
|---|---|
| Command | `C:\…\Python314\python.exe app_web.py --service` |
| Working folder | the repo's `src` folder |
| Port / URL | `5250` / `http://127.0.0.1:5250` |
| Stop grace | 10 s (lets recordings close their files) |

Only one copy of Scr33nX can run at a time. While the service runs, open the
browser page instead of `Scr33nX.bat`; the .bat would say it's already running.
If the desktop app is open when the service starts, the service prints
*already running* and exits.

---

## Local Control API (port 5200)

While Scr33nX is running it serves a small HTTP API on `http://127.0.0.1:5200`, used by the browser extensions **and** by external automation (e.g. the OpenClaw chat bot — see **[OPENCLAW-HOWTO.md](docs/OPENCLAW-HOWTO.md)**). It is loopback-only (no remote access) and open by default; set an **API token** in ⚙ Settings → Local API to require every request to carry it in the `X-Api-Token` header (or `?token=` on GETs) — anything without it gets `401 unauthorized`. The browser extension (⚙ **API token…** in its popup) and `scr33nx_ctl.py` (reads the config file, or the `SCR33NX_TOKEN` env var) both support it.

| Method & path | Body | Action |
|---|---|---|
| `GET /status` | `?name=&site=` | model state: `in_recorder`, `in_saved`, `status`, `auto`, `rank` |
| `GET /models` | — | bulk snapshot: every Recorder + Saved model with the same per-model fields as `/status`, plus per-model `aka`/`linked_recording`/`brec` (Browser recording: `rec`, `paused`, `wait` or null), a global `recording` count and `brec_recording` (browser recordings saving) — one call for clients tracking many models (the extension badges use it) |
| `GET /preview` | `?name=&site=&quality=&any=` | live relay URL for an online/recording Recorder model (`quality` = height cap in px, 0 = Max; `any=1` also resolves models the Recorder doesn't track, fresh from the site) — what the extension's hover mini player plays. Web UI only |
| `GET /links` | — | identity groups (`links`) + same-username-on-another-site `suggestions` |
| `POST /link` | `{a:{name,site}, b:{name,site}}` | mark two tracked models as the same person — ranks sync across the group (highest wins), `/status` & `/models` report the aliases |
| `POST /unlink` | `{name, site}` | remove one model from its identity group |
| `GET /dashboard` | — | aggregate snapshot: per-site (`CB`/`SC`/`CS`/`MFC`) + `all` totals of `total`/`recording`/`online`/`offline`/`browser` (`browser` = Chaturbate models with a live Browser recording window; they're not counted as online/offline) and `data` (bytes downloaded since the app started; default UI only) |
| `POST /add` | `{name, site, target}` | add to `recorder` or `saved` |
| `POST /record` | `{name, site, action}` | `start` / `stop` recording one model |
| `POST /record_on` | `{name, site, to:{name,site}}` | record the same person on another site (added to the Recorder if needed; Chaturbate uses a Browser recording window). If `{name, site}` is being recorded it's stopped once the other one has video, and AUTO/Non-stop move along. Answers `{ok, message}` or `{ok: false, error}` when done, up to ~2 min |
| `POST /browser_record` | `{name, site, action}` | Chaturbate only: `start` opens a Browser recording window for an online model (like right-click → 🎥 Browser Record), `stop` ends and saves it. `/status` reports `brec_ok` (available on this PC) and `brec` (latest state: `opening`/`loading`/`recording`/`saving`/`done`/`failed`). Web UI only |
| `POST /auto` | `{name, site, enabled}` | toggle AUTO for a model |
| `POST /rank` | `{name, site, rank}` | set a model's 0–5 star rank (`0` clears); the model must already be in Saved Models or the Recorder |
| `POST /remove` | `{name, site, target}` | remove from `recorder` or `saved` |
| `POST /stop_all` | — | stop every active download, stop and save every browser recording + clear all AUTO (Non-stop models are left recording, AUTO kept) |
| `POST /clear` | — | pause **both** monitors, force-stop all downloads, stop and save every browser recording, clear AUTO, remove every Recorder model (Saved list kept; scanner paused so nothing resumes). Non-stop models stay in the list, still recording |
| `POST /monitor` | `{target, enabled}` | start/stop the `recorder` monitor or `saved` scanner |
| `POST /pipeline` | `{enabled}` | start/stop the pipeline (starts in stand-by) |
| `POST /pipeline/stage` | `{convert?, upload?}` | tick/untick the Convert and/or Upload stages; applies live if running, otherwise on next start |
| `POST /quit` | — | gracefully shut the app down |

A command-line helper, **`src/scr33nx_ctl.py`**, wraps all of these (plus `open`, which launches the app) — run `python src/scr33nx_ctl.py --help` for the subcommands.

---

## How recording works (architecture notes)

> 📄 **Full technical reference:** see **[RecordingLogics.md](docs/RecordingLogics.md)** for the complete, per-site "how to make it work" documentation — resolver protocols, the relay internals, the Stripchat MOUFLON/Playwright paths, the MyFreeCams FCS websocket, exit codes, and a troubleshooting map. That file is written so another engineer (or LLM) can pick up the recording pipeline cold.

- **Local relay** (`src/cb_relay.py`): ffmpeg never talks to the CDN directly. All HLS traffic goes through a relay on `127.0.0.1` which:
  - pins the **highest-bitrate variant within your quality cap** (per-model override → global setting → unlimited) so quality can't silently change mid-recording,
  - **prefetches upcoming segments in parallel** (64 shared workers, in-memory cache) so ffmpeg is served instantly and falling behind the live window — the cause of 1–2 s timestamp jumps — is avoided,
  - survives the CDN's mid-segment TLS resets that corrupt direct ffmpeg downloads,
  - detects segments that expired before they could be downloaded and reports them (Activity Log + optional notification),
  - feeds the **bandwidth meter** (counts every byte fetched upstream).
- **Proxy** (`src/netproxy.py`): per-site, optional. When set, the relay fetches that site's video through the proxy (for Chaturbate this replaces the IPv4/IPv6 fallback — the proxy picks the route; Chaturbate's room lookups stay direct). The other sites' lookups, the MFC websocket and the Stripchat browser fallback use theirs too. Local traffic (relay, control API) is never proxied. See **Proxy** under Settings and the *refused network* section of [RecordingLogics.md](docs/RecordingLogics.md)
- **Chaturbate / Camsoda**: public HLS resolver → relay → `ffmpeg -c copy`
- **MyFreeCams**: no public API — a guest login over MFC's FCS websocket (`src/mfc.py`) resolves the model's video state + HLS edge, then relay → `ffmpeg -c copy`
- **Stripchat**: native MOUFLON-decrypting path through the relay (no browser) when possible; otherwise a Playwright-driven Chromium session (`src/stripchat_live.py`) writes the MPEG-TS directly. *Note: the browser fallback doesn't pass through the relay, so it isn't counted by the bandwidth meter.*
- **Extension API**: the app serves a small local HTTP API on **port 5200** used by the browser extensions

---

## Notes

- The app polls each model every N seconds (configurable, default 30s)
- If a model is in a private show or temporarily offline, the app keeps checking and resumes when they go public/online
- All settings are saved automatically when you click "💾 Save Settings". Models, AUTO flags, Saved Models and **star ranks** are also saved to disk **immediately on every change** (including changes made from the browser extension), so an abrupt close doesn't lose them
- The settings file keeps **3 rotating backups** (`.bak`/`.bak2`/`.bak3` next to `~/.streamrecorder_config.json`). If the file is ever unreadable at startup, Scr33nX restores the newest good backup automatically (the broken file is preserved as `.corrupt-<timestamp>`) — your Saved Models and ranks can no longer be lost to a corrupt config
- Every model-list change (add/remove/rank/VIP/import/export/clear) is also appended to `%LOCALAPPDATA%\Scr33nX\models_audit.log` as one JSON line with a timestamp and source (`ui`/`api`/`import`) — check it when you want to know when/how a model appeared, vanished, or changed rank
- **Run only one Scr33nX at a time.** Two instances share the same settings file and overwrite each other's models/ranks. If you launch a second one it now warns you at startup (the control port is taken) and offers to close itself — accept unless you really know what you're doing
- Changing or clearing an **existing** star rank by clicking the RANK column asks for confirmation first (misclick guard, app only); rating an unranked model stays one-click, and the browser extension is never prompted
- If many simultaneous recordings drop segments (watch for ⚠ warnings), your total internet bandwidth is the limit. Each 1080p stream needs roughly 5–6 Mbps sustained. In order of preference: set a global **Max Quality** cap (720p roughly halves usage vs. unlimited), enable **⬇ Auto-Downgrade** so only struggling streams lose quality, or record fewer models at once.
- For bug reports, attach `streamrecorder.log` (in `%LOCALAPPDATA%\Scr33nX`) — it contains everything the Activity Log shows plus ffmpeg/relay internals, from either interface (they share the same log file).
