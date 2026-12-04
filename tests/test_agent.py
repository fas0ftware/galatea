import json
import stat
import sys
import time

import pytest

from galatea import agent as ag

FAKE = r'''#!PY
import json, sys, time
open(sys.argv[0] + ".argv", "w").write(json.dumps(sys.argv[1:]))
task = sys.argv[sys.argv.index("-p") + 1]
def out(o):
    print(json.dumps(o), flush=True)
out({"type": "system", "subtype": "init", "session_id": "sess-123"})
out({"type": "assistant", "message": {"content": [{"type": "text", "text": "Bakıyorum."},
    {"type": "tool_use", "name": "Bash", "input": {"command": "ls -la /secret/path", "description": "List the folder"}},
    {"type": "tool_use", "name": "Edit", "input": {"file_path": "/home/x/project/notes.md"}}]}})
if task == "slow":
    time.sleep(30)
if task == "crash":
    print("boom", file=sys.stderr)
    sys.exit(3)
out({"type": "result", "subtype": "success", "is_error": False, "result": "İki dosyayı düzenledim.",
     "session_id": "sess-123", "total_cost_usd": 0.0123})
'''


@pytest.fixture()
def claude(tmp_path):
    p = tmp_path / "claude"
    p.write_text(FAKE.replace("#!PY", "#!" + sys.executable), encoding="utf-8")
    p.chmod(p.stat().st_mode | stat.S_IXUSR)
    return p


def wait(a, state="running", timeout=10):
    end = time.time() + timeout
    while a.view()["state"] == state and time.time() < end:
        time.sleep(0.05)
    return a.view()


def test_a_job_runs_streams_steps_and_ends(claude, tmp_path):
    a = ag.Agent(str(tmp_path), claude=str(claude))
    a.start("Notları düzenle")
    v = wait(a)
    assert v["state"] == "done" and v["result"] == "İki dosyayı düzenledim." and v["cost"] == 0.0123
    kinds = [(s["kind"], s.get("tool"), s["detail"]) for s in v["steps"]]
    assert kinds[0][0] == "task"
    assert ("tool", "Bash", "List the folder") in kinds, "a command shows its description"
    assert ("tool", "Edit", "notes.md") in kinds, "a file shows its name only"
    assert kinds[-1][0] == "end" and v["can_continue"]
    argv = json.loads((tmp_path / "claude.argv").read_text())
    assert argv[:2] == ["-p", "Notları düzenle"]
    assert argv[argv.index("--permission-mode") + 1] == "auto"
    assert "--resume" not in argv and "bypassPermissions" not in argv
    # "devam et": the same session
    a.start("devam", keep_going=True)
    wait(a)
    argv = json.loads((tmp_path / "claude.argv").read_text())
    assert argv[argv.index("--resume") + 1] == "sess-123"
    since = a.view()["steps"][-1]["n"]
    assert a.view(since)["steps"] == []


def test_one_at_a_time_and_stop(claude, tmp_path):
    a = ag.Agent(str(tmp_path), claude=str(claude))
    a.start("slow")
    time.sleep(0.5)
    with pytest.raises(RuntimeError):
        a.start("another")
    v = a.stop()
    assert v["state"] == "stopped"
    time.sleep(0.3)
    assert a.view()["state"] == "stopped", "the reader does not overwrite a stop"


def test_a_crash_is_reported(claude, tmp_path):
    a = ag.Agent(str(tmp_path), claude=str(claude))
    a.start("crash")
    v = wait(a)
    assert v["state"] == "failed" and "boom" in v["result"]


def test_modes_and_missing_claude(tmp_path):
    with pytest.raises(ValueError):
        ag.Agent(mode="bypassPermissions")
    a = ag.Agent(claude="")
    assert not a.available
    with pytest.raises(RuntimeError):
        a.start("x")


def test_trigger():
    assert ag.trigger("Claude, Downloads klasörünü düzenle") == "Downloads klasörünü düzenle"
    assert ag.trigger("Claude'a söyle olympos testlerini çalıştır") == "olympos testlerini çalıştır"
    assert ag.trigger("görev ver: charon ile ödevi gönder") == "charon ile ödevi gönder"
    assert ag.trigger("Firefox'u aç") is None
    assert ag.trigger("görev ekle süt al") is None, "an Iris task is not a Claude job"


def test_only_galateas_page_can_start_a_job(claude, tmp_path):
    import threading
    import urllib.request
    from http.server import ThreadingHTTPServer
    from galatea.office import Office
    from galatea.server import make_handler
    a = ag.Agent(str(tmp_path), claude=str(claude))
    srv = ThreadingHTTPServer(("127.0.0.1", 0), make_handler(Office(), [0], tasks=lambda: [], agent=a))
    threading.Thread(target=srv.serve_forever, daemon=True).start()
    port = srv.server_address[1]

    def post(path, body, headers):
        req = urllib.request.Request(f"http://127.0.0.1:{port}{path}", data=json.dumps(body).encode(), headers=headers, method="POST")
        try:
            with urllib.request.urlopen(req, timeout=5) as r:
                return r.status, json.loads(r.read())
        except urllib.error.HTTPError as e:
            return e.code, None
    try:
        assert post("/api/agent", {"task": "x"}, {"Content-Type": "application/json"})[0] == 403
        assert post("/api/agent", {"task": "x"}, {"Origin": "http://evil.example", "Content-Type": "application/json"})[0] == 403
        page = {"Origin": f"http://127.0.0.1:{port}", "Content-Type": "application/json"}
        code, v = post("/api/agent", {"task": "Notları düzenle"}, page)
        assert code == 200 and v["state"] == "running"
        assert wait(a)["state"] == "done"
        with urllib.request.urlopen(f"http://127.0.0.1:{port}/api/agent?since=0", timeout=5) as r:
            assert json.loads(r.read())["result"] == "İki dosyayı düzenledim."
    finally:
        srv.shutdown()
        srv.server_close()
