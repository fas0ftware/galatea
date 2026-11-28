"""What Olympos knows (projects, CI, backups, security checks), as a few lines for Galatea's answers.

Olympos (https://github.com/fas0ftware/olympos) serves its state on 127.0.0.1:8746 when
`python -m olympos serve` runs. Galatea asks it at most once a minute; if it is not running she
says so instead of guessing. Set [olympos] url = "" in ~/.config/galatea/config.toml to leave it out.

Only Olympos' own short sentences go on: the overall level, the counts and the findings that need
attention (warn and bad), with long paths shortened. Nothing else from its state is passed along.
"""

from __future__ import annotations

import json
import re
import threading
import time
import urllib.request
from collections.abc import Callable

MAX_FINDINGS = 8
MAX_TEXT = 160
CACHE_SECONDS = 60
PATH = re.compile(r"(?:~|/)[\w.@-]*(?:/[\w.@-]+){2,}")


def fetch(url: str, timeout: float = 2.0) -> dict | None:
    """Olympos' /api/state, or None when it is not running (or answers something else)."""
    try:
        with urllib.request.urlopen(f"{url}/api/state", timeout=timeout) as r:  # nosec B310 - loopback http, checked in config
            data = json.loads(r.read(4 * 1024 * 1024))
    except (OSError, ValueError):
        return None
    return data if isinstance(data, dict) and isinstance(data.get("findings"), list) else None


def short(text: object) -> str:
    text = PATH.sub(lambda m: "…/" + m.group(0).rstrip("/").rsplit("/", 1)[-1], " ".join(str(text).split()))
    return text if len(text) <= MAX_TEXT else text[:MAX_TEXT - 1] + "…"


def lines(snap: dict | None) -> list[str]:
    if snap is None:
        return ["olympos: not running (python -m olympos serve), so projects, CI and backups are unknown"]
    c = snap.get("counts") or {}
    head = f"olympos: overall {snap.get('level', '?')}"
    bits = [f"{c[k]} {label}" for k, label in (("bad", "problem(s)"), ("warn", "warning(s)"), ("projects", "project(s)"),
                                                ("ci_failing", "failing CI"), ("open_prs", "open PR(s)"))
            if isinstance(c.get(k), int)]
    projects = snap.get("projects") or []
    dirty = sorted(str(p.get("name", "?")) for p in projects if isinstance(p, dict) and p.get("dirty"))
    ahead = sorted(str(p.get("name", "?")) for p in projects if isinstance(p, dict) and p.get("ahead"))
    if dirty:
        bits.append("uncommitted: " + ", ".join(dirty[:8]))
    if ahead:
        bits.append("not pushed: " + ", ".join(ahead[:8]))
    out = [head + (": " + "; ".join(bits) if bits else "")]
    findings = [f for f in snap["findings"] if isinstance(f, dict) and f.get("level") in ("bad", "warn")]
    for f in findings[:MAX_FINDINGS]:
        out.append(f"- [{f['level']}] {short(f.get('area', '?'))} / {short(f.get('subject', '?'))}: {short(f.get('text', ''))}")
    if len(findings) > MAX_FINDINGS:
        out.append(f"- and {len(findings) - MAX_FINDINGS} more")
    return out


class Olympos:
    """Cached lines; a slow or stopped Olympos never holds an answer up for more than the timeout."""

    def __init__(self, url: str, get: Callable[[str], dict | None] = fetch, clock: Callable[[], float] = time.monotonic):
        self.url = url
        self.get = get
        self.clock = clock
        self.lock = threading.Lock()
        self._at: float | None = None
        self._lines: list[str] = []

    def __call__(self) -> list[str]:
        if not self.url:
            return []
        with self.lock:
            now = self.clock()
            if self._at is None or now - self._at >= CACHE_SECONDS:
                self._lines = lines(self.get(self.url))
                self._at = now
            return list(self._lines)
