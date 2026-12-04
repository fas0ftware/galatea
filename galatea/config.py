"""Settings from ~/.config/galatea/config.toml (all optional) and the assistant's helpers.

    [voice]
    engine = "browser"            # "browser" (the browser's own voice, nothing leaves the computer)
                                  # or "edge" (neural voices through edge-tts: the text goes to Microsoft)
    python = "/path/to/python"    # a Python that has edge_tts (Zarathustra's .venv has it)
    name = "tr-TR-EmelNeural"

    [iris]
    url = "http://127.0.0.1:8090" # for today's tasks in the greeting (this computer only)

    [assistant]
    lang = "tr"                   # "tr" or "en": the language Galatea answers in when you talk to her

    [olympos]
    url = "http://127.0.0.1:8746" # projects, CI and backups in her answers; "" leaves Olympos out

    [hearing]
    model = "~/.local/share/vosk/vosk-model-small-tr-0.3"  # speech recognition on this computer
                                  # (needs the vosk package: pip install ".[hearing]")

    [phone]
    host = "0.0.0.0"              # let Pygmalion (the phone app) in from the home network; "" = off
    port = 8751                   # token: `galatea pair`; firewall: allow the home network only

    [computer]
    commands = true               # "Firefox'u aç", "sesi kıs", "ekranı kilitle", "görev ekle ..." (commands.py)
    [computer.aliases]            # what speech recognition hears -> the menu name
    "fayır foks" = "Firefox"

    [agent]                       # "görev" mode: jobs handed to Claude Code (agent.py)
    cwd = "~"                     # the folder it works in
    mode = "auto"                 # Claude Code permission mode: auto | acceptEdits | plan | dontAsk
    model = ""                    # "" = your Claude Code default

Your own 3D character: put a VRM file at ~/.config/galatea/avatar.vrm.
"""

from __future__ import annotations

import hashlib
import json
import os
import re
import subprocess  # nosec B404 - edge_tts with a fixed argument list
import tempfile
import tomllib
import urllib.request
from collections import OrderedDict
from dataclasses import dataclass
from pathlib import Path

VOICE_NAME = re.compile(r"^[a-z]{2,3}-[A-Z]{2}-[A-Za-z]+Neural$")
MAX_SAY = 400


def config_dir() -> Path:
    return Path(os.environ.get("XDG_CONFIG_HOME") or Path.home() / ".config") / "galatea"


@dataclass
class Settings:
    engine: str = "browser"
    python: str = ""
    voice: str = "tr-TR-EmelNeural"
    iris: str = "http://127.0.0.1:8090"
    lang: str = "tr"
    olympos: str = "http://127.0.0.1:8746"
    hearing: str = ""
    phone_host: str = ""
    phone_port: int = 8751
    commands: bool = True
    aliases: dict | None = None
    agent_cwd: str = ""
    agent_mode: str = "auto"
    agent_model: str = ""


class ConfigError(ValueError):
    pass


