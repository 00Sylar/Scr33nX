"""Record a model on another site (POST /record_on, used by the extension).

Starts `dst` and, when `src` is being recorded, stops `src` only once video is
really arriving from `dst` — so a move never leaves a hole, and a failed one
leaves the running recording alone. Works with both UIs' app objects. Blocks
for up to WAIT_BREC seconds: never call it on the UI thread."""
import contextlib
import logging
import os
import threading
import time

import recorder as recorder_mod
from recorder import ModelStatus

logger = logging.getLogger(__name__)

SITE_NICE = {"chaturbate": "Chaturbate", "stripchat": "Stripchat",
             "camsoda": "Camsoda", "myfreecams": "MyFreeCams"}
WAIT_NORMAL = 45.0      # s for a normal recording's file to start growing
WAIT_BREC = 90.0        # s for a browser window to load and start saving
_POLL = 0.5
_BREC_LIVE = ("opening", "loading", "recording")

_busy: set = set()
_busy_lock = threading.Lock()


def _guard(app):
    return getattr(app, "_rows_lock", None) or contextlib.nullcontext()


def _brec_state(app, name):
    """(state, error) of the model's latest browser recording, or (None, "")."""
    brec = getattr(app, "brec", None)
    for st in (brec.status() if brec else []):
        if st["name"].lower() == name:
            return st["state"], st.get("error") or ""
    return None, ""


def is_live(app, name, site) -> bool:
    """Being recorded right now, normally or in a browser window."""
    cfg = app.recorder.models.get(f"{site}:{name}")
    return bool(cfg and cfg.session) or (
        site == "chaturbate" and _brec_state(app, name)[0] in _BREC_LIVE)


def _is_online(name, site):
    """True / False, or None when the site gave no readable answer."""
    if site == "chaturbate":
        return recorder_mod.chaturbate_lookup(name, max_retries=2,
                                              interactive=True)[1]
    return bool(recorder_mod.get_stream_url(site, name, thorough=True))


def _track(app, name, site):
    """Add to the Recorder if it isn't there (as POST /add does)."""
    key = f"{site}:{name}"
    with _guard(app):
        if key in app._rows:
            return
        app._rows[key] = True
    app.recorder.add_model(name, site, "recorder", quiet=True)
    app.after(0, lambda: app._finish_add_recorder(name, site, source="api"))


def _start(app, name, site) -> str:
    """Start recording and wait until video arrives. Returns "" or an error."""
    nice = SITE_NICE[site]
    if site == "chaturbate" and getattr(app, "_browser_rec_available",
                                        lambda: False)():
        app.brec.note_offline(name)     # you asked for it: lift any AUTO hold
        # auto=True: always saves, even with Settings → Auto record off
        started, skipped = ([name], []) if is_live(app, name, site) \
            else app.brec.start([name], auto=True)
        if not started:
            return f"Not started: {skipped[0] if skipped else name}."
        end = time.monotonic() + WAIT_BREC
        while time.monotonic() < end:
            state, err = _brec_state(app, name)
            if state == "recording":
                s = app.brec._sessions.get(name)
                if s and s.paused:      # window was open with ■ Stop pressed
                    s.set_paused(False)
                return ""
            if state not in _BREC_LIVE:
                return f"The {nice} window stopped{f': {err}' if err else ''}."
            time.sleep(_POLL)
        return (f"The {nice} window is open but no video yet. Check it on "
                "your PC (age check?).")

    rec = app.recorder
    cfg = rec.models[f"{site}:{name}"]
    if not cfg.session and not rec.start_recording(name, site) and not cfg.session:
        return f"Couldn't start on {nice}: {cfg.error_message or 'offline'}."
    end = time.monotonic() + WAIT_NORMAL
    while time.monotonic() < end:
        s = cfg.session
        try:
            if s and s.current_file and os.path.getsize(s.current_file) > 0:
                return ""
        except OSError:
            pass                        # file not created yet
        if not s and cfg.status in (ModelStatus.ERROR, ModelStatus.PRIVATE,
                                    ModelStatus.OFFLINE):
            return (f"Couldn't record on {nice}: "
                    f"{cfg.error_message or cfg.status.name.lower()}.")
        time.sleep(_POLL)
    return f"No video from {nice} yet."


def record_on(app, src, dst) -> dict:
    """`src` and `dst` are (name, site), lowercase. Returns {ok, message} or
    {ok: False, error}."""
    (n1, s1), (n2, s2) = src, dst
    k1, k2 = f"{s1}:{n1}", f"{s2}:{n2}"
    nice1, nice2 = SITE_NICE[s1], SITE_NICE[s2]
    with _busy_lock:
        if k2 in _busy:
            return {"ok": False, "error": f"Already starting on {nice2}."}
        _busy.add(k2)
    try:
        if not is_live(app, n2, s2):
            online = _is_online(n2, s2)
            if not online:
                return {"ok": False, "error":
                        f"{n2} isn't live on {nice2}. Nothing was changed."
                        if online is False else
                        f"Couldn't check {n2} on {nice2}. Nothing was changed."}
        _track(app, n2, s2)
        err = _start(app, n2, s2)
        if err:
            if is_live(app, n1, s1):
                err += f" Still recording on {nice1}."
            return {"ok": False, "error": err}
        if not is_live(app, n1, s1):
            return {"ok": True, "message": f"Recording {n2} on {nice2}."}

        # Move: AUTO (and Non-stop) follow, or AUTO would start src again.
        if app._auto_rec.get(k1):
            app._auto_rec[k1] = False
            app.after(0, lambda: (app._set_auto(k1, False),
                                  app._set_auto(k2, True)))
        if k1 in app.recorder.nonstop and hasattr(app, "_set_nonstop"):
            app.after(0, lambda: app._set_nonstop([k2], True))
        if s1 == "chaturbate" and getattr(app, "brec", None):
            app.brec.stop(n1)
        app.recorder.stop_recording(n1, s1)
        app.after(0, lambda: app._log_add(
            f"⇄ Recording moved: {n1} ({s1}) → {n2} ({s2})", "accent"))
        return {"ok": True, "message": f"Moved to {nice2}. Stopped on {nice1}."}
    except Exception as e:
        logger.exception("record_on %s -> %s failed", k1, k2)
        return {"ok": False, "error": f"Failed: {e}"}
    finally:
        with _busy_lock:
            _busy.discard(k2)
