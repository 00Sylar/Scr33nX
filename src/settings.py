"""
settings.py — Persist user configuration to JSON

Main config (models, output dir, etc.):  ~/.streamrecorder_config.json
Pipeline/Telegram config:                <project>/Pipeline/pipeline_settings.json

Corruption guard: the main config is the ONLY store of the user's model
lists and star ranks, so load_settings() keeps 3 rotating backups
(.bak/.bak2/.bak3) and, if the file ever fails to parse, restores from the
newest readable backup instead of silently starting empty (which the next
save would then persist — wiping every saved model).
"""

import json
import logging
import os
import time
from dataclasses import dataclass, field
from datetime import datetime
from typing import Optional, List

logger = logging.getLogger(__name__)

CONFIG_FILE = os.path.join(os.path.expanduser("~"), ".streamrecorder_config.json")

# Set by load_settings() when it had to recover (or failed to recover) the
# main config; the app surfaces it in the Activity Log after startup.
LOAD_WARNING = ""

# Pipeline settings live alongside the standalone pipeline.py so the app UI
# and the standalone script share one source of truth.
_PROJECT_DIR = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))  # src/ -> repo root
PIPELINE_CONFIG_FILE = os.path.join(_PROJECT_DIR, "Pipeline", "pipeline_settings.json")

_PIPELINE_KEYS = (
    "pipeline_enabled",
    "pipeline_do_convert",
    "pipeline_do_upload",
    "pipeline_converted_dir",
    "telegram_api_id",
    "telegram_api_hash",
    "telegram_group_id",
    "telegram_topic_id",
    "telegram_topic_mode",
    "telegram_session_dir",
)


