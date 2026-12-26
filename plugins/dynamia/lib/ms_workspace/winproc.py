"""Windows only: the process facts Linux has in /proc, read through the Win32 API (ctypes, no PowerShell, no extra packages)."""
from __future__ import annotations

import ctypes
import re
import subprocess
import time
from ctypes import wintypes as w

QUERY, READ, LIMITED = 0x0400, 0x0010, 0x1000
EPOCH = 11644473600   # seconds between 1601 (FILETIME) and 1970

k32 = ctypes.WinDLL("kernel32", use_last_error=True)
adv = ctypes.WinDLL("advapi32", use_last_error=True)
nt = ctypes.WinDLL("ntdll")
for lib, name, res, args in (
        (k32, "OpenProcess", w.HANDLE, [w.DWORD, w.BOOL, w.DWORD]),
        (k32, "CloseHandle", w.BOOL, [w.HANDLE]),
        (k32, "GetCurrentProcess", w.HANDLE, []),
        (k32, "CreateToolhelp32Snapshot", w.HANDLE, [w.DWORD, w.DWORD]),
        (k32, "Process32FirstW", w.BOOL, [w.HANDLE, ctypes.c_void_p]),
        (k32, "Process32NextW", w.BOOL, [w.HANDLE, ctypes.c_void_p]),
        (k32, "GetProcessTimes", w.BOOL, [w.HANDLE] + [ctypes.POINTER(w.FILETIME)] * 4),
        (k32, "K32GetProcessMemoryInfo", w.BOOL, [w.HANDLE, ctypes.c_void_p, w.DWORD]),
        (k32, "ReadProcessMemory", w.BOOL, [w.HANDLE, ctypes.c_void_p, ctypes.c_void_p, ctypes.c_size_t, ctypes.POINTER(ctypes.c_size_t)]),
        (k32, "GlobalMemoryStatusEx", w.BOOL, [ctypes.c_void_p]),
        (k32, "GetTickCount64", ctypes.c_ulonglong, []),
        (adv, "OpenProcessToken", w.BOOL, [w.HANDLE, w.DWORD, ctypes.POINTER(w.HANDLE)]),
        (adv, "GetTokenInformation", w.BOOL, [w.HANDLE, ctypes.c_int, ctypes.c_void_p, w.DWORD, ctypes.POINTER(w.DWORD)]),
        (adv, "GetLengthSid", w.DWORD, [ctypes.c_void_p]),
        (nt, "NtQueryInformationProcess", ctypes.c_long, [w.HANDLE, ctypes.c_int, ctypes.c_void_p, w.ULONG, ctypes.POINTER(w.ULONG)])):
    fn = getattr(lib, name)
    fn.restype, fn.argtypes = res, args


class Entry(ctypes.Structure):
    _fields_ = [("size", w.DWORD), ("usage", w.DWORD), ("pid", w.DWORD), ("heap", ctypes.c_size_t), ("module", w.DWORD), ("threads", w.DWORD),
                ("ppid", w.DWORD), ("prio", w.LONG), ("flags", w.DWORD), ("exe", w.WCHAR * 260)]


class MemCounters(ctypes.Structure):
    _fields_ = [("size", w.DWORD), ("faults", w.DWORD), ("peak", ctypes.c_size_t), ("rss", ctypes.c_size_t)] + [(f"x{i}", ctypes.c_size_t) for i in range(6)]


class MemStatus(ctypes.Structure):
    _fields_ = [("size", w.DWORD), ("load", w.DWORD)] + [(n, ctypes.c_ulonglong) for n in
                ("total", "avail", "page_total", "page_avail", "virt_total", "virt_avail", "ext")]


def _secs(ft: w.FILETIME) -> float:
    return ((ft.dwHighDateTime << 32) | ft.dwLowDateTime) / 1e7


def _sid(proc) -> bytes:
    """The SID of the user a process runs as; empty when it cannot be read."""
    tok = w.HANDLE()
    if not adv.OpenProcessToken(proc, 8, ctypes.byref(tok)):   # TOKEN_QUERY
        return b""
    try:
        buf, n = ctypes.create_string_buffer(256), w.DWORD()
        if not adv.GetTokenInformation(tok, 1, buf, len(buf), ctypes.byref(n)):   # TokenUser
            return b""
        ptr = ctypes.c_void_p.from_buffer(buf).value
        return ctypes.string_at(ptr, adv.GetLengthSid(ptr))
    finally:
        k32.CloseHandle(tok)


