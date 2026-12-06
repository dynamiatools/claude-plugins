"""Read-only checks for WSL 2 (Windows only): is it installed, can this PC run it, which distributions exist, and what the next step is.

Nothing here installs or changes anything. The `wsl` skill does that, one confirmed step at a time: installing WSL needs an
administrator prompt and a restart, and a distribution is a download of hundreds of MB.
"""
from __future__ import annotations

import re
import subprocess
import sys

from containers import _run, decode_wsl, parse_wsl_list


def powershell(script: str, timeout: int = 20) -> str:
    try:
        r = subprocess.run(["powershell", "-NoProfile", "-NonInteractive", "-Command", script], capture_output=True, timeout=timeout, stdin=subprocess.DEVNULL)
    except (OSError, subprocess.SubprocessError):
        return ""
    return r.stdout.decode("utf-8", "replace").strip() if r.returncode == 0 else ""


def parse_online(text: str) -> list[dict]:
    """Rows of `wsl -l -o` as (name, friendly name). The header says NAME or NOMBRE depending on the Windows language, so it is found by its first word."""
    rows, seen_header = [], False
    for line in text.splitlines():
        parts = re.split(r"\s{2,}", line.strip())
        if not seen_header:
            seen_header = len(parts) >= 2 and parts[0].upper() in ("NAME", "NOMBRE", "NOM", "NAMN")
            continue
        if len(parts) >= 2 and re.match(r"^[A-Za-z0-9][A-Za-z0-9._-]*$", parts[0]):
            rows.append({"name": parts[0], "friendly": parts[1]})
    return rows


def systemd_enabled(distro: str) -> bool | None:
    """True if /etc/wsl.conf of the distribution turns systemd on; None when it cannot be read (the distro is not set up yet)."""
    out = _run(["wsl", "-d", distro, "-u", "root", "--", "cat", "/etc/wsl.conf"], timeout=60)
    if not out:
        return None
    text = out.decode("utf-8", "replace")
    return bool(re.search(r"(?im)^\s*systemd\s*=\s*true\s*$", text))


def state() -> dict:
    installed = bool(_run(["wsl", "--version"]))
    info = {"installed": installed, "version": "", "distros": [], "virtualization": None, "hypervisor": None, "admin": None}
    if installed:
        raw = decode_wsl(_run(["wsl", "--version"]))
        info["version"] = next((ln.split(":", 1)[1].strip() for ln in raw.splitlines() if ":" in ln), "")
        info["distros"] = parse_wsl_list(decode_wsl(_run(["wsl", "-l", "-v"])))
    virt = powershell("(Get-CimInstance Win32_Processor | Select-Object -First 1).VirtualizationFirmwareEnabled")
    info["virtualization"] = {"True": True, "False": False}.get(virt)
    hyper = powershell("(Get-CimInstance Win32_ComputerSystem).HypervisorPresent")
    info["hypervisor"] = {"True": True, "False": False}.get(hyper)
    admin = powershell("[Security.Principal.WindowsPrincipal]::new([Security.Principal.WindowsIdentity]::GetCurrent()).IsInRole('Administrator')")
    info["admin"] = {"True": True, "False": False}.get(admin)
    return info


def next_steps(info: dict) -> list[str]:
    """What to do now, in order. Each line is advice for the skill: nothing here has run."""
    steps = []
    if info["virtualization"] is False and not info["hypervisor"]:
        steps.append("enable virtualization (Intel VT-x or AMD-V / SVM) in the BIOS or UEFI: WSL 2 cannot start without it")
    if not info["installed"]:
        steps.append("install WSL without a distribution (administrator prompt, then restart Windows): wsl --install --no-distribution")
        return steps
    if not info["distros"]:
        steps.append("install a distribution: see `toolchain wsl online`, then wsl --install -d NAME --no-launch")
    for d in info["distros"]:
        if d["version"] == 1:
            steps.append(f"convert {d['name']} to WSL 2: wsl --set-version {d['name']} 2")
    return steps


def report() -> list[str]:
    if sys.platform != "win32":
        return ["WSL exists only on Windows: nothing to check on this system"]
    info = state()
    yn = {True: "yes", False: "no", None: "unknown"}
    lines = [f"wsl         {'installed ' + info['version'] if info['installed'] else 'not installed'}",
             f"virtualization  firmware {yn[info['virtualization']]}, hypervisor running {yn[info['hypervisor']]}",
             f"administrator   {yn[info['admin']]}"]
    for d in info["distros"]:
        sd = systemd_enabled(d["name"]) if d["state"] == "Running" else None
        lines.append(f"distro      {d['name']} (WSL {d['version']}, {d['state']}{', default' if d['default'] else ''}"
                     f"{', systemd ' + yn[sd] if d['state'] == 'Running' else ''})")
    if not info["distros"] and info["installed"]:
        lines.append("distro      none")
    steps = next_steps(info)
    lines += [f"next        {s}" for s in steps] or ["next        nothing: WSL 2 is ready"]
    return lines


def online() -> list[str]:
    if sys.platform != "win32":
        return ["WSL exists only on Windows"]
    text = decode_wsl(_run(["wsl", "-l", "-o"], timeout=60))
    rows = parse_online(text)
    if not rows:
        return ["could not read the list: WSL is not installed yet, or there is no network (try: wsl --list --online)"]
    return [f"{r['name']:<28} {r['friendly']}" for r in rows]
