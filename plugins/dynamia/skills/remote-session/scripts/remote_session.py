#!/usr/bin/env python3
"""Open Claude Code with Remote Control in a console window of its own (Windows; elsewhere use dynamia:tmux-session).

    remote_session.py list                          project folders of the base directory
    remote_session.py start <folder> [--name NAME]  a full path, or the name of a folder of the base directory

CLAUDE_TMUX_BASE_DIR is the base directory, the same variable the tmux-session skill uses (default: ~/IdeaProjects)."""
import json
import os
import re
import shutil
import subprocess
import sys
import time
from datetime import datetime
from pathlib import Path

WAIT_SECONDS = 40
# What Claude Code sets for the commands it runs. The new session must not take itself for a child of this one; settings of the
# user (CLAUDE_CONFIG_DIR, CLAUDE_CODE_GIT_BASH_PATH, a provider...) stay.
SESSION_VARS = re.compile(r"^(CLAUDECODE|CLAUDE_PID|CLAUDE_EFFORT|AI_AGENT|CLAUDE_CODE_(CHILD_.*|SESSION_.*|MESSAGING_.*|BRIDGE_.*|"
                          r"STARTER_.*|ENTRYPOINT|VERSION|EXECPATH))$")


def fail(message):
    sys.exit(f"ERROR: {message}")


def base_dir():
    return Path(os.environ.get("CLAUDE_TMUX_BASE_DIR") or Path.home() / "IdeaProjects")


def config_file():
    custom = os.environ.get("CLAUDE_CONFIG_DIR")
    return Path(custom) / ".claude.json" if custom else Path.home() / ".claude.json"


def sessions_dir():
    return Path(os.environ.get("CLAUDE_CONFIG_DIR") or Path.home() / ".claude") / "sessions"


def pick_folder(text):
    folder = Path(text).expanduser()
    if not folder.is_absolute():
        if len(folder.parts) != 1 or text.startswith((".", "-")):
            fail(f"'{text}' is neither a full path nor a plain folder name")
        folder = base_dir() / text
    if not folder.is_dir():
        fail(f"{folder} does not exist")
    return folder.resolve()


def trust(folder):
    """Skip the 'trust this folder' dialog, which nobody could answer from the phone. Claude Code writes its keys with forward slashes."""
    cfg = config_file()
    if not cfg.is_file():
        return
    real = cfg.resolve()
    data = json.loads(real.read_text(encoding="utf-8"))
    entry = data.setdefault("projects", {}).setdefault(folder.as_posix(), {})
    if entry.get("hasTrustDialogAccepted"):
        return
    entry["hasTrustDialogAccepted"] = True
    tmp = real.with_name(f"{real.name}.ms-{os.getpid()}.tmp")
    tmp.write_text(json.dumps(data, indent=2, ensure_ascii=False), encoding="utf-8")
    os.replace(tmp, real)


def pid_alive(pid):
    sys.path.insert(0, str(Path(__file__).resolve().parents[3] / "lib"))
    from ms_workspace.compat import pid_alive as alive
    return alive(pid)


def running(folder, name, since=0.0):
    """The live session with this name in this folder, from the files Claude Code keeps for its own sessions (not a documented format:
    without them the session still starts, only its link is not shown)."""
    for f in sessions_dir().glob("*.json"):
        try:
            s = json.loads(f.read_text(encoding="utf-8"))
            if (s.get("name") == name and os.path.normcase(s["cwd"]) == os.path.normcase(str(folder))
                    and s.get("startedAt", 0) / 1000 >= since and pid_alive(s["pid"])):
                return s
        except (OSError, ValueError, KeyError, TypeError, AttributeError):
            continue
    return None


def link(session):
    remote = (session or {}).get("bridgeSessionId")
    return f"https://claude.ai/code/{remote}" if remote else ""


def start(text, name=""):
    folder = pick_folder(text)
    name = name or re.sub(r"[^\w.-]", "-", folder.name)
    if not re.fullmatch(r"\w[\w.-]*", name):
        fail(f"'{name}' is not a valid session name (letters, digits, '.', '_' and '-')")
    claude = shutil.which("claude")
    if not claude:
        fail("claude is not in PATH")
    old = running(folder, name)
    if old:
        fail(f"session '{name}' is already open in {folder} (pid {old['pid']}) {link(old)}".rstrip())
    trust(folder)
    since = time.time() - 1
    env = {k: v for k, v in os.environ.items() if not SESSION_VARS.match(k)}
    proc = subprocess.Popen([claude, "--name", name, "--remote-control", name], cwd=folder, env=env,
                            creationflags=subprocess.CREATE_NEW_CONSOLE)
    session = None
    while time.time() - since < WAIT_SECONDS:
        session = running(folder, name, since)
        if link(session):
            print(f"session '{name}' is open in {folder} (pid {session['pid']}) with Remote Control: {link(session)}")
            return 0
        if proc.poll() is not None:
            fail(f"claude ended at startup with code {proc.returncode}")
        time.sleep(0.5)
    print(f"session '{name}' was started in {folder} (pid {proc.pid}), but Remote Control is not confirmed after {WAIT_SECONDS}s: "
          "look at its window (a login or a dialog may be waiting) or type /remote-control there")
    return 3


def main(argv):
    if sys.platform != "win32":
        fail("this script is for Windows: use the dynamia:tmux-session skill here")
    for stream in (sys.stdout, sys.stderr):
        stream.reconfigure(encoding="utf-8", errors="replace")   # pipes use the ANSI code page
    if argv == ["list"]:
        base = base_dir()
        if not base.is_dir():
            fail(f"{base} does not exist: set CLAUDE_TMUX_BASE_DIR, or give a full path")
        for d in sorted((d for d in base.iterdir() if d.is_dir() and not d.name.startswith(".")), key=lambda d: d.name.lower()):
            print(f"{datetime.fromtimestamp(d.stat().st_mtime):%Y-%m-%d}  {d.name}")
        return 0
    if len(argv) == 2 and argv[0] == "start":
        return start(argv[1])
    if len(argv) == 4 and argv[0] == "start" and argv[2] == "--name":
        return start(argv[1], argv[3])
    print(__doc__, file=sys.stderr)
    return 2


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))
