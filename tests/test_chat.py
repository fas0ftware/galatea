"""Galatea 0.3: talking. Claude is faked; nothing leaves the computer in these tests."""
import json
import threading
import urllib.error
import urllib.request
from datetime import datetime
from http.server import ThreadingHTTPServer
from types import SimpleNamespace

import pytest

from galatea import chat as chatmod
from galatea.office import Office
from galatea.server import make_handler

VIEW = {"agents": [
    {"kind": "claude", "name": "mentor", "state": "writing", "tool": "Write", "detail": "App.tsx", "for": 12, "helpers": 1},
    {"kind": "claude", "name": "olympos", "state": "waiting", "tool": "", "detail": "", "for": 40, "helpers": 0},
    {"kind": "timer", "name": "hestia", "state": "stuck"},
]}
TASKS = [{"title": "Güvenlik duvarını aç", "priority": "high"}]


class FakeStream:
    def __init__(self, pieces, stop="end_turn", error=None):
        self.pieces, self.stop, self.error = pieces, stop, error

    def __enter__(self):
        if self.error:
            raise self.error
        return self

    def __exit__(self, *exc):
        return False

    @property
    def text_stream(self):
        yield from self.pieces

    def get_final_message(self):
        return SimpleNamespace(stop_reason=self.stop)


class FakeClient:
    def __init__(self, *streams):
        self.streams = list(streams)
        self.calls = []
        self.beta = SimpleNamespace(messages=SimpleNamespace(stream=self.stream))

    def stream(self, **kw):
        self.calls.append(kw)
        return self.streams.pop(0)


def make_chat(*streams):
    client = FakeClient(*streams)
    return chatmod.Chat(lambda: VIEW, lambda: TASKS, "tr", client=client), client


def test_status_has_what_the_page_shows_and_nothing_more():
    text = chatmod.status_text(VIEW, TASKS, "tr", now=datetime(2026, 11, 28, 9, 30))
    assert "2026-11-28 09:30" in text
    assert "mentor, writing, tool Write (App.tsx), for 12 s, 1 helper(s)" in text
    assert "olympos, waiting" in text and "hestia stuck" in text
    assert "[high] Güvenlik duvarını aç" in text
    empty = chatmod.status_text({"agents": []}, [], "tr")
    assert "Ofiste kimse yok" in empty and "Açık iş yok" in empty


def test_answer_streams_and_the_conversation_is_remembered():
    c, client = make_chat(FakeStream(["Olympos ", "seni bekliyor."]), FakeStream(["Evet."]))
    assert "".join(c.ask("Ofiste ne var?")) == "Olympos seni bekliyor."
    kw = client.calls[0]
    assert kw["model"] == "claude-opus-5-5" and kw["fallbacks"] == "default" and kw["betas"] == [chatmod.FALLBACK_BETA]
    assert kw["output_config"] == {"effort": "low"} and "thinking" not in kw
    assert kw["messages"][-1]["content"].startswith("<durum>\n") and kw["messages"][-1]["content"].endswith("Ofiste ne var?")
    assert "".join(c.ask("Emin misin?")) == "Evet."
    sent = client.calls[1]["messages"]
    # earlier turns keep their question only, the new one has a fresh status
    assert sent[0] == {"role": "user", "content": "Ofiste ne var?"}
    assert sent[1] == {"role": "assistant", "content": "Olympos seni bekliyor."}
    assert sent[2]["content"].startswith("<durum>")


def test_history_is_capped_and_reset():
    c, _ = make_chat(*[FakeStream(["ok."]) for _ in range(chatmod.KEEP_TURNS + 3)])
    for i in range(chatmod.KEEP_TURNS + 3):
        list(c.ask(f"soru {i}"))
    assert len(c.history) == 2 * chatmod.KEEP_TURNS and c.history[-2]["content"] == f"soru {chatmod.KEEP_TURNS + 2}"
    c.reset()
    assert c.history == []


def test_errors_become_one_spoken_sentence():
    anthropic = pytest.importorskip("anthropic")
    req = SimpleNamespace(method="POST", url="https://api.anthropic.com/v1/messages", headers={})
    import httpx2 as httpx  # anthropic 1.x+ is built on httpx2
    resp = httpx.Response(401, request=httpx.Request("POST", "https://api.anthropic.com/v1/messages"))
    err = anthropic.AuthenticationError("bad key", response=resp, body=None)
    c, _ = make_chat(FakeStream([], error=err))
    out = "".join(c.ask("merhaba"))
    assert "ANTHROPIC_API_KEY" in out and c.history == []
    c2, _ = make_chat(FakeStream([], error=anthropic.APIConnectionError(request=resp.request)))
    assert "internet" in "".join(c2.ask("merhaba"))
    del req


