"""Talking to Galatea: Claude answers with what is happening on this computer in front of it.

The Anthropic SDK is optional (`pip install anthropic`, see the README); without it the page keeps
working and only the chat box says how to turn it on.

Key: ANTHROPIC_API_KEY in the environment, or in ~/.config/galatea/env as one line
    ANTHROPIC_API_KEY=sk-ant-...
(the file stays on this computer, outside git; it must be readable by you only). Without either,
the SDK's own sign-in (`ant auth login`) is used if there is one.

What goes to Claude with each question: the question, the conversation so far (kept in memory
only, the last few turns), and a short status: the office (agent names, what they are doing,
project folder names, file names and first command words the hook already trimmed), today's open
tasks from Iris (titles) and your timers (names and whether they failed). No file contents,
prompts or full paths: the office never has them. If Olympos runs, also its overall level, counts
and the findings that need attention (see olympos.py). If there is a study plan (study.py), today's
and tomorrow's lessons (subject, minutes, topic) and this week's goals.
"""

from __future__ import annotations

import importlib.util
import os
import stat
import threading
from collections.abc import Callable, Iterator
from datetime import datetime
from pathlib import Path

from . import config

MODEL = "claude-opus-5-5"
MAX_QUESTION = 600
KEEP_TURNS = 8          # question + answer pairs kept for context
MAX_TOKENS = 4096       # spoken answers are short; this is only a ceiling
FALLBACK_BETA = "server-side-fallback-2026-07-01"

SYSTEM = {
    "tr": (
        "Sen Galatea'sın: bu bilgisayarın sahibinin sesli asistanısın. Onun yapay zekâ ajanlarının (Claude Code "
        "oturumları) ve zamanlayıcılarının çalıştığı küçük bir ofisi izliyorsun, Iris'teki günlük işlerini biliyorsun.\n"
        "- Cevapların yüksek sesle okunacak: kısa ve konuşur gibi yaz, genelde 1-3 cümle. Markdown, liste, kod bloğu, "
        "emoji kullanma.\n"
        "- Her sorunun başında <durum> içinde ofisin o anki hâli var. Ofis, işler ve zamanlayıcılar hakkındaki "
        "sorularda sadece ona dayan; orada olmayanı uydurma, bilmiyorsan söyle. \"olympos\" satırları projeleri, "
        "CI'ı, yedekleri ve güvenlik kontrollerini özetler; \"study\" satırları bugünün ve yarının ders planıdır (yazılım, DGS matematik ve Türkçe, freelance, spor): \"bugün ne çalışayım\" gibi sorularda onları söyle, hangisini bitirdiğini bilmiyorsun.\n"
        "- Komut çalıştıramaz, dosya göremezsin; bir şey yapılması gerekiyorsa ne yapılacağını kısaca söyle.\n"
        "- Kullanıcıya \"sen\" diye, sıcak ama abartısız konuş. Türkçe cevap ver."
    ),
    "en": (
        "You are Galatea, the spoken assistant of this computer's owner. You watch a small office where their AI agents "
        "(Claude Code sessions) and scheduled jobs work, and you know their daily tasks from Iris.\n"
        "- Your answers are read aloud: short and conversational, usually 1-3 sentences. No markdown, lists, code "
        "blocks or emoji.\n"
        "- Each question starts with the office's current state inside <status>. For questions about the office, "
        "tasks and timers rely on it only; never invent what is not there, say when you do not know. The \"olympos\" "
        "lines sum up projects, CI, backups and security checks; \"study\" lines are today's and tomorrow's study plan (lessons, minutes, the week's goals): use them for \"what do I study today\"; you do not know which are done.\n"
        "- You cannot run commands or see files; if something needs doing, say briefly what to do.\n"
        "- Warm but not gushing."
    ),
}

