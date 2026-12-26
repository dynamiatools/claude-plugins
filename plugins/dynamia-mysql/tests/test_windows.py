"""Windows support. The parsing and guard tests run on every system; the rest need Windows."""
import os
import subprocess
import sys
import tempfile
import unittest

from _env import FAKE, WINDOWS, Home, load, share

tool = load("mysql-tool")
guard = load("mysql-guard")
ME = "S-1-5-21-1-2-3-1001"


class SddlTest(unittest.TestCase):
    def private(self, sddl):
        return tool.sddl_is_private(sddl, ME)

    def test_user_system_and_administrators_are_private(self):
        self.assertTrue(self.private("O:%sD:AI(A;ID;FA;;;SY)(A;ID;FA;;;BA)(A;ID;FA;;;%s)" % (ME, ME)))
        self.assertTrue(self.private("O:BAD:P(A;;FA;;;SY)(A;;FA;;;BA)(A;;FA;;;OW)"))
        self.assertTrue(self.private("O:%sD:(D;;FA;;;WD)(A;;FA;;;%s)" % (ME, ME)))  # denying everyone opens nothing

    def test_anyone_else_is_not(self):
        for ace in ("(A;;FR;;;WD)", "(A;;FA;;;BU)", "(A;ID;0x1301bf;;;AU)", "(A;;FR;;;S-1-5-21-1-2-3-1002)", "(A;OICI;FR;;;WD)", "(XA;;FR;;;WD;(x))"):
            with self.subTest(ace=ace):
                self.assertFalse(self.private("O:%sD:(A;;FA;;;%s)%s" % (ME, ME, ace)))

    def test_what_cannot_be_read_counts_as_open(self):
        for sddl in ("", "O:%s" % ME, "O:%sD:NO_ACCESS_CONTROL" % ME, "O:S-1-5-21-1-2-3-1002D:(A;;FA;;;OW)", "O:%sD:(A;;FA)" % ME):
            with self.subTest(sddl=sddl):
                self.assertFalse(self.private(sddl))


class GuardPathsTest(unittest.TestCase):
    def kind(self, name, **ti):
        return (guard.check(name, ti) or ("none",))[0]

    def test_backslash_paths_to_the_secrets_are_denied(self):
        p = "C:\\Users\\u\\.config\\dynamia-mysql\\secrets.env"
        self.assertEqual(self.kind("Read", file_path=p), "deny")
        for name, cmd in (("PowerShell", "Get-Content " + p), ("PowerShell", "gc '%s'" % p), ("Bash", "cat '%s'" % p),
                          ("PowerShell", "Get-Content $HOME\\.my.cnf"), ("PowerShell", "mysql -u root -pSecret1 -e 'select 1'")):
            with self.subTest(cmd=cmd):
                self.assertEqual(self.kind(name, command=cmd), "deny")

    def test_powershell_parameters_are_not_passwords(self):
        self.assertNotEqual(self.kind("PowerShell", command="Get-ChildItem -path C:\\mysql -recurse"), "deny")

    def test_the_tool_is_recognized_by_a_windows_path(self):
        self.assertEqual(self.kind("Bash", command="python P:\\p\\bin\\mysql-tool conn-list"), "allow")

    def test_powershell_is_never_approved_silently(self):
        script = os.path.join(os.path.dirname(os.path.abspath(__file__)), "..", "bin", "mysql-guard")
        r = subprocess.run([sys.executable, script], capture_output=True, text=True,
                           input='{"tool_name": "PowerShell", "tool_input": {"command": "mysql-tool query p (Remove-Item x)"}}')
        self.assertEqual((r.returncode, r.stdout), (0, ""))


@unittest.skipUnless(WINDOWS, "Windows only")
class WindowsTest(unittest.TestCase):
    def setUp(self):
        self.h = Home({"select": "a\n\u00f1\n"})
        self.addCleanup(self.h.close)

    def test_a_shared_folder_becomes_private_and_so_do_its_files(self):
        with tempfile.TemporaryDirectory() as d:
            share(d)
            self.assertFalse(tool.is_private(d))
            tool.make_private(d)
            f = os.path.join(d, "f")
            open(f, "w").close()
            self.assertTrue(tool.is_private(d) and tool.is_private(f))

    def test_text_travels_as_utf8_and_newlines_are_kept(self):
        self.assertEqual(tool.run_sql(tool.get_profile("src"), "select '\u00e1\nb'"), "a\n\u00f1\n")
        self.assertEqual(self.h.calls()[0]["raw"], "select '\u00e1\nb'".encode().hex())

    def test_dot_slash_starts_the_bat_next_to_the_shell_script(self):
        with tempfile.TemporaryDirectory() as d:
            for name in ("gradlew", "gradlew.bat"):
                open(os.path.join(d, name), "w").close()
            self.assertEqual(os.path.basename(tool.startable([d + "/gradlew", "x"])[0]).lower(), "gradlew.bat")

    def test_a_client_path_with_spaces_is_accepted(self):
        c = {"host": "h", "user": "u", "client": "C:\\Program Files\\MySQL\\MySQL Server 8.4\\bin\\mysql.exe"}
        self.assertEqual(tool.check_connection("x", c), c)


if __name__ == "__main__":
    unittest.main()
