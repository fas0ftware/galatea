"""Galatea does things on this computer: a short, fixed list of commands, understood here.

    "Firefox'u aç" / "open Firefox"       an application from the menu (its .desktop file, via gio)
    "sesi aç" / "sesi kıs" / "sessize al"  the speaker volume (wpctl, PipeWire)
    "ekranı kilitle" / "lock the screen"
    "görev ekle süt al" / "remind me to …" a task in Iris (source "galatea")
    "saat kaç" / "bugün günlerden ne"
    "bugün ne çalışacağım"                today's lessons from the study plan
    "neler yapabilirsin"                  this list

The commands are matched by a few patterns, not by the model, so they work without an API key, are
instant, and nothing the model says can ever run anything: Galatea only opens what is in your
application menu (never a command line from a question), changes the volume, locks the screen and
writes tasks to Iris on this computer. Anything else goes to Claude as before.
"""

from __future__ import annotations

import configparser
import json
import os
import re
import shutil
import subprocess  # nosec B404 - fixed argument lists, never a shell
import threading
import time
import urllib.request
from collections.abc import Callable
from dataclasses import dataclass
from datetime import datetime
from pathlib import Path

WAKE = ("galatea", "jarvis", "hey", "hi", "merhaba", "lütfen", "please", "acaba")
TR_LOWER = str.maketrans({"I": "ı", "İ": "i"})

MONTHS = {"tr": ["Ocak", "Şubat", "Mart", "Nisan", "Mayıs", "Haziran", "Temmuz", "Ağustos", "Eylül", "Ekim", "Kasım", "Aralık"],
          "en": ["January", "February", "March", "April", "May", "June", "July", "August", "September", "October",
                 "November", "December"]}
DAYS = {"tr": ["Pazartesi", "Salı", "Çarşamba", "Perşembe", "Cuma", "Cumartesi", "Pazar"],
        "en": ["Monday", "Tuesday", "Wednesday", "Thursday", "Friday", "Saturday", "Sunday"]}

TEXT = {
    "tr": {
        "time": "Saat {t}.",
        "date": "Bugün {d} {m} {y}, {wd}.",
        "opened": "{name} açılıyor.",
        "no_app": "Menüde \"{q}\" adında bir uygulama bulamadım.",
        "open_failed": "{name} açılamadı.",
        "vol": "Ses yüzde {v}.",
        "muted": "Sesi kapattım.",
        "no_vol": "Sesi değiştiremedim: wpctl yok ya da hoparlör bulunamadı.",
        "locked": "Ekranı kilitliyorum.",
        "no_lock": "Ekranı kilitleyemedim.",
        "task": "Iris'e ekledim: {t}.",
        "no_task": "Iris'e ulaşamadım, görevi ekleyemedim.",
        "study_none": "Bugün için ders planında bir şey yok.",
        "study_starts": "Ders planı {d} {m} {wd} başlıyor.",
        "study": "Bugün {n} ders var, toplam {mins} dakika. {items}.",
        "help": "Şunları burada, anahtarsız yapabilirim: bir uygulamayı açmak, mesela Firefox'u aç; sesi açmak, kısmak ya da "
                "kapatmak; ekranı kilitlemek; Iris'e görev eklemek, mesela görev ekle süt al; saati, tarihi ve bugünkü "
                "dersleri söylemek. Gerisini Claude'a sorarım.",
        "fallback": "Bunu anlamadım. Sohbet için Claude bağlı değil; bilgisayarda yapabildiklerimi duymak için neler yapabilirsin de.",
    },
    "en": {
        "time": "It is {t}.",
        "date": "Today is {wd}, {m} {d}, {y}.",
        "opened": "Opening {name}.",
        "no_app": "I could not find an application called \"{q}\" in the menu.",
        "open_failed": "{name} could not be opened.",
        "vol": "Volume is at {v} percent.",
        "muted": "Muted.",
        "no_vol": "I could not change the volume: no wpctl or no speaker.",
        "locked": "Locking the screen.",
        "no_lock": "I could not lock the screen.",
        "task": "Added to Iris: {t}.",
        "no_task": "I could not reach Iris, so the task was not added.",
        "study_none": "There is nothing in the study plan for today.",
        "study_starts": "The study plan starts on {wd}, {m} {d}.",
        "study": "{n} lessons today, {mins} minutes in all. {items}.",
        "help": "Here, without a key, I can open an application (say open Firefox), turn the volume up, down or off, lock "
                "the screen, add a task to Iris (add task buy milk), and tell the time, the date and today's lessons. "
                "Anything else I ask Claude.",
        "fallback": "I did not understand that. Claude is not connected for chatting; ask what can you do to hear what I can do here.",
    },
}


