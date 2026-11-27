import json
import subprocess
import sys
import threading
import urllib.error
import urllib.request
from http.server import ThreadingHTTPServer
from pathlib import Path

import pytest

from galatea import hook
from galatea.demo import seed
from galatea.office import IDLE_AFTER, Office, read_timers
from galatea.server import clean_event, make_handler

SECRET = "sk-ant-api03-SECRETSECRETSECRET"


# --- the hook keeps only harmless facts ------------------------------------------------

def test_sanitize_drops_prompts_paths_arguments_and_patterns():
    raw = {"hook_event_name": "PreToolUse", "session_id": "abc-123", "cwd": "/home/z/projects/olympos",
           "tool_name": "Bash", "tool_input": {"command": f"API_KEY={SECRET} curl -H 'Authorization: {SECRET}' https://x"},
           "prompt": f"my password is {SECRET}"}
    e = hook.sanitize(raw)
    text = json.dumps(e)
    assert SECRET not in text and "/home/z" not in text and "password" not in text
    assert e["detail"] == "curl" and e["project"] == "olympos" and e["tool"] == "Bash"
    assert len(e["session"]) == 10 and "abc" not in e["session"]


@pytest.mark.parametrize("tool,inp,want", [
    ("Read", {"file_path": "/home/z/.ssh/id_ed25519"}, "id_ed25519"),
    ("Edit", {"file_path": "/a/b/tasks.py"}, "tasks.py"),
    ("Bash", {"command": "sudo -n git push origin main --force"}, "git push"),
    ("Bash", {"command": "cd /secret && ls"}, "cd"),
    ("Bash", {"command": "echo 'unterminated"}, "echo"),
    ("Grep", {"pattern": SECRET}, ""),
    ("WebFetch", {"url": f"https://docs.rs/x?token={SECRET}"}, "docs.rs"),
    ("Agent", {"subagent_type": "Explore", "prompt": SECRET}, "Explore"),
    ("Write", {"file_path": "/x/my secret notes.txt"}, ""),
])
def test_detail_per_tool(tool, inp, want):
    assert hook.detail(tool, inp) == want


def test_unknown_events_are_ignored():
    assert hook.sanitize({"hook_event_name": "Whatever"}) is None


def test_hook_always_exits_zero_even_without_a_server(tmp_path):
    src = Path(hook.__file__)
    for stdin in (b"not json", b'{"hook_event_name": "Stop", "session_id": "s"}', b""):
        r = subprocess.run([sys.executable, str(src)], input=stdin, capture_output=True, timeout=10,
                           env={"GALATEA_URL": "http://127.0.0.1:9"})
        assert r.returncode == 0 and r.stdout == b""


# --- the office --------------------------------------------------------------------------

class Clock:
    def __init__(self):
        self.t = 1000.0

    def __call__(self):
        return self.t


def ev(kind, tool="", detail="", sid="s1", project="olympos"):
    return {"event": kind, "session": sid, "tool": tool, "detail": detail, "project": project}


def test_states_follow_the_events():
    clock = Clock()
    o = Office(clock)
    o.event(ev("SessionStart"))
    o.event(ev("UserPromptSubmit"))
    assert o.view()["agents"][0]["state"] == "thinking"
    o.event(ev("PreToolUse", "Edit", "tasks.py"))
    a = o.view()["agents"][0]
    assert (a["state"], a["detail"], a["tools"]) == ("writing", "tasks.py", 1)
    o.event(ev("PermissionRequest", "Bash", "git push"))
    v = o.view()
    assert v["agents"][0]["state"] == "waiting" and v["waiting"] == 1
    o.event(ev("SubagentStart"))
    assert o.view()["agents"][0]["helpers"] == 1
    o.event(ev("Stop"))
    a = o.view()["agents"][0]
    assert a["state"] == "done" and a["helpers"] == 0


