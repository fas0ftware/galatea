"""Galatea 0.6: speech recognition on this computer, with a fake Vosk."""
import json
import threading
import urllib.error
import urllib.request
from http.server import ThreadingHTTPServer

import pytest

from galatea import config
from galatea.hearing import MAX_BYTES, Ear
from galatea.office import Office
from galatea.server import make_handler


class FakeVosk:
    """Hears one word per non-silent half second; counts model loads."""

    loads = 0

    class Model:
        def __init__(self, path):
            FakeVosk.loads += 1
            self.path = path

    class KaldiRecognizer:
        def __init__(self, model, rate):
            assert rate == 16000
            self.words, self.pending = [], []

        def AcceptWaveform(self, chunk):
            if any(chunk):
                self.pending.append("merhaba" if not self.words and not self.pending else "galatea")
            if len(self.pending) == 2:          # an utterance ends every two loud chunks
                self.words, self.pending = self.words + self.pending, []
                return True
            return False

        def Result(self):
            return json.dumps({"text": " ".join(self.words[-2:])})

        def FinalResult(self):
            return json.dumps({"text": " ".join(self.pending)})


def ear(tmp_path, engine=FakeVosk):
    model = tmp_path / "model"
    model.mkdir(exist_ok=True)
    return Ear(str(model), engine=engine)


def test_ear_reads_chunks_and_joins_the_text(tmp_path):
    FakeVosk.loads = 0
    e = ear(tmp_path)
    assert e.ready and e.why_not() == ""
    loud, quiet = b"\x01\x00" * 8000, b"\x00\x00" * 8000     # half a second each
    assert e.hear(loud * 3) == "merhaba galatea galatea"
    assert e.hear(quiet * 4) == ""
    assert FakeVosk.loads == 1, "the model loads once"
    with pytest.raises(ValueError):
        e.hear(b"\x01")                                         # half a sample
    with pytest.raises(ValueError):
        e.hear(b"\x00" * (MAX_BYTES + 2))


def test_the_model_is_let_go_when_idle(tmp_path):
    import time
    FakeVosk.loads = 0
    model = tmp_path / "model"
    model.mkdir()
    e = Ear(str(model), engine=FakeVosk, idle=0.2)
    assert not e.loaded
    e.hear(b"\x01\x00" * 100)
    assert e.loaded
    time.sleep(0.1)
    e.hear(b"\x01\x00" * 100)                 # use restarts the clock
    time.sleep(0.15)
    assert e.loaded and FakeVosk.loads == 1
    time.sleep(0.3)
    assert not e.loaded
    e.hear(b"\x01\x00" * 100)
    assert FakeVosk.loads == 2, "loaded again when needed"


def test_ear_explains_why_it_cannot_hear(tmp_path):
    assert "no [hearing] model" in Ear("").why_not() and not Ear("").ready
    assert "not found" in Ear(str(tmp_path / "missing"), engine=FakeVosk).why_not()
    no_vosk = ear(tmp_path, engine=False)
    assert not no_vosk.ready and "vosk" in no_vosk.why_not()
    with pytest.raises(RuntimeError):
        no_vosk.hear(b"\x00\x00")


def test_config_hearing_model(tmp_path):
    f = tmp_path / "config.toml"
    f.write_text('[hearing]\nmodel = "~/.local/share/vosk/m"\n')
    assert config.load(f).hearing == "~/.local/share/vosk/m"
    f.write_text('[hearing]\nmodel = "relative/m"\n')
    with pytest.raises(config.ConfigError):
        config.load(f)
    assert config.load(tmp_path / "none.toml").hearing == ""


@pytest.fixture()
def server(tmp_path):
    def start(e):
        srv = ThreadingHTTPServer(("127.0.0.1", 0), make_handler(Office(), [0], tasks=lambda: [], ear=e))
        threading.Thread(target=srv.serve_forever, daemon=True).start()
        servers.append(srv)
        return f"http://127.0.0.1:{srv.server_address[1]}", srv.server_address[1]
    servers = []
    yield start
    for s in servers:
        s.shutdown()
        s.server_close()


def post(url, data, headers):
    req = urllib.request.Request(url, data=data, headers=headers, method="POST")
    try:
        with urllib.request.urlopen(req, timeout=5) as r:
            return r.status, json.loads(r.read())
    except urllib.error.HTTPError as e:
        return e.code, json.loads(e.read())


def test_hear_over_http_only_from_galateas_page(server, tmp_path):
    base, port = server(ear(tmp_path))
    page = {"Origin": f"http://127.0.0.1:{port}", "Content-Type": "application/octet-stream"}
    loud = b"\x01\x00" * 16000
    assert post(f"{base}/api/hear", loud, {**page, "Origin": "https://evil.example"})[0] == 403
    assert post(f"{base}/api/hear", loud, {"Content-Type": "application/octet-stream"})[0] == 403   # no Origin
    assert post(f"{base}/api/hear", loud, {**page, "Content-Type": "text/plain"})[0] == 403          # a form could send this
    assert post(f"{base}/api/hear", b"\x01", page)[0] == 400
    assert post(f"{base}/api/hear", loud, page) == (200, {"text": "merhaba galatea"})
    with urllib.request.urlopen(f"{base}/api/assistant", timeout=5) as r:
        assert json.loads(r.read())["hearing"] == "local"


def test_without_a_model_the_page_keeps_the_browser(server):
    base, port = server(Ear(""))
    page = {"Origin": f"http://127.0.0.1:{port}", "Content-Type": "application/octet-stream"}
    code, body = post(f"{base}/api/hear", b"\x00\x00", page)
    assert code == 503 and "model" in body["error"]
    with urllib.request.urlopen(f"{base}/api/assistant", timeout=5) as r:
        assert json.loads(r.read())["hearing"] == "browser"