def norm(text: str, wake: bool = True) -> str:
    """Lower case (Turkish dotted and dotless i right), apostrophes and punctuation gone, single spaces."""
    t = text.translate(TR_LOWER).lower()
    t = re.sub(r"['’`]", "", t)
    t = re.sub(r"[^\w\s]", " ", t)
    words = t.split()
    while wake and words and words[0] in WAKE:
        words.pop(0)
    while wake and words and words[-1] in ("lütfen", "please"):
        words.pop()
    return " ".join(words)


def key(text: str) -> str:
    return re.sub(r"[^\w]", "", norm(text, wake=False))


# ---- the application menu ---------------------------------------------------------------------

GENERIC = {"org", "gnome", "kde", "desktop", "application", "app", "new", "open", "the", "web", "browser", "snap",
           "flatpak", "freedesktop", "ubuntu", "linux"}
# Ubuntu keeps menu translations in gettext, not in the .desktop file: the common Turkish names here.
TR_NAMES = {"ayarlar": "settings", "hesap makinesi": "calculator", "dosyalar": "files", "dosya yöneticisi": "files",
            "metin düzenleyici": "texteditor", "takvim": "calendar", "saat": "clocks", "kamera": "camera",
            "resim görüntüleyici": "imageviewer", "sistem izleyici": "systemmonitor", "vs code": "visualstudiocode",
            "vscode": "visualstudiocode", "uçbirim": "terminal", "yazılım": "appcenter", "ekran görüntüsü": "screenshot"}

@dataclass(frozen=True)
class App:
    name: str
    path: Path
    keys: tuple[str, ...]


def app_dirs() -> list[Path]:
    home = Path(os.environ.get("XDG_DATA_HOME") or Path.home() / ".local/share")
    dirs = [home] + [Path(d) for d in (os.environ.get("XDG_DATA_DIRS") or "/usr/local/share:/usr/share").split(":") if d]
    dirs += [Path("/var/lib/snapd/desktop"), Path("/var/lib/flatpak/exports/share"), home / "flatpak/exports/share"]
    seen, out = set(), []
    for d in dirs:
        a = d / "applications"
        if a not in seen:
            seen.add(a)
            out.append(a)
    return out


def read_desktop(path: Path) -> App | None:
    p = configparser.RawConfigParser(interpolation=None, strict=False)
    p.optionxform = str  # keys are case-sensitive: Name[tr]
    try:
        with path.open(encoding="utf-8", errors="replace") as f:
            p.read_file(f)
    except (OSError, configparser.Error):
        return None
    if not p.has_section("Desktop Entry"):
        return None
    e = p["Desktop Entry"]
    if e.get("Type") != "Application" or e.get("NoDisplay", "").lower() == "true" or e.get("Hidden", "").lower() == "true":
        return None
    name = e.get("Name", "").strip()
    if not name:
        return None
    names = {name, e.get("Name[tr]", ""), e.get("GenericName[tr]", "")}
    first = name.split()[0] if name.split() else ""
    if len(first) >= 4 and key(first) not in GENERIC:   # "Brave" for "Brave Web Browser"
        names.add(first)
    for part in re.split(r"[._-]", path.stem):            # "code" from code_code.desktop, "calculator" from org.gnome.Calculator
        if len(part) >= 4 and key(part) not in GENERIC:
            names.add(part)
    keys = tuple(sorted({key(n) for n in names if len(key(n)) >= 3}, key=len, reverse=True))
    return App(name, path, keys) if keys else None


