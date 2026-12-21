"""
webserver.py — serves the Scr33nX web UI to a normal browser.

The desktop window (pywebview) talks to Python through window.pywebview.api.
This server exposes the same Bridge over HTTP so the identical UI works at
http://127.0.0.1:5250 on this PC, or — with "phone / LAN access" switched on —
at http://<this-PC's-IP>:5250 from a phone on the same Wi-Fi.

Routes
  GET  /                 index.html (with the HTTP bridge shim injected)
  GET  /<file>           static files from src/webui/
  POST /bridge/<method>  JSON array of args → Bridge.<method>(*args) → JSON
  GET  /relay/<path>     proxy to the HLS relay (Player tab on a phone)

Security
  * This PC: only Host 127.0.0.1/localhost is accepted (blocks DNS rebinding).
  * Other devices: only when LAN access is on, and only with the access key
    (first visit via the phone link ?k=<key>, then a cookie).
  * Bridge calls need the X-Scr33nX header, which other websites can't send
    cross-origin without a CORS preflight this server never approves.
"""

from __future__ import annotations

import http.client
import ipaddress
import json
import logging
import mimetypes
import os
import secrets
import socket
import threading
import time
import urllib.parse
from collections import deque
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer

log = logging.getLogger("scr33nx.web")

WEB_PORT = 5250
_COOKIE = "sx_key"
_WEBUI = os.path.join(os.path.dirname(os.path.abspath(__file__)), "webui")
_SHIM = ('<script>window.SX_WEB = true;</script>'
         '<script src="web-bridge.js"></script>\n')


# Access codes are short enough to type on a phone (no 0/O, 1/I/L mix-ups).
# Guessing is capped by the rate limits below, so 6 characters are plenty.
_CODE_ALPHABET = "ABCDEFGHJKMNPQRSTUVWXYZ23456789"
_FAIL_WINDOW = 600          # seconds
_FAIL_PER_IP = 8            # wrong codes per device per window
_FAIL_TOTAL = 40            # wrong codes from everyone per window
_fails: dict = {}
_fails_all: deque = deque()
_fails_lock = threading.Lock()


def new_key() -> str:
    return "".join(secrets.choice(_CODE_ALPHABET) for _ in range(6))


def _norm(code: str) -> str:
    """Codes are typed by hand: ignore case, spaces and dashes."""
    return "".join(ch for ch in str(code or "").upper() if ch.isalnum())


def _prune(q: deque, now: float):
    while q and now - q[0] > _FAIL_WINDOW:
        q.popleft()


def _blocked(ip: str) -> bool:
    now = time.monotonic()
    with _fails_lock:
        _prune(_fails_all, now)
        q = _fails.get(ip)
        if q is not None:
            _prune(q, now)
        return len(_fails_all) >= _FAIL_TOTAL or bool(q and len(q) >= _FAIL_PER_IP)


def _record_fail(ip: str):
    now = time.monotonic()
    with _fails_lock:
        _fails.setdefault(ip, deque()).append(now)
        _fails_all.append(now)


def lan_ip() -> str:
    """Best guess at this PC's Wi-Fi/Ethernet address (no traffic is sent)."""
    try:
        s = socket.socket(socket.AF_INET, socket.SOCK_DGRAM)
        s.connect(("10.255.255.255", 1))
        ip = s.getsockname()[0]
        s.close()
        return ip
    except Exception:
        return "127.0.0.1"


def _is_loopback(addr: str) -> bool:
    try:
        return ipaddress.ip_address(addr.split("%")[0]).is_loopback
    except ValueError:
        return False


class _Server(ThreadingHTTPServer):
    daemon_threads = True
    allow_reuse_address = False

    def handle_error(self, request, client_address):
        # Phones drop idle keep-alive connections all the time; that's not
        # worth a traceback in the console. Log anything else.
        import sys
        exc = sys.exc_info()[1]
        if isinstance(exc, (ConnectionResetError, ConnectionAbortedError,
                            BrokenPipeError, TimeoutError)):
            return
        log.warning("web UI request from %s failed: %r", client_address[0], exc)


