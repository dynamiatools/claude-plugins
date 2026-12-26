"""Windows support: the library must import without POSIX-only modules and never signal a pid to test it."""
import os
import subprocess
import sys
import tempfile
import unittest
from pathlib import Path

LIB = Path(__file__).resolve().parent.parent / "lib"


class WindowsCompat(unittest.TestCase):
    def test_core_imports_without_fcntl(self):
        code = ("import sys; sys.modules['fcntl'] = None; sys.path.insert(0, %r)\n"
                "import ms_workspace.core, ms_workspace.cli, ms_workspace.mock, ms_workspace.procs, ms_workspace.thanos" % str(LIB))
        r = subprocess.run([sys.executable, "-c", code], capture_output=True, text=True)
        self.assertEqual(r.returncode, 0, r.stderr)

    def test_lock_file_is_exclusive(self):
        sys.path.insert(0, str(LIB))
        from ms_workspace.compat import lock_file
        with tempfile.TemporaryDirectory() as d:
            a, b = open(Path(d) / "l", "w"), open(Path(d) / "l", "w")
            lock_file(a)
            with self.assertRaises(BlockingIOError):
                lock_file(b)
            a.close()
            b.close()

    def test_pid_alive(self):
        sys.path.insert(0, str(LIB))
        from ms_workspace.compat import pid_alive
        self.assertTrue(pid_alive(os.getpid()))
        p = subprocess.Popen([sys.executable, "-c", "pass"])
        p.wait()
        self.assertFalse(pid_alive(p.pid))

    def test_paths_compare_as_the_system_does(self):
        sys.path.insert(0, str(LIB))
        from ms_workspace.compat import is_within, native_path
        base = os.path.join(os.sep, "w", "app")
        self.assertTrue(is_within(base, base) and is_within(os.path.join(base, "x"), base))
        self.assertFalse(is_within(base + "2", base))
        self.assertEqual(native_path("/c/x"), "C:/x" if os.name == "nt" else "/c/x")
        self.assertEqual(native_path("/tmp/x"), "/tmp/x")
        if os.name == "nt":
            self.assertTrue(is_within("c:/W/App/x", "C:\\w\\app"))

    @unittest.skipUnless(os.name == "nt", "Windows only")
    def test_git_bash_is_used_and_never_the_one_of_wsl(self):
        sys.path.insert(0, str(LIB))
        from ms_workspace.compat import bash
        r = subprocess.run([bash(), "-c", "uname -s"], capture_output=True, text=True)
        self.assertRegex(r.stdout, "MINGW|MSYS")

    @unittest.skipUnless(os.name == "nt", "Windows only")
    def test_process_facts_come_from_the_system(self):
        sys.path.insert(0, str(LIB))
        from ms_workspace import winproc
        with tempfile.TemporaryDirectory() as d:
            p = subprocess.Popen([sys.executable, "-c", "print('up', flush=True); input()", "ñandú"], cwd=d, stdin=subprocess.PIPE, stdout=subprocess.PIPE)
            try:
                p.stdout.readline()
                got = winproc.details(p.pid)
                self.assertTrue(got["mine"])
                self.assertIn("ñandú", got["cmd"])
                self.assertEqual(Path(got["cwd"]).resolve(), Path(d).resolve())
                self.assertIn((p.pid, os.getpid()), [(pid, ppid) for pid, ppid, _ in winproc.processes()])
            finally:
                p.communicate(b"\n")


if __name__ == "__main__":
    unittest.main()
