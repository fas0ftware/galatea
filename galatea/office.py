"""The office: who is at which desk and what they are doing, from hook events and timers.

Everything lives in memory only: restart Galatea and the office is empty again.
"""

from __future__ import annotations

import subprocess  # nosec B404 - systemctl with a fixed argument list
import threading
import time
from collections import deque
from dataclasses import dataclass, field

TOOL_STATE = {
    "Read": "reading", "NotebookRead": "reading", "Grep": "searching", "Glob": "searching", "LS": "searching",
    "Edit": "writing", "Write": "writing", "MultiEdit": "writing", "NotebookEdit": "writing",
    "Bash": "running", "WebFetch": "browsing", "WebSearch": "browsing",
    "Task": "delegating", "Agent": "delegating", "TodoWrite": "planning",
}
BUSY = {"thinking", "reading", "searching", "writing", "running", "browsing", "delegating", "planning", "working"}
IDLE_AFTER = 10 * 60        # a busy agent with no event for this long is idle
SLEEP_AFTER = 30 * 60       # finished and quiet this long: asleep
FORGET_AFTER = 6 * 3600     # gone from the office
LEAVE_AFTER = 60            # after SessionEnd


@dataclass
class Agent:
    id: str
    kind: str                       # "claude" | "timer"
    name: str
    project: str = ""
    state: str = "idle"
    tool: str = ""
    detail: str = ""
    since: float = 0.0              # when the current state began
    updated: float = 0.0
    tools: int = 0                  # tool calls in this session
    helpers: int = 0                # subagents working for it right now
    log: deque = field(default_factory=lambda: deque(maxlen=40))

    def view(self, now: float) -> dict:
        return {"id": self.id, "kind": self.kind, "name": self.name, "project": self.project, "state": self.state,
                "tool": self.tool, "detail": self.detail, "for": round(now - self.since), "tools": self.tools,
                "helpers": self.helpers, "log": list(self.log)[-12:]}


class Office:
    def __init__(self, clock=time.time):
        self.clock = clock
        self.lock = threading.Lock()
        self.agents: dict[str, Agent] = {}

    def _set(self, a: Agent, state: str, now: float, tool: str = "", detail: str = "") -> None:
        if state != a.state or tool != a.tool or detail != a.detail:
            a.since = now if state != a.state else a.since
        a.state, a.tool, a.detail, a.updated = state, tool, detail, now

    def event(self, e: dict) -> None:
        now = self.clock()
        sid = e.get("session") or "unknown"
        kind = e.get("event", "")
        with self.lock:
            a = self.agents.get(sid)
            if a is None:
                if kind == "SessionEnd":
                    return
                a = Agent(id=sid, kind="claude", name=e.get("project") or "Claude", project=e.get("project", ""),
                          since=now, updated=now)
                self.agents[sid] = a
            if e.get("project"):
                a.project = a.name = e["project"]
            tool, detail = e.get("tool", ""), e.get("detail", "")
            if kind == "SessionStart":
                self._set(a, "arriving", now)
            elif kind == "UserPromptSubmit":
                self._set(a, "thinking", now)
            elif kind == "PreToolUse":
                a.tools += 1
                self._set(a, TOOL_STATE.get(tool, "working"), now, tool, detail)
            elif kind == "PostToolUse":
                self._set(a, "thinking", now, tool, detail)
            elif kind == "PostToolUseFailure":
                self._set(a, "stuck", now, tool, detail)
            elif kind in ("Notification", "PermissionRequest"):
                self._set(a, "waiting", now, tool, detail)
            elif kind in ("Stop", "TaskCompleted", "TeammateIdle"):
                a.helpers = 0
                self._set(a, "done", now)
            elif kind == "SubagentStart":
                a.helpers += 1
            elif kind == "SubagentStop":
                a.helpers = max(0, a.helpers - 1)
            elif kind == "PreCompact":
                self._set(a, "tidying", now)
            elif kind == "SessionEnd":
                self._set(a, "leaving", now)
            label = kind if not tool else f"{kind}:{tool}"
            a.log.append({"t": now, "e": label, "d": detail})

    def timers(self, rows: list[dict]) -> None:
        """Rows from systemd: {name, active, result}. A running job sits at its desk."""
        now = self.clock()
        with self.lock:
            seen = set()
            for r in rows:
                aid = "timer:" + r["name"]
                seen.add(aid)
                a = self.agents.get(aid)
                if a is None:
                    a = Agent(id=aid, kind="timer", name=r["name"], since=now, updated=now)
                    self.agents[aid] = a
                state = ("running" if r["active"] in ("activating", "active", "reloading")
                         else "stuck" if r["active"] == "failed" or r.get("result") not in ("", "success")
                         else "resting")
                if state != a.state:
                    a.log.append({"t": now, "e": state, "d": r.get("result", "")})
                    if state == "running":
                        a.tools += 1
                self._set(a, state, now, "", "")
            for aid in [k for k, v in self.agents.items() if v.kind == "timer" and k not in seen]:
                del self.agents[aid]

    def view(self) -> dict:
        now = self.clock()
        with self.lock:
            for aid, a in list(self.agents.items()):
                quiet = now - a.updated
                if a.kind != "claude":
                    continue
                if (a.state == "leaving" and quiet > LEAVE_AFTER) or quiet > FORGET_AFTER:
                    del self.agents[aid]
                elif a.state in BUSY and quiet > IDLE_AFTER:
                    self._set(a, "idle", a.updated + IDLE_AFTER)
                elif a.state in ("done", "idle", "arriving") and quiet > SLEEP_AFTER:
                    a.state = "asleep"
            agents = sorted(self.agents.values(), key=lambda a: (a.kind != "claude", a.name.lower(), a.id))
            out = [a.view(now) for a in agents]
        counts: dict[str, int] = {}
        for a in out:
            counts[a["state"]] = counts.get(a["state"], 0) + 1
        return {"now": now, "agents": out, "counts": counts,
                "busy": sum(1 for a in out if a["state"] in BUSY or (a["kind"] == "timer" and a["state"] == "running")),
                "waiting": counts.get("waiting", 0)}


def read_timers(run=subprocess.run) -> list[dict]:
    """Every user timer and the state of the job it starts (systemctl, no root)."""
    try:
        listed = run(["systemctl", "--user", "list-timers", "--all", "--no-legend", "--plain"],  # nosec B603 B607
                     capture_output=True, text=True, timeout=5, check=False).stdout
    except (OSError, subprocess.TimeoutExpired):
        return []
    services = []
    for line in listed.splitlines():
        parts = line.split()
        if len(parts) >= 2 and parts[-1].endswith(".service") and parts[-2].endswith(".timer"):
            if not parts[-1].startswith(("snap.", "launchpadlib", "ubuntu-")):
                services.append(parts[-1])
    if not services:
        return []
    try:
        shown = run(["systemctl", "--user", "show", "-p", "Id,ActiveState,Result", *services],  # nosec B603 B607
                    capture_output=True, text=True, timeout=5, check=False).stdout
    except (OSError, subprocess.TimeoutExpired):
        return []
    rows, cur = [], {}
    for line in shown.splitlines() + [""]:
        if not line.strip():
            if cur.get("Id"):
                rows.append({"name": cur["Id"].removesuffix(".service"), "active": cur.get("ActiveState", ""),
                             "result": cur.get("Result", "")})
            cur = {}
            continue
        k, _, v = line.partition("=")
        cur[k] = v
    return rows