def test_quiet_agents_go_idle_then_asleep_and_leavers_are_forgotten():
    clock = Clock()
    o = Office(clock)
    o.event(ev("PreToolUse", "Bash", "pytest"))
    clock.t += IDLE_AFTER + 1
    assert o.view()["agents"][0]["state"] == "idle"
    clock.t += 31 * 60
    assert o.view()["agents"][0]["state"] == "asleep"
    o.event(ev("SessionEnd"))
    clock.t += 61
    assert o.view()["agents"] == []
    o.event(ev("SessionEnd", sid="never-seen"))
    assert o.view()["agents"] == []


def test_timers_sit_at_desks_and_leave_when_removed():
    o = Office(Clock())
    o.timers([{"name": "olympos-tasks", "active": "activating", "result": "success"},
              {"name": "hestia", "active": "failed", "result": "exit-code"},
              {"name": "chronos-remind", "active": "inactive", "result": "success"}])
    states = {a["name"]: a["state"] for a in o.view()["agents"]}
    assert states == {"chronos-remind": "resting", "hestia": "stuck", "olympos-tasks": "running"}
    o.timers([{"name": "hestia", "active": "inactive", "result": "success"}])
    assert [a["name"] for a in o.view()["agents"]] == ["hestia"]


def test_read_timers_parses_systemctl():
    listed = ("Fri 2026-11-27 12:00:00 +03 3min Fri 2026-11-27 11:30:00 +03 27min ago olympos-tasks.timer olympos-tasks.service\n"
              "- - - - snap.x.timer snap.x.service\n")
    shown = "Id=olympos-tasks.service\nActiveState=activating\nResult=success\n"

    def run(args, **kw):
        out = listed if "list-timers" in args else shown
        return subprocess.CompletedProcess(args, 0, out, "")

    assert read_timers(run) == [{"name": "olympos-tasks", "active": "activating", "result": "success"}]


def test_demo_seed_fills_the_office():
    o = Office(Clock())
    seed(o)
    v = o.view()
    assert len(v["agents"]) == 9 and v["waiting"] == 1


# --- the server --------------------------------------------------------------------------

def test_clean_event_caps_and_rejects():
    e = clean_event({"event": "Stop", "detail": "x" * 500 + "\x1b[31m"})
    assert e["event"] == "Stop" and len(e["detail"]) == 60
    assert clean_event({"event": 5}) is None and clean_event([]) is None and clean_event({}) is None


@pytest.fixture()
def server():
    office = Office(Clock())
    srv = ThreadingHTTPServer(("127.0.0.1", 0), make_handler(office, [0]))
    threading.Thread(target=srv.serve_forever, daemon=True).start()
    yield f"http://127.0.0.1:{srv.server_address[1]}", office
    srv.shutdown()
    srv.server_close()


def call(url, data=None, headers=None, method=None):
    req = urllib.request.Request(url, data=data, headers=headers or {}, method=method)
    try:
        with urllib.request.urlopen(req, timeout=5) as r:
            return r.status, r.read(), dict(r.headers)
    except urllib.error.HTTPError as e:
        return e.code, e.read(), dict(e.headers)


def test_events_in_office_out(server):
    base, office = server
    body = json.dumps(ev("PreToolUse", "Read", "a.py")).encode()
    assert call(f"{base}/api/events", body, {"Content-Type": "application/json"}, "POST")[0] == 200
    st, out, headers = call(f"{base}/api/office")
    data = json.loads(out)
    assert st == 200 and data["agents"][0]["state"] == "reading"
    assert "default-src 'none'" in headers["Content-Security-Policy"]
    assert call(f"{base}/")[0] == 200 and call(f"{base}/static/app.js")[0] == 200
    assert call(f"{base}/static/../server.py")[0] == 404


def test_events_refused_from_pages_and_foreign_hosts(server):
    base, _ = server
    body = json.dumps(ev("Stop")).encode()
    assert call(f"{base}/api/events", body, {"Origin": "https://evil.example"}, "POST")[0] == 403
    assert call(f"{base}/api/events", body, {"Host": "evil.example"}, "POST")[0] == 403
    assert call(f"{base}/api/office", headers={"Host": "rebound.example:80"})[0] == 403
    assert call(f"{base}/api/events", b"x" * 5000, {}, "POST")[0] == 413
    assert call(f"{base}/api/events", b"nope", {}, "POST")[0] == 400


