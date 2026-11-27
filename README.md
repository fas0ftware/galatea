<img src="galatea/static/galatea.svg" alt="" width="72" align="right">

# Galatea

[![CI](https://github.com/fas0ftware/galatea/actions/workflows/ci.yml/badge.svg)](https://github.com/fas0ftware/galatea/actions/workflows/ci.yml)
![Version](https://img.shields.io/badge/version-0.2.0-blue)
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

`http://127.0.0.1:8750/assistant`: Galatea herself, in 3D. She breathes, blinks, follows your
pointer with her eyes, and tells you what happened in the office: *"olympos has finished"*,
*"mentor is waiting for you"*, *"hestia is stuck"*. Her mouth moves with her voice. On the side:
today's open tasks from [Iris](https://github.com/fas0ftware/iris) (she greets you with them) and
who is working right now. Type a sentence to make her say it.

![Galatea, the assistant](docs/assistant.png)

- **Her own body** is drawn from simple shapes in the page (original, no model file).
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

## Roadmap

- [x] 0.1 The office: Claude Code sessions and systemd timers, live
- [x] 0.2 The assistant: a 3D character (her own, or your VRM) that blinks, breathes and looks around,
      and tells you when an agent finished, is waiting or is stuck; browser or neural voice, mouth
      moving to the sound
- [ ] 0.3 Talking to it: Claude, with read access to [Olympos](https://github.com/fas0ftware/olympos),
      [Iris](https://github.com/fas0ftware/iris) tasks and the office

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
