---
name: credentials
description: Shares or separates git credentials, SSH keys and tokens between Windows and WSL - Git Credential Manager from WSL, Windows OpenSSH agent, key file permissions, and where to keep PATs such as the Maven settings.xml. Use when git asks for a password again in WSL, ssh refuses a key, or a token has to live on both sides. Triggers on prompts like "git me pide la clave en wsl", "usa las credenciales de windows" or "permisos de la llave ssh".
---

# Credentials across Windows and WSL

Never print a token or key; show only where it lives and its permissions. Never copy secrets between the two sides without the user asking.

## Git over https

- Reuse the Windows Git Credential Manager from WSL, if Git for Windows is installed: `git config --global credential.helper "/mnt/c/Program\ Files/Git/mingw64/bin/git-credential-manager.exe"`. Check the file exists first (`ls "/mnt/c/Program Files/Git/mingw64/bin/" | grep -i credential`); the path differs between versions.
- Without Windows Git, log in once inside WSL: `gh auth login` and `gh auth setup-git`, or `git config --global credential.helper store` (a plain-text file: say so).

## SSH

- Keys belong in `~/.ssh` of the Linux filesystem, `chmod 700 ~/.ssh` and `chmod 600` on private keys. Under `/mnt/c` the permissions are not enforced and ssh refuses the key ("UNPROTECTED PRIVATE KEY FILE").
- To use the keys and agent of Windows OpenSSH instead of copying them: `git config --global core.sshCommand ssh.exe` makes git call the Windows ssh. For plain `ssh` use an alias to `ssh.exe`. Needs the Windows `ssh-agent` service running; do not start services without asking.
- Generate a fresh key for WSL (`ssh-keygen -t ed25519`) rather than copying the Windows private key, and add the public key where it is needed.

## Package registry tokens

- Maven: `~/.m2/settings.xml` with `chmod 600` (the `github` and `dynamia-tools` server ids for GitHub Packages). Gradle can read the same file.
- npm: `~/.npmrc` with `chmod 600`. Environment variables for CI-style tokens go in the shell profile only when the user asks.
- A Windows build and a WSL build do not share these files: each side has its own `%USERPROFILE%\.m2` and `~/.m2`.

## Steps

1. Say which side asks for the credential and which helper or agent is configured: `git config --show-origin --get-all credential.helper`, `ls -l ~/.ssh`, `ssh-add -l`.
2. Propose the smallest change above and show the exact command; run it after the user agrees.
3. Verify without leaking: `git ls-remote <url> | head -1`, `ssh -T git@github.com`. Report the result and anything not tested.