@dataclass
class AppSettings:
    output_dir: str = os.path.join(os.path.expanduser("~"), "Videos", "StreamRecorder")
    max_size_mb: Optional[int] = None          # None = unlimited
    check_interval: int = 30                   # seconds
    minimize_to_tray: bool = False
    notifications_enabled: bool = True         # master notification toggle
    gap_warnings_enabled: bool = True          # toast when segments are dropped
    notify_started: bool = True                # per-type notification toggles
    notify_stopped: bool = True
    notify_downgraded: bool = True
    notify_lowdisk: bool = True
    notify_toast_secs: int = 5                 # toast duration 1-5 s (Windows may round)
    notify_vip_only: bool = False              # only notify for VIP-listed models
    brec_dim: int = 0                          # Browser recording windows: default dim 0-100 %
    brec_autostart: bool = True                # Browser recording: save as soon as the window opens
    brec_minimized: bool = False               # Browser recording: open room windows minimized
    brec_max_mb: int = -1                      # Browser recording split size: -1 = Max File Size, 0 = never, >0 = own MB
    brec_quality: int = 0                      # Browser recording: max height (0 = highest)
    vip_list: List[str] = None                 # ["site:name", ...] VIP identities
    privacy_mode_enabled: bool = False         # idle screen cover (starfield)
    privacy_idle_secs: int = 3                 # idle seconds before the cover appears (1-60)
    max_quality: int = 0                       # global cap: variant height px (0 = unlimited)
    auto_downgrade_enabled: bool = False       # step struggling streams down a quality rung
    playwright_fallback_enabled: bool = True   # Stripchat: use browser fallback when native fails
    low_disk_guard_enabled: bool = False       # stop/block all recording when output drive is low on space
    low_disk_stop_gb: float = 20.0             # trip the guard below this many GB free
    low_disk_resume_gb: float = 40.0           # stay tripped until free space reaches this many GB (hysteresis)
    preferred_browser: str = ""                # "" = ask each time, "system" = OS default, else exe path
    preview_mode: str = "external"             # "external" (player window) | "embedded" (in-app)
    preview_engine: str = "auto"               # "auto" | "mpv" | "vlc"
    preview_player_path: str = ""              # optional override path to mpv.exe/vlc.exe (empty = auto-detect)
    max_player_tiles: int = 9                  # Player tab: cap on simultaneously open (and streaming) tiles
    player_quality: int = 0                    # Player tab tile video cap: variant height px (0 = Max)
    dl_limit_mbps: float = 0.0                 # download speed cap for all stream traffic, Mbps (0 = unlimited)
    ul_limit_mbps: float = 0.0                 # Telegram upload speed cap across all workers, Mbps (0 = unlimited)
    gpu_flags: bool = False                    # experimental: extra Chromium GPU/rendering flags for the web view (needs restart)
    api_token: str = ""                        # local API shared secret ("" = no auth, default)
    web_ui_enabled: bool = True                # serve the UI to a browser at http://127.0.0.1:5250
    web_ui_lan: bool = False                   # also allow phones/other devices on the network
    web_ui_key: str = ""                       # access key other devices need (auto-generated)
    proxy_default: str = ""                    # outbound proxy for every site without its own ("" = direct)
    proxies: dict = None                       # {"chaturbate": "socks5h://host:port" | "direct", ...} per-site override
    cb_guard_enabled: bool = True              # pause Chaturbate when its video servers refuse this connection
    cb_guard_trip_models: int = 4              # ...after this many different models are refused
    cb_guard_trip_window: int = 60             # ...within this many seconds
    cb_guard_first_pause_min: float = 2.0      # first pause, minutes (doubles each failed check)
    cb_guard_max_pause_min: float = 30.0       # longest pause, minutes
    cb_guard_fallback_proxy: str = ""          # proxy for Chaturbate video while paused ("" = just pause)
    cb_throttle_enabled: bool = True           # start Chaturbate recordings gradually
    cb_throttle_per_min: int = 10              # max Chaturbate recording starts per minute
    models: List[dict] = None                  # [{name, site, auto_rec, max_q}, ...]
    saved_models: List[dict] = None            # [{name, site}, ...]  view-only list
    ranks: dict = None                         # "site:name" → 0-5 star rank
    # Cross-site identity links — additive keys; never touch the structures
    # above (older configs load unchanged, links default to none).
    model_links: List[list] = None             # [["site:name", ...], ...] aka groups
    link_ignores: List[list] = None            # dismissed same-name suggestions
    # Pipeline / Telegram upload — persisted to PIPELINE_CONFIG_FILE
    pipeline_enabled: bool = False
    pipeline_do_convert: bool = True           # stage 1: .ts → .mp4
    pipeline_do_upload: bool = True            # stage 2: upload .mp4 to Telegram
    pipeline_converted_dir: str = ""           # empty = <output_dir>/converted
    telegram_api_id: str = ""
    telegram_api_hash: str = ""
    telegram_group_id: str = ""                # e.g. -1001234567890
    telegram_topic_id: str = ""                # "0" or empty = no topic
    telegram_topic_mode: str = "fixed"         # "fixed" | "per_model"
    telegram_session_dir: str = ""             # tdlib db folder; empty = ./Pipeline/.tdlib

    def __post_init__(self):
        if self.models is None:
            self.models = []
        if self.saved_models is None:
            self.saved_models = []
        if self.ranks is None:
            self.ranks = {}
        if self.proxies is None:
            self.proxies = {}
        if self.vip_list is None:
            self.vip_list = []
        if self.model_links is None:
            self.model_links = []
        if self.link_ignores is None:
            self.link_ignores = []


def _load_pipeline_file() -> dict:
    if not os.path.exists(PIPELINE_CONFIG_FILE):
        return {}
    try:
        with open(PIPELINE_CONFIG_FILE, "r", encoding="utf-8") as f:
            return json.load(f) or {}
    except Exception:
        return {}


def _save_json(path: str, data: dict):
    os.makedirs(os.path.dirname(path), exist_ok=True)
    tmp = path + ".tmp"
    payload = json.dumps(data, indent=2)
    try:
        with open(tmp, "w", encoding="utf-8") as f:
            f.write(payload)
        # os.replace can fail transiently on Windows (AV/sync holding a
        # handle) — retry briefly before falling back to a direct write.
        for attempt in range(3):
            try:
                os.replace(tmp, path)
                return
            except OSError:
                if attempt == 2:
                    raise
                time.sleep(0.2)
    except Exception:
        # Last resort: non-atomic write. A crash mid-write here can corrupt
        # the file — which is exactly what the .bak rotation in
        # load_settings() exists to recover from.
        try:
            with open(path, "w", encoding="utf-8") as f:
                f.write(payload)
        except Exception:
            logger.exception("could not save %s", path)


_BACKUP_SUFFIXES = (".bak", ".bak2", ".bak3")


