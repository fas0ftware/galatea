import json
import threading
from datetime import date, datetime
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path

from galatea import commands as c
from galatea.study import Plan


def desktop(d: Path, file: str, name: str, extra: str = "") -> None:
    (d / file).write_text(f"[Desktop Entry]\nType=Application\nName={name}\nExec=x\n{extra}", encoding="utf-8")


def apps(tmp_path):
    a = tmp_path / "user"
    b = tmp_path / "system"
    a.mkdir()
    b.mkdir()
    desktop(a, "fa-olympos.desktop", "Olympos")
    desktop(b, "firefox_firefox.desktop", "Firefox Web Browser", "Name[tr]=Firefox\n")
    desktop(b, "libreoffice-calc.desktop", "LibreOffice Calc")
    desktop(b, "libreoffice-startcenter.desktop", "LibreOffice")
    desktop(b, "hidden.desktop", "Secret Tool", "NoDisplay=true\n")
    desktop(b, "fa-olympos.desktop", "Olympos (system copy)")
    (b / "broken.desktop").write_text("not ini at all", encoding="utf-8")
    return c.scan_apps([a, b])


class Fake:
    def __init__(self, tmp_path, lessons=None):
        self.ran, self.spawned, self.tasks = [], [], []
        plan = Plan()
        if lessons:
            plan.days[date(2026, 12, 7)] = lessons

        class S:
            def plan(self_inner):
                return plan
        found = apps(tmp_path)
        self.cmd = c.Commands("tr", study=S(), run=self.run, spawn=self.spawn, add_task=self.add,
                              apps=lambda: found, aliases={"fayır foks": "Firefox"},
                              now=lambda: datetime(2026, 12, 7, 9, 5))

    def run(self, argv):
        self.ran.append(argv)
        if argv[:2] == ["wpctl", "get-volume"]:
            return 0, "Volume: 0.40\n"
        if argv[0] == "gdbus":
            return 1, ""
        return 0, ""

    def spawn(self, argv):
        self.spawned.append(argv)
        return True

    def add(self, title):
        self.tasks.append(title)
        return True


def test_menu_scan(tmp_path):
    names = [a.name for a in apps(tmp_path)]
    assert "Secret Tool" not in names, "NoDisplay entries are not in the menu"
    assert names.count("Olympos") == 1 and "Olympos (system copy)" not in names, "a user entry hides the system one"


def test_open_apps(tmp_path):
    f = Fake(tmp_path)
    assert f.cmd.handle("Galatea, Firefox'u aç") == "Firefox Web Browser açılıyor."
    assert f.spawned[-1][:2] == ["gio", "launch"] and f.spawned[-1][2].endswith("firefox_firefox.desktop")
    assert f.cmd.handle("olymposu açar mısın") == "Olympos açılıyor."
    assert f.cmd.handle("libreoffice calc aç").startswith("LibreOffice Calc"), "the longest name wins"
    assert f.cmd.handle("fayır foksu aç").startswith("Firefox"), "an alias for what speech recognition hears"
    assert f.cmd.handle("open firefox please").startswith("Firefox")
    assert "bulamadım" in f.cmd.handle("photoshop aç")
    assert f.cmd.handle("bana bir hikaye anlatır mısın") is None
    assert f.cmd.handle("şu uzun uzun pencereyi biraz aç") is None, "a sentence is left to Claude"
    assert len(f.spawned) == 5


def test_nothing_from_the_question_reaches_a_command_line(tmp_path):
    f = Fake(tmp_path)
    f.cmd.handle("firefox; rm -rf ~ aç")
    for argv in f.spawned:
        assert argv[:2] == ["gio", "launch"] and argv[2].endswith(".desktop") and len(argv) == 3


def test_volume_lock_time_date(tmp_path):
    f = Fake(tmp_path)
    assert f.cmd.handle("sesi kıs") == "Ses yüzde 40."
    assert ["wpctl", "set-volume", "-l", "1.0", "@DEFAULT_AUDIO_SINK@", "10%-"] in f.ran
    assert f.cmd.handle("Sesi aç!") == "Ses yüzde 40."
    assert ["wpctl", "set-mute", "@DEFAULT_AUDIO_SINK@", "0"] in f.ran, "turning it up also unmutes"
    assert f.cmd.handle("sessize al") == "Sesi kapattım."
    assert f.cmd.handle("EKRANI KİLİTLE") == "Ekranı kilitliyorum."
    assert f.ran[-1] == ["loginctl", "lock-session"], "falls back when GNOME's lock is not there"
    assert f.cmd.handle("saat kaç") == "Saat 09:05."
    assert f.cmd.handle("bugün günlerden ne") == "Bugün 7 Aralık 2026, Pazartesi."


