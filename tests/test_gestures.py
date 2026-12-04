"""Galatea 0.5 gestures: the pure math in static/gestures.js, run by node (skipped without it)."""
import json
import shutil
import subprocess
from pathlib import Path

import pytest

JS = Path(__file__).resolve().parent.parent / "galatea" / "static" / "gestures.js"
NODE = shutil.which("node")
pytestmark = pytest.mark.skipif(not NODE, reason="node is not installed")


def run(body: str):
    code = f"import * as G from {json.dumps(JS.as_uri())};\nconst out = (() => {{ {body} }})();\n" \
           "process.stdout.write(JSON.stringify(out));"
    r = subprocess.run([NODE, "--input-type=module", "-e", code], capture_output=True, text=True, timeout=30)
    assert r.returncode == 0, r.stderr
    return json.loads(r.stdout)


def test_every_gesture_starts_and_ends_still_and_stays_small():
    out = run("""
      const r = {};
      for (const [name, g] of Object.entries(G.GESTURES)) {
        const pts = Array.from({length: 101}, (_, i) => g.at(i / 100));
        const big = Math.max(...pts.flatMap(o => [Math.abs(o.x), Math.abs(o.y), Math.abs(o.z)]));
        r[name] = {start: g.at(0), end: g.at(1), big, dur: g.dur};
      }
      return r;""")
    assert set(out) == {"nod", "shake", "tilt", "greet"}
    for name, g in out.items():
        for k in "xyz":
            assert abs(g["start"][k]) < 1e-9 and abs(g["end"][k]) < 1e-9, (name, g)
        assert 0.05 < g["big"] <= 0.2, f"{name}: a gesture, not a contortion"
        assert 0.5 <= g["dur"] <= 3


def test_player_runs_once_then_rests_and_blends_into_the_next():
    out = run("""
      const m = G.makeGestures();
      const rest = m.update(0.1);
      const unknown = m.play("dance");
      m.play("nod");
      const mid = m.update(0.225);           // a quarter in: the first dip at its lowest
      const busy = m.active;
      let last; for (let i = 0; i < 20; i++) last = m.update(0.1);
      const after = m.active;
      m.play("shake"); m.update(0.3);
      const before = m.offset();
      m.play("nod");                         // switching mid-shake does not jump
      const right = m.update(0);
      return {rest, unknown, mid, busy, last, after, before, right};""")
    assert out["rest"] == {"x": 0, "y": 0, "z": 0} and out["unknown"] is False
    assert out["mid"]["x"] == pytest.approx(0.13) and out["busy"] is True
    assert out["last"] == {"x": 0, "y": 0, "z": 0} and out["after"] is False
    assert out["right"]["y"] == pytest.approx(out["before"]["y"], abs=1e-9)


def test_which_gesture_fits_a_sentence():
    out = run("""return ["Merhaba! Bugün ne yapalım?", "Olympos işini bitirdi.", "cerberus-sweep takıldı.",
                         "Yedek başarısız oldu.", "Ne dersin, şimdi mi yapalım?", "Hello there.",
                         "Bugün 4 commit var.", "", null].map(G.gestureFor);""")
    assert out == ["greet", "nod", "shake", "shake", "tilt", "greet", None, None, None]
