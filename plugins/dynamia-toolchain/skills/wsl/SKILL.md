---
name: wsl
description: Checks, installs and sets up WSL 2 on Windows - the feature itself, a Linux distribution such as Ubuntu, WSL 2 as the default, systemd, updates - confirming every step that changes the system. Use when wsl is missing or broken, a distro must be installed, a distro is still on WSL 1, or Docker or Podman needs WSL 2. Triggers on "instala wsl", "instala ubuntu en windows", "wsl 2".
---

# WSL 2 on Windows

WSL 2 is Windows software: installing it needs an **administrator prompt and a restart**, and a distribution is a download of hundreds of MB. So this skill **checks first, then runs one confirmed step at a time**. Never install, convert, restart or delete anything the user did not approve in this conversation. Windows only; on Linux or macOS say that WSL does not apply.

## Steps

1. **Check** (read-only): `python3 ${CLAUDE_PLUGIN_ROOT}/bin/toolchain wsl status`. It says whether WSL is installed, if virtualization is on, whether this shell is an administrator, each distribution with its WSL version, state and systemd, and a `next` line with what is missing. If it says `nothing: WSL 2 is ready`, stop and report it.
2. **Virtualization off** (`firmware no` and `hypervisor running no`): WSL 2 cannot start. Tell the user to enable Intel VT-x or AMD-V (SVM) in the BIOS or UEFI. Nothing else can be done from here.
3. **Install WSL**, when it is not installed. Show the command and ask. It needs elevation, which this shell does not have, so it opens a Windows UAC prompt that the user must accept:
   `powershell -NoProfile -Command "Start-Process wsl.exe -ArgumentList '--install','--no-distribution' -Verb RunAs -Wait"`
   Then **tell the user to restart Windows**. Do not restart it yourself. After the restart run the check again.
4. **Update and default version** (after the restart, no admin needed): `wsl --update`, then `wsl --set-default-version 2`.
5. **Install a distribution.** Show the choices with `python3 ${CLAUDE_PLUGIN_ROOT}/bin/toolchain wsl online` and recommend Ubuntu (`Ubuntu` or `Ubuntu-24.04`) unless the user prefers another. Ask which one, then run `wsl --install -d NAME --no-launch`. It downloads the image; say so first.
6. **First launch and Linux user.** The first start asks for a username and a password, which only the user may type: ask them to run `! wsl -d NAME` and answer there, then `exit`. If they want no user, `wsl -d NAME -u root` works but is not recommended: say it before using it.
7. **systemd** (needed for Docker Engine, Podman services and Kiri inside WSL), only if the user wants it or the next step needs it. Show the change and ask: append `[boot]` and `systemd=true` to `/etc/wsl.conf` of that distro (check first with `wsl -d NAME -u root -- cat /etc/wsl.conf` that it is not already there). It takes effect after `wsl --shutdown`, which **stops every running distribution and anything running in them**: ask before running it.
8. **Verify**: `wsl -l -v` (the distro shows VERSION 2), `wsl -d NAME -- uname -r`, and the `status` check again. Report the output.

## Other cases

- A distribution on **WSL 1**: `wsl --set-version NAME 2` (can take minutes, keeps the data); ask first.
- **Remove** a distribution: `wsl --unregister NAME` **deletes its whole disk and all files in it**. Only on an explicit request, after showing its name and asking for a clear yes. Never as a way to "fix" something.
- **Docker, Podman or Kiri** inside the distro: use the `containers` skill once `status` is ready.

## Notes

- wsl.exe prints UTF-16 when captured: the script already decodes it. If you read its output yourself, expect NUL characters.
- In Git Bash, arguments such as `/c` are rewritten: set `MSYS_NO_PATHCONV=1` before `wsl` commands that carry Linux paths.
- Commands that need an administrator prompt cannot be answered from here: the UAC window appears on the user's screen. Say so before running them.
- Report what was run, what was verified, and what the user still has to do (restart, accept the UAC prompt, create the Linux user).
