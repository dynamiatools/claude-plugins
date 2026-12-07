---
name: usb
description: Attaches a USB device (Android phone, serial adapter, card reader, token) from Windows to WSL 2 with usbipd-win, and detaches it again. Use when a USB device must be visible inside WSL, for example adb, flashing, serial consoles or hardware tests. Triggers on prompts like "conecta mi telefono a wsl", "no veo el usb en wsl" or "usa adb desde wsl".
---

# USB devices in WSL 2

WSL 2 does not see USB devices by default. `usbipd-win` shares them from Windows. While a device is attached to WSL it **disappears from Windows** until detached: say that before attaching.

## Check (read-only)

1. Installed? `cmd.exe /c "where usbipd" 2>/dev/null | tr -d '\r'` (it is not part of Windows: if missing, nothing below works yet). If missing, show the install and ask: from an administrator terminal on Windows, `winget install --interactive --exact dorssel.usbipd-win`, then restart the terminal. Needs a UAC prompt on the user's screen.
2. Kernel support: WSL 2 kernel 5.10.60.1 or newer (`uname -r`).
3. List devices: `usbipd.exe list` shows BUSID, VID:PID, name and state (`Not shared`, `Shared`, `Attached`).

## Attach and detach

- **Share once** (admin prompt, the user accepts it): `usbipd.exe bind --busid 4-4`.
- **Attach** (no admin after the bind): `usbipd.exe attach --wsl --busid 4-4`. Add `--auto-attach` to reattach after each unplug, only if the user wants it.
- Check inside WSL: `lsusb` (package `usbutils`, install with apt only after asking) or `dmesg | tail`.
- **Detach**: `usbipd.exe detach --busid 4-4`; to stop sharing it, `usbipd.exe unbind --busid 4-4` (admin).

Use the exact BUSID from the list; confirm the device name with the user first, because a wrong BUSID takes a keyboard or mouse away from Windows.

## Notes

- Android with `adb`: the device also needs udev rules in WSL, or run `adb` as root; alternatively use `adb.exe` from Windows (interop) and skip USB sharing.
- Serial adapters show up as `/dev/ttyUSB0` or `/dev/ttyACM0`; the user may need the `dialout` group (a change to their account: ask).
- Disk drives that WSL should only read: `wsl.exe --mount` is a different feature (physical disks), not this one.
- Report the BUSID, the device name, the state before and after, and what you did not verify.
- Not run when this skill was written: `usbipd` was not installed on the test machine, so its commands come from the usbipd-win documentation.
