"""The office page and its API, on 127.0.0.1 only.

    GET  /                 the office
    GET  /assistant        the assistant (a 3D character that tells you what happened)
    GET  /api/office       who is doing what (JSON)
    GET  /api/assistant    the assistant's settings and today's open tasks (from Iris)
    GET  /api/say?text=    speech as mp3 when the edge voice is set up, else 204 (the page speaks itself)
    GET  /avatar.vrm       your own character, if ~/.config/galatea/avatar.vrm exists
    POST /api/events       one event from the hook (JSON); refused from web pages
    POST /api/chat         {"text"}: a command done here (commands.py), else Claude's answer, streamed as plain text;
                           only from Galatea's own page
    POST /api/chat/reset   forget the conversation
    GET  /api/agent?since=n  the Claude Code job: state, steps after n, result
    POST /api/agent         {"task", "continue"}: hand a job to Claude Code; only from Galatea's own page
    POST /api/agent/stop    stop it
    POST /api/hear         raw 16 kHz 16-bit mono audio -> {"text"}, recognized here; only from Galatea's own page
"""

from __future__ import annotations

import json
import threading
import time
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path

from . import __version__
from urllib.parse import parse_qs, urlsplit

from . import agent as agentmod
from . import chat as chatmod
from . import commands as commandsmod
from . import config
from . import hearing as hearingmod
from .olympos import Olympos
from .office import Office, read_timers
from .study import Study

STATIC = Path(__file__).resolve().parent / "static"
TYPES = {".html": "text/html; charset=utf-8", ".css": "text/css; charset=utf-8",
         ".js": "text/javascript; charset=utf-8", ".svg": "image/svg+xml"}
