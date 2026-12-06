"""Read-only detection for the container engines Docker, Podman and Kiri: what is installed, whether WSL 2 is there, which package manager can install.

Nothing here installs anything. Installing is done by the `containers` skill, one confirmed step at a time, because these tools
change the system (services, WSL, admin rights) and not only a folder in the user's home.
"""
from __future__ import annotations

import shutil
import subprocess
import sys

ENGINES = ("docker", "podman", "kiri")


def decode_wsl(raw: bytes) -> str:
    """wsl.exe prints UTF-16 (with NULs) when its output is captured; a Linux wsl or a test may give plain UTF-8."""
    if b"\x00" in raw:
        return raw.decode("utf-16-le", "replace").lstrip("\ufeff")
    return raw.decode("utf-8", "replace")


def parse_wsl_list(text: str) -> list[dict]:
    """Rows of `wsl -l -v`: name, state, version. The default distro has a leading '*'."""
    rows = []
    for line in text.splitlines()[1:]:
        parts = line.replace("*", " ", 1).split()
        if len(parts) >= 3 and parts[-1] in ("1", "2"):
            rows.append({"name": " ".join(parts[:-2]), "state": parts[-2], "version": int(parts[-1]), "default": line.lstrip().startswith("*")})
    return rows


def _run(cmd: list[str], timeout: int = 15) -> bytes:
    try:
        r = subprocess.run(cmd, capture_output=True, timeout=timeout, stdin=subprocess.DEVNULL)
        return r.stdout if r.returncode == 0 else b""
    except (OSError, subprocess.SubprocessError):
        return b""


def engine_version(name: str) -> str | None:
    if not shutil.which(name):
        return None
    out = _run([name, "--version"]).decode("utf-8", "replace").strip()
    return out.splitlines()[0] if out else "found, no version"


def detect() -> list[str]:
    lines = [f"{n:<8} " + (engine_version(n) or "not installed") for n in ENGINES]
    if sys.platform == "win32":
        wsl = shutil.which("wsl")
        distros = parse_wsl_list(decode_wsl(_run(["wsl", "-l", "-v"]))) if wsl else []
        lines.append("wsl      " + ("; ".join(f"{d['name']} (WSL {d['version']}, {d['state']}{', default' if d['default'] else ''})" for d in distros)
                                   if distros else "no distribution (WSL missing, or installed without a distro)"))
        lines.append("winget   " + ("available" if shutil.which("winget") else "not available"))
    else:
        lines.append("packages " + (", ".join(m for m in ("apt-get", "dnf", "zypper", "brew") if shutil.which(m)) or "no known package manager"))
    return lines