class _Handler(BaseHTTPRequestHandler):
    bridge = None            # Bridge instance (set by WebServer)
    lan = False              # LAN access enabled
    key = ""                 # access key for other devices
    local_key = False        # also require the key on this PC (API token set)
    relay_port = None        # callable → current relay port or None
    protocol_version = "HTTP/1.1"

    def log_message(self, fmt, *args):   # keep the console quiet
        pass

    # ── auth ──
    def _local(self) -> bool:
        return _is_loopback(self.client_address[0])

    def _code_login(self) -> bool:
        """Is this client allowed to unlock with the access code?"""
        if not self.key:
            return False
        if self._local():
            return self.local_key
        return self.lan

    def _code_matches(self, given: str) -> bool:
        return bool(given) and secrets.compare_digest(_norm(given), _norm(self.key))

    def _login_page(self, msg: str = "", code: int = 401):
        err = (f"<p style='color:#ff6b6b'>{msg}</p>" if msg else "")
        body = ("<!doctype html><meta charset=utf-8><meta name=viewport "
                "content='width=device-width,initial-scale=1'><title>Scr33nX</title>"
                "<body style='font:16px system-ui;background:#0b0b0d;color:#ddd;"
                "padding:32px 20px;max-width:360px;margin:auto'>"
                "<h2 style='margin:0 0 6px'>Scr33n<span style='color:#e5484d'>X</span></h2>"
                "<p style='color:#999'>Enter the access code shown in Scr33nX &rarr; "
                "Settings &rarr; Web &amp; phone access.</p>" + err +
                "<form method=post action=/login>"
                "<input name=code autofocus autocomplete=off autocapitalize=characters "
                "spellcheck=false placeholder='ABC123' style='width:100%;box-sizing:"
                "border-box;font:600 22px monospace;letter-spacing:4px;padding:12px;"
                "border-radius:8px;border:1px solid #444;background:#16161a;color:#fff'>"
                "<button style='margin-top:12px;width:100%;padding:12px;font:600 16px "
                "system-ui;border:0;border-radius:8px;background:#e5484d;color:#fff'>"
                "Open Scr33nX</button></form>")
        self._send(code, body.encode("utf-8"), "text/html; charset=utf-8")

    def _try_code(self, given: str, location: str):
        """Check a typed/linked code: right → cookie + redirect; wrong → retry
        page (and a strike against this device)."""
        ip = self.client_address[0]
        if _blocked(ip):
            return self._login_page("Too many wrong codes — wait 10 minutes and try again.", 429)
        if not self._code_matches(given):
            _record_fail(ip)
            return self._login_page("Wrong code — check it in Scr33nX Settings.")
        self.send_response(303)
        self.send_header("Location", location or "/")
        self.send_header("Set-Cookie", f"{_COOKIE}={self.key}; Path=/; "
                         "Max-Age=31536000; HttpOnly; SameSite=Strict")
        self.send_header("Content-Length", "0")
        self.end_headers()

    def _authorized(self) -> bool:
        if self._local():
            host = (self.headers.get("Host") or "").rsplit(":", 1)[0].strip("[]")
            if host not in ("127.0.0.1", "localhost", "::1"):
                return False
            if not self.local_key:
                return True
        elif not self.lan or not self.key:
            return False
        if not self.key:
            return False
        jar = self.headers.get("Cookie") or ""
        for part in jar.split(";"):
            k, _, v = part.strip().partition("=")
            if k == _COOKIE and secrets.compare_digest(v, self.key):
                return True
        return False

    def _deny(self):
        body = (b"<!doctype html><meta name=viewport content='width=device-width'>"
                b"<body style='font:16px system-ui;background:#0b0b0d;color:#ddd;"
                b"padding:24px'><h2>Scr33nX</h2><p>Not allowed. Turn on phone "
                b"access in Scr33nX &rarr; Settings &rarr; Web &amp; phone "
                b"access.</p>")
        self._send(403, body, "text/html; charset=utf-8")

    def _send(self, code, body: bytes, ctype: str, extra: dict | None = None):
        self.send_response(code)
        self.send_header("Content-Type", ctype)
        self.send_header("Content-Length", str(len(body)))
        self.send_header("Cache-Control", "no-store")
        self.send_header("X-Content-Type-Options", "nosniff")
        for k, v in (extra or {}).items():
            self.send_header(k, v)
        self.end_headers()
        if self.command != "HEAD":
            self.wfile.write(body)

    # ── GET ──
    def do_GET(self):
        url = urllib.parse.urlsplit(self.path)
        q = urllib.parse.parse_qs(url.query)
        # Link with the code (?k=…) → set the cookie, then drop it from the URL.
        given = (q.get("k") or [""])[0]
        if given and self._code_login() and not self._authorized():
            return self._try_code(given, url.path or "/")
        if not self._authorized():
            # Devices allowed in by code get the code page instead of a wall.
            if self._code_login() and urllib.parse.urlsplit(self.path).path in ("/", "/index.html"):
                return self._login_page(code=200 if self.command == "GET" else 401)
            return self._deny()
        path = urllib.parse.unquote(url.path)
        if path.startswith("/relay/"):
            return self._relay(path[len("/relay/"):], url.query)
        if path in ("/", "/index.html"):
            return self._index()
        self._static(path.lstrip("/"))

    do_HEAD = do_GET

    def _index(self):
        try:
            with open(os.path.join(_WEBUI, "index.html"), "r", encoding="utf-8") as f:
                html = f.read()
        except OSError:
            return self._send(500, b"index.html missing", "text/plain")
        marker = '<script src="app.js'
        i = html.find(marker)
        html = html[:i] + _SHIM + html[i:] if i >= 0 else html + _SHIM
        self._send(200, html.encode("utf-8"), "text/html; charset=utf-8")

    def _static(self, rel: str):
        full = os.path.realpath(os.path.join(_WEBUI, rel))
        if not full.startswith(os.path.realpath(_WEBUI) + os.sep) or not os.path.isfile(full):
            return self._send(404, b"not found", "text/plain")
        ctype = mimetypes.guess_type(full)[0] or "application/octet-stream"
        if ctype.startswith("text/") or ctype in ("application/javascript",):
            ctype += "; charset=utf-8"
        with open(full, "rb") as f:
            self._send(200, f.read(), ctype)

    def _relay(self, rest: str, query: str):
        """Forward to the HLS relay (loopback-only) so a phone can play it."""
        port = self.relay_port() if self.relay_port else None
        if not port:
            return self._send(503, b"relay not running", "text/plain")
        target = "/" + rest + (("?" + query) if query else "")
        try:
            conn = http.client.HTTPConnection("127.0.0.1", port, timeout=30)
            conn.request("GET", target)
            r = conn.getresponse()
            body = r.read()
            ctype = r.getheader("Content-Type") or "application/octet-stream"
            conn.close()
        except Exception as e:
            return self._send(502, str(e).encode(), "text/plain")
        if rest.endswith(".m3u8") or "mpegurl" in ctype.lower():
            body = body.replace(f"http://127.0.0.1:{port}/".encode(), b"/relay/")
        self._send(r.status, body, ctype)

    # ── POST /bridge/<method> ──
    def do_POST(self):
        if urllib.parse.urlsplit(self.path).path == "/login":
            if not self._code_login():
                return self._deny()
            try:
                n = min(int(self.headers.get("Content-Length") or 0), 4096)
                form = urllib.parse.parse_qs(self.rfile.read(n).decode("utf-8", "replace"))
            except Exception:
                form = {}
            return self._try_code((form.get("code") or [""])[0], "/")
        if not self._authorized() or self.headers.get("X-Scr33nX") != "1":
            return self._deny()
        path = urllib.parse.urlsplit(self.path).path
        if not path.startswith("/bridge/"):
            return self._send(404, b"not found", "text/plain")
        name = path[len("/bridge/"):]
        fn = getattr(type(self.bridge), name, None) if not name.startswith("_") else None
        if not callable(fn):
            return self._send(404, b"unknown method", "text/plain")
        try:
            n = int(self.headers.get("Content-Length") or 0)
            args = json.loads(self.rfile.read(n) or b"[]") if n else []
            if not isinstance(args, list):
                args = [args]
        except Exception:
            return self._send(400, b"bad json", "text/plain")
        try:
            result = getattr(self.bridge, name)(*args)
            out = json.dumps(result, default=str)
        except Exception as e:
            log.exception("bridge %s failed", name)
            return self._send(500, json.dumps({"error": str(e)}).encode(),
                              "application/json")
        # Player URLs point at the loopback relay; a phone can't reach that,
        # so route them through /relay/ on this server instead.
        port = self.relay_port() if self.relay_port else None
        if port and not self._local():
            out = out.replace(f"http://127.0.0.1:{port}/", "/relay/")
        self._send(200, out.encode("utf-8"), "application/json")


