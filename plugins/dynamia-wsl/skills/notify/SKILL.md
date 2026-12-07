---
name: notify
description: Shows a Windows toast notification from WSL when a long task ends or needs the user, so they can work in another window. Use when the user asks to be told when a build, test run, download or deploy finishes, or when Claude is waiting on a decision. Triggers on prompts like "avisame cuando termine", "notificame en windows" or "me avisas al terminar el build".
---

# Windows notification

Only when the user asked to be notified, or agreed when you offered. One toast per finished task, never for each step.

## Send one

`toast.ps1` sits next to this file. Windows PowerShell blocks `.ps1` files by default, so it runs with a process-only bypass (no setting changes; only for this plugin's own scripts):

```sh
cd /mnt/c && powershell.exe -NoProfile -ExecutionPolicy Bypass \
  -File "$(wslpath -w "${CLAUDE_PLUGIN_ROOT}/skills/notify/toast.ps1")" \
  -Title 'Build' -Message 'gradle build OK (2m 10s)' | tr -d '\r'
```

It prints `shown` when Windows accepted the toast. Title and message are XML-escaped by the script, so `<`, `&` and quotes are safe.

## Notify when a command ends

Chain it, keeping the command's own exit code in the message:

```sh
./gradlew build; rc=$?; cd /mnt/c && powershell.exe -NoProfile -ExecutionPolicy Bypass \
  -File "$T" -Title 'gradlew build' -Message "exit $rc" | tr -d '\r'
```

For a long run in the background, put this at the end of the same shell command so the toast fires when it really ends, and say what you will report on.

## Notes

- Keep the text short and free of secrets, tokens, customer data and file contents: toasts show on the lock screen and stay in the notification center.
- It reports `shown` even when Focus assist or Do Not Disturb hides the toast. Say "sent", not "you will see it".
- The toast is attributed to Windows PowerShell (an always registered app id), so no app needs installing.
- Tested here: the script returned `shown` with special characters in the text; I could not see the toast myself.
