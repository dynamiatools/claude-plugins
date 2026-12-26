"""Python version gate. Must stay importable on old interpreters, so no modern syntax here."""
import os
import sys

MIN = (3, 11)
QUIET_HOOKS = ("context", "images", "setupcheck")  # hooks that must never print errors into a session


def check(argv, version=None):
    """Return an exit code to stop with, or None to continue.

    `guard` keeps working on older Pythons (it does not read TOML). Other hook commands exit quietly,
    and everything else explains what is needed."""
    version = tuple(version or sys.version_info[:2])
    if version >= MIN:
        return None
    cmd = argv[0] if argv else ""
    if cmd == "guard":
        return None
    if cmd in QUIET_HOOKS:
        return 0
    sys.stderr.write("ms-workspace needs Python >= %d.%d (found %d.%d). Install a newer python3 and make it first in PATH.\n"
                     % (MIN + tuple(version)[:2]))
    return 1


WINDOWS = os.name == "nt"


def detach_kwargs():
    """subprocess.Popen options that start a child detached from this process (POSIX: new session; Windows: new group, no console)."""
    if WINDOWS:
        import subprocess
        return {"creationflags": subprocess.DETACHED_PROCESS | subprocess.CREATE_NEW_PROCESS_GROUP | subprocess.CREATE_NO_WINDOW}
    return {"start_new_session": True}


def pid_alive(pid):
    """True when a process with this pid exists. Never os.kill(pid, 0): on Windows that terminates the process."""
    if WINDOWS:
        import ctypes
        k32 = ctypes.windll.kernel32
        k32.OpenProcess.restype = ctypes.c_void_p
        h = k32.OpenProcess(0x1000, False, int(pid))   # PROCESS_QUERY_LIMITED_INFORMATION
        if not h:
            return k32.GetLastError() == 5             # access denied: it exists, it is not ours
        code = ctypes.c_ulong()
        ok = k32.GetExitCodeProcess(ctypes.c_void_p(h), ctypes.byref(code))
        k32.CloseHandle(ctypes.c_void_p(h))
        return bool(ok) and code.value == 259          # STILL_ACTIVE
    try:
        os.kill(pid, 0)
    except ProcessLookupError:
        return False
    except PermissionError:
        return True
    return True


def program(name):
    """The full path of a program, so `x.cmd` launchers start too (Windows only looks for `x.exe`); the bare name when it is not found."""
    import shutil
    return shutil.which(name) or name


def bash():
    """The bash that runs the commands of workspace.toml. On Windows a bare `bash` is usually System32's, which opens WSL: another
    machine, without this environment or these paths. Git for Windows brings the right one."""
    if not WINDOWS:
        return "bash"
    import shutil
    found = []
    if os.environ.get("CLAUDE_CODE_GIT_BASH_PATH"):
        found.append(os.environ["CLAUDE_CODE_GIT_BASH_PATH"])
    git = shutil.which("git")
    if git:
        folder = os.path.dirname(os.path.realpath(git))
        for _ in range(4):   # <Git>/cmd, <Git>/bin or <Git>/mingw64/bin
            found.append(os.path.join(folder, "bin", "bash.exe"))
            folder = os.path.dirname(folder)
    for base in ("ProgramFiles", "LOCALAPPDATA"):
        if os.environ.get(base):
            found.append(os.path.join(os.environ[base], *(["Programs"] if base == "LOCALAPPDATA" else []), "Git", "bin", "bash.exe"))
    for f in found:
        if os.path.isfile(f):
            return f
    from .core import die
    die("Git Bash was not found: install Git for Windows, or set CLAUDE_CODE_GIT_BASH_PATH to its bash.exe")


def native_path(path):
    """Windows: `/c/x`, as Git Bash writes it, is `C:/x`. Anything else is returned as it is."""
    if WINDOWS and len(path) > 1 and path[0] == "/" and path[1].isalpha() and (len(path) == 2 or path[2] == "/"):
        return path[1].upper() + ":" + (path[2:] or "/")
    return path


def is_within(path, folder):
    """True when `path` is `folder` or below it. Windows paths compare without case and with either slash."""
    a, b = os.path.normcase(str(path)), os.path.normcase(str(folder))
    return a == b or a.startswith(b.rstrip(os.sep) + os.sep)


def current_user():
    return os.environ.get("USER") or os.environ.get("LOGNAME") or (os.environ.get("USERNAME") if WINDOWS else "") or ""


def force_kill_signal():
    import signal
    return getattr(signal, "SIGKILL", signal.SIGTERM)


def lock_file(fh):
    """Try to take an exclusive lock on an open file; BlockingIOError when someone else holds it."""
    if WINDOWS:
        import msvcrt
        fh.seek(0)
        try:
            msvcrt.locking(fh.fileno(), msvcrt.LK_NBLCK, 1)
        except OSError as e:
            raise BlockingIOError(str(e))
    else:
        import fcntl
        fcntl.flock(fh, fcntl.LOCK_EX | fcntl.LOCK_NB)


def relaunch_utf8(script, argv):
    """Windows: files and pipes default to the ANSI code page, so run again in UTF-8 mode. Returns an exit code, or None to continue."""
    if not WINDOWS or sys.flags.utf8_mode or os.environ.get("PYTHONUTF8") == "1":
        return None
    import subprocess
    return subprocess.run([sys.executable, "-X", "utf8", str(script), *argv], env=dict(os.environ, PYTHONUTF8="1")).returncode