def scan_apps(dirs: list[Path] | None = None) -> list[App]:
    """Menu applications; the first file with an id wins (user entries hide system ones, like the menu)."""
    apps, ids = [], set()
    for d in dirs if dirs is not None else app_dirs():
        try:
            files = sorted(d.glob("*.desktop"))
        except OSError:
            continue
        for f in files:
            if f.name in ids:
                continue
            ids.add(f.name)
            a = read_desktop(f)
            if a:
                apps.append(a)
    return apps


def find_app(query: str, apps: list[App], aliases: dict[str, str] | None = None) -> App | None:
    """The app whose name is in what was said ("firefoxu" holds "firefox"); the longest name wins."""
    q = key(query)
    for said, name in {**TR_NAMES, **(aliases or {})}.items():
        if key(said) and key(said) in q:
            q = key(name)
            break
    best, best_len = None, 0
    for a in apps:
        for k in a.keys:
            if k in q and len(k) > best_len:
                best, best_len = a, len(k)
    return best


# ---- the commands -----------------------------------------------------------------------------

OPEN_TR = re.compile(r"^(?P<q>.+?)\s+(?:aç|açar mısın|açabilir misin|açsana|açın|başlat|başlatır mısın|çalıştır)$")
OPEN_EN = re.compile(r"^(?:open|launch|start|run)\s+(?:the\s+)?(?P<q>.+?)(?:\s+app)?$")
TASK = [re.compile(p) for p in (
    r"^(?:görev|iş|not)\s+(?:ekle|al|yaz)\s+(?P<t>.+)$",
    r"^(?P<t>.+?)\s+(?:diye\s+)?(?:görev|not|iş)\s+(?:ekle|al|yaz)$",
    r"^(?:bana\s+)?(?P<t>.+?)\s+(?:diye\s+)?hatırlat$",
    r"^hatırlat\s+(?P<t>.+)$",
    r"^(?:add|create)\s+(?:a\s+)?(?:task|todo|reminder)\s+(?:to\s+)?(?P<t>.+)$",
    r"^remind me to\s+(?P<t>.+)$",
)]
VOL_UP = re.compile(r"^(?:sesi?\s+(?:aç|yükselt|artır|arttır)|(?:turn\s+(?:the\s+)?)?volume\s+up|louder|turn it up|unmute)$")
VOL_DOWN = re.compile(r"^(?:sesi?\s+(?:kıs|azalt|düşür)|(?:turn\s+(?:the\s+)?)?volume\s+down|quieter|turn it down)$")
MUTE = re.compile(r"^(?:sessize al|sesi kapat|sustur|mute)$")
LOCK = re.compile(r"^(?:ekranı\s+kilitle|bilgisayarı\s+kilitle|kilitle|lock(?:\s+the)?\s+(?:screen|computer))$")
TIME = re.compile(r"^(?:saat\s+kaç|saat\s+kaç\s+oldu|what\s+time\s+is\s+it|what\s+is\s+the\s+time|time)$")
DATE = re.compile(r"^(?:bugün\s+(?:günlerden\s+ne|ayın\s+kaçı|ne\s+günü|hangi\s+gün)|tarih\s+ne|bugünün\s+tarihi|"
                  r"what\s+(?:day|date)\s+is\s+it(?:\s+today)?|what\s+is\s+the\s+date)$")
STUDY = re.compile(r"^(?:bugün\s+(?:ne|neler)\s+(?:çalışacağım|çalışayım|çalışıyorum|çalışmalıyım)|bugünkü\s+dersler(?:im)?|"
                   r"bugün\s+(?:hangi\s+)?dersler(?:im)?\s*(?:ne)?|what\s+do\s+i\s+study\s+today|today s\s+lessons)$")
