"""Speech recognition on this computer (Galatea 0.6): no audio leaves it.

The page records the microphone while the button is held and posts the sound here as raw
16-bit mono PCM at 16 kHz; Vosk (an offline recognizer, optional extra `.[hearing]`) turns it
into text. Set it up in ~/.config/galatea/config.toml:

    [hearing]
    model = "/home/me/.local/share/vosk/vosk-model-small-tr-0.3"

Without a model (or without the vosk package) the page keeps the browser's recognizer, which
in Chrome sends the voice to Google; the page says so before the first use.
"""

from __future__ import annotations

import json
import threading
from pathlib import Path

RATE = 16000
MAX_SECONDS = 30
MAX_BYTES = RATE * 2 * MAX_SECONDS   # 16-bit samples
CHUNK = RATE * 2 // 2               # half a second at a time


def _vosk():
    try:
        import vosk  # optional: pip install ".[hearing]"
    except ImportError:
        return None
    vosk.SetLogLevel(-1)
    return vosk


IDLE_SECONDS = 600


def _give_back() -> None:
    """glibc keeps freed memory for later; hand it back to the system (146 -> 48 MB measured)."""
    try:
        import ctypes
        ctypes.CDLL("libc.so.6").malloc_trim(0)
    except (OSError, AttributeError):
        pass  # not glibc: nothing to do


class Ear:
    """Loads the model on first use and lets it go after 10 idle minutes (~150 MB for the small
    Turkish one, on a laptop that also runs a browser); one recognition at a time."""

    def __init__(self, model: str = "", engine=None, idle: float = IDLE_SECONDS):
        self.path = Path(model).expanduser() if model else None
        self._engine = engine          # tests pass a fake with Model and KaldiRecognizer
        self._model = None
        self._lock = threading.Lock()
        self._idle = idle
        self._timer: threading.Timer | None = None

    @property
    def loaded(self) -> bool:
        return self._model is not None

    def _forget(self) -> None:
        with self._lock:
            self._model = None
            self._timer = None
        _give_back()

    def engine(self):
        if self._engine is None:
            self._engine = _vosk() or False
        return self._engine or None

    @property
    def ready(self) -> bool:
        return bool(self.path and self.path.is_dir() and self.engine())

    def why_not(self) -> str:
        if not self.path:
            return "no [hearing] model set"
        if not self.path.is_dir():
            return f"model folder not found: {self.path}"
        if not self.engine():
            return "the vosk package is not installed (pip install '.[hearing]')"
        return ""

    def hear(self, pcm: bytes) -> str:
        """Text from raw s16le mono 16 kHz audio; "" for silence. ValueError for bad input."""
        if not self.ready:
            raise RuntimeError(self.why_not())
        if len(pcm) % 2 or len(pcm) > MAX_BYTES:
            raise ValueError("audio must be 16-bit samples, at most 30 seconds")
        eng = self.engine()
        with self._lock:
            if self._model is None:
                self._model = eng.Model(str(self.path))
            rec = eng.KaldiRecognizer(self._model, RATE)
            parts = []
            for i in range(0, len(pcm), CHUNK):
                if rec.AcceptWaveform(pcm[i:i + CHUNK]):
                    parts.append(json.loads(rec.Result()).get("text", ""))
            parts.append(json.loads(rec.FinalResult()).get("text", ""))
            del rec
            if self._timer:
                self._timer.cancel()
            self._timer = threading.Timer(self._idle, self._forget)
            self._timer.daemon = True
            self._timer.start()
        text = " ".join(p.strip() for p in parts if p and p.strip())
        return "".join(c for c in text if c.isprintable())[:300]