def _read_config(path: str) -> Optional[dict]:
    """Parse a config JSON file; None when unreadable/invalid."""
    try:
        with open(path, "r", encoding="utf-8") as f:
            data = json.load(f)
        return data if isinstance(data, dict) else None
    except Exception:
        return None


def _rotate_backups():
    """Keep 3 generations of the main config (.bak newest). Skipped when
    .bak already matches the current file byte-for-byte, so repeated loads
    (e.g. the control CLI) don't collapse all generations into one copy."""
    bak = CONFIG_FILE + ".bak"
    try:
        with open(CONFIG_FILE, "rb") as f:
            cur = f.read()
    except OSError:
        return
    try:
        with open(bak, "rb") as f:
            if f.read() == cur:
                return
    except OSError:
        pass
    try:
        for src, dst in ((CONFIG_FILE + ".bak2", CONFIG_FILE + ".bak3"),
                         (bak, CONFIG_FILE + ".bak2")):
            if os.path.exists(src):
                os.replace(src, dst)
        with open(bak, "wb") as f:
            f.write(cur)
    except OSError:
        pass  # backups are best-effort; never block startup on them


def load_settings() -> AppSettings:
    global LOAD_WARNING
    LOAD_WARNING = ""
    main = {}
    if os.path.exists(CONFIG_FILE):
        parsed = _read_config(CONFIG_FILE)
        if parsed is not None:
            main = parsed
            _rotate_backups()
        else:
            # Corrupt config. Preserve the broken file, then restore from the
            # newest readable backup — NEVER continue with empty lists, or the
            # next save would overwrite the config and wipe every saved
            # model/rank for good.
            stamp = datetime.now().strftime("%Y%m%d-%H%M%S")
            corrupt = f"{CONFIG_FILE}.corrupt-{stamp}"
            try:
                os.replace(CONFIG_FILE, corrupt)
            except OSError:
                corrupt = CONFIG_FILE  # couldn't move it; recover in place
            for suffix in _BACKUP_SUFFIXES:
                data = _read_config(CONFIG_FILE + suffix)
                if data is not None:
                    main = data
                    LOAD_WARNING = (
                        f"⚠ Config file was corrupt — restored from the "
                        f"{suffix} backup ({len(data.get('saved_models') or [])} "
                        f"saved models, {len(data.get('models') or [])} recorder "
                        f"models). The unreadable file was kept at {corrupt}.")
                    _save_json(CONFIG_FILE, data)  # write the restore back (atomic)
                    break
            else:
                LOAD_WARNING = (
                    f"⚠ Config file was corrupt and no readable backup exists — "
                    f"starting with EMPTY model lists. The unreadable file was "
                    f"kept at {corrupt} for manual recovery.")
            logger.warning(LOAD_WARNING)

    s = AppSettings()
    s.output_dir = main.get("output_dir", s.output_dir)
    s.max_size_mb = main.get("max_size_mb", s.max_size_mb)
    s.check_interval = main.get("check_interval", s.check_interval)
    s.minimize_to_tray = main.get("minimize_to_tray", s.minimize_to_tray)
    s.notifications_enabled = main.get("notifications_enabled", s.notifications_enabled)
    s.gap_warnings_enabled = main.get("gap_warnings_enabled", s.gap_warnings_enabled)
    s.notify_started = main.get("notify_started", s.notify_started)
    s.notify_stopped = main.get("notify_stopped", s.notify_stopped)
    s.notify_downgraded = main.get("notify_downgraded", s.notify_downgraded)
    s.notify_lowdisk = main.get("notify_lowdisk", s.notify_lowdisk)
    s.notify_toast_secs = main.get("notify_toast_secs", s.notify_toast_secs)
    s.notify_vip_only = main.get("notify_vip_only", s.notify_vip_only)
    try:
        s.brec_dim = max(0, min(100, int(main.get("brec_dim", s.brec_dim) or 0)))
    except (TypeError, ValueError):
        s.brec_dim = 0
    s.brec_autostart = bool(main.get("brec_autostart", s.brec_autostart))
    s.brec_minimized = bool(main.get("brec_minimized", s.brec_minimized))
    try:
        s.brec_quality = max(0, int(main.get("brec_quality", s.brec_quality) or 0))
    except (TypeError, ValueError):
        s.brec_quality = 0
    try:
        s.brec_max_mb = max(-1, int(main.get("brec_max_mb", s.brec_max_mb)))
    except (TypeError, ValueError):
        s.brec_max_mb = -1
    s.vip_list = main.get("vip_list", []) or []
    s.privacy_mode_enabled = main.get("privacy_mode_enabled", s.privacy_mode_enabled)
    try:
        s.privacy_idle_secs = max(1, min(60, int(main.get("privacy_idle_secs", s.privacy_idle_secs))))
    except (TypeError, ValueError):
        pass
    s.max_quality = main.get("max_quality", s.max_quality)
    s.auto_downgrade_enabled = main.get("auto_downgrade_enabled", s.auto_downgrade_enabled)
    s.playwright_fallback_enabled = main.get("playwright_fallback_enabled", s.playwright_fallback_enabled)
    s.low_disk_guard_enabled = main.get("low_disk_guard_enabled", s.low_disk_guard_enabled)
    s.low_disk_stop_gb = main.get("low_disk_stop_gb", s.low_disk_stop_gb)
    s.low_disk_resume_gb = main.get("low_disk_resume_gb", s.low_disk_resume_gb)
    if s.low_disk_resume_gb <= s.low_disk_stop_gb:
        s.low_disk_resume_gb = s.low_disk_stop_gb + 1
    s.preferred_browser = main.get("preferred_browser", s.preferred_browser)
    s.preview_mode = main.get("preview_mode", s.preview_mode)
    s.preview_engine = main.get("preview_engine", s.preview_engine)
    s.preview_player_path = main.get("preview_player_path", s.preview_player_path)
    s.max_player_tiles = max(1, min(100, int(main.get("max_player_tiles", s.max_player_tiles) or s.max_player_tiles)))
    try:
        s.player_quality = int(main.get("player_quality", s.player_quality) or 0)
    except (TypeError, ValueError):
        s.player_quality = 0
    for f in ("dl_limit_mbps", "ul_limit_mbps"):
        try:
            setattr(s, f, max(0.0, float(main.get(f, 0) or 0)))
        except (TypeError, ValueError):
            setattr(s, f, 0.0)
    s.gpu_flags = bool(main.get("gpu_flags", s.gpu_flags))
    s.api_token = str(main.get("api_token", "") or "")
    s.web_ui_enabled = bool(main.get("web_ui_enabled", True))
    s.web_ui_lan = bool(main.get("web_ui_lan", False))
    s.web_ui_key = str(main.get("web_ui_key", "") or "")
    s.proxy_default = str(main.get("proxy_default", "") or "")
    s.proxies = {str(k): str(v) for k, v in (main.get("proxies") or {}).items()
                 if isinstance(v, str)} if isinstance(main.get("proxies"), dict) else {}
    s.cb_guard_enabled = bool(main.get("cb_guard_enabled", s.cb_guard_enabled))
    s.cb_throttle_enabled = bool(main.get("cb_throttle_enabled", s.cb_throttle_enabled))
    s.cb_guard_fallback_proxy = str(main.get("cb_guard_fallback_proxy", "") or "")
    for f, lo, hi in (("cb_guard_trip_models", 2, 50), ("cb_guard_trip_window", 10, 3600),
                      ("cb_guard_first_pause_min", 0.5, 240), ("cb_guard_max_pause_min", 0.5, 1440),
                      ("cb_throttle_per_min", 1, 600)):
        default = getattr(s, f)
        try:
            v = type(default)(main.get(f, default))
        except (TypeError, ValueError):
            v = default
        setattr(s, f, max(type(default)(lo), min(type(default)(hi), v)))
    s.models = main.get("models", [])
    s.saved_models = main.get("saved_models", [])
    s.ranks = main.get("ranks", {}) or {}
    s.model_links = main.get("model_links", []) or []
    s.link_ignores = main.get("link_ignores", []) or []

    # Pipeline config: prefer Pipeline/pipeline_settings.json; migrate legacy
    # fields from the main config file on first load if present.
    pipe = _load_pipeline_file()
    legacy_present = any(k in main for k in _PIPELINE_KEYS)
    if not pipe and legacy_present:
        pipe = {k: main[k] for k in _PIPELINE_KEYS if k in main}
        _save_json(PIPELINE_CONFIG_FILE, pipe)

    s.pipeline_enabled        = pipe.get("pipeline_enabled", s.pipeline_enabled)
    s.pipeline_do_convert     = pipe.get("pipeline_do_convert", s.pipeline_do_convert)
    s.pipeline_do_upload      = pipe.get("pipeline_do_upload", s.pipeline_do_upload)
    s.pipeline_converted_dir  = pipe.get("pipeline_converted_dir", "")
    s.telegram_api_id         = pipe.get("telegram_api_id", "")
    s.telegram_api_hash       = pipe.get("telegram_api_hash", "")
    s.telegram_group_id       = pipe.get("telegram_group_id", "")
    s.telegram_topic_id       = pipe.get("telegram_topic_id", "")
    s.telegram_topic_mode     = pipe.get("telegram_topic_mode", "fixed")
    s.telegram_session_dir    = pipe.get("telegram_session_dir", "")

    # Strip legacy pipeline fields from main config on next save
    if legacy_present:
        save_settings(s)
    return s