HELP = re.compile(r"^(?:neler\s+yapabilirsin|ne\s+yapabilirsin|yardım|komutlar|what\s+can\s+you\s+do|help)$")


def _run(argv: list[str], timeout: float = 5.0) -> tuple[int, str]:
    if not shutil.which(argv[0]):
        return 127, ""
    try:
        p = subprocess.run(argv, capture_output=True, text=True, timeout=timeout, check=False)  # nosec B603 - fixed argv
    except (OSError, subprocess.SubprocessError):
        return 1, ""
    return p.returncode, p.stdout


def _spawn(argv: list[str]) -> bool:
    if not shutil.which(argv[0]):
        return False
    try:
        subprocess.Popen(argv, stdin=subprocess.DEVNULL, stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL,  # nosec B603
                         start_new_session=True)
    except OSError:
        return False
    return True


def iris_add(base: str, title: str, timeout: float = 3.0) -> bool:
    """Add one task to Iris under the source "galatea". Iris keeps a source's whole list, so Galatea
    remembers its own (open ones only, at most 50) in ~/.local/state/galatea/tasks.json."""
    state = Path(os.environ.get("XDG_STATE_HOME") or Path.home() / ".local/state") / "galatea" / "tasks.json"
    try:
        items = json.loads(state.read_text(encoding="utf-8"))
        if not isinstance(items, list):
            items = []
    except (OSError, ValueError):
        items = []
    try:  # forget the ones done in Iris, so the list does not grow forever
        with urllib.request.urlopen(f"{base}/api/tasks?state=all", timeout=timeout) as r:  # nosec B310 - loopback, checked in config
            known = {t.get("key"): t.get("state") for t in json.loads(r.read()) if isinstance(t, dict)}
        items = [i for i in items if known.get(f"galatea:{i.get('item')}") not in ("done", "gone")]
    except (OSError, ValueError, TypeError, AttributeError):
        pass
    items = [i for i in items if isinstance(i, dict) and i.get("item") and i.get("title")][-49:]
    items.append({"item": f"v{int(time.time() * 1000)}", "title": title[:200], "why": "Galatea", "priority": "normal"})
    body = json.dumps({"tasks": items}).encode()
    req = urllib.request.Request(f"{base}/api/tasks/galatea", data=body, method="PUT",
                                 headers={"Content-Type": "application/json"})
    try:
        with urllib.request.urlopen(req, timeout=timeout) as r:  # nosec B310 - loopback
            ok = json.loads(r.read()).get("ok") is True
    except (OSError, ValueError, AttributeError):
        return False
    if ok:
        state.parent.mkdir(parents=True, exist_ok=True)
        tmp = state.with_suffix(".tmp")
        tmp.write_text(json.dumps(items, ensure_ascii=False), encoding="utf-8")
        tmp.replace(state)
    return ok


