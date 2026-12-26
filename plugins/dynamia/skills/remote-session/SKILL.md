---
name: remote-session
description: Starts a new Claude Code session in another project folder with Remote Control on, so it can be driven from claude.ai/code or the phone. On Windows it opens a console window of its own; on Linux and macOS it delegates to dynamia:tmux-session. Use when the user asks to launch, open or start a Claude session in a folder, a remote session, or a session with remote control. Triggers on prompts like "launch a session in X", "lanza una sesión en la carpeta X", "abre una sesión remota".
---

# dynamia:remote-session

Look at the platform in your environment information first.

## Linux and macOS

Use the `dynamia:tmux-session` skill with the same folder and follow it to the end. Nothing below applies. If the user named a folder outside the
base directory, set `CLAUDE_TMUX_BASE_DIR` to its parent for that command.

## Windows

The script is next to this file: use the "Base directory for this skill" shown above. The commands are the same in Git Bash and PowerShell.

1. **Find the folder.** When the user named one, use its full path (check that it exists; "dev/shop" may be `P:\dev\shop`). When they named none,
   list the candidates and ask with `AskUserQuestion`:
   ```bash
   python3 "<base directory of this skill>/scripts/remote_session.py" list
   ```
2. **Start it.** The name defaults to the folder's:
   ```bash
   python3 "<base directory of this skill>/scripts/remote_session.py" start "<folder>" [--name <name>]
   ```
   It marks the folder as trusted (nobody could answer that dialog from a phone), opens Claude Code in a new window with Remote Control, and
   waits until the session is connected.
3. **Report** the session name, its folder, that the folder is now trusted, and the link the script printed.

If it says the session is already open, give its link and ask before starting a second one with another `--name`. Exit code 3 means that the
window opened but the connection was not confirmed: say so, and do not call it connected.

The session lives in that window: closing it ends the session. To end one, the user types `/exit` in it, or, only when they ask you to, stop the pid
the script printed (`Stop-Process -Id <pid>`).