def _params(h) -> tuple[str, str]:
    """(command line, working directory) from the process parameters block; empty strings when it cannot be read.
    The offsets are those of a 64-bit process, the only kind 64-bit Windows gives a native block for."""
    if ctypes.sizeof(ctypes.c_void_p) != 8:
        return "", ""

    def read(addr, size):
        buf, n = ctypes.create_string_buffer(size), ctypes.c_size_t()
        return buf.raw if addr and k32.ReadProcessMemory(h, addr, buf, size, ctypes.byref(n)) and n.value == size else b""

    def pointer(addr):
        return int.from_bytes(read(addr, 8), "little")

    def text(addr):   # UNICODE_STRING: length, capacity, padding, pointer
        head = read(addr, 16)
        size = int.from_bytes(head[:2], "little") if head else 0
        return read(int.from_bytes(head[8:], "little"), size).decode("utf-16-le", "replace") if size else ""

    info = (ctypes.c_size_t * 6)()   # PROCESS_BASIC_INFORMATION; [1] is the address of the PEB
    if nt.NtQueryInformationProcess(h, 0, info, ctypes.sizeof(info), None) != 0:
        return "", ""
    params = pointer(info[1] + 0x20)
    return (text(params + 0x70), text(params + 0x38)) if params else ("", "")


def details(pid: int) -> dict | None:
    """{mine, cmd, cwd, cpu, age, rss} of a process; None when it cannot be opened (gone, or another user's)."""
    h = k32.OpenProcess(QUERY | READ, False, pid)
    full = bool(h)
    h = h or k32.OpenProcess(LIMITED, False, pid)
    if not h:
        return None
    try:
        t = [w.FILETIME() for _ in range(4)]
        k32.GetProcessTimes(h, *(ctypes.byref(x) for x in t))
        mem = MemCounters(size=ctypes.sizeof(MemCounters))
        k32.K32GetProcessMemoryInfo(h, ctypes.byref(mem), mem.size)
        sid = _sid(h)
        cmd, cwd = _params(h) if full else ("", "")
        return {"mine": bool(sid) and sid == _sid(k32.GetCurrentProcess()), "cmd": cmd.strip(), "cwd": cwd.rstrip("\\") if len(cwd) > 3 else cwd,
                "cpu": _secs(t[2]) + _secs(t[3]), "age": max(0, int(time.time() + EPOCH - _secs(t[0]))) if _secs(t[0]) else 0, "rss": mem.rss // 1024}
    finally:
        k32.CloseHandle(h)


def processes() -> list[tuple[int, int, str]]:
    """(pid, parent pid, executable name) of every process."""
    snap, out = k32.CreateToolhelp32Snapshot(2, 0), []
    e = Entry(size=ctypes.sizeof(Entry))
    try:
        more = k32.Process32FirstW(snap, ctypes.byref(e))
        while more:
            if e.pid:
                out.append((e.pid, e.ppid, e.exe))
            more = k32.Process32NextW(snap, ctypes.byref(e))
    finally:
        k32.CloseHandle(snap)
    return out


def memory_kb() -> dict:
    """The /proc/meminfo keys the callers use, in kB. Windows counts the page file together with RAM, so swap is the difference."""
    m = MemStatus(size=ctypes.sizeof(MemStatus))
    if not k32.GlobalMemoryStatusEx(ctypes.byref(m)):
        return {}
    swap = max(0, m.page_total - m.total)
    return {"MemTotal": m.total / 1024, "MemAvailable": m.avail / 1024, "SwapTotal": swap / 1024,
            "SwapFree": min(swap, max(0, m.page_avail - m.avail)) / 1024}


def uptime() -> float:
    return k32.GetTickCount64() / 1000


def cpu_model() -> str:
    import winreg
    try:
        with winreg.OpenKey(winreg.HKEY_LOCAL_MACHINE, r"HARDWARE\DESCRIPTION\System\CentralProcessor\0") as key:
            return str(winreg.QueryValueEx(key, "ProcessorNameString")[0]).strip()
    except OSError:
        return ""


def listeners() -> list[tuple[str, int, int]]:
    """(address, port, pid) of the listening TCP sockets. The state column of netstat is translated, a foreign port 0 is not."""
    out = subprocess.run(["netstat", "-ano"], capture_output=True, text=True, errors="replace").stdout
    rows = []
    for line in out.splitlines():
        m = re.match(r"\s*TCP\s+(\S+):(\d+)\s+\S+:0\s.*?(\d+)\s*$", line)
        if m:
            rows.append((m.group(1), int(m.group(2)), int(m.group(3))))
    return rows