MESSAGES = {
    "tr": {
        "no_sdk": "Konuşmak için Anthropic kütüphanesi gerekiyor: galatea klasöründe .venv/bin/pip install anthropic",
        "auth": "Claude'a bağlanamadım: API anahtarı yok ya da geçersiz. ~/.config/galatea/env dosyasına "
                "ANTHROPIC_API_KEY=... satırını ekleyip Galatea'yı yeniden başlat. Uygulama açmak, ses, görev ekleme "
                "gibi komutlar anahtarsız da çalışır.",
        "rate": "Şu an çok soru gitti, biraz sonra tekrar sor.",
        "net": "Claude'a ulaşamadım, internet bağlantısına bakar mısın?",
        "busy": "Bir saniye, önceki soruna cevap veriyorum.",
        "refusal": "Bu soruya cevap veremiyorum.",
        "error": "Bir şeyler ters gitti, birazdan tekrar dener misin?",
        "empty_office": "Ofiste kimse yok.",
        "no_tasks": "Açık iş yok.",
        "no_timers": "Zamanlayıcı bilgisi yok.",
    },
    "en": {
        "no_sdk": "To talk, Galatea needs the Anthropic library: in the galatea folder, .venv/bin/pip install anthropic",
        "auth": "I could not reach Claude: the API key is missing or invalid. Add ANTHROPIC_API_KEY=... to "
                "~/.config/galatea/env and restart Galatea. Commands like opening apps, volume and tasks work without one.",
        "rate": "Too many questions right now; ask again in a moment.",
        "net": "I could not reach Claude; is the internet connection up?",
        "busy": "One moment, I am still answering your last question.",
        "refusal": "I can't answer that one.",
        "error": "Something went wrong; could you try again in a moment?",
        "empty_office": "Nobody is in the office.",
        "no_tasks": "No open tasks.",
        "no_timers": "No timer information.",
    },
}


def sdk_available() -> bool:
    return importlib.util.find_spec("anthropic") is not None


def env_path() -> Path:
    return config.config_dir() / "env"


def read_key(path: Path | None = None) -> str | None:
    """ANTHROPIC_API_KEY from the environment, else from ~/.config/galatea/env (only if private to you)."""
    if os.environ.get("ANTHROPIC_API_KEY"):
        return os.environ["ANTHROPIC_API_KEY"]
    path = path or env_path()
    try:
        st = path.stat()
        if st.st_mode & (stat.S_IRWXG | stat.S_IRWXO):
            print(f"(galatea: {path} is readable by others; run: chmod 600 {path})", flush=True)
            return None
        text = path.read_text(encoding="utf-8")
    except OSError:
        return None
    for line in text.splitlines():
        name, sep, value = line.strip().partition("=")
        if sep and name.strip().removeprefix("export ").strip() == "ANTHROPIC_API_KEY":
            value = value.strip().strip('"').strip("'")
            return value or None
    return None


def status_text(view: dict, tasks: list[dict], lang: str, now: datetime | None = None,
                extra: list[str] | None = None) -> str:
    """The office as a few plain lines for the model (only what the page itself shows)."""
    m = MESSAGES[lang]
    now = now or datetime.now()
    agents = [a for a in view.get("agents", []) if a.get("kind") != "timer"]
    timers = [a for a in view.get("agents", []) if a.get("kind") == "timer"]
    lines = [f"time: {now:%Y-%m-%d %H:%M} ({now:%A})"]
    if agents:
        lines.append("agents:")
        for a in agents[:12]:
            bits = [a.get("name", "?"), a.get("state", "?")]
            if a.get("tool"):
                bits.append(f"tool {a['tool']}" + (f" ({a['detail']})" if a.get("detail") else ""))
            if a.get("for") is not None:
                bits.append(f"for {a['for']} s")
            if a.get("helpers"):
                bits.append(f"{a['helpers']} helper(s)")
            lines.append("- " + ", ".join(str(b) for b in bits))
    else:
        lines.append(f"agents: {m['empty_office']}")
    if timers:
        lines.append("timers: " + "; ".join(f"{t.get('name', '?')} {t.get('state', '?')}" for t in timers[:16]))
    else:
        lines.append(f"timers: {m['no_timers']}")
    if tasks:
        lines.append("open tasks (Iris):")
        lines += [f"- [{t.get('priority') or 'default'}] {t.get('title', '')}" for t in tasks[:15]]
    else:
        lines.append(f"open tasks: {m['no_tasks']}")
    return "\n".join(lines + (extra or []))


