"""Tests for skills/remote-session/scripts/remote_session.py. No session is started: Popen is replaced and HOME is private."""
import contextlib
import importlib.util
import io
import json
import os
import sys
import tempfile
import time
import unittest
from pathlib import Path
from unittest import mock

SCRIPT = Path(__file__).resolve().parent.parent / "skills" / "remote-session" / "scripts" / "remote_session.py"
spec = importlib.util.spec_from_file_location("remote_session", SCRIPT)
rs = importlib.util.module_from_spec(spec)
spec.loader.exec_module(rs)


class TestRemoteSession(unittest.TestCase):
    def setUp(self):
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.tmp = Path(tmp.name).resolve()
        self.cfg = self.tmp / "cfg"
        (self.cfg / "sessions").mkdir(parents=True)
        self.shop = self.tmp / "dev" / "my shop"
        self.shop.mkdir(parents=True)
        (self.cfg / ".claude.json").write_text(json.dumps({"theme": "ñ", "projects": {"/old": {"x": 1}}}, ensure_ascii=False), encoding="utf-8")
        env = {"CLAUDE_CONFIG_DIR": str(self.cfg), "CLAUDE_TMUX_BASE_DIR": str(self.tmp / "dev"), "CLAUDECODE": "1", "CLAUDE_CODE_SESSION_ID": "s",
               "CLAUDE_CODE_MESSAGING_TOKEN": "t", "CLAUDE_CODE_GIT_BASH_PATH": "b"}
        self.popen = mock.Mock(side_effect=self.launched)
        for p in (mock.patch.dict(os.environ, env), mock.patch.object(rs.shutil, "which", return_value="claude.exe"),
                  mock.patch.object(rs.subprocess, "Popen", self.popen), mock.patch.object(rs.subprocess, "CREATE_NEW_CONSOLE", 16, create=True)):
            p.start()
            self.addCleanup(p.stop)
        self.connects = True

    def session(self, **extra):
        data = {"pid": os.getpid(), "name": "my-shop", "cwd": str(self.shop), "startedAt": time.time() * 1000, "bridgeSessionId": "session_1", **extra}
        (self.cfg / "sessions" / f"{len(list(self.cfg.glob('sessions/*')))}.json").write_text(json.dumps(data), encoding="utf-8")

    def launched(self, argv, **kw):
        if self.connects:
            self.session()
        return mock.Mock(pid=77, returncode=1, poll=mock.Mock(return_value=None if self.connects else 1))

    def start(self, *args):
        out = io.StringIO()
        with contextlib.redirect_stdout(out):
            code = rs.start(*args)
        return code, out.getvalue()

    def test_starts_trusts_and_prints_the_link(self):
        for given in (str(self.shop), "my shop"):
            with self.subTest(given=given):
                for f in (self.cfg / "sessions").iterdir():
                    f.unlink()
                code, out = self.start(given)
                self.assertEqual(code, 0)
                self.assertIn("https://claude.ai/code/session_1", out)
        argv, kw = self.popen.call_args[0][0], self.popen.call_args[1]
        self.assertEqual(argv, ["claude.exe", "--name", "my-shop", "--remote-control", "my-shop"])
        self.assertEqual(kw["cwd"], self.shop)
        self.assertFalse({"CLAUDECODE", "CLAUDE_CODE_SESSION_ID", "CLAUDE_CODE_MESSAGING_TOKEN"} & set(kw["env"]))
        self.assertEqual((kw["env"]["CLAUDE_CODE_GIT_BASH_PATH"], kw["env"]["CLAUDE_CONFIG_DIR"]), ("b", str(self.cfg)))
        data = json.loads((self.cfg / ".claude.json").read_text(encoding="utf-8"))
        self.assertTrue(data["projects"][self.shop.as_posix()]["hasTrustDialogAccepted"])
        self.assertEqual((data["theme"], data["projects"]["/old"]), ("ñ", {"x": 1}), "the rest of the file is kept")

    def test_an_open_session_is_not_started_twice(self):
        self.session()
        with self.assertRaisesRegex(SystemExit, "already open.*session_1"):
            rs.start(str(self.shop))
        self.popen.assert_not_called()

    def test_a_dead_or_unreadable_record_does_not_count(self):
        self.session(pid=2 ** 22 + 12345)
        (self.cfg / "sessions" / "broken.json").write_text("{", encoding="utf-8")
        self.assertIsNone(rs.running(self.shop, "my-shop"))

    def test_bad_input_and_an_early_exit_are_errors(self):
        for given in ("nope", "../dev", "a/b", ".", "-x"):
            with self.subTest(given=given), self.assertRaises(SystemExit):
                rs.start(given)
        with self.assertRaisesRegex(SystemExit, "not a valid session name"):
            rs.start(str(self.shop), "a b")
        self.popen.assert_not_called()
        self.connects = False
        with self.assertRaisesRegex(SystemExit, "ended at startup"):
            rs.start(str(self.shop))

    @unittest.skipIf(sys.platform == "win32", "elsewhere the script only points to tmux-session")
    def test_other_systems_are_sent_to_tmux_session(self):
        with self.assertRaisesRegex(SystemExit, "tmux-session"):
            rs.main(["list"])


if __name__ == "__main__":
    unittest.main()
