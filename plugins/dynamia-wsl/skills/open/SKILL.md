---
name: open
description: Opens a folder, file or URL in Windows from the Linux shell and moves text through the Windows clipboard on WSL, with explorer.exe, powershell.exe and clip.exe. Use when the user wants to see a file, report or page in a Windows app, copy output to the clipboard, or read what they copied. Triggers on prompts like "abrelo en windows", "copialo al portapapeles" or "abre esta carpeta en el explorador".
---

# Open things in Windows, use the clipboard

All of this uses Windows programs that WSL can run by name (interop). If `explorer.exe` is not found, use the `interop` skill if installed, or check `/etc/wsl.conf` `[interop]`.

## Open

- **Folder in Explorer**: `explorer.exe .` opens the current folder; for another one `explorer.exe "$(wslpath -w /path)"`. Explorer returns exit code 1 even when it worked: do not treat that as a failure.
- **File with its Windows program** (PDF, HTML report, image): `explorer.exe "$(wslpath -w /path/file.pdf)"`, or `powershell.exe -NoProfile -Command Start-Process "'$(wslpath -w /path/file.pdf)'"`.
- **URL in the Windows browser**: `powershell.exe -NoProfile -Command Start-Process 'https://example.com'`. If the `wslu` package is installed, `wslview URL` does the same; check with `command -v wslview` and do not install it unasked.
- **Edit a file in a Windows editor without blocking** (Notepad, VS Code, any program that stays open):
  ```sh
  cd /mnt/c && P="$(wslpath -w /path/file)" && powershell.exe -NoProfile -Command \
    "Start-Process -FilePath notepad.exe -ArgumentList ('\"' + '$P' + '\"')" >/dev/null 2>&1 </dev/null
  ```
  It returns in about a second. Calling `notepad.exe "$path"` directly **waits until the window is closed**, and so does `cmd.exe /c start "" notepad.exe ...` (both tested: the Claude session stayed blocked until the user closed the file). Never use those two. `explorer.exe` and `Start-Process` return at once. If a program still blocks, run the command with the Bash tool's background option instead of waiting for it.
- **Select a file in Explorer**: `explorer.exe /select,"$(wslpath -w /path/file)"`.

## Clipboard

- **Copy**: `printf '%s' "$text" | clip.exe`. Check accents and non-ASCII characters after pasting; if they come out garbled, use `powershell.exe -NoProfile -Command Set-Clipboard -Value 'text'` instead.
- **Paste into the shell**: `powershell.exe -NoProfile -Command Get-Clipboard | tr -d '\r'`.
- The clipboard is the user's: copy only when asked, and say what you copied.

## Notes

- `powershell.exe` takes about a second to start; prefer `explorer.exe` and `clip.exe` for plain opening and copying.
- Quote every converted path: it may contain spaces.
- Do not open untrusted files or URLs on the user's behalf without saying so.
