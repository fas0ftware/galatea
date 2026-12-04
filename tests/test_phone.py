"""Galatea 0.7: the phone door Pygmalion talks through."""
import json
import shutil
import subprocess
import urllib.error
import urllib.request

import pytest

from galatea import config, phone
from galatea.hearing import Ear
from galatea.office import Office
from tests.test_hearing import FakeVosk

TOKEN = "t" * 32


class FakeChat:
    lang = "tr"
    available = True

    def __init__(self):
        self.asked, self.resets = [], 0

    def ask(self, text):
        self.asked.append(text)
        yield "Ofis "
        yield "sakin."

    def reset(self):
        self.resets += 1


@pytest.fixture()
def door(tmp_path, monkeypatch):
    monkeypatch.setattr(phone.time, "sleep", lambda s: None)   # failed logins wait; not in tests
    model = tmp_path / "model"
    model.mkdir()
    chat = FakeChat()
    office = Office()
    office.event({"event": "SessionStart", "session": "s1", "project": "olympos", "tool": "", "detail": "", "agent": ""})
    handler = phone.make_phone_handler(TOKEN, office, lambda: [{"title": "Push olympos", "priority": "default"}],
                                       chat, Ear(str(model), engine=FakeVosk), lambda: ["level: ok"])
    srv = phone.start("127.0.0.1", 0, handler)
    yield f"http://127.0.0.1:{srv.server_address[1]}", chat
    srv.shutdown()
    srv.server_close()


def call(url, data=None, headers=None, method=None):
    req = urllib.request.Request(url, data=data, headers=headers or {}, method=method or ("POST" if data is not None else "GET"))
    try:
        with urllib.request.urlopen(req, timeout=10) as r:
            return r.status, json.loads(r.read())
    except urllib.error.HTTPError as e:
        return e.code, json.loads(e.read())


AUTH = {"Authorization": f"Bearer {TOKEN}"}


def test_everything_needs_the_token(door):
    base, chat = door
    for path, data in (("/api/phone/state", None), ("/api/phone/ask", b'{"text":"x"}'),
                       ("/api/phone/hear", b"\x00\x00"), ("/api/phone/reset", b"{}")):
        assert call(base + path, data)[0] == 401
        assert call(base + path, data, {"Authorization": "Bearer " + "t" * 31 + "u"})[0] == 401
    assert chat.asked == [] and chat.resets == 0
    # the page, the office API and the event intake are not on this port at all
    for path in ("/", "/assistant", "/api/office", "/api/assistant", "/static/assistant.js"):
        assert call(base + path, None, AUTH)[0] == 404
    assert call(base + "/api/events", b'{"event":"Stop"}', AUTH)[0] == 404


def test_state_ask_reset(door):
    base, chat = door
    code, st = call(base + "/api/phone/state", None, AUTH)
    assert code == 200 and st["name"] == "Galatea" and st["hearing"] is True and st["chat"] is True
    assert st["tasks"] == [{"title": "Push olympos", "priority": "default"}] and st["olympos"] == ["level: ok"]
    assert [a["project"] for a in st["agents"]] == ["olympos"]
    assert call(base + "/api/phone/ask", json.dumps({"text": "Ofiste ne var?"}).encode(), AUTH) == (200, {"answer": "Ofis sakin."})
    assert chat.asked == ["Ofiste ne var?"]
    assert call(base + "/api/phone/ask", b'{"text":"  "}', AUTH)[0] == 400
    assert call(base + "/api/phone/ask", b"not json", AUTH)[0] == 400
    assert call(base + "/api/phone/reset", b"{}", AUTH)[0] == 200 and chat.resets == 1


def test_hear_refuses_what_is_not_a_known_recording(door):
    base, _ = door
    assert call(base + "/api/phone/hear", b"\x00\x00", {**AUTH, "Content-Type": "application/octet-stream"})[0] == 400
    # not an mp4: ffmpeg refuses it (400); a computer without ffmpeg says so instead (503)
    expected = 400 if shutil.which("ffmpeg") else 503
    assert call(base + "/api/phone/hear", b"\x00" * 16, {**AUTH, "Content-Type": "audio/mp4"})[0] == expected
    big = b"\x00" * (phone.MAX_AUDIO + 1)
    req = urllib.request.Request(base + "/api/phone/hear", data=big, headers={**AUTH, "Content-Type": "audio/mp4"})
    with pytest.raises((urllib.error.HTTPError, ConnectionError, urllib.error.URLError)) as e:
        urllib.request.urlopen(req, timeout=10)
    if isinstance(e.value, urllib.error.HTTPError):
        assert e.value.code == 413


