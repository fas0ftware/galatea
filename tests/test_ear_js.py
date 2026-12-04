"""Galatea 0.6: the page's recording code (static/ear.js), run by node (skipped without it)."""
import json
import shutil
import subprocess
from pathlib import Path

import pytest

JS = Path(__file__).resolve().parent.parent / "galatea" / "static" / "ear.js"
NODE = shutil.which("node")
pytestmark = pytest.mark.skipif(not NODE, reason="node is not installed")


def run(body: str):
    code = f"import * as E from {json.dumps(JS.as_uri())};\nconst out = (() => {{ {body} }})();\n" \
           "process.stdout.write(JSON.stringify(out));"
    r = subprocess.run([NODE, "--input-type=module", "-e", code], capture_output=True, text=True, timeout=30)
    assert r.returncode == 0, r.stderr
    return json.loads(r.stdout)


def test_48k_becomes_16k_and_chunks_join():
    out = run("""
      const a = new Float32Array(4800).fill(0.5), b = new Float32Array(4800).fill(-0.5);
      const pcm = E.toPCM16([a, b], 48000);
      return {n: pcm.length, first: pcm[0], last: pcm[pcm.length - 1], mid: pcm[1599], bytes: pcm.buffer.byteLength};""")
    assert out["n"] == 3200 and out["bytes"] == 6400       # 0.2 s at 16 kHz, 2 bytes a sample
    assert out["first"] == round(0.5 * 0x7FFF) and out["last"] == -0x4000


def test_clipping_and_the_30_second_cap():
    out = run("""
      const loud = E.toPCM16([Float32Array.from([2, -2, 1, -1])], 16000);
      const long = E.toPCM16([new Float32Array(44100 * 31)], 44100);
      const none = E.toPCM16([], 48000);
      return {loud: Array.from(loud), long: long.length, none: none.length};""")
    assert out["loud"] == [32767, -32768, 32767, -32768]
    assert out["long"] == 16000 * 30 and out["none"] == 0


def test_interpolates_between_samples():
    out = run("return Array.from(E.toPCM16([Float32Array.from([0, 1, 0, -1])], 8000));")
    # 8 kHz -> 16 kHz: every other sample sits half way between two
    assert out[:4] == [0, round(0.5 * 0x7FFF), 32767, round(0.5 * 0x7FFF)]
