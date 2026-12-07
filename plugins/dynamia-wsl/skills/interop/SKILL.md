---
name: interop
description: Runs Windows programs from the WSL shell and Linux programs from Windows, shares environment variables with WSLENV, and fixes the usual problems (program not found, garbled output, CRLF, quoting, UNC warning, interop disabled). Use when a .exe must run from Linux, git.exe or code is wanted inside WSL, or interop breaks. Triggers on prompts like "ejecuta powershell desde wsl", "no encuentra el .exe" or "wsl.exe sale con caracteres raros".
---

# WSL interop

## Run Windows programs from Linux

- Call them by name with the extension: `explorer.exe`, `powershell.exe -NoProfile -Command ...`, `cmd.exe /c ...`, `git.exe`, `ssh.exe`. They are found because the Windows `PATH` is appended to the Linux one (`[interop] appendWindowsPath`, default true).
- Pass files as Windows paths: `tool.exe "$(wslpath -w file)"`. The program does not understand `/home/...`.
- Not found: check `command -v name.exe`, then `cat /proc/sys/fs/binfmt_misc/WSLInterop*` (first line `enabled`) and `/etc/wsl.conf` for `[interop]` `enabled=false` or `appendWindowsPath=false`. Fix that file only after the user confirms; it takes effect after `wsl.exe --shutdown`, which stops every distro: ask first (see `config`).

## Output and quoting

- Output from Windows programs has CRLF: pipe through `tr -d '\r'`. `wsl.exe` output is UTF-16: use `tr -d '\0\r'`.
- A `cmd.exe` started from a Linux folder warns that UNC paths are not supported and runs from `C:\Windows`. Send stderr to `/dev/null` or `cd /mnt/c` first.
- Nested quoting breaks easily: for anything longer than one command put the script in a `.ps1` file and run `powershell.exe -NoProfile -File "$(wslpath -w script.ps1)"`.
- Exit codes pass through, but `explorer.exe` returns 1 on success.

## Share variables

`WSLENV` lists variables that cross the boundary, separated by `:`, each with flags: `/p` converts a path, `/l` a list of paths, `/u` only when going Windows to Linux, `/w` only the other way. Example: `export WSLENV=MY_DIR/p:$WSLENV` makes `MY_DIR` appear to Windows programs as a Windows path. Put it in the user's shell profile only if they ask.

## Run Linux from Windows

`wsl.exe -d <distro> -- <command>` runs a command in the distro; `wsl.exe --cd ~ -- ls` starts in a folder. Use `-u root` only when needed and say so.

## Notes

- A slow `powershell.exe` is normal (about a second per call); batch work into one call.
- Windows tools see the Linux files through `\\wsl.localhost\<distro>`; some tools refuse UNC paths. Copy the file to `/mnt/c/...` in that case, with the user's consent, and delete the copy after.
