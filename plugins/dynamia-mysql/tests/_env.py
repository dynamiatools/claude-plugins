import json
import os
import stat
import subprocess
import sys
import tempfile
import importlib.machinery
import importlib.util

HERE = os.path.dirname(os.path.abspath(__file__))
BIN = os.path.join(HERE, "..", "bin")


def load(name):
    loader = importlib.machinery.SourceFileLoader(name.replace("-", "_"), os.path.join(BIN, name))
    spec = importlib.util.spec_from_loader(loader.name, loader)
    mod = importlib.util.module_from_spec(spec)
    loader.exec_module(mod)
    return mod


WINDOWS = os.name == "nt"
_WRAPPERS = tempfile.TemporaryDirectory()


def launchable(script):
    """The path that starts a Python script as a program: itself, or on Windows (no shebang) a .cmd next to nothing else."""
    if not WINDOWS:
        return script
    cmd = os.path.join(_WRAPPERS.name, os.path.splitext(os.path.basename(script))[0] + ".cmd")
    with open(cmd, "w") as fh:
        fh.write('@"%s" "%s" %%*\n' % (sys.executable, script))
    return cmd


FAKE = launchable(os.path.join(HERE, "fake_client.py"))


def fakebin():
    """A folder to put first in PATH, with the fake mysqldump and xtrabackup."""
    src = os.path.join(HERE, "fakebin")
    if not WINDOWS:
        return src
    for name in os.listdir(src):
        launchable(os.path.join(src, name))
    return _WRAPPERS.name


def share(path):
    """Lets every user of the machine read path."""
    if WINDOWS:
        subprocess.run(["icacls", path, "/grant", "*S-1-1-0:R"], check=True, capture_output=True)
    else:
        os.chmod(path, 0o755 if os.path.isdir(path) else 0o644)


def assert_private(test, tool, path):
    test.assertTrue(tool.is_private(path), "%s is readable by other users" % path)
    if not WINDOWS:
        test.assertEqual(oct(os.stat(path).st_mode & 0o777), "0o700" if os.path.isdir(path) else "0o600")


class Home:
    """A throwaway DYNAMIA_MYSQL_HOME with a profile that uses the fake client."""

    def __init__(self, responses=None, secrets="PROD_PW=s3cr3t-pw!\nREPL_PW=repl'pw\\x\n", shared=False):
        self.dir = tempfile.TemporaryDirectory()
        d = self.dir.name
        self.log = os.path.join(d, "log.jsonl")
        self.resp = os.path.join(d, "resp.json")
        with open(self.resp, "w") as fh:
            json.dump(responses or {}, fh)
        fake = FAKE.replace("\\", "\\\\")
        with open(os.path.join(d, "profiles.toml"), "w") as fh:
            fh.write('[profiles.src]\nhost="10.0.0.1"\nuser="dba"\nsecret="PROD_PW"\nclient="%s"\n'
            '[profiles.rep]\nhost="10.0.0.2"\nuser="dba"\nsecret="PROD_PW"\nclient="%s"\n' % (fake, fake))
        sp = os.path.join(d, "secrets.env")
        with open(sp, "w") as fh:
            fh.write(secrets)
        os.chmod(sp, 0o600)
        if shared:
            share(sp)
        os.environ.update(DYNAMIA_MYSQL_HOME=d, FAKE_LOG=self.log, FAKE_RESP=self.resp)
        os.environ.pop("FAKE_FAIL", None)

    def calls(self):
        if not os.path.exists(self.log):
            return []
        with open(self.log) as fh:
            return [json.loads(l) for l in fh]

    def close(self):
        self.dir.cleanup()