def load(path: Path | None = None) -> Settings:
    path = path or config_dir() / "config.toml"
    s = Settings()
    try:
        raw = tomllib.loads(path.read_text(encoding="utf-8"))
    except FileNotFoundError:
        return s
    except (OSError, tomllib.TOMLDecodeError, UnicodeDecodeError) as exc:
        raise ConfigError(f"{path}: {exc}") from None
    v = raw.get("voice", {})
    s.engine = str(v.get("engine", s.engine))
    if s.engine not in ("browser", "edge"):
        raise ConfigError('voice.engine must be "browser" or "edge"')
    s.python = str(v.get("python", "")).strip()
    s.voice = str(v.get("name", s.voice))
    if not VOICE_NAME.match(s.voice):
        raise ConfigError("voice.name looks like tr-TR-EmelNeural")
    s.iris = str(raw.get("iris", {}).get("url", s.iris)).rstrip("/")
    if not re.fullmatch(r"http://(127\.0\.0\.1|localhost):\d{1,5}", s.iris):
        raise ConfigError("iris.url must be http://127.0.0.1:<port>")
    s.olympos = str(raw.get("olympos", {}).get("url", s.olympos)).rstrip("/")
    if s.olympos and not re.fullmatch(r"http://(127\.0\.0\.1|localhost):\d{1,5}", s.olympos):
        raise ConfigError('olympos.url must be http://127.0.0.1:<port> or ""')
    s.lang = str(raw.get("assistant", {}).get("lang", s.lang))
    if s.lang not in ("tr", "en"):
        raise ConfigError('assistant.lang must be "tr" or "en"')
    ph = raw.get("phone", {})
    s.phone_host = str(ph.get("host", "")).strip()
    if s.phone_host and not re.fullmatch(r"(\d{1,3}\.){3}\d{1,3}", s.phone_host):
        raise ConfigError('phone.host must be an IPv4 address such as "0.0.0.0", or ""')
    try:
        s.phone_port = int(ph.get("port", s.phone_port))
    except (TypeError, ValueError):
        raise ConfigError("phone.port must be a number") from None
    if not 1024 <= s.phone_port <= 65535:
        raise ConfigError("phone.port must be 1024..65535")
    comp = raw.get("computer", {})
    s.commands = comp.get("commands", True) is not False
    al = comp.get("aliases", {})
    if not isinstance(al, dict) or not all(isinstance(k, str) and isinstance(v, str) for k, v in al.items()):
        raise ConfigError('computer.aliases: "what you say" = "Menu name" lines')
    s.aliases = {k[:60]: v[:60] for k, v in list(al.items())[:100]}
    ag = raw.get("agent", {})
    s.agent_cwd = str(ag.get("cwd", "")).strip()
    if s.agent_cwd and not (s.agent_cwd.startswith("/") or s.agent_cwd.startswith("~")):
        raise ConfigError("agent.cwd must be an absolute path (or start with ~)")
    s.agent_mode = str(ag.get("mode", "auto"))
    if s.agent_mode not in ("auto", "acceptEdits", "plan", "dontAsk"):
        raise ConfigError('agent.mode must be "auto", "acceptEdits", "plan" or "dontAsk" (never bypassPermissions)')
    s.agent_model = str(ag.get("model", "")).strip()[:60]
    s.hearing = str(raw.get("hearing", {}).get("model", "")).strip()
    if s.hearing and not (s.hearing.startswith("/") or s.hearing.startswith("~/")):
        raise ConfigError("hearing.model must be an absolute path (or start with ~/)")
    return s


def avatar_path() -> Path | None:
    p = config_dir() / "avatar.vrm"
    return p if p.is_file() else None


def open_tasks(s: Settings, timeout: float = 2.0) -> list[dict]:
    """Today's open tasks from Iris on this computer (no token needed locally). [] if unavailable."""
    try:
        with urllib.request.urlopen(f"{s.iris}/api/tasks?state=open", timeout=timeout) as r:  # nosec B310 - loopback http, checked
            data = json.loads(r.read())
    except (OSError, ValueError):
        return []
    if not isinstance(data, list):
        return []
    return [{"title": str(t.get("title", ""))[:200], "priority": str(t.get("priority", ""))} for t in data[:20]
            if isinstance(t, dict)]


class Voice:
    """Text to speech through edge-tts in another Python (kept out of Galatea's own dependencies)."""

    def __init__(self, s: Settings, run=subprocess.run):
        self.s = s
        self.run = run
        self.cache: OrderedDict[str, bytes] = OrderedDict()

    @property
    def available(self) -> bool:
        return self.s.engine == "edge" and bool(self.s.python) and Path(self.s.python).is_file()

    def say(self, text: str) -> bytes | None:
        text = " ".join(text.split())[:MAX_SAY]
        if not text or not self.available:
            return None
        key = hashlib.sha256(f"{self.s.voice}|{text}".encode()).hexdigest()
        if key in self.cache:
            self.cache.move_to_end(key)
            return self.cache[key]
        with tempfile.TemporaryDirectory() as tmp:
            out = Path(tmp) / "say.mp3"
            r = self.run([self.s.python, "-m", "edge_tts", "--voice", self.s.voice, "--text", text,  # nosec B603
                          "--write-media", str(out)], capture_output=True, timeout=30, check=False)
            if r.returncode != 0 or not out.exists():
                return None
            audio = out.read_bytes()
        self.cache[key] = audio
        while len(self.cache) > 40:
            self.cache.popitem(last=False)
        return audio
