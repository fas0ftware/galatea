"""The office page and its API, on 127.0.0.1 only.

    GET  /                 the office
    GET  /api/office       who is doing what (JSON)
    POST /api/events       one event from the hook (JSON); refused from web pages
"""

from __future__ import annotations

import json
import threading
import time
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path

from . import __version__
from .office import Office, read_timers

STATIC = Path(__file__).resolve().parent / "static"
TYPES = {".html": "text/html; charset=utf-8", ".css": "text/css; charset=utf-8",
         ".js": "text/javascript; charset=utf-8", ".svg": "image/svg+xml"}
CSP = ("default-src 'none'; script-src 'self'; style-src 'self'; img-src 'self' data:; connect-src 'self'; "
       "base-uri 'none'; form-action 'none'; frame-ancestors 'none'")
FIELDS = {"event": 40, "session": 16, "tool": 40, "detail": 60, "project": 40, "agent": 40}
DEFAULT_PORT = 8750


def clean_event(body: object) -> dict | None:
    """The hook already trims everything; the server checks again (anything local can post)."""
    if not isinstance(body, dict):
        return None
    out = {}
    for k, limit in FIELDS.items():
        v = body.get(k, "")
        if not isinstance(v, str):
            return None
        out[k] = "".join(c for c in v if c.isprintable())[:limit]
    return out if out["event"] else None


def make_handler(office: Office, port_ref: list):
    class Handler(BaseHTTPRequestHandler):
        server_version = "Galatea"
        sys_version = ""

        def log_message(self, fmt, *args):
            pass

        def send(self, code: int, body: bytes, ctype: str = "application/json") -> None:
            self.send_response(code)
            for k, v in (("Content-Type", ctype), ("Content-Length", str(len(body))), ("Content-Security-Policy", CSP),
                         ("X-Content-Type-Options", "nosniff"), ("Referrer-Policy", "no-referrer"),
                         ("Cache-Control", "no-store")):
                self.send_header(k, v)
            self.end_headers()
            self.wfile.write(body)

        def js(self, code: int, obj) -> None:
            self.send(code, json.dumps(obj).encode())

        def host_ok(self) -> bool:
            port = self.server.server_address[1]
            return self.headers.get("Host") in (f"127.0.0.1:{port}", f"localhost:{port}")

        def do_GET(self):
            if not self.host_ok():
                return self.js(403, {"error": "unexpected Host"})
            path = self.path.split("?")[0]
            if path == "/api/office":
                return self.js(200, {"version": __version__, **office.view()})
            name = "index.html" if path == "/" else path.removeprefix("/static/")
            file = (STATIC / name).resolve()
            if (path == "/" or path.startswith("/static/")) and file.parent == STATIC and file.is_file() and file.suffix in TYPES:
                return self.send(200, file.read_bytes(), TYPES[file.suffix])
            return self.js(404, {"error": "not found"})

        def do_POST(self):
            if not self.host_ok():
                return self.js(403, {"error": "unexpected Host"})
            if self.path != "/api/events":
                return self.js(404, {"error": "not found"})
            if self.headers.get("Origin"):          # web pages may not post events (CSRF)
                return self.js(403, {"error": "cross-origin request refused"})
            try:
                length = int(self.headers.get("Content-Length", "0"))
            except ValueError:
                length = -1
            if not 0 < length <= 4096:
                return self.js(413, {"error": "bad size"})
            try:
                event = clean_event(json.loads(self.rfile.read(length)))
            except (json.JSONDecodeError, UnicodeDecodeError):
                event = None
            if event is None:
                return self.js(400, {"error": "bad event"})
            office.event(event)
            return self.js(200, {"ok": True})

    return Handler


def watch_timers(office: Office, stop: threading.Event, every: float = 5.0, read=read_timers) -> None:
    while not stop.is_set():
        try:
            office.timers(read())
        except Exception as exc:  # keep the office open
            print(f"(galatea: timers: {type(exc).__name__})", flush=True)
        stop.wait(every)


def serve(office: Office, port: int = DEFAULT_PORT, timers: bool = True, extra=None) -> None:
    srv = ThreadingHTTPServer(("127.0.0.1", port), make_handler(office, [port]))
    srv.daemon_threads = True
    stop = threading.Event()
    if timers:
        threading.Thread(target=watch_timers, args=(office, stop), daemon=True).start()
    if extra:
        threading.Thread(target=extra, args=(office, stop), daemon=True).start()
    print(f"Galatea {__version__}: the office on http://127.0.0.1:{port}  (Ctrl+C to quit)", flush=True)
    try:
        srv.serve_forever()
    except KeyboardInterrupt:
        pass
    finally:
        stop.set()
        srv.server_close()
        time.sleep(0.05)