@pytest.mark.skipif(not shutil.which("ffmpeg"), reason="ffmpeg is not installed")
def test_hear_a_real_m4a_through_ffmpeg(door, tmp_path):
    base, _ = door
    m4a = tmp_path / "a.m4a"
    subprocess.run(["ffmpeg", "-loglevel", "error", "-f", "lavfi", "-i", "sine=frequency=440:duration=1.2",
                    "-c:a", "aac", str(m4a)], check=True)
    code, body = call(base + "/api/phone/hear", m4a.read_bytes(), {**AUTH, "Content-Type": "audio/mp4"})
    # 1.2 s of tone -> 2.4 loud half-second chunks for the fake recognizer
    assert code == 200 and body["text"].startswith("merhaba galatea"), body
    pcm = phone.to_pcm(m4a.read_bytes(), "audio/mp4")
    assert abs(len(pcm) - 1.2 * 16000 * 2) < 16000 * 2 * 0.1, "about 1.2 s at 16 kHz, 16-bit"


def test_token_file_is_private_and_pair_prints_a_code(tmp_path, monkeypatch, capsys):
    monkeypatch.setenv("XDG_CONFIG_HOME", str(tmp_path))
    from galatea.__main__ import main
    assert main(["pair"]) == 0
    out = capsys.readouterr().out
    token = phone.read_token()
    assert len(token) >= 16 and f":8751#{token}" in out and "[phone]" in out and "ufw allow from" in out
    assert (phone.token_path().stat().st_mode & 0o777) == 0o600
    assert main(["pair"]) == 0 and phone.read_token() == token, "the same token until --new"
    assert main(["pair", "--new"]) == 0 and phone.read_token() != token
    phone.token_path().write_text("short\n")
    assert phone.read_token() == "", "a token too short to be safe counts as none"


def test_phone_settings(tmp_path):
    f = tmp_path / "config.toml"
    f.write_text('[phone]\nhost = "0.0.0.0"\nport = 8751\n')
    s = config.load(f)
    assert (s.phone_host, s.phone_port) == ("0.0.0.0", 8751)
    assert config.load(tmp_path / "none.toml").phone_host == "", "off unless asked for"
    for bad in ('host = "evil.example"', 'host = "0.0.0.0"\nport = 80', 'host = "0.0.0.0"\nport = "x"'):
        f.write_text(f"[phone]\n{bad}\n")
        with pytest.raises(config.ConfigError):
            config.load(f)
    with pytest.raises(ValueError):
        phone.make_phone_handler("short", Office(), list, FakeChat(), Ear(""))


def test_a_guesser_is_slowed_down(door, monkeypatch):
    base, _ = door
    waits = []
    monkeypatch.setattr(phone.time, "sleep", waits.append)
    for _ in range(7):
        call(base + "/api/phone/state", None, {"Authorization": "Bearer nope"})
    assert waits == [1, 2, 3, 4, 5, 5, 5]
    assert call(base + "/api/phone/state", None, AUTH)[0] == 200 and len(waits) == 7


def test_commands_from_the_phone(tmp_path):
    class Cmd:
        def handle(self, text):
            return "Iris'e ekledim: süt al." if text.startswith("görev ekle") else None
    chat = FakeChat()
    handler = phone.make_phone_handler(TOKEN, Office(), lambda: [], chat, Ear("", engine=FakeVosk), commands=Cmd())
    srv = phone.start("127.0.0.1", 0, handler)
    base = f"http://127.0.0.1:{srv.server_address[1]}"
    try:
        assert call(base + "/api/phone/ask", json.dumps({"text": "görev ekle süt al"}).encode(), AUTH) == \
            (200, {"answer": "Iris'e ekledim: süt al."})
        assert chat.asked == [], "a command never goes to Claude"
        assert call(base + "/api/phone/ask", json.dumps({"text": "nasılsın"}).encode(), AUTH)[1]["answer"] == "Ofis sakin."
    finally:
        srv.shutdown()
        srv.server_close()
