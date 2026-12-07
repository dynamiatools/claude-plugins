---
name: screenshot
description: Captures one specific Windows window to a PNG from WSL, or saves the image the user copied with Win+Shift+S, so Claude can read it. Use when the user wants Claude to see an app, error dialog or UI on the Windows side, or says "mira esta ventana". Triggers on prompts like "captura la ventana de X", "mira mi pantalla" or "te paso un pantallazo".
---

# Screenshot of a Windows window

A screenshot can show passwords, mail and private data, and the image goes into Claude's context. So: **one window, only when asked, confirmed each time**. Never capture the whole screen, never loop, never keep images longer than needed.

## Choose the way

1. **The user copies it** (preferred, most private): they press `Win+Shift+S`, select the area, and say it is ready. They choose what Claude sees. Save it with `clipboard-image.ps1` (below).
2. **Claude captures a named window**: only when the user names the window or app. Use `capture-window.ps1`.

## Run the scripts

Both live next to this file. Windows PowerShell blocks `.ps1` files by default, so run them with a process-only bypass (it changes no setting and applies to that one call; use it only for this plugin's own scripts, never for a downloaded one) and tell the user once:

```sh
S="$(wslpath -w "${CLAUDE_PLUGIN_ROOT}/skills/screenshot")"
OUT='C:\Users\<user>\claude-shots'     # %USERPROFILE%: cmd.exe /c "echo %USERPROFILE%"
cd /mnt/c
# the user copied an image:
powershell.exe -NoProfile -ExecutionPolicy Bypass -File "$S\clipboard-image.ps1" -Out "$OUT\clip.png" | tr -d '\r'
# a named window (the title only needs to contain the text):
powershell.exe -NoProfile -ExecutionPolicy Bypass -File "$S\capture-window.ps1" -Title 'Notepad' -Out "$OUT\win.png" | tr -d '\r'
```

Then read the PNG with the Read tool at `/mnt/c/Users/<user>/claude-shots/win.png`.

## Steps

1. Say which window you will capture and why; wait for a yes.
2. Run the script. Exit codes of `capture-window.ps1`: `2` no window matches, `3` several match (ask which; `-List` prints the process and title of every window, so use it only if the user asked, since titles reveal what is open), `4` the window is minimized (ask the user to restore it; do not restore it yourself), `5` capture failed. `clipboard-image.ps1` exits `2` when the clipboard has no image.
3. Read the image, answer what the user asked, and **delete the file** afterwards (`rm`) unless the user wants to keep it. Remove the folder if it is empty.
4. Report what you captured, and that you deleted it.

## Limits

- Minimized windows cannot be captured; hardware-accelerated content (video, some games, some browsers) may come out black: use `win+shift+s` instead.
- The capture is in real pixels (the script marks itself DPI aware), so a high-DPI screen gives a large PNG.
- The clipboard script reads whatever image is in the clipboard, so ask the user to copy right before. It can be an old image: check the size and, if in doubt, ask.
- Tested: the window capture (a console window the test opened and closed itself), the Microsoft Store window, the no-match error and the clipboard script with a real copied image. Not tested: high-DPI screens and video windows.
