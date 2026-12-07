# dynamia-wsl

Daily work between Windows and Linux on WSL 2. Every skill checks first (read-only) and asks before it changes a config file, restarts WSL or touches the other side. No hooks, no scripts: only the commands WSL and Windows already ship, each one checked on a real WSL 2 machine.

Installing WSL itself (admin prompt, restart, first distro) is a different job: if `dynamia-toolchain` is installed, use `/dynamia-toolchain:wsl`; otherwise `/plugin install dynamia-toolchain@dynamia-tools`.

## Install

```
/plugin install dynamia-wsl --marketplace dynamiatools/claude-plugins
```

## Skills

| Skill | Use it when |
|---|---|
| `/dynamia-wsl:doctor` | Something is slow or odd and you want the facts: distro, WSL version, systemd, interop, network mode, mounts, memory, disk, config files. Read-only |
| `/dynamia-wsl:paths` | A `C:\...` or `\\wsl.localhost\...` path shows up (`wslpath`), or you wonder where to keep a project (`~` versus `/mnt/c`) |
| `/dynamia-wsl:open` | Open a folder, file or URL in Windows, or copy to and read from the Windows clipboard |
| `/dynamia-wsl:interop` | Run `.exe` programs from Linux, `wsl.exe` from Windows, share variables with `WSLENV`, fix garbled output and quoting |
| `/dynamia-wsl:line-endings` | `^M` in scripts, git showing every line changed, `.gitattributes`, lost executable bits |
| `/dynamia-wsl:network` | A port is unreachable across Windows and WSL, NAT versus mirrored mode, firewall, DNS and VPN |
| `/dynamia-wsl:config` | `.wslconfig` and `/etc/wsl.conf` (memory, processors, systemd, automount), `wsl --shutdown`, disk space |
| `/dynamia-wsl:browser` | Open, read or test a page in your Windows browser from WSL, through the Windows install of Claude Code and Claude in Chrome (which does not run inside WSL) |
| `/dynamia-wsl:credentials` | Git Credential Manager, SSH keys and agent, key permissions, tokens such as the Maven `settings.xml` |

## Safety

- `wsl.exe --shutdown` stops every distro and what runs in them: always asked first.
- Admin-only steps (firewall, `netsh`) open a UAC prompt on your screen that Claude cannot answer.
- Secrets are never printed or copied between the two sides unless you ask.

MIT licensed.
