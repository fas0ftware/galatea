"""Galatea hands a job to Claude Code on this computer ("görev" mode, 0.12).

You say or type what you want done ("Olympos'taki kırmızı CI'ı düzelt", "İndirilenler klasörünü
düzenle", "Charon'la Ödev klasörünü telefona gönder"); Galatea runs

    claude -p TASK --output-format stream-json --verbose --permission-mode auto

in the folder you chose, shows every step on the page as it happens (reading a file, running a
command, editing), lets you stop it at any moment, and reads the outcome aloud. "Devam et" goes
on in the same Claude Code session (--resume), so a job can take several rounds.

Safety, on purpose:
- Claude Code's own permission system stays on. The default mode is "auto": its safety check
  lets ordinary work through and stops risky or irreversible actions. Galatea never passes
  bypassPermissions; config.toml can only choose between "auto", "acceptEdits", "plan" and
  "dontAsk" (dontAsk: only what your Claude Code settings already allow).
- Only Galatea's own page on 127.0.0.1 can start a job (Origin + JSON). The phone door cannot.
- One job at a time; the task text is passed as one argument, never through a shell.
- It runs as you, with your Claude Code login: no API key in Galatea for this.
"""

from __future__ import annotations

import json
import os
import re
import shutil
import signal
import subprocess  # nosec B404 - fixed argument list, never a shell
import threading
import time
from collections import deque
from pathlib import Path

MODES = ("auto", "acceptEdits", "plan", "dontAsk")
MAX_TASK = 2000
KEEP = 300   # steps kept for the page

SYSTEM = {
    "tr": ("Bu görevi sana Galatea verdi: kullanıcının sesli/yazılı asistanı. Kullanıcı Türkçe konuşur. "
           "İşi yap; bitince son mesajın yüksek sesle okunacak: 1-3 kısa Türkçe cümleyle ne yaptığını ve "
           "kullanıcının bir şey yapması gerekiyorsa ne olduğunu söyle, markdown kullanma. Geri alınamaz ya da "
           "riskli bir şey gerekiyorsa yapma, kullanıcıya sor."),
    "en": ("Galatea, the user's voice assistant, gave you this task. Do the work; your last message is read "
           "aloud: say in 1-3 short sentences what you did and whether the user needs to do anything, no "
           "markdown. If something irreversible or risky is needed, do not do it: ask."),
}


def find_claude() -> str | None:
    """The claude command; a user service often has no ~/.local/bin in its PATH."""
    for c in (shutil.which("claude"), str(Path.home() / ".local/bin/claude"), str(Path.home() / ".claude/local/claude")):
        if c and os.access(c, os.X_OK):
            return c
    return None


def short(text: object, n: int = 90) -> str:
    t = " ".join(str(text or "").split())
    return t if len(t) <= n else t[: n - 1] + "…"


def step_of(block: dict) -> dict | None:
    """One tool call as a line for the page: what kind, and a short human detail."""
    name = str(block.get("name", ""))
    inp = block.get("input") if isinstance(block.get("input"), dict) else {}
    if name == "Bash":
        detail = inp.get("description") or inp.get("command")
    elif name in ("Read", "Edit", "Write", "NotebookEdit", "MultiEdit"):
        detail = Path(str(inp.get("file_path") or inp.get("notebook_path") or "")).name
    elif name in ("Grep", "Glob"):
        detail = inp.get("pattern")
    elif name in ("WebFetch",):
        detail = inp.get("url")
    elif name == "WebSearch":
        detail = inp.get("query")
    elif name in ("Agent", "Task"):
        detail = inp.get("description")
    elif name == "TodoWrite":
        todos = inp.get("todos") if isinstance(inp.get("todos"), list) else []
        doing = [t.get("content") for t in todos if isinstance(t, dict) and t.get("status") == "in_progress"]
        detail = doing[0] if doing else f"{len(todos)} adım"
    else:
        detail = ""
    return {"kind": "tool", "tool": name[:40], "detail": short(detail)}


TRIGGER = re.compile(r"^\s*(?:hey\s+)?(?:galatea\s*[,:]?\s+)?(?:claude(?:'?(?:a|ye))?\s*[,:]?\s+(?:söyle\s+|sor\s+)?|görev\s+ver\s*[,:]?\s+|"
                     r"(?:new\s+)?job\s*[,:]\s*)(?P<t>.+)$", re.IGNORECASE | re.DOTALL)


def trigger(text: str) -> str | None:
    """The job in "Claude, şunu yap", "Claude'a söyle ...", "görev ver ...", "job: ..."; else None."""
    m = TRIGGER.match(text or "")
    return m["t"].strip(" .") if m and len(m["t"].strip()) > 3 else None


def started_text(task: str, lang: str) -> str:
    return (f"Tamam, Claude'a verdim: {short(task, 80)}. Adımları ekranda görebilirsin; bitince söylerim."
            if lang == "tr" else f"Done, Claude has it: {short(task, 80)}. You can watch the steps; I will tell you when it is finished.")


