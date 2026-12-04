<img src="galatea/static/galatea.svg" alt="" width="72" align="right">

# Galatea

[![CI](https://github.com/fas0ftware/galatea/actions/workflows/ci.yml/badge.svg)](https://github.com/fas0ftware/galatea/actions/workflows/ci.yml)
![Version](https://img.shields.io/badge/version-0.12.0-blue)
![Python](https://img.shields.io/badge/python-3.11%2B-blue)
![Dependencies](https://img.shields.io/badge/dependencies-none-brightgreen)

**See your agents at work.** Every Claude Code session gets a desk in a small office: it thinks,
reads, writes, runs a command, browses, hands work to a helper, finishes, falls asleep, and waves
at you when it needs an answer. The timers of your own tools (backups, network sweeps, checks)
sit at desks too, as little robots that wake up when their job runs.

In the myth, Pygmalion carved a statue so lifelike that it came alive: Galatea. This project is
heading the same way. The office is the first stage; an assistant you can talk to, a 3D character
with a voice, is the next.

![The office (demo): three sessions and six timers](docs/office-dark.png)

<details><summary>Light theme</summary>

![The office, light theme](docs/office-light.png)

</details>

## The assistant

`http://127.0.0.1:8750/assistant`: Galatea herself, a holographic core (0.11): rings of light
turning at their own speeds around a glowing heart, a circle of sound bars that moves with her
voice, a scanning sweep while she thinks, drifting specks of light, and readouts in the corners
(clock, agents at work, open tasks). Her colour is her mood: cyan, a cooler blue while thinking,
teal when happy, amber when something needs you. The stage tilts a little toward your pointer.
She tells you what happened in the office: *"olympos has finished"*,
*"mentor is waiting for you"*, *"hestia is stuck"*. On the side:
today's open tasks from [Iris](https://github.com/fas0ftware/iris) (she greets you with them) and
who is working right now.

**Talk to her** (0.3): ask *"what is happening in the office?"*, *"which job is stuck?"*, *"what should I
do first today?"*. Claude (`claude-opus-5-5`) answers in one to three spoken sentences, from the
office as it is right now; the answer streams in and she says each sentence as soon as it is
complete. Without the setup below the box simply makes her say what you type.

**Ask out loud** (0.4): hold the 🎤 button, speak, let go; your words go in as the question. When
[Olympos](https://github.com/fas0ftware/olympos) runs (`python -m olympos serve`), she also knows
how your projects, CI, backups and security checks are doing: *"is anything broken?"*,
*"did the backup run?"*.

**Your study plan** (0.8): when Iris holds a study plan (`iris study FILE`, the one
Mentor shows), she knows today's and tomorrow's lessons and the week's goals: *"what do I study today?"*.
Only subjects, minutes, topics and goals go to Claude; which lessons you ticked stays on your phone.

**Your study plan** (0.8): ask *"what do I study today?"* and she reads you today's and tomorrow's
lessons and the week's goals from the plan Iris keeps for Mentor (`iris study FILE`, kept in
`~/.config/iris/study.txt`). Only subjects, minutes, topics and goals go to Claude.

**Hearing on this computer** (0.6): with a [Vosk](https://alphacephei.com/vosk/) model set up,
the 🎤 button records while you hold it and Galatea's own server turns the sound into text; the
recording goes nowhere else (otherwise the browser's recognizer is used, which in Chrome sends your
voice to Google, and the page says so first). The small Turkish model is 36 MB, recognizes a
sentence in about a second and needs about 150 MB of memory while loaded; after 10 minutes without use it is let go.

```bash
pip install ".[hearing]"                          # into the Python that runs Galatea
mkdir -p ~/.local/share/vosk && cd ~/.local/share/vosk
curl -LO https://alphacephei.com/vosk/models/vosk-model-small-tr-0.3.zip && unzip vosk-model-small-tr-0.3.zip
# English: vosk-model-small-en-us-0.15
```

```toml
# ~/.config/galatea/config.toml
[hearing]
model = "~/.local/share/vosk/vosk-model-small-tr-0.3"
```

**From your phone** (0.7): [Pygmalion](https://github.com/fas0ftware/pygmalion), a small app: hold
the button, ask, and she answers out loud on the phone, with today's tasks, the office and Olympos
under the conversation. Galatea opens a second, token-only port for it on the home network (off
until you set `[phone]`); the phone's recording comes to this computer, ffmpeg and Vosk turn it into
text here, and only the words go to Claude.

```bash
# ~/.config/galatea/config.toml:  [phone]  host = "0.0.0.0"  port = 8751
python3 -m galatea pair        # the token (once) and the pairing code to paste into the app
sudo ufw allow from 192.168.1.0/24 to any port 8751 proto tcp
```

**Gestures** (0.5): she nods when something is done, shakes her head when something failed or is
stuck, greets you with a small bow, and leans in while you hold the microphone or when she asks
you something. On the core a nod tips the rings, a shake turns them, a greeting flares the heart; a VRM character
moves its head.

![Asking Galatea what she can do: a command she answers herself (demo office)](docs/talking.png)

![Galatea, the assistant](docs/assistant.png)

- **The core** (`static/hud.js`) is drawn from lines and rings in the page: no image or model
  files. Her earlier bodies are still there: the cloud (0.10) at `/assistant#cloud`, the drawn
  character at `/assistant#character`.
- **Your own character:** put a VRM file (VRoid Studio exports one) at
  `~/.config/galatea/avatar.vrm`; she then blinks, looks, smiles and speaks with that body.
- **Voice:** the browser's own voice by default (nothing leaves the computer). For a neural voice,
  set `[voice] engine = "edge"` and a Python that has `edge_tts` in `~/.config/galatea/config.toml`
  (the sentences then go to Microsoft's speech service). Browsers start sound only after a click:
  press **Turn sound on** once.

```toml
# ~/.config/galatea/config.toml (all optional)
[voice]
engine = "edge"
python = "/path/to/Zarathustra_TTS/.venv/bin/python"
name = "tr-TR-EmelNeural"
```

## What you see

| At the desk | When |
|---|---|
| a thought bubble, dots on the screen | Claude is thinking (after your prompt, between tools) |
| lines appearing on the screen, hands typing | writing a file (the bubble shows its name) |
| a page, or a lens moving over it | reading a file / searching |
| a progress bar | running a command (the bubble shows `git push`, `pytest`, ...) |
| a globe | on the web (the bubble shows the site) |
| small figures next to the chair | helpers (subagents) working for it |
| an amber screen and a waving arm, **!** | **waiting for you**: a permission or a question |
| a **?** | a tool failed |
| arms up, a check mark | done |
| Zzz | asleep (finished half an hour ago) |

Click a desk (or a name in the list) for its latest events. The header counts who is working,
who is waiting for you and who is idle.

## Start

```bash
python -m galatea serve --demo      # a made-up office, nothing else needed
python -m galatea serve             # the real one, on http://127.0.0.1:8750
python -m galatea install-hook      # copies the hook to ~/.local/bin/galatea-hook and prints
                                    # the hook settings for ~/.claude/settings.json
python -m galatea install-hook --apply   # ...and adds them there itself (backup kept)
```

The hook settings go **next to** any hooks already there (another tool's hooks keep working).
To keep the office open all the time: `contrib/galatea.service` (a systemd user service).

### Jobs for Claude Code (0.12): one sentence, the computer does it

Say or type a job (*"Claude, Olympos'taki kırmızı CI'ı düzelt"*, *"görev ver: İndirilenler
klasörünü düzenle"*, or write it in the **Job** box) and Galatea hands it to
[Claude Code](https://claude.com/claude-code) on this computer:

```
claude -p "<job>" --output-format stream-json --verbose --permission-mode auto
```

Every step shows up on the page as it happens (a command and what it is for, a file it reads or
edits, a search), the core turns blue and sweeps while it works, and when it is done she reads
the outcome aloud. **Stop** ends it at once (the whole process group). **Continue** sends the next
sentence into the same Claude Code session (`--resume`), so a job can take several rounds.

![A job for Claude Code, step by step (demo, a stand-in claude)](docs/job.png)

- It runs **as you, with your Claude Code login**: no API key in Galatea for this.
- **Claude Code's own permission system stays on.** The default `auto` mode lets ordinary work
  through and stops risky or irreversible actions by itself. `[agent] mode` can be `auto`,
  `acceptEdits`, `plan` (look, do not touch) or `dontAsk` (only what your Claude Code settings
  already allow); `bypassPermissions` is refused.
- Only Galatea's own page on `127.0.0.1` can start a job (`Origin` + JSON); the phone door
  cannot. One job at a time; the job text is one argument, never a shell line.
- `[agent] cwd` is the folder it starts in (default your home), `[agent] model` picks a model.

### Working the computer (0.9)

Some things Galatea does herself, typed or spoken, **without an API key** and without Claude:

| Say | She does |
|---|---|
| *Firefox'u aç*, *ayarları aç*, *open Visual Studio Code* | opens that app from your application menu |
| *sesi aç*, *sesi kıs*, *sessize al* | the speaker volume (PipeWire `wpctl`), and says where it is |
| *ekranı kilitle*, *lock the screen* | locks the screen |
| *görev ekle annemi ara*, *DGS denemesi çöz diye hatırlat*, *remind me to …* | a task in Iris (source `galatea`) |
| *saat kaç*, *bugün günlerden ne*, *bugün ne çalışacağım* | the time, the date, today's lessons |
| *neler yapabilirsin* | this list |

They are matched by a few fixed patterns in `galatea/commands.py`, never by the model, so nothing
in an answer can run anything. Apps are opened only from their `.desktop` files (the menu), with
`gio launch`: no command line is ever built from what you said. When speech recognition writes a
name its own way, add an alias in `config.toml`:

```toml
[computer.aliases]
"fayır foks" = "Firefox"
```

`[computer] commands = false` turns them off. On GNOME a shortcut opens her window at once
(Settings → Keyboard → Custom Shortcuts; on the author's machine `Super+J` runs the launcher's
`galatea-assistant`).

### Turning on talking

```bash
cd galatea && python3 -m venv .venv && .venv/bin/pip install ".[chat]"   # the Anthropic SDK, only for talking
install -m 600 /dev/null ~/.config/galatea/env                            # a file only you can read
echo 'ANTHROPIC_API_KEY=sk-ant-...' >> ~/.config/galatea/env              # your key, never in git
systemctl --user restart galatea.service                                  # if it runs as a service
.venv/bin/python -m galatea serve
```

The key comes from [console.anthropic.com](https://console.anthropic.com) → **API Keys** →
*Create Key* (it needs a little credit under **Billing**; it is shown once, so paste it straight
into the file). Without an `env` file the SDK's own sign-in (`ant auth login`) is used if you have one. Galatea
refuses an `env` file that others can read. `[assistant] lang = "en"` in `config.toml` makes her
answer in English (default Turkish).

**What goes to Claude** with each question: the question, the conversation so far (in memory only,
the last 8 turns, forgotten on **New conversation** or restart), and a short status of what the page
already shows: agent names (project folder names), what they are doing, the file name or first
command word the hook kept, your timers' names and whether they failed, and today's open task
titles from Iris. Never file contents, prompts or full paths: the office does not have them.
Only Galatea's own page can ask (`Origin` and JSON are checked), so other web sites cannot spend
your key. If Claude declines a question, the API retries on a fallback model
(`fallbacks: "default"`).

**With Olympos** (asked at most once a minute on `127.0.0.1:8746`): its overall level, the counts
(problems, warnings, projects, failing CI, open PRs), the names of projects with uncommitted or
unpushed work, and up to 8 of its findings that need attention, with long paths shortened to
their last part. `[olympos] url = ""` in `config.toml` leaves Olympos out.

**The microphone** uses the browser's own speech recognition, so where your voice goes depends on
the browser: Chrome sends it to Google to turn it into text. The first press only says so; the
second starts listening. The button is hidden in browsers without speech recognition (Firefox):
type there instead.

## Privacy and safety

The hook runs on every Claude Code event, so it is built to be harmless:

- **It sends almost nothing.** The event, the tool, the name of the project folder, a short
  session label (a hash), and one harmless detail: a file's name *without its folder*, the first
  word of a command (`git push`, never its arguments), a web site's host name. Never your
  prompts, file contents, full paths, full commands or search patterns. Tests feed it a secret in
  every place and check that it never comes out.
- **Only to this computer.** It posts to `127.0.0.1` only (any other address is ignored), and the
  server listens on `127.0.0.1` only, checks the `Host` header (DNS rebinding) and refuses events
  that come from a web page (`Origin`).
- **It never gets in your way.** It waits at most half a second, swallows every error, always
  exits 0, and the settings add `|| true`: Galatea being closed, or the disk with the code being
  unplugged, can never block or fail a tool call.
- **Memory only.** The office forgets everything when it restarts.

The microphone (0.6): with local hearing the recording is posted only to Galatea's own server,
recognized in memory and thrown away; only the words go on to Claude as your question. The server
takes audio only from its own page (`Origin` plus `application/octet-stream`, which a page on
another site cannot send without a CORS answer it never gets) and at most 30 seconds of it.

The phone door (0.7) is a separate server, off unless `[phone] host` is set. It serves four paths and
nothing else (no page, no office events), each only with the token (`~/.config/galatea/phone-token`,
mode 600, compared in constant time; wrong tries wait 1 to 5 seconds). Recordings are at most 2 MB;
ffmpeg reads them from a temporary file with the demuxer named by the content type and only the
`file` protocol, so a crafted file cannot make it open anything else.

## Roadmap

- [x] 0.1 The office: Claude Code sessions and systemd timers, live
- [x] 0.2 The assistant: a 3D character (her own, or your VRM) that blinks, breathes and looks around,
      and tells you when an agent finished, is waiting or is stuck; browser or neural voice, mouth
      moving to the sound
- [x] 0.3 Talking to her: Claude answers from the office, your timers and [Iris](https://github.com/fas0ftware/iris)
      tasks, streamed and spoken sentence by sentence
- [x] 0.4 [Olympos](https://github.com/fas0ftware/olympos) in her answers (projects, CI, backups, security
      checks); a push-to-talk microphone
- [x] 0.5 Gestures: a nod, a shake, a curious tilt and a greeting, on her own body and on a VRM
- [x] 0.6 Speech recognition on this computer with Vosk (no audio leaves it)
- [x] 0.7 A phone door for [Pygmalion](https://github.com/fas0ftware/pygmalion): talk to her from your phone
- [x] 0.8 Your study plan in her answers: today's and tomorrow's lessons, the week's goals
- [x] 0.9 She works the computer: opens menu apps, sets the volume, locks the screen, adds Iris tasks,
      tells the time and today's lessons; understood here, no API key needed
- [x] 0.10 A living cloud instead of the drawn character
- [x] 0.11 A holographic core: rings, sound bars, a scanning sweep, readouts
- [x] 0.12 Jobs for Claude Code: one sentence, every step on screen, stop and continue; the
      holographic look on every page
- [ ] Jobs from the phone, with a confirmation on the computer (share a folder with Charon, start a backup), a small always-on-top window

## Tests

```bash
pip install -r requirements-dev.txt
python -m pytest -q
```

## License

[MIT](LICENSE)

## Third-party code

`galatea/static/vendor/` holds [three.js](https://threejs.org) 0.187 and
[@pixiv/three-vrm](https://github.com/pixiv/three-vrm) 3.6 (both MIT, licenses next to them), served
from this computer so the page needs nothing from the internet. Their `import "three"` lines are
rewritten to relative paths so no inline import map is needed under the strict CSP.
