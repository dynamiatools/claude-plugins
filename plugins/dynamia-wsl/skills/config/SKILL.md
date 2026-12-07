---
name: config
description: Reads and tunes the two WSL config files - .wslconfig on Windows (memory, processors, swap, networking mode, memory reclaim, sparse disk) and /etc/wsl.conf in the distro (systemd, automount options, interop, default user, DNS) - and frees disk space of the WSL virtual disk. Use when builds run out of memory, WSL eats RAM, the disk is full, systemd or mounts need changing. Triggers on prompts like "wsl consume mucha memoria", "limita la ram de wsl" or "se lleno el disco de wsl".
---

# .wslconfig, wsl.conf and disk

Two files, two places. Show the change and ask before writing either; applying them stops WSL.

## `.wslconfig` (Windows, all WSL 2 distros)

Location: `%UserProfile%\.wslconfig`, from Linux `$(wslpath "$(cmd.exe /c 'echo %USERPROFILE%' 2>/dev/null | tr -d '\r')")/.wslconfig`. It may not exist (all defaults). Typical content:

```ini
[wsl2]
memory=8GB
processors=6
swap=4GB
networkingMode=mirrored

[experimental]
autoMemoryReclaim=gradual
sparseVhd=true
```

- Size `memory` from the real need: `free -h` and `nproc` show what WSL has now; a Gradle build with `-Xmx3g` plus a database needs headroom. Leave Windows at least a quarter of the RAM.
- `autoMemoryReclaim` gives cached memory back to Windows; `sparseVhd` lets the virtual disk shrink on its own. Both are under `[experimental]` in some versions: check the key in Microsoft's "Advanced settings configuration in WSL" page before writing it.

## `/etc/wsl.conf` (inside the distro)

```ini
[boot]
systemd=true

[automount]
options="metadata"

[interop]
enabled=true
appendWindowsPath=true

[user]
default=<user>
```

Read the file first (`cat /etc/wsl.conf`) and edit, do not overwrite: the distro may already have `systemd=true`. Use `sudo` for the write.

## Apply

Changes to either file need `wsl.exe --shutdown`, which **stops every running distro and everything in them** (tmux sessions, servers, Docker containers, an open Claude session). Ask, name what will stop, run it only on a clear yes, and tell the user to reopen the terminal afterwards. `wsl.exe -t <distro>` stops just one distro and is enough for `wsl.conf`.

## Disk

- See use: `df -h /` (the distro) and `du -sh ~/* 2>/dev/null | sort -h | tail`.
- Deleting files does not shrink the Windows `.vhdx` by itself unless it is sparse. For an existing distro: `wsl.exe --manage <distro> --set-sparse true` (stops that distro; check `wsl.exe --help` on the installed version first).
- Clean what the tools keep: `~/.gradle/caches`, `~/.m2/repository`, `node_modules`, Docker (`docker system df` first). Deleting is the user's call: list sizes, then ask.

## Report

What was read, what was written, whether a shutdown is still pending, and what was not verified.
