---
name: backup
description: Backs up a WSL distro safely - files with tar from inside, or a full distro export that the user runs from Windows - checks space first, and explains restore and import without ever unregistering a distro. Use when the user wants a copy of their WSL environment before an upgrade, a reset or a move to another PC. Triggers on prompts like "haz backup de mi wsl", "exporta la distro" or "guarda mi entorno antes de actualizar".
---

# WSL backup

Two kinds of backup. Check space first (read-only), then show the command and ask.

## 1. Files, from inside (default, stops nothing)

What matters is usually `~` and a few config files. Pick the target on a Windows drive so it survives the distro:

```sh
df -h ~ /mnt/c /mnt/d 2>/dev/null          # free space on each side
du -sh ~ --exclude=.cache 2>/dev/null       # rough size
tar czf /mnt/d/backups/debian-home-$(date +%F).tgz -C ~ --exclude=.cache --exclude=node_modules --exclude=.gradle --exclude=.m2/repository .
```

- Exclude what can be downloaded again: `.cache`, `node_modules`, `.gradle`, `.m2/repository`, build folders. State the exclusions.
- The archive contains `~/.m2/settings.xml`, `.ssh` and tokens. Say so, keep it out of cloud-synced folders unless the user decides, and give it `chmod 600`.
- Verify: `tar tzf FILE | head` and `ls -l FILE`.

## 2. Full distro export (the user runs it from Windows)

`wsl.exe --export <Distro> <FileName> [Options]` writes a `.tar` of the whole distro (the options include `--vhd`, see `wsl.exe --help`). It can stop the distribution while it runs, and **this very session lives in that distro**: running it from here would end the session in the middle. So show the command and let the user run it in a Windows terminal:

```
wsl.exe --export Debian D:\backups\debian-2026-12-06.tar
```

Check first with `wsl.exe -l -v` (the name in the first column) and free space on the target drive, which must be at least the used size of the distro (`df -h /`).

## Restore or move to another PC

`wsl.exe --import <NewName> <InstallDir> <file.tar>` creates a distro from the export. Use a **new** name and an empty folder, then check it before switching to it. Never `wsl.exe --unregister` the original to "make room": it deletes the distro and all its files. Only on an explicit request, naming the distro, and not while it is the only copy.

## Report

What was backed up, where, its size, how it was verified, what was excluded, and the restore command. Say what was not verified (a restore test).

Not run here: the `tar` and `--export` commands (they need the user's target and time); the flags were checked against `wsl.exe --help` of this install (WSL 3.0.5).
