# dynamia-toolchain

Download, check and switch the tools a project needs, from one place and without a version manager: **JDKs of any distribution, Node.js (with npm), Maven, Gradle, Go, Rust (cargo) and the Android SDK**, and it guides the install of **Docker, Podman and Kiri**.

Everything comes from the tool's official site and is installed only when the checksum that site publishes matches. Nothing edits your shell files or your own `~/.cargo`, `~/.nvm` and similar folders.

## Install

```
/plugin marketplace add dynamiatools/claude-plugins
/plugin install dynamia-toolchain@dynamia-tools
```

## Skills

| Skill | What it does |
|---|---|
| `/dynamia-toolchain:jdk` | Any JDK (Temurin, Corretto, Zulu, GraalVM, Liberica, Microsoft...) through the Foojay Disco API, into `~/.jdks` |
| `/dynamia-toolchain:node` | Node.js and npm from nodejs.org; pnpm and yarn through corepack |
| `/dynamia-toolchain:maven` | Apache Maven |
| `/dynamia-toolchain:gradle` | Gradle |
| `/dynamia-toolchain:go` | Go |
| `/dynamia-toolchain:rust` | cargo and rustc through the official `rustup-init`, in a folder of their own |
| `/dynamia-toolchain:containers` | Docker, Podman or Kiri on Windows or inside WSL 2 (and Linux, macOS): detects what exists, asks where to install it, and confirms every step that changes the system |
| `/dynamia-toolchain:wsl` | WSL 2 on Windows: checks virtualization and distributions, installs WSL (UAC prompt, restart), a distro such as Ubuntu, WSL 2 as default and systemd, confirming each step |
| `/dynamia-toolchain:android` | Android SDK command-line tools, then the packages you need; the user accepts the licenses |

## Where things go

- **Home** (default): `~/.jdks` for JDKs (IntelliJ IDEA finds them there) and `~/.toolchains/<tool>` for the rest.
- **The repo**, when you ask (`--project`): `<repo>/.jdks` or `<repo>/.toolchains/<tool>`, and the folder is added to `.gitignore` (`--no-ignore` skips that).
- Any other folder with `--where /path`.

## The script

```
python3 bin/toolchain tools
python3 bin/toolchain jdk available
python3 bin/toolchain jdk install temurin 21           # a major, "lts" or a full version
python3 bin/toolchain node install lts --project
python3 bin/toolchain go list
python3 bin/toolchain wsl status                       # Windows: is WSL 2 ready and what is next (read-only); `wsl online` lists distros
python3 bin/toolchain containers detect                # Docker, Podman, Kiri, WSL 2 and winget: read-only
eval "$(python3 bin/toolchain jdk env temurin-21.0.5)"  # load it into your shell (env --unload undoes it); in PowerShell: ... env NAME --shell powershell | Invoke-Expression
python3 bin/toolchain maven run maven-3.9.9 -- mvn -v   # or just for one command
python3 bin/toolchain android sdk 'platform-tools' 'platforms;android-35'
```

Claude Code starts a fresh shell for every command, so for its own commands use `run` (nest it to combine tools: `jdk run NAME -- python3 bin/toolchain maven run NAME -- mvn -v`) and give you the `env` line for your terminal.

## WSL 2

On Windows the `wsl` skill runs `wsl status` (installed? virtualization on? which distributions, WSL 1 or 2, systemd?) and then walks the missing steps: `wsl --install --no-distribution` through a UAC prompt (then you restart), `wsl --update`, WSL 2 as default, a distribution you choose from `wsl online`, systemd in `/etc/wsl.conf`. It never restarts Windows, never deletes a distribution without an explicit yes, and leaves the Linux username and password to you.

## Containers

Docker, Podman and Kiri are not a folder in your home: they install services, can need WSL 2 and administrator rights. The `containers` skill never installs by itself: it runs `containers detect`, asks which engine and, on Windows, whether it goes in **Windows** or inside a **WSL 2** distribution, shows the exact commands (`winget`, the distro's package manager or the official script, saved and shown before it runs) and runs them one at a time after you say yes. Kiri is beta and its Windows installer was not downloadable yet when this was written.

## Notes

- Standard library Python, written for 3.9 or newer (tested on 3.15). Linux, macOS and Windows, x64 and arm64.
- **Windows:** archives are the official `.zip` builds; Maven, Gradle and the Android SDK run through their `.cmd` and `.bat` scripts. `env` prints PowerShell lines by default (`--shell sh` in Git Bash, with `/c/Users/...` paths): `python bin/toolchain jdk env NAME | Invoke-Expression`. `rust install` runs `rustup-init.exe`, and Rust on Windows needs the Visual Studio C++ Build Tools to link. Use `python` or `py -3` when `python3` is not on the PATH.
- The Android repository publishes only a sha1 checksum; that is what is checked. `sdkmanager` is deprecated by Google in favour of a newer `android` command in the same folder, but still works.
- No hooks, no network use except the downloads you ask for. The base URL of each site can be overridden with `TOOLCHAIN_*_URL` variables (the tests use this to run offline).
- `rust install` runs the downloaded `rustup-init` (after its checksum matches), with its own `CARGO_HOME` and `RUSTUP_HOME`.
