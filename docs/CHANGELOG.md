# Changelog

All notable changes to **Scr33nX** are documented here.

The format is loosely based on [Keep a Changelog](https://keepachangelog.com/).
Dates are `YYYY-MM-DD`. Versioning starts at **V1.0**; earlier entries are
grouped by date / milestone.

---

## [Unreleased]

### Added
- **Extension: record on another site.** On a model's page, the add-on popup
  now has a button for each linked account in Saved Models, e.g. **⏺ Record on Stripchat**. If
  you're already recording on the page's site it becomes **⇄ Move recording
  to Stripchat**: the other recording starts first, and this one stops only
  once video arrives there. If that fails, your recording carries on. AUTO
  and Non-stop move along. Chaturbate records in a Browser recording
  window. New API endpoint `POST /record_on`. Restart Scr33nX and reload the
  extension to get it.
- **Extension: Browser REC filter.** **Highlight** and **Dim thumbnails** have
  a **● Browser REC** choice for models in a Browser recording window.
  **● REC** now means normal recordings only.
- **Extension warns about browser recordings on a linked account.** The popup's
  "Already recording on…" note now also covers Browser recordings.
- **Extension: dim thumbnails.** Under **Highlight thumbnails** in the add-on
  popup there's now **Dim thumbnails**: pick any mix of **● REC**,
  **● Browser REC**, **Online**, **Saved**, **★5–★1** and **No rank**, and
  those models go dark on the browse pages (hover to light one up). Pick
  **Saved** and all five stars to keep only models you haven't saved or ranked
  bright. Models you haven't added to Scr33nX are never dimmed by it. Works
  together with Highlight. This replaces **Hide thumbnails**, which removed
  them; your picks are kept. Reload the extension and refresh open tabs.
- **Non-stop mode.** Each Recorder model has a **Non-stop** switch next to
  AUTO. A Non-stop model keeps recording through **Stop All Downloads**,
  **Clear Recorder** (it also stays in the list), **Stop Monitor / Scanner**
  and the **low-disk guard**. Only stopping that model on its own ends its
  recording. If you stop a selection of several models, the Non-stop ones are
  skipped and Scr33nX tells you. Works for normal and browser recordings.
  Also on the Player's big tile, in the right-click menus and in the toolbar
  (**∞ Non-stop**, in **⋯** on a phone). Closing Scr33nX still stops
  everything. Note: with the low-disk guard on, Non-stop recordings can fill
  the drive.
- **Data used per site.** Each site's heading in the Recorder list and its row
  in the live panel show how much was downloaded from it since Scr33nX
  started (**↓ 3.2 GB**), with the total under **ALL**. It counts recordings,
  browser recordings, Player tiles and previews. Stripchat recordings that
  use the Playwright browser fallback aren't counted. `GET /dashboard` has
  the same figure as `data` (bytes).
- **Browser recording for Chaturbate.** Chaturbate's video servers now only
  serve real browsers, so normal Chaturbate recording is refused (the
  **Chaturbate paused** tiles). On the **Recorder** or **Saved Models** tab
  (or a Player tile), tick up to 60 online Chaturbate models, right-click →
  **🎥 Browser Record**. Each room opens in
  its own window, with images, page sounds, ads and chat blocked, and Scr33nX
  saves the video that page's player downloads: same quality, no
  re-encoding, nothing downloaded twice. Click the site's age check once the
  first time. A **Browser recordings** panel shows time and size with
  **Show** / **Stop**. Each recording ends with the show and is saved as a
  normal `.ts` in your output folder. Rooms never open or reopen by
  themselves. Works in the app window, with `Scr33nX.bat --web`, and with
  `--service` when it's started from your desktop (e.g. by a launcher). The
  room windows open on this PC's desktop. Not available as a real Windows
  service. Room windows are locked to the stream's highest quality, so the
  player's "Auto" can't drop it mid-show. Once the video plays, the window
  shows only the video, filling the window (no chat, menus or ads); press
  **F2** in the window to toggle the full page.
- **Stop in a browser recording window turns AUTO off.** Pressing
  **■ Stop recording** in a room window also switches that model's AUTO off,
  so the next check can't start it again. **● Start recording** doesn't
  switch AUTO back on.
- **AUTO uses Browser recording for Chaturbate.** A Chaturbate model with
  AUTO on now opens a Browser recording window by itself when it comes online,
  instead of the normal recording Chaturbate refuses (which also kept tripping
  the **Chaturbate paused** protection). It reopens 2 minutes after a show
  ends if the model is still online. After you press **Stop**, close the
  window, or a recording fails, it waits until the model has gone offline and
  come back. Up to **60** browser recordings can run at once (was 10).
- **Browser recording status, panel arrow and in-window buttons.** A model
  being browser-recorded now shows **BROWSER REC** in the status column
  (Recorder, Saved Models, Player tiles) instead of a plain ONLINE. The
  **Browser recordings** panel has a **▾** arrow that slides it down to its
  title bar and back up (remembered), and its list scrolls under a fixed title.
  Each room window has **■ Stop recording** / **● Start recording** buttons in
  the top-left: Stop pauses saving without closing the window, and Start
  resumes into a new part file.
- **Dim slider in Browser recording windows.** Under the Stop/Start button, a
  slider dims the video from 0 to 100%. By default every window shares one
  level (moving it in one window moves them all). Click **🔗 All** to make a
  window keep its own level, and click again to rejoin.
- **Settings → 🎥 Browser recording card.** **Auto record** (off = windows you
  open start paused until you press **● Start recording**; AUTO-opened
  windows always record), **Default dim** (where every linked window's slider
  starts; saving moves the open ones), and **Quality** (best at or under your
  choice instead of always the highest).
- **REC and Stop work for browser recording.** On Chaturbate models, the
  toolbar **▶ REC** / **⏹ Stop** buttons, the right-click Start/Stop Recording
  entries and the Player's REC/Stop now open or close a Browser recording
  window (one model or a whole selection), since Chaturbate refuses normal
  recording. Models already in a window are left alone; offline ones are
  skipped and listed in the log.
- **Browser rec status filter.** The **Status ▾** filter on the Recorder,
  Saved Models and Player tabs has a **Browser rec** choice; models in a
  Browser recording window no longer match **Online**.
- **Open browser-recording windows minimized.** New setting in the
  🎥 Browser recording card: room windows open on the taskbar and keep
  recording there; the panel's **Show** brings one up.
- **Live panel counts browser recordings.** The sidebar's live panel has a
  **◉ BROWSER** column (and a striped bar segment) for Chaturbate models in a
  Browser recording window, and **LIVE** now counts them, instead of showing
  them as ONLINE with 0 LIVE. `GET /dashboard` has the same `browser` count.
- **Extension shows browser recordings without opening the popup.** The
  toolbar icon shows **BREC** on the page of a model being browser-recorded
  (amber when paused, **BR…** while its window loads) and counts browser
  recordings in the global number; thumbnails get a glowing
  **● BROWSER REC** badge (amber **❚❚ BROWSER REC** when paused).
- **Browser recording file size.** The 🎥 Browser recording settings card has
  a **File size** choice: follow **Max File Size** (as before), **never split**
  (one file per show), or split at its own size used only for browser
  recordings. The card is also split into clear sections now.
- **Watch browser recordings in the Player.** Chaturbate Player tiles (and
  the extension's hover mini player) now play a model that's being
  browser-recorded, using the video its room window already downloads, so
  nothing is downloaded twice. It's about 6–10 s behind the window. Chaturbate
  tiles no longer try the direct stream, which Chaturbate refuses (and which
  kept tripping **Chaturbate paused**); without a browser recording they show
  "Browser Record this model to watch it here".
- **Browser Record from the browser extension.** Add a Chaturbate model to the
  Recorder from its room page; once it's online the popup offers
  **🎥 Browser Record**, then **Stop Browser Recording** while it runs (Chrome
  and Firefox). New local API endpoint `POST /browser_record`.
- **Filters remember your picks.** The **Status ▾** (including **Hide
  cross-site recording**) and **Rank ▾** filters on the Recorder, Saved Models
  and Player tabs now stay as you left them when the page reloads, e.g. after
  switching browser tabs or apps on a phone. Each browser keeps its own
  choices; **Clear filter** resets them.
- **Use Scr33nX in a browser.** The default UI is now also served at
  **http://127.0.0.1:5250** — open it in Chrome, Edge or Firefox on this PC
  while Scr33nX runs. Everything works the same as in the window. To run with
  no window at all, start **`Scr33nX.bat --web`**. That opens the browser, and
  the tray icon's *Show* opens it again.
- **Run Scr33nX as a background service.** `python app_web.py --service`
  (from `src\`) runs Scr33nX with no window, tray icon or browser tab, so a
  service manager such as MicroTerminal Manager can keep it running. The
  activity log and the PC/phone links appear in the manager's console. Its
  **Stop** shuts Scr33nX down cleanly.
- **Phone access.** Turn on **⚙ Settings → 📱 Web & phone access → Allow
  phone access**, Save, and open the short address shown there (e.g.
  `http://10.0.0.14:5250`) on a phone on the same Wi-Fi. It asks once for the
  6-character **access code** shown next to the address, then remembers it.
  Other devices on the network can't get in without the code, and repeated
  wrong guesses are blocked. Choose your own code with **Set code**, or make a
  random one with **🔄 New code**.
- **Phone layout.** On a narrow screen, the sidebar (Add Model and live
  dashboard) moves behind a **☰** button and recorder rows become two-line
  cards. In Theater mode the big video fills the phone's width (portrait) or
  height (landscape), with the other tiles in a sideways row underneath. The tabs scroll sideways. The Player tab works on
  the phone too.
- **Privacy Mode delay is adjustable.** Under **⚙ Settings → Behavior → 🔒
  Privacy Mode**, the new **Cover the screen after** box sets how many seconds
  the app must sit untouched before the cover appears: 1 to 60 (default 3,
  the old fixed value).
- **Compact phone toolbars.** On a phone each tab's toolbar is two short rows
  instead of a wall of buttons: search and a **⋯** menu, then **Sort**,
  **Status** and **Rank**. **Sort** does what tapping a column header does on
  the PC (Model, Rank, Status, Size, Auto, Saved; tap again to flip). **⋯**
  holds the other buttons (Start/Stop Monitor, Remove Offline, Clear
  Recorder, Stop All Downloads, Links, Export, Import, Fill Top Ranked…) and,
  when rows are selected, REC / Stop / Toggle AUTO / Remove / Add to Saved.
  In Theater on a phone, the big tile's controls sit on two tidy lines, the
  thumbnails are smaller, and the Strip: Bottom / Side switch is hidden
  because it had no effect there. The PC layout is unchanged.
- **Select many models at once on a phone.** In Recorder and Saved Models,
  hold a row for a moment, then keep your finger down and slide up or down.
  Every row you pass is selected, and sliding back un-selects. Start on the
  checkbox column to skip the hold and select as soon as you slide. Checked
  rows get a light red tint (in the app window too). At the top or
  bottom edge the list scrolls by itself, like Google Photos. While rows are
  selected, a tap adds or removes one, and a bar at the bottom shows the count
  with **All**, **Actions** (the usual row menu, for all selected rows) and
  **✕** to clear.
- **The Player is the same on every screen.** Tiles added or closed on the
  phone, in a PC browser or in the app window show up everywhere within about
  a second. Each screen keeps its own layout (Grid/Theater) and plays its own
  video; tiles on a screen that isn't showing the Player stay paused.
- **A Telegram topic per model.** Output / Upload → **Upload to** now has two
  modes: **One fixed topic**, which works as before, or **A topic per model**.
  In per-model mode, the first upload for a model creates a topic named after
  them, or reuses one that already has that name, and all of their videos go
  there. If a topic is deleted, the next upload makes a new one. You can
  switch modes at any time, even while the pipeline is running. The group must
  have Topics turned on, and your Telegram account must be allowed to create
  topics.

- If you've set an **API token**, the browser page on this PC also needs its
  key. Open it with the link shown under **📱 Web & phone access**.

### Changed
- **Removing from Saved Models always asks first.** Whether you remove one
  model or a whole selection, from the Saved Models tab, the Recorder or a
  Player tile, Scr33nX now lists the models and waits for you to confirm.
  Restart Scr33nX to get it.
- The app window now keeps its browser data between launches (in
  `%LOCALAPPDATA%\Scr33nX\webview`), so the site's age check in Browser
  recording windows and your saved filters survive a restart. Background
  throttling is always off, so covered or minimized windows keep playing.
- Telegram uploads now also send the topic in the format the bundled TDLib
  (1.8.64) uses, alongside the older one.

### Fixed

- **Browser recordings no longer stop when a live room freezes.** If the video
  stopped for a minute, Scr33nX took it as the end of the show, closed the
  window and left at least 2 minutes unrecorded. Now it checks whether the
  model is still live and, if so, reloads the room in the same window and
  keeps recording in a new part.
- **AUTO no longer overloads the PC.** It opens Browser recording windows one
  at a time instead of in bursts, and waits while 3 or more rooms are frozen
  (Non-stop models still open). It also retries a room that showed no video
  after 10 minutes instead of giving up until the model went offline.
  Restart Scr33nX to get these fixes.
- **Speed meter now counts browser recordings.** The ↓ meter ignored them, so
  it could show 0 while dozens of rooms were downloading. They're now in the
  header total, and the **Browser recordings** panel shows each room's speed
  and the total. (The download speed limit still can't slow them.)
- **Low-disk guard now covers browser recordings.** With **⛔ Stop All on Low
  Disk Space** on, browser recordings kept writing and new ones could still
  open while the app said recording was blocked. Now open ones are stopped
  and saved, and new ones (yours or AUTO's) are refused until free space
  reaches the resume level; AUTO then reopens its models that are still
  online. It works with monitoring off too.
- **Stop All Downloads and Clear Recorder now stop browser recordings.** They
  left them running; now every open one is stopped and saved, a few at a time.
  `POST /stop_all`, `POST /clear` and the bot's `stop-all` / `clear` do the same.
- **Saving a browser recording needs less free space.** Each part's temporary
  files are deleted as soon as that part is saved, instead of all at the end,
  so a split recording no longer needs room for a second full copy.
- **Browser recordings left as separate video/audio files.** When several
  rooms were stopped at once, joining a recording's last part could fail.
  That part was then left as two files (`…_video.mp4` and `…_audio.mp4`),
  which the pipeline never converts or uploads. The join is now retried
  once, and the log shows why it failed.
- **Frame loss in browser recordings.** Two causes fixed. A piece of
  video that was still missing when its segment moved out of the live
  playlist's "parts" window was skipped at once without being logged,
  dropping up to a segment of video; it's now waited for (and logged as a
  gap only if it never comes). And when WebView2 hands over an empty copy
  of a piece the player downloaded (it does for some live pieces), the room
  window now fetches that piece again — usually from its own cache — and
  passes it on, instead of leaving a hole.

- **Saved browser recordings kept counting time.** The Browser recordings
  panel's time now stops when a recording ends (at the last video for a
  show that ended), instead of running on after it was saved.

- **Browser recording windows did more work than needed.** Their request
  filter failed on every non-image request (a misspelled WebView2 name), so
  the chat connection and ad/tracker sites were never blocked and kept
  running in every room window. They're blocked now, as intended (if a
  room's player needs the connection, the window reloads once with it on).

- **Room-window buttons stay put.** A fast scroll in a Browser recording
  window could make the site rebuild its player and the Start/Stop and dim
  controls seem to disappear. The page under the video no longer scrolls,
  a short gap without video keeps the video-only view, and the controls are
  put back if the page ever removes them.

- **Sorting the Recorder by Status with browser recordings.** Models shown as
  **BROWSER REC** were sorted as ONLINE and scattered among online models;
  they now sort right after normal recordings (saving, then paused, then
  loading).
- **Privacy Mode kept covering the screen while you used the phone.** Only
  taps counted as activity, so dragging or scrolling with a finger looked
  idle. Touching, dragging and scrolling (including the glide after a flick)
  now all count.

---

## V3.0 — 2026-11-10

**The final release.** Scr33nX is now feature-complete and **no further updates
are planned**. It was built purely for educational purposes — to explore how HLS
live-stream recording, local relays and desktop UIs fit together — and it still
works as of this release (November 2026). Sites change without notice, so a future
site update may eventually break a resolver; the source stays here for anyone who
wants to study or fork it.

### Added
- **Average speed next to the meters.** The ↓ and ↑ meters now show a small red **avg** — the average over the last minute. The big number keeps jumping because every recording downloads its video in short bursts; the average is the steady figure.

### Changed
- **Drop warning light: click for details.** Clicking the **⚠ LOST** light now opens a panel that stays open (and keeps updating) until you click elsewhere or press Esc. The old hover tooltip vanished after a second, too fast to read.

### Fixed
- **Half the requests to the video servers.** ffmpeg downloaded each stream's small "init" file again after every playlist refresh — about one extra request per video piece (~47 a second with 64 recordings), each one a wait for the recording. Scr33nX now keeps one copy and answers those itself, so Chaturbate and Stripchat see far fewer requests.

---

## V2.11 — 2026-11-03

### Added
- **Extension: mini player controls.** Move the mouse onto the hover mini player for a control bar: **● REC / ■ STOP** (adds the model to the Recorder first if needed), **AUTO**, **＋ Recorder**, **☆ Saved**, and the model's star rank in the bottom bar (click to set). Small size shows icons only.
- **Extension: hover mini player.** Rest the mouse on the thumbnail of a model that's online or recording in your Recorder and a small live player opens next to it (click to toggle sound). Turn on **Preview any model** to also preview models that aren't in your Recorder (slower to start; off by default). Set it up in the add-on popup under **⚙ Mini player**: on/off, preview any model, size, hover delay (0.5–3 s), quality and start muted. Needs the default (web) UI. Firefox users: also grant the `127.0.0.1` permission in `about:addons`.
- **Extension: highlight filter.** In the add-on popup, pick any mix of **● REC**, **Online**, **★5–★1** and **No rank** — every other thumbnail on the browse pages goes dark, so the ones you picked stand out.
- **API: `GET /preview`** returns the live stream link for an online/recording Recorder model (used by the mini player).
- **Chaturbate protection** (**⚙ Settings → 🛡️ Chaturbate protection**). Chaturbate blocks an IP that hits its video servers too hard, and endless retries kept the block going.
  - **Auto-pause:** when several different models are refused (403) within a short window, Scr33nX pauses Chaturbate. No new recordings start, and Player tiles show "Chaturbate paused" instead of retrying.
  - **Resuming:** after the pause (2 minutes by default) one stream is tested. If it plays, Chaturbate resumes; if not, the next pause is twice as long, up to 30 minutes.
  - **Fallback proxy (optional):** Chaturbate video goes through this proxy during a pause instead of stopping.
  - **Controls:** a live status line and a **Resume now** button.
  - **Gradual start:** Chaturbate recordings start at most N per minute (default 10), so opening the app or a burst of restarts doesn't send 40 requests at once. After a pause, recordings always come back gradually.
  - Everything can be switched off or tuned.

- **Drop warning light.** A small **⚠ Ns LOST** light now appears left of the ↓ speed meter, but only while recordings are losing pieces of video (the jumps) in the last 2 minutes. Amber means a few isolated drops; red means many recordings are dropping at once, so the connection or the site can't keep up. Hover it to see which models and what to do (stop a few recordings or lower Max quality).
- **Relay health line in the log.** Once a minute the log shows how many video pieces downloaded fine, how many failed and why (refused, missing, timed out), and how busy the downloader was, to make the cause of video jumps easy to find.

### Changed
- **Extension: easier-to-see thumbnail badges.** On cam-site browse pages the **REC** badge is now bigger, white-bordered and pulses with a glow instead of fading, so it stands out on any thumbnail. ON/OFF badges are a bit larger too.
- **Extension: star rank on thumbnails.** Saved Models no longer show a plain blue ★ — their badge now shows the model's rank (e.g. ★★★☆☆), so you can see how you rated someone right from the listing.

### Fixed
- **Chaturbate: fewer dropped segments (video jumps).** Chaturbate's video servers don't all accept the same connection type (IPv4 vs IPv6) at the same time. Scr33nX kept one shared choice for all of them, so it kept switching back and forth, and about every other video piece was asked for twice. That slowed downloads enough that recordings lost pieces. Each server now keeps its own choice, so pieces download in one try and fewer refusals go to Chaturbate.
- **A stuck download can no longer hold up a recording for a minute.** Each video piece now gets a 15-second download budget; a server that sends it too slowly is cut off, instead of tying up a downloader (and the recording waiting on it) for up to 60 seconds. A download that breaks off halfway is retried right away.

---

## V2.10 — 2026-11-01

**Live dashboard & self-healing Player.** The sidebar counts stay current on every
tab, and Player tiles come back on their own after the window was minimized.

### Fixed
- The sidebar dashboard (LIVE count and per-site REC / ONLINE / IDLE numbers) now
  updates live on every tab. It used to freeze until you opened the Recorder tab.
- Player tiles recover by themselves when you come back to Scr33nX after
  minimizing it or switching to another app. Before, they showed "playback error
  — retrying…" until you switched tabs and back.

---

## V2.9 — 2026-10-30

**Speed limits & a lighter Player.** Cap Scr33nX's download and Telegram upload
speed, add any model to the Player (even offline), add + record + AUTO in one click,
and a Player that no longer starves your recordings.

### Added
- **Add to Player for any model.** Right-click → **Add to Player** is now always there on
  the Recorder and Saved Models tabs (single rows and selections), not only for live
  models. An offline model's tile waits quietly and starts playing on its own as soon
  as the model goes live.
- **Add to Recorder & Start Recording + AUTO ON.** New right-click entry on Saved Models
  (and on Player tiles of saved models): adds the model to the Recorder, starts
  recording if it's live, and turns **AUTO** on. For offline models it shows as
  **＋ Add to Recorder + AUTO ON** and AUTO starts the recording when they go live.
- **Speed limits** (**⚙ Settings → 🚦 Speed limits**). Cap the total **download**
  (recordings + Player tiles) and/or the total Telegram **upload** in Mbps, the same unit
  as the header meters (0 = unlimited, the default). Takes effect on Save. Note: a
  download cap below what your live recordings need makes them drop segments.
- **Player quality dropdown.** The Player tab toolbar has a new **Quality** selector
  (*Max / 720p / 480p / 360p*) for what tiles pull. Tiles are small, so a lower
  setting saves a lot of bandwidth, and it never affects what a recording captures.
  The default is **Max**, exactly as before, and your choice is remembered. Changing
  it reloads the open tiles.
- **Hidden tiles pause automatically.** A tile that is scrolled out of view, filtered
  out (Status/Rank), on another tab, or in a hidden/minimized window stops loading
  after ~3 s and resumes at the live edge the moment it is shown again.
- Tiles open in small batches (4 at a time) so "Fill Top Ranked" doesn't hit the
  network in one burst; a single tile still starts instantly.
- **Settings → Performance snapshot.** A **Capture (10 s)** button that samples where
  the app spends CPU (per thread group, with the functions involved, plus relay
  cache/queue numbers) and shows a report you can copy. Run it while the lag is
  happening. It is also saved next to the logs. Nothing is sent anywhere.
- **Settings → Experimental: GPU / rendering flags** (off by default, restart required).
  Passes extra Chromium flags to the web view: GPU rasterization, zero-copy video,
  and no background/occlusion throttling.

### Changed
- A Telegram upload now only times out after **10 minutes without progress** (it used
  to give up after 2 hours total), so large files under an upload limit aren't cut off
  and re-sent.
- **Less UI work per second.** The 1 s refresh now skips what hasn't changed: rows,
  counters and header text are only rewritten when their data changes, the Recorder
  and Saved tables are only rebuilt while their tab is showing, model look-ups are
  indexed instead of scanned per tile, and the refresh slows to ~3 s while the
  window is hidden/minimized (back to 1 s the moment it's shown). Nothing changes
  automatically in quality or tile count.
- The per-second state snapshot no longer scans every saved model.
- Player tiles use a lighter buffer (10 s ahead) — they're muted thumbnails.
- The relay's segment cache now keeps a segment for a few seconds while tiles are
  open, so a tile and a recording of the same model share one download instead of
  fetching it twice.

### Fixed
- **Opening many Player tiles no longer makes every recording lose segments.** When the
  relay's cache hit its cap it used to switch segment prefetching off entirely, so all
  recordings fell behind at once ("download can't keep up", "prefetch cache full").
  It now makes room by dropping already-served segments first, and tile prefetching
  runs on its own small pool, limited to the newest segments and to part of the cache,
  so tiles can't take capacity from recordings.
- A Player tile's quality and lost-segment tracking are now kept separate from the
  recording of the same model, so a struggling tile can't downgrade a recording.

---

## V2.8 — 2026-10-03

**Proxy support — because Chaturbate can now refuse a whole network.**

**What's happening with Chaturbate.** Since 2026‑10‑02, Chaturbate's video
servers (the "edges") have started refusing *every* video request from some
networks — over both IPv4 and IPv6. The symptoms look like the V2.6/V2.7
problems: the model resolves ("url ok"), then every playlist answers
`403 Forbidden`, Player tiles show `manifestLoadError`, and nothing records.
Chaturbate's own website shows it too — its player gives up on video and falls
back to a slow, low‑frame‑rate slideshow of still images.

This is a **different** break from V2.6/V2.7. Those were the servers refusing
one connection type (IPv6, then IPv4), which Scr33nX can detect and switch
around. This time the servers refuse the *whole network*, whatever Scr33nX
sends: every header set, cookies, a browser‑identical TLS fingerprint, other
URL shapes and server hostnames, and the website's own video endpoint all get
the same 403. The same streams play fine when the request comes from a
different network address — for example through a VPN or Cloudflare WARP —
because the video server you're assigned follows your IP's location. So
nothing in how Scr33nX asks can fix it; the only way around is to reach
Chaturbate from a different network address, which is what the new proxy
setting is for.

### Added
- **Proxy support (Settings → 🌐 Proxy).** If a site refuses your network, you
  can now send just Scr33nX's traffic for that site through a SOCKS5/HTTP
  proxy, without changing anything else on your computer. Set a **default
  proxy** for every site, or one per site (Chaturbate, Stripchat, Camsoda,
  MyFreeCams), or `direct` to opt a site out. Each row has a **Test** button
  that shows where the proxy exits and whether Chaturbate's video servers
  accept it. Chaturbate's room lookups stay direct; only its video goes
  through the proxy.
- **How to use it.** Install a proxy or VPN that exposes a SOCKS5/HTTP
  address. A free option is **Cloudflare WARP**: install it, run
  `warp-cli mode proxy` and `warp-cli connect`, then in Scr33nX open
  **Settings → 🌐 Proxy**, enter WARP's proxy address (it listens on port
  40000 of the same computer) in the **Chaturbate** row, press **Test** (it
  should say the video servers accept the connection), then **Save**. In proxy
  mode only the video Scr33nX sends through it uses WARP; everything else on
  the computer is untouched. A recording that's already running keeps its old
  route until it restarts.
- **Proxy speed matters.** All of that site's video flows through the proxy,
  so a slow proxy means dropped segments (about 5 Mbps per 1080p stream).
  Check the proxy's speed before relying on it for many streams.
- New dependency: `PySocks` (SOCKS proxy support) — run
  `pip install -r requirements.txt` after updating.

---

## V2.7 — 2026-10-02

**Chaturbate fix AGAIN!** Chaturbate changed its connection rules a second
time, undoing the V2.6 fix. V2.7 adapts on its own, so it shouldn't break
this way again.

### Fixed
- **Chaturbate recording works again (and shouldn't break the same way
  twice).** The V2.6 fix pinned Chaturbate to IPv4 because its video servers
  had started refusing IPv6. They have since flipped and now refuse IPv4
  instead, so every Chaturbate record failed instantly with
  `403 Forbidden` and Player tiles showed `manifestLoadError` — even though
  the model resolved fine. Scr33nX no longer picks a side: it tries one
  connection type, and if Chaturbate's servers refuse it, switches to the
  other and remembers which one works, so a future flip back is handled
  automatically. Other sites are unchanged.

---

## V2.6 — 2026-09-28

**Chaturbate works again, and it's much faster: Player, saved scan and
status checks.** Also: the Player's filters now apply to open tiles, and a
fix for uploads stranded in the converted folder.

### Fixed
- **Chaturbate works again: recording and Player tiles.** Since about
  2026-09-23, Chaturbate's video servers refuse connections made over IPv6.
  On a normal dual-stack home connection, every Chaturbate stream failed:
  the model resolved, then the playlist was refused (Player tiles showed
  `manifestLoadError` and nothing recorded). Scr33nX now connects to
  Chaturbate over IPv4. Other sites are unchanged.
- **Uploaded files no longer get stranded in the converted folder.** After a
  successful upload the pipeline deletes the local `.mp4`, but Telegram can
  hold the file open for a moment longer than it takes to report the send as
  done — the delete then failed, and because the file was already recorded as
  uploaded, the pipeline skipped it from then on. It sat in the converted
  folder for ever while a one-line warning scrolled past. The delete is now
  retried for about 15 seconds, which clears the race; if the file still can't
  be removed it's moved into a **`stuck\`** sub-folder of the converted
  folder, so it's out of the pipeline's way and plainly visible instead of
  silently piling up.

### Changed
- **Chaturbate is much faster: Player, saved-models scan, and status checks.**
  Scr33nX used to send Chaturbate requests one at a time, at least 1.5 s
  apart. A Player wall of 16 Chaturbate tiles took ~24 s to start, and a
  saved-models scan took ~2.5 minutes, blocking everything else behind it.
  Requests are now paced adaptively and run in parallel:
  - The 16-tile wall resolves in about a second.
  - A full saved scan takes ~18 s.
  - With 45 or fewer saved Chaturbate models, the scan checks them directly,
    so their Player tiles open instantly.
  - If Chaturbate starts rate-limiting, Scr33nX slows itself down
    automatically and keeps each model's last known status instead of
    wrongly showing her OFFLINE.
  - Retrying a Chaturbate tile, or opening one for a model that's already
    recording, no longer fails with `manifestLoadError`. Chaturbate's stream
    links only work once, so the relay now reuses the first playlist it got.
- **Player tab: the Status ▾ / Rank ▾ filters now filter the open tiles too.**
  Previously they only scoped what the **＋ Add Tile** picker offered, so
  using them with tiles already open appeared to do nothing. They now work
  like the Recorder/Saved filters: the Player shows only the tiles whose
  live status and rank match — e.g. **Status: Online** leaves a wall of just
  the models that are up right now — and the same filter still scopes the
  picker, so anything you add matches what you're looking at. Hidden tiles
  are only hidden, never closed: they keep streaming in the background and
  reappear instantly when you clear the filter (nothing reloads). The tile
  counter gains a "· N shown" suffix while a filter is active, ★ Fill Top
  Ranked tells you if it added tiles the filter is hiding, and in Theater
  mode a centred tile that gets filtered out hands off to the first visible
  one instead of leaving a blank stage.

---

## V2.5 — 2026-08-25

**Faster ways to find and manage models in the Player and Saved Models tabs.**

### Added
- **"Hide cross-site recording" filter (Saved Models tab).** A new checkbox
  at the bottom of the Status ▾ dropdown hides any model whose linked (🔗)
  identity is already recording on another site — independent of that row's
  own status. Combine with **Status: Online** to see only models that are
  online and not already being captured elsewhere under a different account.
- **Status/Rank filters for the Player tab's "+ Add Tile" picker.** A
  Status ▾ / Rank ▾ pair now sits in the Player toolbar, left of ★ Fill Top
  Ranked, scoping what the picker offers — narrowing thousands of tracked
  models down to e.g. only ★4+ online ones is as fast as on the Recorder/
  Saved tabs. They persist until cleared, like the Recorder/Saved filters
  (only the picker's own name search resets each time it opens), and never
  affect tiles already open.
- **Right-click context menu on Player tiles.** A tile now offers the same
  menu as its model's row on the Recorder or Saved Models tab — start/stop
  recording, set rank, edit links, VIP, copy URL, open in browser — plus a
  Player-only **✕ Close Tile** that removes just the tile, leaving the
  Recorder/Saved entry untouched. A tile whose model was since removed from
  both (closing a tile never removes it there, and vice versa) gets a
  minimal menu (Close Tile, Open in Browser).

---

## V2.4 — 2026-08-25

**Stripchat is back.** Stripchat silently changed its API partway through
V2.3's life, breaking the Player, Preview, and recording for every Stripchat
model while status still showed online. This release fixes that and also
speeds up how fast Chaturbate models open in the Player.

### Changed
- **Chaturbate models open much faster in the Player.** Opening a tile used to
  re-resolve the stream from scratch; it now reuses the URL the online check
  already fetched (up to 30 seconds old), so the tile opens without a single
  request. Stripchat gets the same treatment. Online/offline detection is
  unchanged — those checks still go out to the site every time, so a model
  going offline is noticed exactly as fast as before. Still slow in one case:
  the first open of a *saved* model while a background scan is running, since
  nothing has fetched its URL yet.

### Fixed
- **Stripchat models are recordable and previewable again.** Stripchat's bot
  filter started answering the endpoint the app used to look up a model's
  stream id (`/api/front/v2/models/username/<name>/cam`) with HTTP 418 on
  every request. Nothing after that lookup could work: the Player and the
  right-click Preview reported "couldn't resolve" for models who were plainly
  online, and every recording silently dropped to the slower Playwright
  browser fallback (or, with that fallback turned off, didn't record at all).
  The stream id now comes from the model page instead, so the lightweight
  browserless path works again.
- **Stripchat online checks no longer build a dead playlist URL.** The URL the
  scanner used to confirm a model was up (`media-hls.doppiocdn.com/hls/…`) had
  been returning 404; it now points at the master playlist that actually
  serves.

---

## V2.3 — 2026-07-25

**Cross-site recording warnings, now in the app itself.** V2.2 taught the
browser extension to flag when a linked model is already being recorded
elsewhere; V2.3 brings that same protection into the app and turns it from a
passive warning into an active confirmation before a recording starts —
plus a Player tab refinement.

### Added
- **In-app cross-site warnings (linked identities).** The 🔗 marker on
  Recorder / Saved rows and Player tiles now escalates with live state:
  amber **🔗⧉** when the same person is also in the Recorder on another
  site, a red **REC·<site>** chip when a linked account is being recorded
  right now, and **REC ×2** on both rows when two accounts of the same
  person are recording at once. Hover the marker for the exact accounts.
- **"Record anyway?" confirmation.** Starting a recording (row menu, Saved,
  Player tile, or preview REC) on a model whose linked account is already
  being recorded now asks for confirmation before starting; Cancel aborts,
  nothing starts behind your back. The browser extensions ask the same
  question: the popup's Start Recording button swaps to an inline
  **Yes, record / Cancel** confirm when her other account is already
  recording. Adding (without starting) still just shows an amber heads-up
  toast, and adds from any source (extension, API, bot) log the warning in
  the Activity log.
- **AUTO toggle on the Theater tile.** The Player tab's big Theater tile now
  has the same Auto-Record switch as the Recorder table, next to its
  REC/Stop buttons — flip auto-record for the model you're watching without
  leaving the Player. Dimmed (with a hint) when the model isn't in the
  Recorder yet, since Auto-Record only applies to Recorder models. Theater
  tile only — grid and strip tiles stay clean.

---

## V2.2 — 2026-07-20

**Linked identities.** Scr33nX now understands when the same model has
accounts on multiple sites — link them once and her star rank stays in sync
everywhere, with a warning (never a block) if you're about to double-record
her under a different username. Plus a big round of browser-extension
upgrades (dynamic badges, right-click add), config-corruption recovery, a
full model audit log, an optional local-API token, several Player tab
refinements, and a fix for a low-disk-guard bug that could leave ffmpeg
processes running — and downloading — long after the app reported 0 active
recordings.

### Added
- **Linked identities (🔗 aka groups).** Link the accounts one model has on
  different sites — same or different usernames — so Scr33nX knows they're
  one person. Effects: her **star rank stays identical across all linked
  accounts** (rating any of them re-rates the rest, highest rank wins when
  first linking), and the browser extension shows an **amber REC** toolbar
  and thumbnail badge plus an "⚠ Already recording on … as …" popup warning
  when you're looking at an account whose linked twin is being recorded — so
  you never double-record the same person by accident (recording is never
  blocked, only flagged). Manage links from the web UI (**🔗 Links** button
  on the Saved Models tab: current groups, one-click **same-username
  suggestions**, manual pairing of any two tracked models), from the bot /
  CLI (`link`, `unlink`, `links`), or the API (`POST /link`, `POST /unlink`,
  `GET /links`; `/status` and `/models` now report `aka` +
  `linked_recording`). Stored in the **new, additive** `model_links` config
  key — existing models / saved models / ranks data is untouched, and links
  survive Clear Recorder. Link/unlink events go to the audit log.
- **Link editor + bulk linking.** Right-click any model (Recorder or Saved)
  → **🔗 Edit Links…**, or click a row's 🔗 marker: a card shows her account
  on each of the four sites with **type-ahead search** fields — type a few
  letters, pick from your tracked models on that site, Save. Groups of 3–4
  accounts are set up in one card; typing a username you don't track yet
  offers "➕ add to Saved & link" in one step; clearing a field unlinks that
  account. The Links dialog also gained a **filter box**, type-ahead inputs
  instead of two giant dropdowns, and a **🔗 Link all N** button that
  confirms every same-username suggestion in one click (ranks sync per
  group, one confirm dialog).
- **Extension: dynamic toolbar badge.** The extension icon now shows live
  state for the tab you're on — **REC** (red) while that model is recording,
  **ON** (green) when it's online in your Recorder, **OFF** (grey) when it's
  in the Recorder but idle, **★** (blue) when it's only in Saved Models. On
  every other tab the badge shows the number of active recordings, so a red
  "3" means three recordings running. Updates on tab switch/navigation and
  every 30 s in the background (both Chromium and Firefox).
- **Extension: live status badges on browse pages.** While browsing
  Chaturbate / Stripchat / Camsoda / MyFreeCams listings, thumbnails of
  models you track get a small corner badge (pulsing **REC**, **ON**,
  **OFF**, or **★**) — see who's already being recorded without opening
  their page. Hover a badged card for details. Requires the new cam-site
  permissions (Firefox: grant them in `about:addons` → Permissions).
- **Extension: right-click add.** Right-click any model link or thumbnail →
  **Add to Scr33nX Recorder** / **Add to Scr33nX Saved Models** — add
  models without ever opening their tab.
- **`GET /models` API endpoint + `models` bot command.** Bulk snapshot of
  every Recorder + Saved model (same per-model fields as `/status`, plus a
  global `recording` count) in one call — feeds the extension badges. The
  `scr33nx_ctl.py` CLI (and so the OpenClaw bot) wraps it as
  `models [--site S] [--recording] [--online] [--min-rank N]`, so asking the
  bot "who's recording?" or "which of my 4★+ models are live?" is now one
  call instead of a per-model loop.
- **Config backups + corruption recovery — saved models/ranks can no longer
  be wiped by a bad config file.** The settings file (the only store of your
  model lists and star ranks) now keeps 3 rotating backups (`.bak`/`.bak2`/
  `.bak3`). Previously, if `~/.streamrecorder_config.json` ever failed to
  parse (truncated write, disk hiccup), the app silently started with empty
  lists and the next save overwrote the file — permanently deleting every
  saved model and rank. Now the newest readable backup is restored
  automatically, the unreadable file is preserved as `.corrupt-<timestamp>`,
  and a warning appears in the Activity Log.
- **Model audit log.** Every membership/rank event — add/remove on Recorder
  and Saved, rank changes (old → new), VIP changes, import/export summaries,
  Clear Recorder — is appended as one JSON line to
  `%LOCALAPPDATA%\Scr33nX\models_audit.log` (rotating, 2 MB × 3), tagged
  with its source (`ui` / `api` / `import`), from both interfaces. Lets you
  reconstruct later when a model appeared, vanished, or changed rank.
- **Rank changes now show in the Activity Log** (`⭐ Rank ★★☆☆☆ → ★★★★☆:
  name (site)`; bulk changes log one summary line). They were previously
  completely silent.
- **Rank filter.** A **Rank: All ▾** dropdown next to the status filter on
  the Recorder and Saved Models tabs shows only models ranked ★N-and-up, or
  only unranked ones; combines with the name/status filters.
- **★ Fill Top Ranked (Player tab).** One click opens tiles for your
  highest-ranked models that are online right now (Recorder + Saved, best
  rank first) until the tile cap is reached.
- **Optional API token for the local control API.** Set a token in
  ⚙ Settings → Local API and every request to port 5200 must carry it in the
  `X-Api-Token` header (or `?token=` on GETs) or it gets `401` — blocks
  other local apps/webpages from controlling Scr33nX. Empty (the default)
  keeps the API open exactly as before. Supported by the browser extension
  (⚙ **API token…** link at the bottom of the popup — appears automatically
  when the app starts rejecting it) and by `scr33nx_ctl.py` / the OpenClaw
  bot (reads the app's config file automatically, or the `SCR33NX_TOKEN`
  env var).
- **Star ranks in the preview overlay, Player-tab grid, and Theater tile.**
  The 1–5 star rank now shows (and is clickable, same as the tables) right
  after the model's name in the embedded preview overlay, right below the
  name on Player-tab **Grid** tiles, and right after the name in the big
  Theater tile.
- **Max Player tiles cap raised from 20 to 100.** Settings still defaults to
  9, but you can now open up to 100 tiles in the **▶ Player** tab if your
  bandwidth/CPU can take it.
- **🧹 Clear Player button.** One click (plus a confirm) removes every tile
  from the **▶ Player** tab. Only the Player empties — recordings, the
  Recorder list, and Saved Models are untouched.

### Changed
- **Update check re-polls every 24 h.** It used to run once at startup, so a
  long-running app never learned that a new release shipped.
- **Pipeline split is much faster on big files.** The Convert stage's
  splitter now seeks the input (`-ss` before `-i`) instead of reading the
  whole file up to each cut point — part N of a multi-GB recording no longer
  re-reads everything before it. Cut points still land on keyframes exactly
  as before (stream copy); please verify one split output plays fine.
- **Windows toasts now identify as "Scr33nX"** instead of the old
  "StreamRecorder" app name.
- **Player tiles keep streaming while you're on other tabs.** Leaving the
  **▶ Player** tab used to stop every tile, so hopping Recorder ⇄ Player
  reloaded all streams from scratch. Tiles now start loading the moment a
  model is sent to the Player and keep playing in the background, so the tab
  is instantly live when you come back. (Streams still count against
  bandwidth while backgrounded — use 🧹 Clear Player or close tiles to stop
  them.)

### Fixed
- **Low-disk guard (and Stop All / Clear Recorder) could leave orphaned ffmpeg
  processes running, still downloading and writing to disk, even though the
  UI showed 0 active recordings.** A model that's in both the Recorder list
  and Saved Models list has its split/stall housekeeping polled by two
  independent monitor loops; with no lock between them, both could act on the
  same session at a split point and each launch a replacement ffmpeg process
  — only one wins the tracked session reference, so the other kept running
  forever, invisible to Stop All, Clear Recorder, and the low-disk guard
  (which showed "⛔ LOW DISK — recording blocked" while the orphan kept
  eating bandwidth and disk space). Session start/split/restart is now
  serialized per model (`ModelConfig.session_lock`), and `stop_all_recordings`
  additionally sweeps every process this app has ever launched — not just the
  one a model currently references — so a bookkeeping mismatch can no longer
  leave a process behind.
- **Esc on the Telegram login prompt no longer hangs the pipeline.** Pressing
  Escape on the phone/OTP/2FA prompt used to hide the dialog without
  answering it, leaving the upload worker blocked for up to 5 minutes. Esc
  now cancels the prompt properly (same as the Cancel button). Esc also
  closes the Player picker and the Setup Wizard now.
- **Clicking a rank star on a Player grid tile no longer yanks you into
  Theater mode.** The star click was also being treated as a tile click; now
  it just rates the model.
- **Convert stage no longer retries a broken `.ts` forever.** A file that
  fails to convert is retried twice and then skipped until the pipeline is
  restarted (same 3-attempt policy uploads already had) — previously it
  re-converted on every scan pass, burning CPU endlessly.
- **"Remember my choice" now works in "Open in Browser (choose…)".** The
  checkbox was silently ignored when the picker was opened via the explicit
  choose flow.
- **Extension /add can no longer corrupt a state pass.** The API handler
  wrote to the web UI's shared model dicts without taking the lock that
  protects them (the same race family as the "Recorder list rendering
  empty" fix in this release) — all shared-dict accesses (Recorder rows,
  Saved list, ranks — including import/export and the /add path) are now
  consistently lock-guarded.
- **Removing Saved Models reports the real count** (it used to count
  requested rows, including ones that no longer existed), and ranking a
  Player tile whose model was just removed from both lists is now refused
  with a note instead of storing a rank that silently vanished on restart.
- **🧹 Clear Recorder now actually stops the downloads it clears.** Previously
  the button removed every model from the list while firing the "stop all"
  off in a background thread that raced the removal, and it left the **Saved
  scanner** running — so a model that was also Saved got re-recorded moments
  after it was killed, and the download appeared to vanish from the list yet
  kept writing to disk in the background. Clear now pauses **both** monitors,
  force-stops every active download and **waits for the ffmpeg processes to
  exit before** removing the models, so nothing survives the clear. Your Saved
  list is kept, but the Saved scanner is left paused (its toggle reflects this)
  so nothing resumes on its own.
- **Player Grid now scrolls.** With more tiles than fit the window, the
  bottom rows were simply cut off; the Grid (and Theater) area now scrolls
  vertically.
- **Recorder list occasionally rendering empty.** `_rows` (the set of
  models the web UI tracks) was read on one thread and mutated on another
  with no synchronization, which could intermittently raise an error mid-poll
  and silently abort a state update — the more add/remove activity accumulated
  over a session, the likelier it got. The read/write paths are now
  lock-protected, JS errors that used to be swallowed silently are now logged
  to the console, and the Recorder list self-corrects within one polling
  cycle if it ever renders empty while it shouldn't.
- **Telegram-pipeline `.mp4`s exceeding the configured Max File Size.** The
  Convert stage split files against a hardcoded ~3.8 GB (Telegram's own
  upload cap) instead of the user's **Max File Size** setting, so a 1000 MB
  limit could still produce multi-GB `.mp4`s. The split now honors Max File
  Size (capped at Telegram's limit only when the Upload stage is also on),
  plus a small safety margin so variable-bitrate streams don't overshoot it.

---

## V2.1 — 2026-07-09

**The ▶ Player tab.** Watch several live models at once inside the app — a
muted grid of tiles, or one playing large in Theater mode — and start/stop
recording straight from the tile or preview you're watching. Plus
configurable low-disk thresholds, consistent tab icons, and a round of
Player, Telegram-upload, and star-rating fixes.

### Added
- **▶ Player tab** (web UI only). Open several models at once as tiles
  picked from Recorder/Saved Models. Every open tile streams live and
  **muted** at once in a **Grid** wall, so you can monitor several cams
  visually without a wall of simultaneous audio; click a tile to switch to
  **Theater** mode, where that tile plays large and the rest sit — still
  playing — in a thumbnail strip you can toggle between Bottom and Side
  placement. More open tiles means more concurrent streams, so the number
  you can have open at once is capped by a new **Max Player tiles** setting
  (1–20, default 9). Add tiles from the Player tab's **+ Add Tile** picker,
  or right-click an **online/recording** model on the Recorder or Saved
  Models tab → **▶ Add to Player** (single or multi-select) for a faster
  path.
- **Start/Stop recording from the Player and the preview.** The embedded
  preview overlay now shows the model's live status next to Close, plus
  **▶ REC** / **⏹ Stop** buttons; the big Theater tile gets the same
  controls beside its status badge (thumbnails stay clean). REC is enabled
  only when the model is online, Stop only while recording. Starting a
  model that isn't in the Recorder adds it automatically.
- **Configurable low-disk thresholds.** Settings → Behavior now has "Stop
  below (GB free)" and "Resume at (GB free)" fields (defaults 20 GB / 40 GB)
  instead of a hardcoded 20 GB cutoff. Applied to both the web UI and the
  classic (`--classic`) Tkinter UI.

### Changed
- **Web UI: consistent tab icons.** All six navigation tabs now carry a
  matching line icon (previously only Player and Settings had ad-hoc text
  glyphs, which looked inconsistent).
- **Player Theater layout fits the window.** The big Theater tile is now
  height-capped so the thumbnail strip always stays on screen (previously
  a tall stream pushed the Bottom strip out of view entirely), and the
  Side strip scrolls vertically when more tiles are open than fit. In
  Bottom mode the big tile hugs the video's 16:9 shape and stays centered
  (no letterbox bars), and the strip scrolls horizontally — previously,
  once enough tiles were open, their combined width silently stretched
  the whole stage past the window edge, shoving the player off-center and
  putting the strip's scrollbar out of reach.
- **Smooth Theater switching + polish.** Switching the active Theater tile
  (or Grid ↔ Theater) now moves the live tiles in place instead of
  rebuilding them, so streams keep playing with no gray flicker/rebuffer.
  The status badge is centered in the big tile's bar and in the preview
  overlay's header (REC/Stop stay on the right), the theater strip's
  scrollbar is red for visibility, and the mouse wheel scrolls the Bottom
  strip horizontally.

### Fixed
- **Star rating silently lost right after adding a model.** Rating a model
  (via the browser extension, or the web UI's own Add buttons) immediately
  after adding it to Saved Models/Recorder could race the add — the server
  confirmed the add before the model actually registered, so a rank request
  landing in that window was rejected and the rating never saved, even
  though the extension's stars appeared to update. Model membership is now
  recorded synchronously on add, closing the race.
- **Low-disk guard restart loop.** The guard used a single free-space
  threshold (20 GB) to both trip and clear, so as soon as free space ticked
  back over the line, auto-record models would relaunch immediately, eat the
  sliver of headroom, and re-trip the guard on the next check — looping
  start/stop indefinitely. The guard now trips below a **stop** threshold and
  stays tripped until free space climbs back up to a separate, higher
  **resume** threshold (hysteresis), stopping the flapping.
- **Player tab showed a stretched, empty duplicate tile.** Switching Grid ↔
  Theater layout set the other panel's `hidden` attribute, but the panel's
  own CSS `display` rule silently overrode it, leaving both panels visible
  at once. Also, Player tiles now always resolve an embedded in-page stream
  regardless of the general **Preview mode** setting — previously, if that
  setting was left on its default (**External window**), tiles would try to
  spawn external mpv/VLC windows instead of playing in the tile itself.
- **Telegram uploads silently lost when a send failed.** When Telegram
  rejected a video (wrong topic ID, size cap, no write access, …), the
  uploader treated the failure exactly like a success: the file was marked
  as uploaded and skipped forever — with no error anywhere. A whole folder
  of .mp4s could pile up "ignored" this way. Failed sends now log the real
  Telegram error, are retried up to 3 times, and are **never** marked as
  uploaded; files that were wrongly marked before have been un-marked and
  will upload on the next pipeline run. Bonus hardening: the uploader no
  longer queues .mp4s that ffmpeg is still writing (previously it could
  send a truncated video), and a file that uploads but can't be deleted is
  now reported instead of silently left behind.
- **Player tiles failed silently and could stop retrying.** A tile whose
  stream couldn't start (model in a private show, playback error, stalled
  resolver call) just sat on its poster forever with no hint. Tiles now
  show a short error line ("no public stream — retrying…"), retry every
  30 s (immediately when you re-open the tab), log in-page playback errors
  to the Activity Log, and a stuck resolver call can no longer wedge the
  tile permanently. Tiles also no longer restart their streams in the
  background after you leave the Player tab, and switching Grid ↔ Theater
  re-attaches live streams correctly instead of corrupting them.
- **Player tiles played video into invisible elements.** The two big ones:
  switching Grid ↔ Theater left the previous layout's tile nodes in the
  (hidden) inactive panel, so the player attached the stream to the stale
  hidden copy of the tile — audio-less video "played" where nobody could
  see it while the visible tile kept its poster. And the tile's initial
  `play()` could be cancelled by the player's own media load ("AbortError"),
  leaving the video permanently paused. Layout switches now clear the
  inactive panel, and playback retries once the media is ready.
- **Player tiles: video played but stayed invisible — root cause found.**
  The tile videos had been playing correctly all along; the gray poster
  card drawn over each tile never actually went away, because the HTML
  `hidden` attribute is only a browser *default* (`display:none`) and the
  poster's own `display:flex` rule silently overrode it. A global
  `[hidden] { display:none !important }` rule now makes `hidden` always
  win, app-wide, eliminating this entire bug class (the same trap had
  already caused the duplicate-panel bug). Along the way the tile player
  was also rebuilt on the preview overlay's proven pattern
  (`<video autoplay muted>`, plain block styling), the big Theater tile
  gained player controls (pause / unmute one model — tiles stay muted by
  default), and the recorder's transient "checking" poll state no longer
  stops tile playback every cycle.

---

## V2.0 — 2026-07-07

**The web UI redesign.** A complete visual and structural rebuild of
Scr33nX — a modern dark red/black interface with smooth animations,
shadows, and transitions, rendered in a native window (Windows WebView2;
no browser involved) — built and refined over many rounds of hands-on
testing. Same recording engine, same config files, zero feature loss.

### Added
- **New web-based UI.** Recorder tab (full toolbar, right-click menus with
  per-model quality and rank submenus, column sorting, search + status
  filters, checkboxes, Shift/Ctrl/marquee selection), Saved Models (smooth
  with thousands of rows via virtual scrolling, scanner, import/export, add
  prompt), Output/Upload (pipeline with live stage toggles, setup wizard,
  re-auth, in-app Telegram login prompts), Activity Log, full Settings (all
  options + System Check with one-click fixes), stream preview (external
  mpv/VLC/ffplay **and** a new built-in in-app player), privacy mode with a
  starfield cover, tray, update check, single-instance lock, and the
  identical port-5200 API. Feature-parity reference: `docs/PARITY.md`.
- **Desktop-style drag-rectangle (marquee) selection** over the model
  tables, and **collapsible per-site groups** with [+]/[−] controls — on
  both the Recorder and Saved Models tabs.
- **Embedded preview without VLC:** in-app previews use a built-in player
  (hls.js through the local relay) — python-vlc/libmpv are no longer needed
  for embedded preview in the new UI (still used by the classic UI).
- **Multi-condition status filter:** the Recorder and Saved Models status
  filters let you pick any combination (e.g. Online **and** Recording); the
  button shows how many are active.
- **Right-click ▶ Add to Recorder & Start Recording** on an online model in
  Saved Models (adds it and starts recording in one step).
- **Notifications settings box + VIP list.** Notifications now have their
  own Settings card, separate from Behavior:
  - **Per-type toggles** — turn each notification on/off independently:
    Recording started, Recording stopped, Dropped segments, Quality
    downgraded, Low disk space. (An "app is broken" ffmpeg-missing alert
    always fires.)
  - **Toast duration** slider (1–5 s). Note: Windows ultimately controls how
    long a toast stays up, so the value is a hint it may round.
  - **🌟 VIP List** — add models via right-click (Recorder **or** Saved
    Models → *Add to VIP List*), then enable **VIP only** to receive
    per-model notifications *just* for your VIP models. Global safety alerts
    (low disk, ffmpeg) always come through. Manage/remove VIPs right in the box.

### Changed
- **`Scr33nX.bat` now launches the new web UI by default.** The previous
  interface still works exactly as before (same engine, same settings, same
  config files — nothing about it changed) — double-click the new
  **`Scr33nX-Classic.bat`**, or run `Scr33nX.bat --classic`.
  `Scr33nX-WebUI.bat` is kept as an alias for the new default.
- **`pywebview` is now a required dependency** (previously only needed to try
  the redesign preview) — `pip install -r requirements.txt` picks it up.
- **App version bumped to `2.0`.**

### Fixed
- **No more false "dropped segments" toast when a model goes offline.** The
  last live-edge segments of an ending stream looked identical to bandwidth
  loss; the toast is now deferred a few seconds and only fires if the model is
  still recording, so a normal offline no longer triggers a spurious warning.
  (The gap is still always written to the Activity Log.)
- **Telegram pipeline — uploads no longer wait for conversion.** The Convert
  and Upload stages now run as fully independent workers: the uploaders start
  sending any `.mp4` in the converted folder as soon as it appears (including
  files already there before you started, or produced mid-batch), instead of
  waiting for the entire `.ts → .mp4` conversion pass to finish first. Applies
  to both the classic and the new UI.
- **Web UI:** Copy Model URL now works (a 64-bit clipboard-handle truncation
  silently dropped the copy); pipeline status lines no longer leave a large
  blank gap before the log; clicking empty table space clears the selection;
  Add-to-Saved now has its own site dropdown instead of assuming Chaturbate
  for a bare username; toolbar button hovers are consistent (destructive
  buttons are tinted at rest rather than only reddening on hover); the
  browser-picker radio buttons no longer flicker; Ctrl/Cmd+A now selects all
  visible rows in Recorder and Saved Models; Save Settings moved to a
  centered bar below all Settings cards (it applies to all of them, not just
  one); the "preview not available" message is now short and user-facing,
  with the full reason kept in the Activity Log for troubleshooting.

---

## V1.6 — 2026-07-04

Minor bug fixes plus a few safety features: a low-disk guard, a hard
single-instance lock, and faster offline detection.

### Added
- **⛔ Low-disk guard** (Settings checkbox, off by default). When enabled and
  the drive holding the output folder falls below **20 GB free**, all active
  recordings are stopped immediately and every new start — manual REC,
  auto-rec, auto-restart, and max-size file splits — is blocked until you
  free up space or disable the option. You get one toast when the guard
  trips and a log line when space recovers.
- **Rank misclick guard (app only).** Clicking the RANK stars on a model that
  already has a rank now asks for confirmation ("★★★★☆ → ★★☆☆☆?") before
  changing or clearing it. Rating an unranked model stays one-click, and the
  browser extension / bot API are never prompted.
- **Single-instance lock.** Launching Scr33nX while another instance is
  already running (control port 5200 taken) now shows "You can only open one
  instance of this app" and the new window closes itself. Two live instances
  share one settings file and silently overwrite each other's models and star
  ranks — the most likely cause of "my ranks disappeared after a restart".
- **✕ Remove Offline button** (Recorder toolbar, next to ✕ Remove) — removes
  every model whose status is currently **OFFLINE** in one click, after a
  confirmation. Goes by the visible status, so RECORDING / PRIVATE / CHECKING
  / ERROR rows are kept, and Saved Models are never touched.

### Changed
- **Launcher renamed** `StreamRecorder.bat` → **`Scr33nX.bat`** to match the
  app name. Update any shortcuts pointing at the old name; the bot's `open`
  command uses the new name automatically.

### Fixed
- **Faster RECORDING → offline detection.** When a model went offline,
  ffmpeg often kept reconnecting instead of exiting, so the status stayed
  **RECORDING** for up to ~75 s until the 60 s stall timeout fired. Now, when a
  recording's file stalls for ~20 s, the app quietly asks the resolver whether
  she's still online (off the monitor thread, so no slowdown) — if she's
  offline it stops the recording right away (≈25 s instead of ~75 s); if she's
  just buffering it's left alone. The 60 s stall hard-stop remains as a backstop.
- **Stripchat recordings no longer get stuck on RECORDING after a model goes
  offline.** When a Stripchat model goes offline, the CDN often swaps her live
  playlist for a looping advert placeholder — the recorder kept downloading
  those filler segments, the file kept growing, and stall detection never
  triggered, so the row showed **RECORDING** indefinitely (recording adverts).
  The relay now spots the advert markers on every playlist refresh (no extra
  network traffic or CPU) and stops the recording immediately → **OFFLINE**.
- **Stall detection now also covers recordings that never create their output
  file.** A recorder process that hung before writing anything was invisible
  to the stall check and stayed **RECORDING** forever; a missing file now
  counts as 0 bytes, so the normal 20 s probe / 60 s stop applies.
- **Column sorting no longer resets while a status filter is active.** With
  e.g. *Online* filtered and the list sorted by rank, every status update
  re-applied the filter and shuffled rows back to their original order, so
  the sort had to be redone over and over. The last-clicked sort is now
  remembered and re-applied after every filter pass (Recorder and Saved tabs).

---

## V1.5 — 2026-06-28

In-app stream preview, a dedicated Settings tab with a dependency **System
Check**, a guided Telegram setup, a split stand-by pipeline, a browser picker,
and a round of UI-freeze fixes.

### Added
- **▶ Stream preview (mpv / VLC / ffplay).** Right-click a model → **Preview**
  to watch its live stream (available on both the Recorder and Saved Models
  tabs). A brief "Opening preview…" indicator shows while the stream resolves,
  then the player appears and is brought to the foreground. Choose **Mode**
  (External window / Embedded in-app) and **Preview engine** (Auto / mpv / VLC)
  in Settings:
  - *External* launches a standalone **mpv**, **VLC**, or **ffplay** window in its
    own process (minimal impact on recording) — ffplay (bundled with ffmpeg)
    works with no extra install.
  - *Embedded* plays inside a window with play/pause/mute/volume via **python-vlc**
    (easiest — auto-finds an installed VLC, no DLL step) or **python-mpv**
    (needs libmpv-2.dll in the `src/` folder). If neither is available you're told
    and offered the external player instead.
  Playback goes through the same local relay the recorder uses; an optional
  player-path setting overrides auto-detection. The `python-vlc` bridge ships in
  `requirements.txt`, and if it's ever missing while VLC is installed, the app
  offers a **one-click install** the first time you open an embedded preview.
- **Choose which browser "Open in Browser" uses.** Right-click a model →
  **Open in Browser** now lets you pick the browser (System default, or any of
  Chrome / Edge / Firefox / Brave / Opera / Vivaldi detected on your PC) the
  first time, with a *Remember my choice* option so you're not asked again. A new
  **Open links with** dropdown in Settings changes or resets the saved default at
  any time, and an **Open in Browser (choose…)** menu entry re-opens the picker
  for a one-off browser without touching your saved default.
- **Telegram Setup Wizard.** A new **🧙 Setup Wizard** button on the Output /
  Upload tab walks first-time users through configuring the upload pipeline:
  API ID / Hash (with a link to my.telegram.org), the destination group/topic
  ID, and optional folders. It saves everything to the normal settings and can
  start the pipeline straight away — the phone-number/login-code prompts then run
  through the usual login flow.
- **Split the pipeline into independent Convert and Upload stages, with a
  live stand-by model.** The Output / Upload tab now has two **Stages**
  checkboxes — *① Convert .ts → .mp4* and *② Upload .mp4 to Telegram*. The
  pipeline starts even with nothing checked and sits in **● STAND BY**; tick
  stages at any time and they apply immediately (the header shows *CONVERTING*,
  *UPLOADING*, or *CONVERTING & UPLOADING*). Unchecking a stage stops it after
  its current task finishes — an in-progress conversion or upload is never
  interrupted. Run Convert alone to get `.mp4` files without uploading, Upload
  alone to send `.mp4`s you already have, or both for the full flow. Enabling
  Upload connects to Telegram on demand (reusing your saved session — no restart,
  no re-login); credentials are only needed when Upload is on. Stage choices
  persist across restarts.
- **Control the pipeline stages from the OpenClaw bot.** New
  `scr33nx_ctl.py pipeline convert on|off` and `pipeline upload on|off` commands
  tick/untick the stages from your phone — working whether the pipeline is
  running or stopped. Backed by a new `POST /pipeline/stage` local-API endpoint.
- **System Check panel (⚙ Settings).** A dependency validator showing whether
  each external tool / package is found: ffmpeg, ffplay, mpv, VLC, python-vlc,
  python-mpv + libmpv, tdjson, and Playwright Chromium. It catches the common
  "installed but not on PATH" case (e.g. mpv) and offers one-click fixes — **Add
  to PATH** (appends to your user PATH, no admin, applied immediately),
  **Install** for the Python packages / the Stripchat browser, and **Re-check**.
  System apps (mpv/VLC) are detected and guided rather than silently installed.

### Changed
- **Settings moved to their own ⚙ Settings tab.** All settings now live in a
  dedicated, scrollable **⚙ Settings** tab; the left panel keeps just **Add
  Model** and the live status panel, so adding models stays one click away.

### Fixed
- **Preview an offline model no longer crashes the app.** An offline model
  resolved to a dead stream that could hard-crash the in-process player
  (libVLC/libmpv). Preview now runs only for **online or recording** models and
  shows a clear note otherwise.
- **Stripchat preview now works.** Preview resolves Stripchat through the same
  browserless MOUFLON path the recorder uses, so the relay can decrypt it.
- **"Settings saved" confirmation.** Saving settings shows a brief on-screen
  confirmation that auto-clears, and warns when the chosen Preview engine isn't
  installed (so the fallback is no longer a silent mystery).
- **UI no longer freezes when opening many model pages at once.** "Open in
  Browser" launches the tabs on a background thread instead of blocking the app.
- **Smoother UI under heavy load (monitor + scanner, recording storms).** Engine
  status updates are applied in small coalesced batches (~150 ms) instead of one
  event per model, so a scan pass or a burst of recordings no longer stalls the
  event loop.
- **Removed a UI-thread lock contention.** The status handler no longer grabs the
  recorder lock on the UI thread during a recording storm.

---

## V1.4 — 2026-06-26

First release published as an official GitHub Release — from this version on,
Scr33nX checks GitHub on startup and flags when a newer build is available.

### Added
- **Version number in the header.** The running build (e.g. `v1.3`) now shows
  next to the Scr33nX logo, so it's easy to tell which version you have when
  comparing with someone else. Driven by a single `APP_VERSION` constant.
- **Automatic update check.** On startup Scr33nX checks GitHub for the latest
  published release in the background. If a newer version exists, a clickable
  `● Update available (vX.Y)` indicator appears in the header and opens the
  releases page. It fails silently when offline and never interrupts you with a
  popup. *Note: requires releases to be published on GitHub, not just tags.*
- **Rank models from the OpenClaw bot.** New `scr33nx_ctl.py rank <model> 0-5`
  command sets a model's star rank, and `add-saved` / `add-recorder` / `record`
  gained a `--rank N` option so *"save her and rank 5"* adds **and** rates in one
  step. A bare `rank` requires the model to already be in Saved Models or the
  Recorder (same rule as the app/extension); the bot relays the error otherwise.
  Wired into the OpenClaw command map in `OPENCLAW-HOWTO.md`.

- **⛔ Force Quit / Terminate.** A new red **Terminate** button in the header
  (and a **Force Quit (Terminate)** item in the system-tray right-click menu)
  instantly hard-kills Scr33nX and its whole child-process tree — ffmpeg, the
  relay, any Playwright/Chromium — like Task Manager's *End Task*, instead of the
  graceful Quit that flushes recordings first. It confirms only when a recording
  is active, so an idle app dies immediately and a misclick mid-recording can't
  silently drop footage.

### Changed
- **Reorganized the project into a cleaner layout.** All Python source (and
  `icons/`) now lives under `src/`, and the docs (`CHANGELOG`, `CONTRIBUTING`,
  `OPENCLAW-HOWTO`, the renamed `RecordingLogics`) under `docs/`. The repo root
  is now just `README`, `CLAUDE.md`, `requirements.txt`, `StreamRecorder.bat`,
  and the top-level folders. **No change to how you run it** — double-click
  `StreamRecorder.bat` exactly as before. Stray/private files (a leftover
  `saved_models.json`, the outdated `Sample Content/` samples) were removed from
  the repo and are now git-ignored.

### Fixed
- **Taskbar icon could show blank.** With the app's explicit taskbar identity
  set, Tk's `iconbitmap`/`iconphoto` didn't reliably reach the Windows taskbar
  button, leaving a blank icon. The `.ico` is now pushed to the taskbar directly
  via `WM_SETICON` (both icon sizes), with 64-bit handle types declared so the
  handles aren't truncated.
- **Ranks no longer linger in memory after a model leaves both lists.** Removing
  a model from Saved Models (or the Recorder) while it's on no other list now
  drops its rank from the live session too, matching the on-save pruning — so a
  removed model can't report a stale rank until the next restart.

---

## V1.3 — 2026-06-24

### Added
- **⭐ 1–5 star model ranks.** Rate models on both the Recorder and Saved
  Models tabs: a sortable **RANK** column where you click a star to set 1–5
  (click the current star again to clear), or right-click → **Set Rank** to
  rate a single row or a whole checked/selected set at once. Ranks are keyed
  by model identity, so the same model shows the same stars on both tabs and
  in the browser extension, and they persist between sessions (in
  `~/.streamrecorder_config.json` under `ranks`). The Saved Models **export
  now carries ranks and merges** into an existing export file (keeps
  file-only entries, refreshes ranks) instead of overwriting; **import
  back-fills** stars onto models you already have.
- **Rank from the browser extension.** The popup (Chromium **and** Firefox)
  shows a clickable star row for the model on the current page. To avoid
  "orphan" ranks with no row to manage them, rating is only enabled once the
  model is in **Saved Models or the Recorder** — otherwise the stars are
  shown disabled with a hint. New `POST /rank {name, site, rank}` endpoint
  (rejects ranking a model that isn't on a list); `GET /status` now also
  returns `rank`.
- **Live polling in the browser-extension popup.** While the popup is open it
  keeps polling the backend, so a model's status (and rank / list membership)
  updates in place without closing and reopening it.
- **Status dashboard (left panel).** The single "N recording · N offline" line
  is now a per-site + totals breakdown: one row per site that has models —
  🟡 CB, 🔴 SC, 🔵 CS, 🟢 MFC (colors match each site's brand) — showing
  total / ▶ recording / ● online / ○ offline, plus an ALL summary line.

### Fixed
- **Privacy Mode could freeze the whole app.** Moving or resizing the window
  while the idle starfield cover was up popped a **modal** "Exit privacy mode?"
  dialog that rendered *behind* the full-window cover — the window kept the
  modal's input grab but the dialog was invisible, so the UI looked frozen
  (recordings and background threads kept running). Moving the window no
  longer prompts; clicking the cover now shows an **Exit / Stay panel drawn on
  the cover itself** — no modal, no grab, nothing that can hang the event loop.
- **UI freeze when starting (or stopping) many recordings at once.** A burst
  of starts — the monitor finding many models online, AUTO firing on all of
  them, or "Start" on a large selection — spawned one thread *and one ffmpeg
  subprocess per model simultaneously*, storming the CPU/disk and freezing
  the window. Launches now go through a bounded pool (4 concurrent) with
  per-model dedupe, so a big batch staggers smoothly instead of stampeding.
- **Silent duplicate-instance.** Starting a second Scr33nX while one was
  already running left the new one unable to bind the API port (5200); it ran
  half-working, and its tray icon and the browser extension actually
  controlled the *other* instance. The failed bind is now logged and shown in
  the Activity Log with a clear "another Scr33nX is likely running" warning.
- **Saved Models desync between the API and the lazy-built UI rows.** Adding or
  removing models via the extension/bot now stays consistent with the
  on-screen Saved rows even when the Saved tab hasn't been opened yet.

---

## V1.2 — 2026-06-13

### Added
- **🧹 CLEAR RECORDER button** (next to STOP ALL DOWNLOADS). One click to a
  clean slate: stops the recorder monitor, force-stops every active download,
  unchecks all AUTO, and removes every model from the Recorder (all sites).
  Saved Models are untouched. Confirms first. Also exposed to the bot via the
  new `POST /clear` endpoint and `scr33nx_ctl.py clear` command.
- **Bot dashboard + clear (OpenClaw).** New `GET /dashboard` endpoint returns the
  aggregate per-site (CB/SC/CS/MFC) + totals snapshot, and `POST /clear` clears
  the Recorder. Wired into `scr33nx_ctl.py` as `dashboard` and `clear` commands,
  so you can ask the bot "Scr33nX dashboard status" or "clear the recorder".
- **🎭 Stripchat Browser Fallback toggle (Settings).** Gates the Playwright
  browser fallback used when Stripchat's browserless native path can't resolve
  a stream. Enabled (default) = unchanged behavior. Disabled = native path
  only; if it fails the stream is simply not recorded and Playwright never
  launches under any circumstance.
- **Chat-bot / agent control via the local API (OpenClaw).** Scr33nX can now be
  driven from a messaging app (Telegram/WhatsApp) through an OpenClaw agent that
  calls the local API. New control script `scr33nx_ctl.py` wraps every action
  (record / stop / stop-all / add to recorder or saved / remove / AUTO on-off /
  status / start-stop the recorder monitor, saved scanner, and Telegram pipeline /
  open / close the app). Full walkthrough in the new **`OPENCLAW-HOWTO.md`**.
- **New local-API endpoints (port 5200).** Added `POST /stop_all` (stop every
  download + clear AUTO), `POST /monitor {target, enabled}` (start/stop the
  recorder monitor or saved scanner), `POST /pipeline {enabled}` (start/stop the
  Telegram pipeline), and `POST /quit` (graceful shutdown). `POST /remove` now
  also accepts `target: "saved"` to remove from Saved Models. All API-triggered
  actions use no-dialog code paths so they never block the UI thread that serves
  the API.

### Changed
- **Standardized output filenames across all sites.** A recording that never
  splits now keeps NO part suffix (`modelname_CB_20240515_143022.ts`); the
  moment a size-split happens, the first segment is renamed and the set reads
  `_part001`, `_part002`, … All parts of one recording share a single
  timestamp, and the Telegram-pipeline `.mp4` splits use the same 3-digit
  `_partNNN` padding as the recorder (was `_part1`).

### Fixed
- **STOP TELEGRAM PIPELINE now halts the uploader workers.** Previously the
  converter stopped but the Telegram upload clients kept draining the queued
  backlog. Stopping now lets the in-flight upload finish, then halts the
  uploaders and closes the TDLib clients until the pipeline is resumed.

---

## V1.1 — 2026-06-12

### Added
- **OneTab / browser integration.** Right-click on either tab now offers
  "🌐 Open in Browser" (opens each model's page as a browser tab; asks for
  confirmation above 10 tabs) and, for multi-selections, "📋 Copy as OneTab
  List" — copies one `URL | name (site)` line per model, ready to paste into
  OneTab's Import/Export URLs page. Both act on the checked set when boxes
  are checked, otherwise on the highlighted selection.
- **Status filter on both tabs.** A "Status ▾" dropdown next to the name
  filter with one checkbox per status (Online, Recording, Offline, Private,
  Checking, Error) — any combination works (e.g. Online + Recording).
  Nothing checked = show all. The view updates live: a model whose status
  changes moves in/out of the filtered list automatically, and the name
  filter and status filter combine.
- **Row checkboxes on both tabs.** A ☐/☑ box at the start of each model row
  builds an explicit working set: when any rows are checked, every bulk
  action (REC, Stop, Toggle AUTO, Remove, Add to Saved, right-click menu)
  operates on the checked rows instead of the click-selection. The counter
  label shows "✓ N checked" (click it to clear). Right-click offers
  "Check All Visible" (respects active filters — e.g. filter to Online,
  check all, act) and "Uncheck All". Checks survive filtering and sorting.
- **Faster multi-selection.** Press-and-drag across rows selects the whole
  range (with edge auto-scroll); Shift+click range-select and Ctrl+click
  toggle now work everywhere in the row (the checkbox zone ignores modified
  clicks); right-click "Check Selected" converts the highlight into checked
  boxes in one step.
- **Saved-tab bulk actions.** Right-click acts on the checked set (or the
  multi-selection): "Add to Recorder (N)" with duplicate-skipping and
  "Remove from Saved (N)" with a single log/persist instead of N.

---

## V1.0 — 2026-06-11

### Added
- **Filter boxes on the Recorder and Saved Models tabs.** Type to show only
  matching model names (debounced; hidden rows keep updating and reappear
  when the filter clears). The Saved tab shows a "X / Y shown" counter.
- **Lazy Saved Models tab.** With a large watchlist (1500+ models) the tab
  used to cost startup time, Tk memory, and engine overhead even when never
  opened. Rows are now built on the first visit to the tab, and models are
  registered in the recording engine only when the scanner starts. Status
  mirroring is preserved: a model recording in the Recorder tab shows
  RECORDING in Saved Models the moment the rows are built, and live updates
  take over from there. Export/import/persistence now read from the data
  list, so nothing is lost even if the tab is never opened.

### Fixed
- **Tray-icon hard crashes (access violations).** Two combined causes: several
  Win32 calls lacked 64-bit `restype` declarations, so ctypes truncated
  pointer-sized handles (`GetModuleHandleW`/`LoadIconW`/`CreatePopupMenu`),
  and the tray window class was re-registered on every minimize with a fresh
  WNDPROC trampoline while the previous one could still be referenced by a
  live window. The class is now registered once per process with a single
  persistent trampoline, and tray creation no longer blocks the UI thread
  (the old code could freeze the window for up to 5 s).
- **Recordings stalled after the first file split.** Split parts relaunched
  ffmpeg without a stderr-drain thread; once the pipe buffer filled, ffmpeg
  blocked mid-write until the stall detector killed it. Every launch path now
  drains stderr.
- **Auto-restart could resurrect a stopped recording.** The guard intended to
  block restarts after a stop was dead code (`if not self._running:` on a
  dict that is always truthy). Explicit stops now set a per-model flag the
  delayed restart respects. Restarts also re-resolve the stream URL instead
  of falling back to the expired one (which burned a restart attempt on a
  guaranteed failure).
- **Quit no longer freezes the window.** Closing with many active recordings
  ran the full ffmpeg flush (up to ~20 s) on the UI thread; it now runs in
  the background while the header shows STOPPING…, and quitting from the
  tray first restores the window so the confirm dialog is visible.

### Changed — UI smoothness with many recordings
- **Privacy-mode starfield (and the whole UI) no longer stutters under load.**
  Worker-thread log lines (ffmpeg stderr, relay warnings) were posted as one
  Tk event per line and flooded the event loop; they are now queued and
  inserted in one batch per 250 ms tick, and the log only autoscrolls when
  actually visible. Per-model file-size timers (blocking `getsize` calls on
  the UI thread) were replaced by a single worker-thread sweep that posts one
  batched update. Header stats are recomputed at most twice per second
  instead of on every status callback.
- **Starfield is time-based and cheaper.** Motion now advances by elapsed
  time (late frames no longer freeze-and-jump the stars), star widths are
  only rewritten when they visibly change, and the animation pauses while
  the window is minimized.
- **Monitor checks run in parallel.** Due online checks go through a small
  thread pool (8 workers) instead of one serial pass, so one slow site no
  longer delays every other model's check and the split/stall housekeeping.
  Chaturbate API calls remain globally rate-limited as before.
- **Relay housekeeping.** The prefetch cache size is tracked incrementally
  (the old per-refresh full-cache scan ran under the global lock), and a
  janitor thread prunes expired segments — previously, stopping all
  recordings could leave up to 768 MB of cached segments in RAM forever.
- **Logs moved out of the app folder** to `%LOCALAPPDATA%\Scr33nX`
  (`streamrecorder.log`, `streamrecorder_crash.log`). The app folder is often
  cloud-synced (OneDrive), where sync locks break log rotation. The crash log
  also restarts once it exceeds 1 MB instead of growing forever. The app now
  warns when the recordings output folder itself is inside a cloud-synced
  directory.

---

## 2026-06-11 — High-concurrency fixes & quality control

### Added
- **Quality caps.** Global "Max Quality (all models)" dropdown in Settings
  (Unlimited / 1080p / 720p / 480p) plus a per-model override in the model
  right-click menu (single and multi-select). Resolution order:
  per-model → global → unlimited. Applied by the relay when a recording
  (re)starts; if a stream has no variant at/below the cap, the lowest
  available is used. Stripchat is not capped (it bypasses variant selection).
- **⬇ Auto-Downgrade Struggling Streams** (Settings checkbox, off by default).
  A stream that loses ≥10 s of video within a 60 s window is restarted one
  quality step lower (720p → 480p → 240p), with a 2-minute cooldown between
  steps. Only the struggling stream is touched; models with a manual quality
  override are never auto-downgraded. The downgrade is session-only — it
  resets when the model's recording ends.
- **Beta log file in the app directory.** `streamrecorder.log` (rotating,
  5 MB × 3) next to `app.py` captures the Activity Log, ffmpeg stderr, relay
  warnings, and thread tracebacks; crash dumps go to
  `streamrecorder_crash.log`. Previously a 1 MB hidden file in the home dir.

### Fixed
- **Mass segment loss with many concurrent recordings.** The relay's shared
  prefetch pool starved at ~10–15 simultaneous streams: 16 workers, each
  stallable for up to 60 s (3 × 20 s retries), and a 300 MB cache cap that
  silently disabled prefetching entirely. Now 64 workers, fail-fast segment
  fetches (2 tries, 5 s connect / 10 s read), 768 MB cache cap with a logged
  warning when hit, and a larger upstream connection pool (32/128).
- **ffmpeg "Error number -138" connecting to the relay.** The relay's listen
  backlog was the Python default of 5 pending connections; raised to 128 so
  dozens of concurrent ffmpeg processes don't get connection-refused.
- **Bogus upload-meter spikes** (e.g. ↑760 Mbps on a 200 Mbps line): TDLib
  reports a file as instantly uploaded when Telegram dedupes or resumes it;
  such physically implausible samples are now discarded.

## 2026-06 — Documentation

### Added
- **`RercordingLogics.md`** — full per-site technical reference ("how to make it
  work") covering the relay, resolvers, Stripchat MOUFLON/Playwright paths, the
  MyFreeCams FCS websocket, ffmpeg invocation, exit codes, and a troubleshooting
  map. Written so another engineer or LLM can pick up the recording pipeline cold.
- **This `CHANGELOG.md`** to track changes going forward.

---

## 2026-06 — MyFreeCams support

### Added
- **MyFreeCams (`MFC`) recording.** New `mfc.py` resolver speaks MFC's FCS chat
  protocol over a guest websocket (no public API exists): fetches `serverconfig.js`,
  connects `wss://{xchat}.myfreecams.com/fcsl`, does a USERNAMELOOKUP, maps the
  video-state (`vs`) to online/away/private/offline, and probes candidate HLS edge
  URLs (`f4v_cmaf` / `f4v_mobile`) until one answers. Records through the existing
  relay + `ffmpeg -c copy` path.
- MFC integrated into the saved-watchlist bulk scanner (one websocket per sweep),
  with `PRIVATE` status + 5-minute cooldown for away/private/group shows.
- `websocket-client` added to `requirements.txt`.

## 2026-06 — Branding & icons

### Changed
- App now sets its Windows `AppUserModelID` so the taskbar shows the devil icon
  instead of python.exe's default icon.
- Browser extensions (Chromium **and** Firefox) use the red devil icon in the
  manifest and popup header.
- Devil app icon recolored to brand red for contrast on the dark theme.

### Added
- Devil app icon, upload-speed meter, and settings-checkbox icons.

## Earlier — Reliability, relay & UI

### Added
- **Segment-drop fix for concurrent recordings:** the local relay (`cb_relay.py`)
  now prefetches upcoming HLS segments in parallel (16 workers, in-memory cache)
  so slow streams catch up instead of dropping 1–2 s chunks.
- **Live bandwidth meter** (`↓ X.X Mbps`) in the header — counts every byte the
  relay fetches upstream.
- **Dropped-segment warnings** — toast + Activity Log entry when a stream loses
  segments because bandwidth can't keep up (toggle in Settings).
- **Highest-bitrate variant pinning** through the relay, so ffmpeg can never
  silently fall back to a lower resolution mid-recording.
- **Native (browserless) Stripchat recording** via MOUFLON decryption
  (`stripchat_native.py`), with automatic Playwright/Chromium fallback
  (`stripchat_live.py`) when keys rotate or the model isn't public.
- Camsoda recording (highest-quality, via relay).
- "Copy Model URL" right-click menu entry.
- Site hashtag in Telegram upload captions.

### Changed
- App renamed to **Scr33nX**; UI redesigned to an elegant black & red minimalist
  theme.
- Improved recorder reliability and overall app UI/settings.
- Hide the console window of ffmpeg spawned inside `stripchat_live`.

### Fixed
- Corrupted `.ts` files: ffmpeg is now shut down gracefully (`q`) so the MPEG-TS
  trailer flushes.
- Camsoda recording (extension whitelist / relay routing).
