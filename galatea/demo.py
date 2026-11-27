"""A made-up office for screenshots and trying it out: three sessions and a few timers at work."""

from __future__ import annotations

import random
import threading

SCRIPTS = {
    "a1b2c3d4e5": ("olympos", [("UserPromptSubmit", "", ""), ("PreToolUse", "Read", "health.py"), ("PostToolUse", "Read", "health.py"),
                               ("PreToolUse", "Edit", "tasks.py"), ("PostToolUse", "Edit", "tasks.py"),
                               ("PreToolUse", "Bash", "pytest"), ("PostToolUse", "Bash", "pytest"), ("Stop", "", "")]),
    "f6e5d4c3b2": ("mentor", [("UserPromptSubmit", "", ""), ("PreToolUse", "Grep", ""), ("PostToolUse", "Grep", ""),
                              ("PreToolUse", "Write", "TodayScreen.tsx"), ("PostToolUse", "Write", "TodayScreen.tsx"),
                              ("PreToolUse", "Bash", "npx tsc"), ("PostToolUse", "Bash", "npx tsc"),
                              ("PermissionRequest", "Bash", "git push")]),
    "9a8b7c6d5e": ("cerberus", [("UserPromptSubmit", "", ""), ("PreToolUse", "WebFetch", "docs.rs"), ("PostToolUse", "WebFetch", "docs.rs"),
                                ("PreToolUse", "Task", "Explore"), ("SubagentStart", "", ""), ("SubagentStop", "", ""),
                                ("PostToolUse", "Task", "Explore"), ("PreToolUse", "Edit", "web.rs")]),
}
TASKS = [{"title": "Turn the firewall on", "priority": "high"}, {"title": "Install the waiting updates", "priority": "default"},
         {"title": "Close risky ports on the network", "priority": "default"}, {"title": "Push olympos", "priority": "default"}]
TIMERS = [("cerberus-sweep", "running", "success"), ("olympos-tasks", "inactive", "success"),
          ("mnemosyne-backup", "inactive", "success"), ("chronos-remind", "inactive", "success"),
          ("themis", "inactive", "success"), ("hestia", "failed", "exit-code")]


def seed(office) -> None:
    """Put everyone somewhere interesting at once (screenshots, tests)."""
    office.timers([{"name": n, "active": a, "result": r} for n, a, r in TIMERS])
    for sid, (project, steps) in SCRIPTS.items():
        office.event({"event": "SessionStart", "session": sid, "project": project})
        for kind, tool, detail in steps[: len(steps) - 1 if sid != "f6e5d4c3b2" else len(steps)]:
            office.event({"event": kind, "session": sid, "tool": tool, "detail": detail, "project": project})


def run(office, stop: threading.Event, step: float = 2.5) -> None:
    """Keep the made-up sessions moving."""
    rnd = random.Random(3)  # nosec B311 - demo only
    seed(office)
    pos = {sid: 0 for sid in SCRIPTS}
    while not stop.wait(step):
        sid = rnd.choice(list(SCRIPTS))
        project, steps = SCRIPTS[sid]
        kind, tool, detail = steps[pos[sid] % len(steps)]
        pos[sid] += 1
        office.event({"event": kind, "session": sid, "tool": tool, "detail": detail, "project": project})
        if rnd.random() < 0.15:
            rows = [{"name": n, "active": rnd.choice(["inactive", "inactive", "activating"]) if r == "success" else a,
                     "result": r} for n, a, r in TIMERS]
            office.timers(rows)