class Agent:
    def __init__(self, cwd: str = "", mode: str = "auto", lang: str = "tr", claude: str | None = None,
                 model: str = "", popen=subprocess.Popen):
        if mode not in MODES:
            raise ValueError(f"agent mode must be one of {', '.join(MODES)}")
        self.cwd = str(Path(cwd).expanduser()) if cwd else str(Path.home())
        self.mode, self.lang, self.model = mode, lang if lang in SYSTEM else "en", model
        self.claude = claude if claude is not None else find_claude()
        self.popen = popen
        self.lock = threading.Lock()
        self.proc: subprocess.Popen | None = None
        self.steps: deque = deque(maxlen=KEEP)
        self.seq = 0
        self.task = ""
        self.state = "idle"            # idle | running | done | failed | stopped
        self.result = ""
        self.session = ""              # Claude Code's session id, for "devam et"
        self.started = 0.0
        self.cost = 0.0

    @property
    def available(self) -> bool:
        return bool(self.claude)

    def _add(self, step: dict) -> None:
        with self.lock:
            self.seq += 1
            self.steps.append({"n": self.seq, "t": time.time(), **step})

    def start(self, task: str, keep_going: bool = False) -> dict:
        task = " ".join(str(task).split())[:MAX_TASK]
        if not task:
            raise ValueError("empty task")
        if not self.claude:
            raise RuntimeError("Claude Code (the claude command) was not found on this computer")
        with self.lock:
            if self.state == "running":
                raise RuntimeError("a job is already running; stop it first")
            argv = [self.claude, "-p", task, "--output-format", "stream-json", "--verbose",
                    "--permission-mode", self.mode, "--append-system-prompt", SYSTEM[self.lang]]
            if self.model:
                argv += ["--model", self.model]
            if keep_going and self.session:
                argv += ["--resume", self.session]
            else:
                self.session = ""
            self.task, self.result, self.state, self.started, self.cost = task, "", "running", time.time(), 0.0
            self.steps.clear()
        self._add({"kind": "task", "detail": short(task, 200), "resume": bool(keep_going and self.session)})
        env = {**os.environ, "GALATEA_AGENT": "1"}
        try:
            self.proc = self.popen(argv, cwd=self.cwd, stdin=subprocess.DEVNULL, stdout=subprocess.PIPE,  # nosec B603
                                   stderr=subprocess.PIPE, text=True, bufsize=1, env=env, start_new_session=True)
        except OSError as exc:
            with self.lock:
                self.state = "failed"
                self.result = str(exc)
            self._add({"kind": "error", "detail": short(exc)})
            return self.view()
        threading.Thread(target=self._read, args=(self.proc,), daemon=True).start()
        return self.view()

    def _read(self, proc) -> None:
        final = None
        for line in proc.stdout:
            try:
                ev = json.loads(line)
            except ValueError:
                continue
            if not isinstance(ev, dict):
                continue
            kind = ev.get("type")
            if kind == "system" and ev.get("subtype") == "init" and ev.get("session_id"):
                self.session = str(ev["session_id"])[:80]
            elif kind == "assistant":
                content = (ev.get("message") or {}).get("content") or []
                for b in content if isinstance(content, list) else []:
                    if not isinstance(b, dict):
                        continue
                    if b.get("type") == "tool_use":
                        self._add(step_of(b))
                    elif b.get("type") == "text" and str(b.get("text", "")).strip():
                        self._add({"kind": "say", "detail": short(b["text"], 300)})
            elif kind == "result":
                final = ev
        err = proc.stderr.read() if proc.stderr else ""
        code = proc.wait()
        with self.lock:
            if self.state == "stopped":
                return
            if final:
                self.session = str(final.get("session_id") or self.session)[:80]
                self.result = str(final.get("result") or "").strip()
                try:
                    self.cost = float(final.get("total_cost_usd") or 0)
                except (TypeError, ValueError):
                    self.cost = 0.0
                self.state = "failed" if final.get("is_error") else "done"
            else:
                self.state = "failed"
                self.result = short(err.strip().splitlines()[-1] if err.strip() else f"claude exited with {code}", 300)
        self._add({"kind": "end", "detail": short(self.result, 300), "state": self.state})

    def stop(self) -> dict:
        with self.lock:
            proc = self.proc
            if self.state != "running" or proc is None:
                return self.view_locked()
            self.state = "stopped"
            self.result = "Durdurdum." if self.lang == "tr" else "Stopped."
        try:
            os.killpg(proc.pid, signal.SIGTERM)   # claude and whatever it started
        except (OSError, ProcessLookupError):
            pass
        self._add({"kind": "end", "detail": self.result, "state": "stopped"})
        return self.view()

    def view_locked(self, since: int = 0) -> dict:
        return {"available": self.available, "state": self.state, "task": self.task, "result": self.result,
                "can_continue": bool(self.session) and self.state != "running", "mode": self.mode,
                "cwd": self.cwd, "elapsed": round(time.time() - self.started) if self.started else 0,
                "cost": round(self.cost, 4), "steps": [s for s in self.steps if s["n"] > since]}

    def view(self, since: int = 0) -> dict:
        with self.lock:
            return self.view_locked(since)
