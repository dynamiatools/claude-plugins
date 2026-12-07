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


if __name__ == "__main__":
    unittest.main()
