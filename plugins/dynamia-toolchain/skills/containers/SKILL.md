---
name: containers
description: Checks and installs a container engine - Docker, Podman or Kiri - on Windows or inside WSL 2 (and on Linux and macOS), asking first where to install it and confirming every step that changes the system. Use when docker, podman or kiri is missing, or the user asks to install a container runtime or to set up containers on Windows. Triggers on "instala docker", "necesito podman", "instala kiri".
---

# Docker, Podman and Kiri

These are not a zip in the user's home like the other tools: they install services, may need WSL 2 and administrator rights, and change the system. So this skill **detects, asks, and runs one confirmed step at a time**. Never install anything the user did not approve in this conversation, and never run a downloaded script before showing what it is.

## Steps

1. **Detect** (read-only): `python3 ${CLAUDE_PLUGIN_ROOT}/bin/toolchain containers detect`. It lists Docker, Podman and Kiri with their versions, the WSL distributions and their WSL version (Windows), `winget` or the Linux package manager. If one is installed, say so and stop unless the user wants another.
2. **Ask which engine** when the user did not say. All three serve the Docker API, so `docker` commands work with any of them. Docker Desktop has a paid license for larger companies; Podman is daemonless and rootless; Kiri is a beta engine (see below).
3. **Windows only: ask where**, with one question: *Windows* (a Windows app, the engine runs inside WSL 2 behind it) or *inside a WSL 2 distribution* (Linux packages, `docker` runs in that distro). If WSL 2 or a distribution is missing, use the `wsl` skill first (`/dynamia-toolchain:wsl`: it checks, asks, and needs an administrator prompt and a restart) and ask before anything else.
4. **Show the exact commands for that case, then ask to run them.** After a yes, run them one by one, stop on the first error and report it. Commands that need `sudo` or an administrator prompt cannot be answered here: give the line and ask the user to run it with `! <command>`.
5. **Verify**: `docker --version`, then `docker run --rm hello-world` (`podman run --rm hello-world` for Podman). Report the output; if you could not run it, say so.

## Commands by case

| Engine | Windows | Inside WSL 2 (Ubuntu or Debian), Linux |
|---|---|---|
| Docker | `winget install -e --id Docker.DockerDesktop` (needs WSL 2; administrator prompt; restart) | Docker's convenience script, `curl -fsSL https://get.docker.com -o get-docker.sh`, show it, then `sudo sh get-docker.sh` and `sudo usermod -aG docker $USER`. Needs systemd in WSL: `systemd=true` under `[boot]` in `/etc/wsl.conf`, then `wsl --shutdown` |
| Podman | `winget install -e --id RedHat.Podman`, then `podman machine init` and `podman machine start` (the machine is a WSL 2 distro); `RedHat.Podman-Desktop` is the optional UI | `sudo apt-get update && sudo apt-get install -y podman` (`dnf install podman` on Fedora) |
| Kiri | The Windows installer (`.msi`, per user) was announced but not downloadable when this skill was written: check https://runkiri.com/windows/ and tell the user if it is still "coming soon". It sets up WSL 2 on first run | Official script `curl -fsSL https://runkiri.com/install.sh -o install-kiri.sh`, show it, then `bash install-kiri.sh`; then `sudo usermod -aG kiri $USER` and log in again. It runs as the systemd service `kiri.service`, so systemd must be on in WSL |

Kiri is **beta**, does not publish a license on its site and its Windows installers are not code-signed yet: say so before recommending it for work machines. Facts above came from runkiri.com; check the page again if the user relies on a detail.

## Notes

- Two engines on the same machine can fight over the Docker socket (`/var/run/docker.sock`, the Windows pipe). Say so when another one is already installed, and do not remove the other without asking.
- Docker Desktop and Podman can also be installed with `choco` or from their sites: use `winget` first, it is the one that `detect` checks for.
- On Windows `python3` may be missing: use `python` or `py -3`.
- Report what was run, what was verified, and what the user still has to do (restart, log out and in, accept a license).