def test_apply_settings_keeps_other_hooks_and_is_idempotent(tmp_path):
    from galatea.__main__ import apply_settings
    path = tmp_path / "settings.json"
    other = {"matcher": "", "hooks": [{"type": "command", "command": "node other.js", "timeout": 5}]}
    path.write_text(json.dumps({"theme": "dark", "hooks": {"Stop": [other]}, "permissions": {"allow": ["Bash(x)"]}}))
    assert apply_settings(path, "/h/galatea-hook || true") == 12
    data = json.loads(path.read_text())
    assert data["theme"] == "dark" and data["permissions"] == {"allow": ["Bash(x)"]}
    assert data["hooks"]["Stop"][0] == other and data["hooks"]["Stop"][1]["hooks"][0]["command"] == "/h/galatea-hook || true"
    assert (tmp_path / "settings.json.galatea-backup").exists()
    assert apply_settings(path, "/h/galatea-hook || true") == 0
    assert len(json.loads(path.read_text())["hooks"]["Stop"]) == 2


# --- the assistant ---------------------------------------------------------------------------

from galatea import config  # noqa: E402


def test_config_defaults_and_checks(tmp_path):
    assert config.load(tmp_path / "none.toml").engine == "browser"
    f = tmp_path / "c.toml"
    f.write_text('[voice]\nengine = "edge"\npython = "/x/python"\nname = "en-GB-SoniaNeural"\n')
    s = config.load(f)
    assert (s.engine, s.voice) == ("edge", "en-GB-SoniaNeural")
    for bad in ('[voice]\nengine = "cloud"\n', '[voice]\nname = "x; rm -rf"\n', '[iris]\nurl = "http://10.0.0.2:8090"\n'):
        f.write_text(bad)
        with pytest.raises(config.ConfigError):
            config.load(f)


def test_voice_runs_edge_tts_with_an_argument_list_and_caches(tmp_path):
    py = tmp_path / "python"
    py.write_text("")
    calls = []

    def run(args, **kw):
        calls.append(args)
        Path(args[args.index("--write-media") + 1]).write_bytes(b"ID3fake")
        return subprocess.CompletedProcess(args, 0, b"", b"")

    v = config.Voice(config.Settings(engine="edge", python=str(py)), run=run)
    assert v.say("Merhaba;  $(rm -rf ~)") == b"ID3fake"
    assert calls[0][:3] == [str(py), "-m", "edge_tts"] and calls[0][calls[0].index("--text") + 1] == "Merhaba; $(rm -rf ~)"
    v.say("Merhaba;  $(rm -rf ~)")
    assert len(calls) == 1, "cached"
    assert config.Voice(config.Settings(), run=run).say("x") is None, "browser voice: the page speaks"


def test_assistant_endpoints(server, tmp_path, monkeypatch):
    base, _ = server
    monkeypatch.setenv("XDG_CONFIG_HOME", str(tmp_path))
    st, body, _ = call(f"{base}/api/assistant")
    data = json.loads(body)
    assert st == 200 and data["vrm"] is False and data["voice"] == "browser" and isinstance(data["tasks"], list)
    assert call(f"{base}/api/say?text=hello")[0] == 204
    assert call(f"{base}/avatar.vrm")[0] == 404
    (tmp_path / "galatea").mkdir()
    (tmp_path / "galatea" / "avatar.vrm").write_bytes(b"glTF")
    st, body, headers = call(f"{base}/avatar.vrm")
    assert st == 200 and body == b"glTF" and headers["Content-Type"] == "model/gltf-binary"
    st, page, _ = call(f"{base}/assistant")
    assert st == 200 and b"assistant.js" in page
    assert call(f"{base}/static/vendor/three/three.module.js")[0] == 200
    assert call(f"{base}/static/vendor/../../server.py")[0] == 404
    assert call(f"{base}/static/vendor/three/LICENSE")[0] == 404, "only page files are served"