class Commands:
    def __init__(self, lang: str = "tr", iris: str = "http://127.0.0.1:8090", study=None,
                 run: Callable[[list[str]], tuple[int, str]] = _run, spawn: Callable[[list[str]], bool] = _spawn,
                 add_task: Callable[[str], bool] | None = None, apps: Callable[[], list[App]] = scan_apps,
                 aliases: dict[str, str] | None = None, now: Callable[[], datetime] = datetime.now):
        self.lang = lang if lang in TEXT else "en"
        self.m = TEXT[self.lang]
        self.study = study
        self.run, self.spawn, self.now = run, spawn, now
        self.add_task = add_task or (lambda t: iris_add(iris, t))
        self._apps_src, self._apps, self._apps_at = apps, [], 0.0
        self.aliases = aliases or {}
        self.lock = threading.Lock()

    def apps(self) -> list[App]:
        with self.lock:   # the menu changes rarely: read it again at most once a minute
            if not self._apps or time.monotonic() - self._apps_at > 60:
                self._apps, self._apps_at = self._apps_src(), time.monotonic()
            return self._apps

    def handle(self, text: str) -> str | None:
        """The answer if `text` is one of the commands (and it has been done), else None."""
        t = norm(text)
        if not t or len(t) > 200:
            return None
        m = self.m
        if HELP.match(t):
            return m["help"]
        if TIME.match(t):
            return m["time"].format(t=self.now().strftime("%H:%M"))
        if DATE.match(t):
            n = self.now()
            return m["date"].format(d=n.day, m=MONTHS[self.lang][n.month - 1], y=n.year, wd=DAYS[self.lang][n.weekday()])
        if STUDY.match(t):
            return self.today_lessons()
        if MUTE.match(t):
            return m["muted"] if self.run(["wpctl", "set-mute", "@DEFAULT_AUDIO_SINK@", "1"])[0] == 0 else m["no_vol"]
        for pat, step in ((VOL_UP, "10%+"), (VOL_DOWN, "10%-")):
            if pat.match(t):
                return self.volume(step)
        if LOCK.match(t):
            return self.lock_screen()
        for pat in TASK:
            g = pat.match(t)
            if g:
                title = text_of(text, g["t"])
                return m["task"].format(t=title) if self.add_task(title) else m["no_task"]
        g = OPEN_TR.match(t) or OPEN_EN.match(t)
        if g:
            return self.open(g["q"])
        return None

    def fallback(self) -> str:
        return self.m["fallback"]

    def open(self, query: str) -> str | None:
        app = find_app(query, self.apps(), self.aliases)
        if app is None:
            # "kapıyı aç" is not about the computer: only answer when it looked like an app name
            return self.m["no_app"].format(q=query) if len(query.split()) <= 3 else None
        ok = self.spawn(["gio", "launch", str(app.path)])
        return self.m["opened" if ok else "open_failed"].format(name=app.name)

    def volume(self, step: str) -> str:
        sink = "@DEFAULT_AUDIO_SINK@"
        if step.endswith("+"):
            self.run(["wpctl", "set-mute", sink, "0"])
        if self.run(["wpctl", "set-volume", "-l", "1.0", sink, step])[0] != 0:
            return self.m["no_vol"]
        rc, out = self.run(["wpctl", "get-volume", sink])
        g = re.search(r"Volume:\s*([\d.]+)", out) if rc == 0 else None
        return self.m["vol"].format(v=round(float(g[1]) * 100)) if g else self.m["vol"].format(v="?")

    def lock_screen(self) -> str:
        # GNOME's own lock first (works from a user service), then the freedesktop helpers.
        for argv in (["gdbus", "call", "--session", "--dest", "org.gnome.ScreenSaver", "--object-path",
                      "/org/gnome/ScreenSaver", "--method", "org.gnome.ScreenSaver.Lock"],
                     ["loginctl", "lock-session"], ["xdg-screensaver", "lock"]):
            if self.run(argv)[0] == 0:
                return self.m["locked"]
        return self.m["no_lock"]

    def today_lessons(self) -> str:
        plan = self.study.plan() if self.study else None
        today = self.now().date()
        lessons = plan.days.get(today, []) if plan else []
        if not lessons:
            if plan and plan.days and today < min(plan.days):
                first = min(plan.days)
                return self.m["study_starts"].format(d=first.day, m=MONTHS[self.lang][first.month - 1],
                                                     wd=DAYS[self.lang][first.weekday()])
            return self.m["study_none"]
        unit = "dakika" if self.lang == "tr" else "minutes"
        items = "; ".join(f"{s} {mins} {unit}: {topic}" if topic else f"{s} {mins} {unit}" for s, mins, topic in lessons[:6])
        return self.m["study"].format(n=len(lessons), mins=sum(x for _, x, _ in lessons), items=items)


def text_of(original: str, normalized_part: str) -> str:
    """The task as the user typed it (case, apostrophes), found back from the normalized match."""
    words = normalized_part.split()
    raw = original.strip().split()
    for i in range(len(raw)):
        for j in range(len(raw), i, -1):
            if norm(" ".join(raw[i:j])) == normalized_part:
                return " ".join(raw[i:j]).strip(" .,!?")
    return " ".join(words)