def save_settings(s: AppSettings):
    data = {
        "output_dir": s.output_dir,
        "max_size_mb": s.max_size_mb,
        "check_interval": s.check_interval,
        "minimize_to_tray": s.minimize_to_tray,
        "notifications_enabled": s.notifications_enabled,
        "gap_warnings_enabled": s.gap_warnings_enabled,
        "notify_started": s.notify_started,
        "notify_stopped": s.notify_stopped,
        "notify_downgraded": s.notify_downgraded,
        "notify_lowdisk": s.notify_lowdisk,
        "notify_toast_secs": s.notify_toast_secs,
        "notify_vip_only": s.notify_vip_only,
        "brec_dim": s.brec_dim,
        "brec_autostart": s.brec_autostart,
        "brec_quality": s.brec_quality,
        "brec_max_mb": s.brec_max_mb,
        "brec_minimized": s.brec_minimized,
        "vip_list": s.vip_list,
        "privacy_mode_enabled": s.privacy_mode_enabled,
        "privacy_idle_secs": s.privacy_idle_secs,
        "max_quality": s.max_quality,
        "auto_downgrade_enabled": s.auto_downgrade_enabled,
        "playwright_fallback_enabled": s.playwright_fallback_enabled,
        "low_disk_guard_enabled": s.low_disk_guard_enabled,
        "low_disk_stop_gb": s.low_disk_stop_gb,
        "low_disk_resume_gb": s.low_disk_resume_gb,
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
        "web_ui_key": s.web_ui_key,
        "proxy_default": s.proxy_default,
        "proxies": s.proxies,
        "cb_guard_enabled": s.cb_guard_enabled,
        "cb_guard_trip_models": s.cb_guard_trip_models,
        "cb_guard_trip_window": s.cb_guard_trip_window,
        "cb_guard_first_pause_min": s.cb_guard_first_pause_min,
        "cb_guard_max_pause_min": s.cb_guard_max_pause_min,
        "cb_guard_fallback_proxy": s.cb_guard_fallback_proxy,
        "cb_throttle_enabled": s.cb_throttle_enabled,
        "cb_throttle_per_min": s.cb_throttle_per_min,
        "models": s.models,
        "saved_models": s.saved_models,
        "ranks": s.ranks,
        "model_links": s.model_links,
        "link_ignores": s.link_ignores,
    }
    _save_json(CONFIG_FILE, data)
    save_pipeline_settings(s)


def save_pipeline_settings(s: AppSettings):
    data = {
        "pipeline_enabled":        s.pipeline_enabled,
        "pipeline_do_convert":     s.pipeline_do_convert,
        "pipeline_do_upload":      s.pipeline_do_upload,
        "pipeline_converted_dir":  s.pipeline_converted_dir,
        "telegram_api_id":         s.telegram_api_id,
        "telegram_api_hash":       s.telegram_api_hash,
        "telegram_group_id":       s.telegram_group_id,
        "telegram_topic_id":       s.telegram_topic_id,
        "telegram_topic_mode":     s.telegram_topic_mode,
        "telegram_session_dir":    s.telegram_session_dir,
    }
    _save_json(PIPELINE_CONFIG_FILE, data)