class WebServer:
    """Owns the HTTP server; restart() re-binds when the LAN switch changes."""

    def __init__(self, bridge, relay_port=None):
        self._bridge = bridge
        self._relay_port = relay_port
        self._srv: _Server | None = None
        self._lock = threading.Lock()
        self.lan = False
        self.error = ""

    @property
    def running(self) -> bool:
        return self._srv is not None

    def start(self, lan: bool, key: str, local_key: bool = False) -> bool:
        with self._lock:
            self._stop_locked()
            handler = type("WebHandler", (_Handler,), {
                "bridge": self._bridge, "lan": bool(lan), "key": key or "",
                "local_key": bool(local_key and key),
                "relay_port": staticmethod(self._relay_port or (lambda: None))})
            host = "0.0.0.0" if lan else "127.0.0.1"
            try:
                self._srv = _Server((host, WEB_PORT), handler)
            except OSError as e:
                self._srv = None
                self.error = f"port {WEB_PORT} unavailable ({e})"
                log.warning("web UI server: %s", self.error)
                return False
            self.lan, self.error = bool(lan), ""
            threading.Thread(target=self._srv.serve_forever, daemon=True,
                             name="web-ui").start()
            log.info("web UI at http://%s:%s/", host, WEB_PORT)
            return True

    def stop(self):
        with self._lock:
            self._stop_locked()

    def _stop_locked(self):
        if self._srv is not None:
            try:
                self._srv.shutdown()
                self._srv.server_close()
            except Exception:
                pass
            self._srv = None
