"""Galatea 0.4: what Olympos knows goes into her answers (Olympos itself is faked)."""
import json
import threading
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer

import pytest

from galatea import chat as chatmod
from galatea import config
from galatea.olympos import Olympos, fetch, lines, short

SNAP = {
    "level": "bad",
    "counts": {"bad": 1, "warn": 2, "projects": 24, "ci_failing": 1, "open_prs": 0},
    "projects": [{"name": "mentor", "dirty": True, "ahead": 0}, {"name": "iris", "dirty": False, "ahead": 2},
                 {"name": "aegis"}],
    "findings": [
        {"level": "bad", "area": "backups", "subject": "mnemosyne", "text": "no backup for 3 days: run mnemosyne backup"},
        {"level": "warn", "area": "ci", "subject": "fas0ftware/iris", "text": "CI failed on main"},
        {"level": "warn", "area": "security", "subject": "Disk encryption",
         "text": "files are stored unencrypted: /home/z/secret/place/notes"},
        {"level": "info", "area": "projects", "subject": "aegis", "text": "quiet for 2 weeks"},
    ],
    "units": [{"name": "should-not-appear"}],
}


def test_lines_hold_counts_attention_and_no_more():
    out = lines(SNAP)
    assert out[0].startswith("olympos: overall bad: 1 problem(s); 2 warning(s); 24 project(s); 1 failing CI; 0 open PR(s)")
    assert "uncommitted: mentor" in out[0] and "not pushed: iris" in out[0]
    assert "- [bad] backups / mnemosyne: no backup for 3 days: run mnemosyne backup" in out
    assert not any("quiet for 2 weeks" in x for x in out)         # info level stays out
    text = "\n".join(out)
    assert "/home/z" not in text and "…/notes" in text and "should-not-appear" not in text


def test_not_running_is_said_plainly():
    assert "not running" in lines(None)[0]


def test_short_trims():
    assert short("x" * 500).endswith("…") and len(short("x" * 500)) == 160
    assert short("see ~/.config/olympos/olympos.toml") == "see …/olympos.toml"
    assert short("disk / at 61%") == "disk / at 61%"


def test_cache_and_off():
    calls, now = [], [0.0]
    o = Olympos("http://127.0.0.1:1", get=lambda url: calls.append(url) or SNAP, clock=lambda: now[0])
    assert o()[0].startswith("olympos: overall bad")
    now[0] = 30
    o()
    assert len(calls) == 1
    now[0] = 61
    o()
    assert len(calls) == 2
    assert Olympos("", get=lambda url: pytest.fail("asked")).__call__() == []


def test_fetch_from_a_running_olympos_and_a_stopped_one():
    class H(BaseHTTPRequestHandler):
        def log_message(self, *a):
            pass

        def do_GET(self):
            body = json.dumps(SNAP if self.path == "/api/state" else {}).encode()
            self.send_response(200 if self.path == "/api/state" else 404)
            self.send_header("Content-Length", str(len(body)))
            self.end_headers()
            self.wfile.write(body)
    srv = ThreadingHTTPServer(("127.0.0.1", 0), H)
    threading.Thread(target=srv.serve_forever, daemon=True).start()
    try:
        url = f"http://127.0.0.1:{srv.server_address[1]}"
        assert fetch(url)["level"] == "bad"
    finally:
        srv.shutdown()
        srv.server_close()
    assert fetch(url, timeout=0.5) is None


def test_olympos_lines_reach_the_question():
    from tests.test_chat import FakeClient, FakeStream, VIEW, TASKS
    client = FakeClient(FakeStream(["Yedek üç gündür alınmamış."]))
    c = chatmod.Chat(lambda: VIEW, lambda: TASKS, "tr", client=client, extra=lambda: lines(SNAP))
    assert "".join(c.ask("Bir sorun var mı?")) == "Yedek üç gündür alınmamış."
    sent = client.calls[0]["messages"][-1]["content"]
    assert "olympos: overall bad" in sent and sent.index("olympos:") < sent.index("</durum>")


def test_config_url(tmp_path):
    p = tmp_path / "config.toml"
    p.write_text('[olympos]\nurl = ""\n')
    assert config.load(p).olympos == ""
    p.write_text('[olympos]\nurl = "http://127.0.0.1:9000/"\n')
    assert config.load(p).olympos == "http://127.0.0.1:9000"
    p.write_text('[olympos]\nurl = "https://example.com"\n')
    with pytest.raises(config.ConfigError):
        config.load(p)
    assert config.Settings().olympos == "http://127.0.0.1:8746"
