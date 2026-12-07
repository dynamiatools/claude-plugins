---
name: processes
description: Inspects Windows processes from WSL - who holds a port, what uses memory, how much RAM WSL takes - and ends a process only after explicit confirmation. Use when a port is busy on Windows, the PC is slow, vmmemWSL is big, or a Windows program must be closed. Triggers on prompts like "quien usa el puerto en windows", "que consume la memoria" or "cierra ese proceso".
---

# Windows processes from WSL

Read first, end processes only when the user says which one.

## Look (read-only)

Run through `powershell.exe -NoProfile -Command "..."` from `/mnt/c`, and pipe through `tr -d '\r'`.

- **Who holds a port**: `$c = Get-NetTCPConnection -LocalPort PORT -ErrorAction SilentlyContinue; $c | ForEach-Object { '{0} {1}' -f $_.State, (Get-Process -Id $_.OwningProcess).ProcessName }`. Checked here for a listening port; it resolved to its process name.
- **Top memory**: `Get-Process | Sort-Object WS -Descending | Select-Object -First 10 Name,Id,@{n='MB';e={[int]($_.WS/1MB)}}`.
- **How much RAM WSL takes**: the process `vmmemWSL` (about 1.7 GB on this machine, idle). To lower it, see `config` (`memory`, `autoMemoryReclaim`), not by killing it.
- **Linux side**: `ps aux --sort=-%mem | head`, `ss -ltnp` (see `network`).

## End a process

1. Show name, PID, and what it is (window title, owner), and ask for a clear yes naming that process.
2. `powershell.exe -NoProfile -Command "Stop-Process -Id PID"` (a normal close request first; `-Force` only if it ignores it and the user agrees). `taskkill.exe /PID PID` is the same.
3. Check it is gone with `Get-Process -Id PID` and report.

## Never, without an explicit request naming it

- `vmmemWSL`, `vmmem`, `wslservice`, `wslhost`, `wsl`: ending these stops WSL and every session in it, including this one.
- System processes (`services`, `svchost`, `lsass`, `csrss`, `winlogon`, `System`), `explorer`, antivirus (`MsMpEng`), and anything you did not see the user ask about.
- Many processes by name pattern (`Stop-Process -Name ...` kills all of them); use PIDs.
- Processes of other users or services you do not understand.

## Report

The facts you read, what you ended (name and PID) and whether it is gone, and what you left alone.