# Audio from /api/say is played through a blob: URL; WebGL needs blob: images for VRM textures.
CSP = ("default-src 'none'; script-src 'self'; style-src 'self'; img-src 'self' data: blob:; connect-src 'self' blob:; "
       "media-src 'self' blob:; "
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


def make_handler(office: Office, port_ref: list, settings: config.Settings | None = None, voice: config.Voice | None = None,
                 tasks=None, chat: chatmod.Chat | None = None, ear: hearingmod.Ear | None = None,
                 commands: commandsmod.Commands | None = None, agent: agentmod.Agent | None = None):
    settings = settings or config.Settings()
    ear = ear or hearingmod.Ear(settings.hearing)
    voice = voice or config.Voice(settings)
    tasks = tasks or (lambda: config.open_tasks(settings))
    chat = chat or chatmod.Chat(office.view, tasks, settings.lang, extra=Olympos(settings.olympos))
    if commands is None and settings.commands:
        commands = commandsmod.Commands(settings.lang, settings.iris, Study(), aliases=settings.aliases)
    agent = agent or agentmod.Agent(settings.agent_cwd, settings.agent_mode, settings.lang, model=settings.agent_model)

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
            parts = urlsplit(self.path)
            path = parts.path
            if path == "/api/office":
                return self.js(200, {"version": __version__, **office.view()})
            if path == "/api/assistant":
                return self.js(200, {"version": __version__, "vrm": config.avatar_path() is not None,
                                     "voice": "edge" if voice.available else "browser",
                                     "chat": chat.available, "commands": commands is not None, "lang": chat.lang,
                                     "agent": agent.available,
                                     "hearing": "local" if ear.ready else "browser", "tasks": tasks()})
            if path == "/api/agent":
                try:
                    since = int(parse_qs(parts.query).get("since", ["0"])[0])
                except ValueError:
                    since = 0
                return self.js(200, agent.view(since))
            if path == "/api/say":
                text = parse_qs(parts.query).get("text", [""])[0]
                audio = voice.say(text)
                if audio is None:
                    self.send_response(204)
                    self.end_headers()
                    return None
                return self.send(200, audio, "audio/mpeg")
            if path == "/avatar.vrm":
                vrm = config.avatar_path()
                if vrm is None:
                    return self.js(404, {"error": "no avatar.vrm"})
                return self.send(200, vrm.read_bytes(), "model/gltf-binary")
            name = {"/": "index.html", "/assistant": "assistant.html"}.get(path) or path.removeprefix("/static/")
            file = (STATIC / name).resolve()
            if (path in ("/", "/assistant") or path.startswith("/static/")) and file.is_relative_to(STATIC) \
                    and file.is_file() and file.suffix in TYPES:
                return self.send(200, file.read_bytes(), TYPES[file.suffix])
            return self.js(404, {"error": "not found"})

        def same_page(self) -> bool:
            """A POST from Galatea's own page: its Origin, and JSON (a form on another site can send neither)."""
            port = self.server.server_address[1]
            return self.headers.get("Origin") in (f"http://127.0.0.1:{port}", f"http://localhost:{port}") and \
                self.headers.get("Content-Type", "").split(";")[0].strip() == "application/json"

        def body(self, limit: int):
            try:
                length = int(self.headers.get("Content-Length", "0"))
            except ValueError:
                return None
            if not 0 < length <= limit:
                return None
            try:
                return json.loads(self.rfile.read(length))
            except (json.JSONDecodeError, UnicodeDecodeError):
                return None

        def do_chat(self):
            if not self.same_page():
                return self.js(403, {"error": "only Galatea's own page can talk to her"})
            if self.path == "/api/chat/reset":
                chat.reset()
                return self.js(200, {"ok": True})
            body = self.body(4096)
            text = body.get("text") if isinstance(body, dict) else None
            if not isinstance(text, str) or not text.strip():
                return self.js(400, {"error": "send {\"text\": ...}"})
            # Streamed: no Content-Length, the connection closes at the end (HTTP/1.0).
            self.send_response(200)
            for k, v in (("Content-Type", "text/plain; charset=utf-8"), ("Content-Security-Policy", CSP),
                         ("X-Content-Type-Options", "nosniff"), ("Cache-Control", "no-store")):
                self.send_header(k, v)
            self.end_headers()
            job = agentmod.trigger(text) if agent.available else None
            if job:   # "Claude, ..." / "görev ver ...": a job for Claude Code, said back at once
                try:
                    agent.start(job)
                    done = agentmod.started_text(job, chat.lang)
                except RuntimeError as exc:
                    done = str(exc)
                self.wfile.write(done.encode())
                return None
            done = commands.handle(text) if commands else None
            if done is None and not chat.available and commands:
                done = commands.fallback()
            if done is not None:
                self.wfile.write(done.encode())
                return None
            try:
                for piece in chat.ask(text):
                    self.wfile.write(piece.encode())
                    self.wfile.flush()
            except (BrokenPipeError, ConnectionResetError):
                pass  # the page went away
            return None

        def do_hear(self):
            # Raw audio is not a "simple" request type: a page elsewhere would need CORS, which is never given.
            port = self.server.server_address[1]
            if self.headers.get("Origin") not in (f"http://127.0.0.1:{port}", f"http://localhost:{port}") or \
                    self.headers.get("Content-Type", "").split(";")[0].strip() != "application/octet-stream":
                return self.js(403, {"error": "only Galatea's own page can send audio"})
            if not ear.ready:
                return self.js(503, {"error": ear.why_not()})
            try:
                length = int(self.headers.get("Content-Length", "0"))
            except ValueError:
                length = -1
            if not 0 < length <= hearingmod.MAX_BYTES:
                return self.js(413, {"error": "at most 30 seconds of audio"})
            try:
                text = ear.hear(self.rfile.read(length))
            except ValueError as exc:
                return self.js(400, {"error": str(exc)})
            return self.js(200, {"text": text})

        def do_agent(self):
            if not self.same_page():
                return self.js(403, {"error": "only Galatea's own page can hand out jobs"})
            if self.path == "/api/agent/stop":
                return self.js(200, agent.stop())
            body = self.body(8192)
            task = body.get("task") if isinstance(body, dict) else None
            if not isinstance(task, str) or not task.strip():
                return self.js(400, {"error": "send {\"task\": ...}"})
            try:
                return self.js(200, agent.start(task, keep_going=bool(body.get("continue"))))
            except RuntimeError as exc:
                return self.js(409, {"error": str(exc)})

        def do_POST(self):
            if not self.host_ok():
                return self.js(403, {"error": "unexpected Host"})
            if self.path in ("/api/agent", "/api/agent/stop"):
                return self.do_agent()
            if self.path in ("/api/chat", "/api/chat/reset"):
                return self.do_chat()
            if self.path == "/api/hear":
                return self.do_hear()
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


def serve(office: Office, port: int = DEFAULT_PORT, timers: bool = True, extra=None,
          settings: config.Settings | None = None, tasks=None) -> None:
    settings = settings or config.Settings()
    tasks = tasks or (lambda: config.open_tasks(settings))
    olympos = Olympos(settings.olympos)
    study = Study()
    chat = chatmod.Chat(office.view, tasks, settings.lang, extra=lambda: olympos() + study())
    ear = hearingmod.Ear(settings.hearing)
    commands = commandsmod.Commands(settings.lang, settings.iris, study, aliases=settings.aliases) if settings.commands else None
    agent = agentmod.Agent(settings.agent_cwd, settings.agent_mode, settings.lang, model=settings.agent_model)
    srv = ThreadingHTTPServer(("127.0.0.1", port), make_handler(office, [port], settings, tasks=tasks, chat=chat, ear=ear,
                                                                 commands=commands, agent=agent))
    srv.daemon_threads = True
    stop = threading.Event()
    phone_srv = None
    if settings.phone_host:
        from . import phone
        token = phone.read_token()
        if not token:
            print("(galatea: [phone] is set but there is no token yet: run galatea pair)", flush=True)
        else:
            try:
                phone_srv = phone.start(settings.phone_host, settings.phone_port,
                                        phone.make_phone_handler(token, office, tasks, chat, ear, olympos,
                                                                         commands=commands))
                print(f"Galatea: the phone door on {settings.phone_host}:{settings.phone_port} (token required)", flush=True)
            except OSError as exc:
                print(f"(galatea: phone door: {exc})", flush=True)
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
        if phone_srv:
            phone_srv.shutdown()
            phone_srv.server_close()
        time.sleep(0.05)