def test_tasks(tmp_path):
    f = Fake(tmp_path)
    assert f.cmd.handle("görev ekle Annemi ara") == "Iris'e ekledim: Annemi ara."
    assert f.cmd.handle("Yarın DGS denemesini çöz diye hatırlat") == "Iris'e ekledim: Yarın DGS denemesini çöz."
    assert f.cmd.handle("remind me to call Ali") == "Iris'e ekledim: call Ali."
    assert f.tasks == ["Annemi ara", "Yarın DGS denemesini çöz", "call Ali"]


def test_study_and_help(tmp_path):
    f = Fake(tmp_path, [("Yazılım", 90, "Expo nedir"), ("Matematik", 60, "")])
    assert f.cmd.handle("bugün ne çalışacağım") == \
        "Bugün 2 ders var, toplam 150 dakika. Yazılım 90 dakika: Expo nedir; Matematik 60 dakika."
    assert "uygulama" in f.cmd.handle("neler yapabilirsin")
    assert Fake(tmp_path / "x" if (tmp_path / "x").mkdir() is None else tmp_path).cmd.handle("bugünkü derslerim") == \
        "Bugün için ders planında bir şey yok."


def test_iris_add_keeps_the_whole_list(tmp_path, monkeypatch):
    monkeypatch.setenv("XDG_STATE_HOME", str(tmp_path))
    got, states = [], {}

    class H(BaseHTTPRequestHandler):
        def log_message(self, *a):
            pass

        def do_GET(self):
            body = json.dumps([{"key": k, "state": v} for k, v in states.items()]).encode()
            self.send_response(200)
            self.send_header("Content-Length", str(len(body)))
            self.end_headers()
            self.wfile.write(body)

        def do_PUT(self):
            assert self.path == "/api/tasks/galatea" and not self.headers.get("Origin")
            got.append(json.loads(self.rfile.read(int(self.headers["Content-Length"])))["tasks"])
            for t in got[-1]:
                states.setdefault("galatea:" + t["item"], "open")
            self.send_response(200)
            self.end_headers()
            self.wfile.write(b'{"ok": true}')

    srv = ThreadingHTTPServer(("127.0.0.1", 0), H)
    threading.Thread(target=srv.serve_forever, daemon=True).start()
    base = f"http://127.0.0.1:{srv.server_address[1]}"
    try:
        assert c.iris_add(base, "bir")
        assert c.iris_add(base, "iki")
        assert [t["title"] for t in got[-1]] == ["bir", "iki"], "the list is sent whole"
        states["galatea:" + got[-1][0]["item"]] = "done"
        assert c.iris_add(base, "üç")
        assert [t["title"] for t in got[-1]] == ["iki", "üç"], "tasks done in Iris are forgotten"
    finally:
        srv.shutdown()
    assert not c.iris_add("http://127.0.0.1:9", "kapalı")


def test_study_not_started_yet(tmp_path):
    f = Fake(tmp_path, [("Yazılım", 90, "")])
    f.cmd.now = lambda: datetime(2026, 12, 5, 10, 0)
    assert f.cmd.handle("bugün ne çalışacağım") == "Ders planı 7 Aralık Pazartesi başlıyor."


def test_no_key_at_all_is_said_not_raised():
    from galatea.chat import MESSAGES, spoken_error
    import pytest
    pytest.importorskip("anthropic")
    err = TypeError('"Could not resolve authentication method. Expected one of api_key, auth_token"')
    assert "ANTHROPIC_API_KEY" in spoken_error(err, MESSAGES["tr"])
    assert spoken_error(TypeError("something else"), MESSAGES["tr"]) is None


def test_norm():
    assert c.norm("Hey Galatea, İZMİR'i aç lütfen") == "izmiri aç"
    assert c.norm("IŞIK") == "ışık"
