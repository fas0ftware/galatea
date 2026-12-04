"""python -m galatea [serve | hook | install-hook | pair]

    serve [--port P] [--demo]   the office on http://127.0.0.1:8750
    hook                        read one Claude Code hook event on stdin and pass it on (always exits 0)
    install-hook                copy the hook to ~/.local/bin/galatea-hook and print the settings to add
    pair [--new]                the code Pygmalion (the phone app) pairs with; makes the token once
"""

from __future__ import annotations

import argparse
import json
import os
import shutil
import sys
from pathlib import Path

from . import __version__

HOOK_EVENTS = ["SessionStart", "SessionEnd", "UserPromptSubmit", "PreToolUse", "PostToolUse", "PostToolUseFailure",
               "Stop", "SubagentStart", "SubagentStop", "Notification", "PermissionRequest", "PreCompact"]


def hook_settings(command: str) -> dict:
    entry = [{"matcher": "", "hooks": [{"type": "command", "command": command, "timeout": 2}]}]
    return {"hooks": {e: entry for e in HOOK_EVENTS}}


def apply_settings(path: Path, command: str) -> int:
    """Add the Galatea hook to every event in a Claude Code settings file, next to the hooks
    already there. Keeps a backup (settings.json.galatea-backup). Returns how many were added."""
    data = json.loads(path.read_text(encoding="utf-8")) if path.exists() else {}
    if not isinstance(data, dict):
        raise ValueError(f"{path} is not a JSON object")
    hooks = data.setdefault("hooks", {})
    added = 0
    for event, entries in hook_settings(command)["hooks"].items():
        current = hooks.setdefault(event, [])
        if any(h.get("command") == command for m in current for h in m.get("hooks", [])):
            continue
        current.extend(entries)
        added += 1
    if added:
        if path.exists():
            shutil.copyfile(path, path.with_name(path.name + ".galatea-backup"))
        tmp = path.with_name(path.name + ".tmp")
        tmp.write_text(json.dumps(data, indent=2, ensure_ascii=False) + "\n", encoding="utf-8")
        os.replace(tmp, path)
    return added


def pair(new: bool) -> int:
    from . import config, phone
    try:
        s = config.load()
    except config.ConfigError as exc:
        print(f"galatea: {exc}", file=sys.stderr)
        return 2
    token = phone.read_token()
    if new or not token:
        token = phone.new_token()
        print(f"New token in {phone.token_path()}. Restart Galatea: systemctl --user restart galatea.service")
    ip = phone.lan_address()
    print(f"Pairing code for Pygmalion (it holds the token: keep it private, no screenshots):\n\n"
          f"  http://{ip}:{s.phone_port}#{token}\n")
    if not s.phone_host:
        print("The phone door is off. To open it, add to ~/.config/galatea/config.toml and restart:\n"
              f"  [phone]\n  host = \"0.0.0.0\"\n  port = {s.phone_port}\n")
    net = ".".join(ip.split(".")[:3]) + ".0/24" if ip.count(".") == 3 else "your-network/24"
    print(f"Let only the home network through the firewall:\n  sudo ufw allow from {net} to any port {s.phone_port} proto tcp")
    return 0


def main(argv=None) -> int:
    p = argparse.ArgumentParser(prog="galatea", description="Watch your agents work.")
    p.add_argument("--version", action="version", version=f"galatea {__version__}")
    sub = p.add_subparsers(dest="cmd")
    sv = sub.add_parser("serve")
    sv.add_argument("--port", type=int, default=8750)
    sv.add_argument("--demo", action="store_true", help="made-up sessions instead of real ones")
    sub.add_parser("hook")
    pr = sub.add_parser("pair")
    pr.add_argument("--new", action="store_true", help="a new token (a paired phone must pair again)")
    ih = sub.add_parser("install-hook")
    ih.add_argument("--apply", action="store_true",
                    help="also add the hooks to ~/.claude/settings.json (a backup is kept; other hooks stay)")
    args = p.parse_args(argv)

    if args.cmd == "hook":
        from .hook import main as hook_main
        return hook_main()

    if args.cmd == "install-hook":
        target = Path.home() / ".local" / "bin" / "galatea-hook"
        target.parent.mkdir(parents=True, exist_ok=True)
        shutil.copyfile(Path(__file__).with_name("hook.py"), target)
        text = target.read_text()
        if not text.startswith("#!"):
            target.write_text("#!/usr/bin/env python3\n" + text)
        os.chmod(target, 0o700)   # only you run it
        # "|| true": the hook can never block or fail a tool call, even if Python itself is missing.
        command = f"{target} || true"
        print(f"Hook installed: {target}")
        if args.apply:
            settings = Path.home() / ".claude" / "settings.json"
            n = apply_settings(settings, command)
            print(f"{settings}: added to {n} event(s), other hooks kept"
                  + (f" (backup: {settings.name}.galatea-backup)" if n else " (already there)")
                  + ". New Claude Code sessions use it; open /hooks once to reload a running one.")
        else:
            print("Add these to ~/.claude/settings.json (next to any hooks already there), or run with --apply:\n")
            print(json.dumps(hook_settings(command), indent=2))
        return 0

    if args.cmd == "pair":
        return pair(args.new)

    from . import config
    from .office import Office
    from .server import serve
    try:
        settings = config.load()
    except config.ConfigError as exc:
        print(f"galatea: {exc}", file=sys.stderr)
        return 2
    office = Office()
    if getattr(args, "demo", False):
        from .demo import TASKS, run
        serve(office, args.port, timers=False, extra=run, settings=settings, tasks=lambda: TASKS)
    else:
        serve(office, getattr(args, "port", 8750), settings=settings)
    return 0


if __name__ == "__main__":
    sys.exit(main())
