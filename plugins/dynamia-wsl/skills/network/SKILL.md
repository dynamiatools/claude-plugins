---
name: network
description: Debugs networking between Windows and WSL 2 - a service in WSL that Windows or the LAN cannot reach, a Windows service that WSL cannot reach, localhost, ports, NAT versus mirrored mode, firewall, DNS and VPN problems. Use when a dev server, database or API is unreachable across the Windows and WSL boundary. Triggers on prompts like "no llego al puerto desde windows", "wsl no resuelve dns" or "localhost no funciona".
---

# Windows and WSL networking

Diagnose first (read-only), change config only after the user confirms.

## Steps

1. **Mode**: `wslinfo --networking-mode` prints `nat` (default) or `mirrored`. Older WSL without `wslinfo`: read `networkingMode` in `.wslconfig` (see `config`).
2. **Is the service listening, and on what?** In WSL: `ss -ltnp | grep :PORT`. Bound to `127.0.0.1` or `0.0.0.0` is reachable from Windows through `localhost` in both modes. Bound to a specific other address, it is not.
3. **Windows to WSL (service runs in WSL)**: open `http://localhost:PORT` in Windows. In NAT mode `localhostForwarding` (default true) maps it. If it fails: another Windows program already owns that port (`powershell.exe -NoProfile -Command "Get-NetTCPConnection -LocalPort PORT"`), or the server in WSL listens on IPv6 only.
4. **WSL to Windows (service runs on Windows)**:
   - NAT: the host is the default gateway, `ip route show default | awk '{print $3}'`; the Windows firewall must allow the port from the WSL network.
   - Mirrored: `localhost` is shared both ways.
5. **LAN to a service in WSL** (a phone or another PC):
   - NAT: Windows must forward the port, `netsh interface portproxy add v4tov4 listenport=PORT connectaddress=<WSL ip>` from an administrator prompt, plus a firewall rule. The WSL IP changes on restart, so this is fragile: recommend mirrored mode instead.
   - Mirrored: allow inbound traffic for the WSL VM in the Hyper-V firewall (`Set-NetFirewallHyperVVMSetting`, see Microsoft's WSL networking page, which has the exact VM creator id) and add a normal Windows firewall rule.
6. **DNS fails** (`ping 8.8.8.8` works, names do not): usually a VPN or a corporate resolver. `cat /etc/resolv.conf` shows the nameserver; `dnsTunneling` in `[wsl2]` of `.wslconfig` often fixes VPN cases, or set `generateResolvConf=false` in `/etc/wsl.conf` and write your own resolver. These are config changes: show them and ask.
7. **Switch to mirrored** (Windows 11 22H2 or newer): `[wsl2]` `networkingMode=mirrored` in `.wslconfig`, then `wsl.exe --shutdown`. That stops every running distro and what runs in them: ask before running it.
8. **Report** the mode, what listens where, what you changed, and what you did not test (for example reachability from another machine).

## Notes

- Docker or Podman inside WSL add their own bridge networks; a port published by a container shows in `ss` too.
- Admin-only steps (`netsh`, firewall) open a UAC prompt on the user's screen that you cannot answer: say so first.
- Do not open ports to the LAN without the user asking for it.
