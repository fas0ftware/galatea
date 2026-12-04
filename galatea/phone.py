"""The door for the phone (Galatea 0.7): Pygmalion talks to Galatea from the home network.

A second, small server, off unless [phone] is set up. It answers only these, and only with
`Authorization: Bearer <token>` (the token `galatea pair` makes, kept in ~/.config/galatea/phone-token):

    GET  /api/phone/state  her name and version, today's open tasks, who is working, Olympos' summary
    POST /api/phone/ask    {"text"} -> {"answer"}: the same conversation as the page (whole, not streamed:
                           React Native's fetch cannot read a stream)
    POST /api/phone/hear   the phone's recording (m4a/mp4, 3gp, aac, wav or webm, at most 2 MB) -> {"text"},
                           turned into 16 kHz PCM by ffmpeg and recognized here by Vosk: the audio stays home
    POST /api/phone/reset  forget the conversation

Nothing else is served on this port: no page, no office events, no avatar.
"""

from __future__ import annotations

import hmac
import json
import os
import secrets
import shutil
import socket
import subprocess  # nosec B404 - ffmpeg with a fixed argument list
import tempfile
import threading
import time
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path

from . import __version__, config
from .hearing import MAX_BYTES as MAX_PCM

DEFAULT_PORT = 8751
MAX_AUDIO = 2 * 1024 * 1024
# The container decides the demuxer; ffmpeg is never left to guess from the bytes.
DEMUXERS = {"audio/mp4": "mp4", "audio/m4a": "mp4", "audio/x-m4a": "mp4", "audio/3gpp": "mp4",
            "audio/aac": "aac", "audio/wav": "wav", "audio/x-wav": "wav", "audio/webm": "webm"}


def token_path() -> Path:
    return config.config_dir() / "phone-token"


def read_token(path: Path | None = None) -> str:
    try:
        token = (path or token_path()).read_text().strip()
    except OSError:
        return ""
    return token if len(token) >= 16 else ""


def new_token(path: Path | None = None) -> str:
    path = path or token_path()
    path.parent.mkdir(parents=True, exist_ok=True, mode=0o700)
    token = secrets.token_urlsafe(24)
    fd = os.open(path, os.O_CREAT | os.O_WRONLY | os.O_TRUNC, 0o600)
    with os.fdopen(fd, "w") as f:
        f.write(token + "\n")
    return token


def lan_address() -> str:
    """This computer's address on the home network (no packet is sent: UDP connect only picks a route)."""
    s = socket.socket(socket.AF_INET, socket.SOCK_DGRAM)
    try:
        s.connect(("192.0.2.1", 9))
        return s.getsockname()[0]
    except OSError:
        return "127.0.0.1"
    finally:
        s.close()


def to_pcm(audio: bytes, ctype: str, ffmpeg: str | None = None, timeout: float = 20.0) -> bytes:
    """The phone's recording -> raw 16 kHz 16-bit mono, at most 30 seconds. ValueError if it is not audio."""
    demuxer = DEMUXERS.get(ctype)
    if demuxer is None:
        raise ValueError(f"send one of: {', '.join(sorted(DEMUXERS))}")
    ffmpeg = ffmpeg or shutil.which("ffmpeg")
    if not ffmpeg:
        raise RuntimeError("ffmpeg is not installed")
    with tempfile.TemporaryDirectory() as tmp:
        src = Path(tmp) / "in"
        src.write_bytes(audio)     # mp4 keeps its index at the end: ffmpeg needs a file it can seek in
        try:
            r = subprocess.run(   # nosec B603 - fixed arguments, the input is a file we wrote
                [ffmpeg, "-nostdin", "-hide_banner", "-loglevel", "error", "-protocol_whitelist", "file",
                 "-f", demuxer, "-i", str(src), "-t", "30", "-vn", "-ac", "1", "-ar", "16000", "-f", "s16le", "pipe:1"],
                capture_output=True, timeout=timeout, check=False)
        except subprocess.TimeoutExpired:
            raise ValueError("the recording took too long to read") from None
    if r.returncode != 0:
        raise ValueError("that is not a recording ffmpeg can read")
    return r.stdout[:MAX_PCM - MAX_PCM % 2]


