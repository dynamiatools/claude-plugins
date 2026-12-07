---
name: doctor
description: Read-only health check of a WSL 2 setup - distro, WSL version, systemd, interop, networking mode, mounts, memory and disk, wsl.conf and .wslconfig, repos stored on the slow Windows drive. Use first when something between Windows and Linux misbehaves or the user asks how WSL is configured. Triggers on prompts like "revisa mi wsl", "por que va lento wsl" or "diagnostica wsl".
---

# WSL doctor

Read-only. It changes nothing; it reports and points to the skill that fixes each finding. Only for a WSL shell: `[ -n "$WSL_DISTRO_NAME" ]` is true there. On plain Linux or macOS say WSL does not apply and stop.

## Steps

1. **Collect** in one Bash call:
   ```sh
   echo "distro: $WSL_DISTRO_NAME"; grep PRETTY_NAME /etc/os-release
   uname -r; wslinfo --networking-mode 2>&1
   ps -p 1 -o comm=; systemctl is-system-running 2>&1
   cat /proc/sys/fs/binfmt_misc/WSLInterop* 2>&1 | head -1
   cat /etc/wsl.conf 2>&1
   free -h | sed -n 2p; nproc; df -h / /mnt/c 2>&1
   mount | grep -E 'drvfs|9p' | head -5
   git config --global --get core.autocrlf
   ```
2. **Windows side**: `wsl.exe --version | tr -d '\0'` (UTF-16: the NULs must go). The `.wslconfig` is at `$(wslpath "$(cmd.exe /c 'echo %USERPROFILE%' 2>/dev/null | tr -d '\r')")/.wslconfig`; read it if it exists, and say "no .wslconfig: all defaults" if not.
3. **Look for known problems** and name the skill for each:
   - the current repo or the user's projects under `/mnt/c` or `/mnt/d`: slow git and builds, unreliable permissions and file watching -> `paths`.
   - `core.autocrlf` unset or `true` inside WSL, or CRLF in scripts -> `line-endings`.
   - `interop` not enabled, or Windows programs not found -> `interop`.
   - `networkingMode` `nat` while the user needs localhost both ways, or a port that Windows cannot reach -> `network`.
   - `systemctl` says `degraded` or systemd is not PID 1 while Docker or services are needed; memory or disk near full; no `.wslconfig` while builds run out of memory -> `config`.
   - Git asks for credentials again, or ssh keys under `/mnt/c` -> `credentials`.
4. **Report** in a short list: the facts, then the findings with the skill to use. Say what you could not read (for example no `.wslconfig`, or `wslinfo` missing on an old WSL). Do not fix anything unless the user asks.

## Notes

- `wsl.exe` output is UTF-16 with NULs and CRLF: always pipe it through `tr -d '\0\r'`.
- `cmd.exe` started from a Linux folder prints a "UNC paths are not supported" warning on stderr and still works: send stderr to `/dev/null`, or `cd /mnt/c` first.