def test_refusal_and_empty_question():
    c, client = make_chat(FakeStream([], stop="refusal"))
    assert list(c.ask("   ")) == [] and client.calls == []
    assert "".join(c.ask("x")) == chatmod.MESSAGES["tr"]["refusal"]


def test_one_question_at_a_time():
    c, _ = make_chat(FakeStream(["a."]))
    c.lock.acquire()
    try:
        assert "".join(c.ask("x")) == chatmod.MESSAGES["tr"]["busy"]
    finally:
        c.lock.release()


def test_key_file_must_be_private(tmp_path, monkeypatch, capsys):
    monkeypatch.delenv("ANTHROPIC_API_KEY", raising=False)
    env = tmp_path / "env"
    env.write_text('# my key\nexport ANTHROPIC_API_KEY="sk-ant-test-123"\n')
    env.chmod(0o600)
    assert chatmod.read_key(env) == "sk-ant-test-123"
    env.chmod(0o644)
    assert chatmod.read_key(env) is None
    assert "chmod 600" in capsys.readouterr().out and "sk-ant" not in capsys.readouterr().out
    assert chatmod.read_key(tmp_path / "missing") is None
    monkeypatch.setenv("ANTHROPIC_API_KEY", "from-env")
    assert chatmod.read_key(env) == "from-env"


# --- over HTTP ----------------------------------------------------------------------------------

@pytest.fixture()
def server():
    c, client = make_chat(FakeStream(["Merhaba, ", "ofis sakin."]))
    srv = ThreadingHTTPServer(("127.0.0.1", 0), make_handler(Office(), [0], tasks=lambda: TASKS, chat=c))
    threading.Thread(target=srv.serve_forever, daemon=True).start()
    port = srv.server_address[1]
    yield f"http://127.0.0.1:{port}", port, c, client
    srv.shutdown()
    srv.server_close()


def post(url, body, headers):
    req = urllib.request.Request(url, data=json.dumps(body).encode(), headers=headers, method="POST")
    try:
        with urllib.request.urlopen(req, timeout=5) as r:
            return r.status, r.read().decode()
    except urllib.error.HTTPError as e:
        return e.code, e.read().decode()


def test_chat_over_http_only_from_galateas_page(server):
    base, port, c, client = server
    page = {"Origin": f"http://127.0.0.1:{port}", "Content-Type": "application/json"}
    assert post(f"{base}/api/chat", {"text": "x"}, {"Origin": "https://evil.example", "Content-Type": "application/json"})[0] == 403
    assert post(f"{base}/api/chat", {"text": "x"}, {"Content-Type": "application/json"})[0] == 403      # no Origin (curl, hooks)
    assert post(f"{base}/api/chat", {"text": "x"}, {"Origin": page["Origin"], "Content-Type": "text/plain"})[0] == 403
    assert post(f"{base}/api/chat", {"text": ""}, page)[0] == 400
    assert client.calls == []
    assert post(f"{base}/api/chat", {"text": "Ofiste ne var?"}, page) == (200, "Merhaba, ofis sakin.")
    assert len(c.history) == 2
    assert post(f"{base}/api/chat/reset", {}, page)[0] == 200 and c.history == []
    with urllib.request.urlopen(f"{base}/api/assistant", timeout=5) as r:
        info = json.loads(r.read())
    assert info["chat"] is True and info["lang"] == "tr" and info["tasks"] == TASKS


def test_a_command_from_the_page_never_reaches_claude():
    c, client = make_chat(FakeStream(["cevap"]))

    class Cmd:
        def handle(self, text):
            return "Saat 09:05." if text == "saat kaç" else None

        def fallback(self):
            return "anlamadım"
    srv = ThreadingHTTPServer(("127.0.0.1", 0), make_handler(Office(), [0], tasks=lambda: [], chat=c, commands=Cmd()))
    threading.Thread(target=srv.serve_forever, daemon=True).start()
    port = srv.server_address[1]
    page = {"Origin": f"http://127.0.0.1:{port}", "Content-Type": "application/json"}
    try:
        assert post(f"http://127.0.0.1:{port}/api/chat", {"text": "saat kaç"}, page) == (200, "Saat 09:05.")
        assert client.calls == [] and c.history == []
        assert post(f"http://127.0.0.1:{port}/api/chat", {"text": "ofiste ne var"}, page) == (200, "cevap")
        with urllib.request.urlopen(f"http://127.0.0.1:{port}/api/assistant", timeout=5) as r:
            assert json.loads(r.read())["commands"] is True
    finally:
        srv.shutdown()
        srv.server_close()