def state(office, tasks, chat, ear, olympos) -> dict:
    agents = [{"name": a.get("name", ""), "state": a.get("state", ""), "project": a.get("project", "")}
              for a in office.view().get("agents", [])]
    return {"name": "Galatea", "version": __version__, "lang": chat.lang, "chat": chat.available,
            "hearing": ear.ready, "tasks": tasks(), "agents": agents[:30], "olympos": olympos()[:12]}


def make_phone_handler(token: str, office, tasks, chat, ear, olympos=lambda: [], ffmpeg: str | None = None,
                       commands=None):
    if len(token) < 16:
        raise ValueError("the phone door needs a token of 16+ characters (galatea pair)")
    fails: list[float] = []
    fail_lock = threading.Lock()

    class Handler(BaseHTTPRequestHandler):
        server_version = "Galatea"
        sys_version = ""

        def log_message(self, fmt, *args):
            pass

        def js(self, code: int, obj) -> None:
            body = json.dumps(obj, ensure_ascii=False).encode()
            self.send_response(code)
            for k, v in (("Content-Type", "application/json; charset=utf-8"), ("Content-Length", str(len(body))),
                         ("Cache-Control", "no-store"), ("X-Content-Type-Options", "nosniff")):
                self.send_header(k, v)
            self.end_headers()
            self.wfile.write(body)

        def authorized(self) -> bool:
            given = self.headers.get("Authorization", "").removeprefix("Bearer ").strip()
            ok = hmac.compare_digest(given.encode(), token.encode())
            if not ok:
                # a guesser gets slower: one second per failure in the last minute, at most five
                with fail_lock:
                    now = time.monotonic()
                    fails[:] = [t for t in fails if now - t < 60] + [now]
                    wait = min(5, len(fails))
                time.sleep(wait)
            return ok

        def length(self, limit: int) -> int:
            try:
                n = int(self.headers.get("Content-Length", "0"))
            except ValueError:
                return -1
            return n if 0 < n <= limit else -1

        def do_GET(self):
            if self.path != "/api/phone/state":
                return self.js(404, {"error": "not found"})
            if not self.authorized():
                return self.js(401, {"error": "pair the phone first (galatea pair)"})
            return self.js(200, state(office, tasks, chat, ear, olympos))

        def do_POST(self):
            if self.path not in ("/api/phone/ask", "/api/phone/hear", "/api/phone/reset"):
                return self.js(404, {"error": "not found"})
            if not self.authorized():
                return self.js(401, {"error": "pair the phone first (galatea pair)"})
            if self.path == "/api/phone/reset":
                chat.reset()
                return self.js(200, {"ok": True})
            if self.path == "/api/phone/ask":
                n = self.length(4096)
                if n < 0:
                    return self.js(413, {"error": "bad size"})
                try:
                    body = json.loads(self.rfile.read(n))
                except (json.JSONDecodeError, UnicodeDecodeError):
                    body = None
                text = body.get("text") if isinstance(body, dict) else None
                if not isinstance(text, str) or not text.strip():
                    return self.js(400, {"error": "send {\"text\": ...}"})
                done = commands.handle(text) if commands else None   # "görev ekle ..." works from the phone too
                return self.js(200, {"answer": done if done is not None else "".join(chat.ask(text)).strip()})
            # /api/phone/hear
            if not ear.ready:
                return self.js(503, {"error": ear.why_not()})
            n = self.length(MAX_AUDIO)
            if n < 0:
                return self.js(413, {"error": "at most 2 MB of audio"})
            audio = self.rfile.read(n)
            ctype = self.headers.get("Content-Type", "").split(";")[0].strip().lower()
            try:
                pcm = to_pcm(audio, ctype, ffmpeg)
                return self.js(200, {"text": ear.hear(pcm)})
            except ValueError as exc:
                return self.js(400, {"error": str(exc)})
            except RuntimeError as exc:
                return self.js(503, {"error": str(exc)})

    return Handler


def start(host: str, port: int, handler) -> ThreadingHTTPServer:
    srv = ThreadingHTTPServer((host, port), handler)
    srv.daemon_threads = True
    threading.Thread(target=srv.serve_forever, daemon=True).start()
    return srv
