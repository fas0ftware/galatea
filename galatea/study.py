"""Today's lessons from the study plan, for Galatea's answers ("what do I study today?").

The plan is the dated text Mentor takes from Iris (`iris study FILE` keeps it in
~/.config/iris/study.txt; Ders/plan/plan.py writes it):

    # Hafta 1 · 2026-12-07 · Faz A · temeller
    ! a goal of this week
    2026-12-07 Pzt
    Yazılım 90 | Terminal ve bash (1/4) | Yazilim/02-terminal.md

Only lesson subjects, minutes, topics and the week's goals go to Claude; which lessons are ticked
lives on the phone and is not known here.
"""

from __future__ import annotations

import os
import re
import threading
from dataclasses import dataclass, field
from datetime import date, timedelta
from pathlib import Path

WEEK = re.compile(r"^#\s*(?:Hafta|Week)\s+(\d+)\s*[·|-]\s*(\d{4}-\d{2}-\d{2})\s*(?:[·|-]\s*(.*))?$", re.I)
DAY = re.compile(r"^(\d{4}-\d{2}-\d{2})(?:\s+\S+)?$")
LESSON = re.compile(r"^(.+?)\s+(\d{1,3})\s*\|\s*([^|]+?)\s*(?:\|\s*(.+?))?\s*$")
MAX_BYTES = 400_000


def default_path() -> Path:
    base = Path(os.environ.get("XDG_CONFIG_HOME") or Path.home() / ".config")
    return base / "iris" / "study.txt"


@dataclass
class Week:
    no: int
    start: date
    title: str
    goals: list[str] = field(default_factory=list)


@dataclass
class Plan:
    days: dict[date, list[tuple[str, int, str]]] = field(default_factory=dict)
    weeks: list[Week] = field(default_factory=list)

    def week_of(self, day: date) -> Week | None:
        found = None
        for w in self.weeks:
            if w.start <= day:
                found = w
        return found if found and (day - found.start).days < 7 else None


def _date(text: str) -> date | None:
    try:
        return date.fromisoformat(text)
    except ValueError:
        return None


def parse(text: str) -> Plan:
    plan = Plan()
    week: Week | None = None
    day: date | None = None
    for raw in text.splitlines():
        line = raw.strip()
        if not line or line.startswith("//"):
            continue
        m = WEEK.match(line)
        if m and _date(m[2]):
            week = Week(int(m[1]), _date(m[2]), (m[3] or "").strip())
            plan.weeks.append(week)
            continue
        if line.startswith("!") and week:
            if line[1:].strip():
                week.goals.append(line[1:].strip()[:200])
            continue
        m = DAY.match(line)
        if m and _date(m[1]):
            day = _date(m[1])
            plan.days.setdefault(day, [])
            continue
        m = LESSON.match(line)
        if m and day and 0 < int(m[2]) <= 600:
            plan.days[day].append((m[1].strip()[:40], int(m[2]), m[3].strip()[:200]))
    return plan


def lines(plan: Plan, today: date) -> list[str]:
    """A few plain lines for the model: today's and tomorrow's lessons and this week's goals."""
    if not plan.days:
        return []
    out = []
    week = plan.week_of(today)
    if week:
        out.append(f"study plan: week {week.no}" + (f" ({week.title})" if week.title else ""))
        out += [f"- goal: {g}" for g in week.goals[:6]]
    first, last = min(plan.days), max(plan.days)
    if today < first:
        out.append(f"study plan starts on {first.isoformat()}; first day:")
        shown = [(first, plan.days[first])]
    elif today > last:
        return out + [f"study plan: finished on {last.isoformat()}"]
    else:
        tomorrow = today + timedelta(days=1)
        shown = [(today, plan.days.get(today, [])), (tomorrow, plan.days.get(tomorrow, []))]
    for d, lessons in shown:
        label = "today" if d == today else "tomorrow" if d == today + timedelta(days=1) else d.isoformat()
        if not lessons:
            out.append(f"study {label}: no lessons")
            continue
        total = sum(m for _, m, _ in lessons)
        out.append(f"study {label} ({total} min in all):")
        out += [f"- {s} {m} min: {t}" for s, m, t in lessons[:8]]
    return out


class Study:
    """Reads the plan file again only when it changes; a missing file means no lines."""

    def __init__(self, path: Path | None = None, today=date.today):
        self.path = path or default_path()
        self.today = today
        self.lock = threading.Lock()
        self._mtime: float | None = None
        self._plan = Plan()

    def plan(self) -> Plan:
        with self.lock:
            try:
                st = self.path.stat()
            except OSError:
                self._mtime, self._plan = None, Plan()
                return self._plan
            if st.st_mtime != self._mtime:
                try:
                    with self.path.open("rb") as f:
                        text = f.read(MAX_BYTES).decode("utf-8", errors="replace")
                except OSError:
                    text = ""
                self._plan = parse(text)
                self._mtime = st.st_mtime
            return self._plan

    def __call__(self) -> list[str]:
        return lines(self.plan(), self.today())