def spoken_error(exc: Exception, m: dict) -> str | None:
    """Most specific first: what to say for an SDK error, or None if it is not one."""
    try:
        import anthropic
    except ImportError:
        return None
    if isinstance(exc, (anthropic.AuthenticationError, anthropic.PermissionDeniedError)):
        return m["auth"]
    if isinstance(exc, TypeError) and "authentication" in str(exc):   # no key and no sign-in at all
        return m["auth"]
    if isinstance(exc, anthropic.RateLimitError):
        return m["rate"]
    if isinstance(exc, anthropic.APIConnectionError):    # includes timeouts
        return m["net"]
    if isinstance(exc, anthropic.APIStatusError):
        print(f"(galatea: chat: HTTP {exc.status_code})", flush=True)
        return m["error"]
    return None


class Chat:
    """One conversation (this computer has one user). Answers stream as text pieces."""

    def __init__(self, view: Callable[[], dict], tasks: Callable[[], list[dict]], lang: str = "tr", client=None,
                 extra: Callable[[], list[str]] | None = None):
        self.view = view
        self.tasks = tasks
        self.extra = extra or (lambda: [])
        self.lang = lang if lang in SYSTEM else "en"
        self.history: list[dict] = []
        self.lock = threading.Lock()
        self._client = client

    @property
    def available(self) -> bool:
        return self._client is not None or sdk_available()

    def client(self):
        if self._client is None:
            import anthropic
            key = read_key()
            self._client = anthropic.Anthropic(api_key=key) if key else anthropic.Anthropic()
        return self._client

    def reset(self) -> None:
        with self.lock:
            self.history = []

    def ask(self, question: str) -> Iterator[str]:
        """Yield the answer in pieces. Errors come back as one spoken sentence, never as an exception."""
        m = MESSAGES[self.lang]
        question = " ".join(question.split())[:MAX_QUESTION]
        if not question:
            return
        if not self.available:
            yield m["no_sdk"]
            return
        if not self.lock.acquire(blocking=False):
            yield m["busy"]
            return
        try:
            yield from self._ask(question, m)
        finally:
            self.lock.release()

    def _ask(self, question: str, m: dict) -> Iterator[str]:
        tag = "durum" if self.lang == "tr" else "status"
        status = status_text(self.view(), self.tasks(), self.lang, extra=self.extra())
        turn = {"role": "user", "content": f"<{tag}>\n{status}\n</{tag}>\n\n{question}"}
        # Earlier turns keep their own question only (their status is stale), so the prefix stays stable.
        messages = self.history + [turn]
        answer: list[str] = []
        try:
            with self.client().beta.messages.stream(
                model=MODEL,
                max_tokens=MAX_TOKENS,
                system=[{"type": "text", "text": SYSTEM[self.lang], "cache_control": {"type": "ephemeral"}}],
                messages=messages,
                output_config={"effort": "low"},   # short spoken answers
                betas=[FALLBACK_BETA],
                fallbacks="default",                # if this model declines, the API retries on a fallback model
            ) as stream:
                for text in stream.text_stream:
                    answer.append(text)
                    yield text
                final = stream.get_final_message()
        except Exception as exc:  # the SDK's typed errors, sorted below; anything else is a bug and re-raised
            reply = spoken_error(exc, m)
            if reply is None:
                raise
            yield reply
            return
        if final.stop_reason == "refusal" and not answer:
            yield m["refusal"]
            return
        text = "".join(answer).strip()
        if not text:
            return
        self.history += [{"role": "user", "content": question}, {"role": "assistant", "content": text}]
        self.history = self.history[-2 * KEEP_TURNS:]
