"""The Claude Code hook: read one hook event on stdin, keep only harmless facts, send them on.

Installed as ~/.local/bin/galatea-hook (a copy of this file, standard library only) and run by
Claude Code for every hook event. It must never get in the way:

- it always exits 0, even when Galatea is not running or the event is malformed;
- it waits at most half a second for the server;
- it sends only the event name, the tool, a short harmless detail (a file's name without its
  folder, the first word of a command, a web site's host name), the project folder's name and
  a short session id. Never a prompt, a file's content, a full path, a full command or a search
  pattern: those can hold secrets.
"""

from __future__ import annotations

import hashlib
import json
import os
import re
import shlex
import sys
import urllib.request
from urllib.parse import urlsplit

_base = os.environ.get("GALATEA_URL", "")
# Only ever this computer: the events say what you are working on.
URL = (_base if re.fullmatch(r"http://(127\.0\.0\.1|localhost):\d{1,5}", _base) else "http://127.0.0.1:8750") + "/api/events"
FILE_TOOLS = {"Read", "Edit", "Write", "MultiEdit", "NotebookEdit", "NotebookRead"}
TWO_WORD = {"git", "npm", "npx", "cargo", "docker", "gh", "systemctl", "pip", "uv", "make", "kubectl", "go", "yarn", "pnpm"}
SAFE_WORD = re.compile(r"^[A-Za-z0-9][A-Za-z0-9._+-]{0,30}$")
EVENTS = {"SessionStart", "SessionEnd", "UserPromptSubmit", "PreToolUse", "PostToolUse", "PostToolUseFailure",
          "Stop", "SubagentStart", "SubagentStop", "Notification", "PermissionRequest", "PreCompact",
          "TeammateIdle", "TaskCompleted"}


def _word(text: str) -> str:
    return text if SAFE_WORD.match(text) else ""


def command_detail(command: str) -> str:
    """'FOO=1 sudo git push origin main' -> 'git push'. Arguments are never kept."""
    try:
        words = shlex.split(command, posix=True)[:8]
    except ValueError:
        words = command.split()[:8]
    words = [w for w in words if "=" not in w.split("/")[0]]          # drop VAR=value
    while words and words[0] in ("sudo", "env", "time", "nice", "timeout", "exec"):
        words = words[1:]
        while words and (words[0].startswith("-") or words[0].isdigit()):
            words = words[1:]
    if not words:
        return ""
    first = _word(os.path.basename(words[0]))
    if first in TWO_WORD and len(words) > 1 and re.fullmatch(r"[a-z][a-z-]{1,20}", words[1]):
        return f"{first} {words[1]}"
    return first


def detail(tool: str, tool_input: dict) -> str:
    if not isinstance(tool_input, dict):
        return ""
    if tool in FILE_TOOLS:
        path = tool_input.get("file_path") or tool_input.get("notebook_path") or ""
        return _word(os.path.basename(str(path)))[:40]
    if tool == "Bash":
        return command_detail(str(tool_input.get("command", "")))[:40]
    if tool in ("WebFetch",):
        host = urlsplit(str(tool_input.get("url", ""))).hostname or ""
        return host[:60] if re.fullmatch(r"[a-z0-9.-]+", host) else ""
    if tool in ("Task", "Agent"):
        return _word(str(tool_input.get("subagent_type", "")))
    return ""


def sanitize(raw: dict) -> dict | None:
    event = str(raw.get("hook_event_name", ""))
    if event not in EVENTS:
        return None
    session = str(raw.get("session_id", ""))
    tool = _word(str(raw.get("tool_name", ""))) if raw.get("tool_name") else ""
    cwd = str(raw.get("cwd", ""))
    return {
        "event": event,
        # a short, stable label: enough to tell sessions apart, useless to look anything up
        "session": hashlib.sha256(session.encode()).hexdigest()[:10] if session else "",
        "tool": tool,
        "detail": detail(tool, raw.get("tool_input") or {}) if tool else "",
        "project": _word(os.path.basename(cwd.rstrip("/")))[:40],
        "agent": _word(str(raw.get("agent_type", "")))[:30],
    }


def main() -> int:
    try:
        raw = json.loads(sys.stdin.read(1_000_000) or "{}")
        event = sanitize(raw) if isinstance(raw, dict) else None
        if event:
            req = urllib.request.Request(URL, data=json.dumps(event).encode(), method="POST",
                                         headers={"Content-Type": "application/json"})
            urllib.request.urlopen(req, timeout=0.5).close()  # nosec B310 - fixed loopback http URL
    except Exception:  # nosec B110 - a hook must never fail or block Claude Code
        pass
    return 0


if __name__ == "__main__":
    sys.exit(main())
