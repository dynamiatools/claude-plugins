---
name: paths
description: Converts file paths between Windows and Linux on WSL (C:\Users\x to /mnt/c/Users/x, and the \\wsl.localhost view of the Linux files), and explains where to keep a project. Use when a path, drive letter or backslash shows up, when git or a build is slow under /mnt/c, or when a Windows program needs a file that lives in Linux. Triggers on prompts like "convierte esta ruta de windows", "donde pongo el proyecto" or "esta lento en /mnt/c".
---

# Paths between Windows and Linux

## Convert with `wslpath`

It ships with WSL, no install:

| Want | Command | Example result |
|---|---|---|
| Windows path to Linux | `wslpath -u 'C:\Users\<user>'` | `/mnt/c/Users/<user>` |
| Linux path to Windows | `wslpath -w ~/proyecto` | `\\wsl.localhost\Debian\home\<user>\proyecto` |
| Windows path with forward slashes | `wslpath -m ~/proyecto` | `//wsl.localhost/Debian/home/<user>/proyecto` |

Quote Windows paths in single quotes (the backslashes are literal) and add `-a` for an absolute result. The distro name in `\\wsl.localhost\<name>` is `$WSL_DISTRO_NAME`.

## Where to keep a project

- **Inside the Linux filesystem (`~`)**: fast git, builds and file watchers, real permissions and symlinks. Default choice for everything built or run in WSL.
- **Under `/mnt/c` or `/mnt/d`**: goes through a network-style filesystem (9p). Git status, Gradle, Maven and `node_modules` are much slower, `chmod` may not stick and watchers can miss changes. Use it only for files that Windows programs must own.
- Windows programs reach the Linux files at `\\wsl.localhost\<distro>\home\<user>`: an editor or Explorer on Windows can open them there, so the project does not need to move to `C:`.

## Steps

1. Convert the path with `wslpath` and show the result; do not guess drive letters from memory (`mount | grep 9p` lists the mounted drives).
2. If the user's repo is under `/mnt/<drive>` and the work is slow or flaky, say so and recommend moving it: `git clone` again into `~`, or copy it, after the user confirms. Never move or delete the original without asking.
3. Before passing a Linux path to a Windows program, convert it with `wslpath -w`; the program does not understand `/home/...`.

## Notes

- Spaces and accents survive `wslpath`; keep the quotes in the next command.
- Case: `/mnt/c` is case-insensitive by default, the Linux filesystem is not: a repo with two files that differ only by case breaks on `/mnt/c`.
- Windows reserved names (`con`, `aux`, `nul`) and characters (`:` `?` `*`) in file names cannot be created under `/mnt/c`.
