import base64
import contextlib
import importlib.machinery
import importlib.util
import io
import json
import os
import re
import shutil
import subprocess
import sys
import tempfile
import threading
import unittest
import urllib.error
import urllib.request

BIN = os.path.join(os.path.dirname(os.path.abspath(__file__)), "..", "bin")
TOOL, GUARD = os.path.join(BIN, "dev-secret"), os.path.join(BIN, "secret-guard")
loader = importlib.machinery.SourceFileLoader("dev_secret", TOOL)
ds = importlib.util.module_from_spec(importlib.util.spec_from_loader("dev_secret", loader))
loader.exec_module(ds)
VALUE = "p'a\"s\\s ñ=1&2"
# What the page does, run by Node: the page's own script with just enough of a document.
NODE = r"""
const fs = require('fs'), els = {}, el = id => els[id] ??= {focus() {}, dataset: {}};
globalThis.document = {getElementById: el, querySelectorAll: () => [], documentElement: {}};
Object.defineProperty(globalThis, 'navigator', {value: {language: 'en'}, configurable: true});
globalThis.crypto ??= require('crypto').webcrypto;
eval(fs.readFileSync(process.argv[2], 'utf8').match(/<script>([\s\S]*)<\/script>/)[1]);
el('secret').value = process.env.VALUE;
el('form').onsubmit({preventDefault() {}}).then(() => console.log(el('out').value || el('error').textContent));
"""


class DevSecret(unittest.TestCase):
    def setUp(self):
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.tmp = tmp.name
        self.home = os.path.join(tmp.name, "home")
        old = os.environ.get("DYNAMIA_SECRETS_HOME")
        os.environ["DYNAMIA_SECRETS_HOME"] = self.home
        self.addCleanup(lambda: os.environ.pop("DYNAMIA_SECRETS_HOME") if old is None else os.environ.update(DYNAMIA_SECRETS_HOME=old))

    def tool(self, *args):
        r = subprocess.run([sys.executable, TOOL, *args], capture_output=True, stdin=subprocess.DEVNULL, timeout=60)
        return r.returncode, (r.stdout + r.stderr).decode("utf-8")

    def make_request(self, *extra):
        page = os.path.join(self.tmp, "page.html")
        code, out = self.tool("request", "APP_PW", "--page", page, *extra)
        self.assertEqual(code, 0, out)
        with open(page, encoding="utf-8") as fh:
            return page, fh.read()

    def seal(self, html, value=VALUE):
        der = base64.b64decode(re.search(r"KEY = '([^']+)'", html).group(1))
        pub = os.path.join(self.tmp, "pub.pem")
        with open(pub, "wb") as fh:
            fh.write(ds.openssl(["pkey", "-pubin", "-inform", "DER", "-pubout"], der))
        data = ds.openssl(["pkeyutl", "-encrypt", "-pubin", "-inkey", pub, "-pkeyopt", "rsa_padding_mode:oaep", "-pkeyopt", "rsa_oaep_md:sha256",
                           "-pkeyopt", "rsa_mgf1_md:sha256"], value.encode())
        return "dsec1:%s:%s" % (re.search(r"ID = '([^']+)'", html).group(1), base64.urlsafe_b64encode(data).decode().rstrip("="))

    def test_store_is_private_and_lists_only_names(self):
        ds.store("APP_PW", VALUE)
        self.assertEqual(ds.value_of("APP_PW"), VALUE)
        self.assertTrue(ds.is_private(ds.store_path()))
        self.assertEqual(self.tool("list"), (0, "APP_PW" + os.linesep))
        self.assertEqual(self.tool("remove", "APP_PW")[0], 0)
        self.assertEqual(ds.load(), {})

    @unittest.skipIf(os.name == "nt", "POSIX modes")
    def test_an_open_store_is_refused(self):
        ds.store("APP_PW", VALUE)
        os.chmod(ds.store_path(), 0o644)
        with self.assertRaises(ds.Fail):
            ds.load()

    def test_refusals(self):
        ds.store("APP_PW", VALUE)
        for name, value in (("app", "abcd"), ("PROD_DB", "abcd"), ("APP_PW", "other"), ("A", "abc"), ("A", "x" * 201), ("A", "a\nB=c"), ("A", "sk_live_123")):
            with self.subTest(name=name, value=value[:12]), self.assertRaises(ds.Fail):
                ds.store(name, value)
        ds.store("APP_PW", "other", replace=True)
        self.assertEqual(ds.load(), {"APP_PW": "other"})

    def test_encrypted_text_is_stored_once(self):
        _, html = self.make_request()
        self.assertNotIn("PRIVATE", html)
        text = self.seal(html)
        broken = text[:-20] + "A" * 20
        self.assertEqual(self.tool("receive", broken)[0], 1)
        code, out = self.tool("receive", "here: " + text[:200] + "\n" + text[200:] + " thanks")
        self.assertEqual((code, out.strip()), (0, "APP_PW stored"))
        self.assertEqual(ds.value_of("APP_PW"), VALUE)
        self.assertEqual(os.listdir(self.home), ["secrets.env"], "the key is gone")
        self.assertIn("already used", self.tool("receive", text)[1])
        self.assertEqual(self.tool("request", "APP_PW", "--page", os.path.join(self.tmp, "x"))[0], 1, "an existing name needs --replace")

    def test_expired_request_is_refused_and_removed(self):
        _, html = self.make_request()
        text = self.seal(html)
        info = [os.path.join(self.home, f) for f in os.listdir(self.home) if f.endswith(".json")][0]
        with open(info) as fh:
            data = json.load(fh)
        with open(info, "w") as fh:
            json.dump({**data, "expires": 1}, fh)
        self.assertIn("expired", self.tool("receive", text)[1])
        self.assertEqual(os.listdir(self.home), [])

    @unittest.skipUnless(shutil.which("node"), "needs node")
    def test_the_page_itself_encrypts_what_the_tool_reads(self):
        page, _ = self.make_request()
        js = os.path.join(self.tmp, "page.js")
        with open(js, "w") as fh:
            fh.write(NODE)
        r = subprocess.run(["node", js, page], env={**os.environ, "VALUE": VALUE}, capture_output=True, text=True, timeout=60)
        self.assertTrue(r.stdout.startswith("dsec1:"), r.stdout + r.stderr)
        self.assertEqual(self.tool("receive", r.stdout)[0], 0)
        self.assertEqual(ds.value_of("APP_PW"), VALUE)

    def test_run_passes_the_value_and_redacts_it(self):
        ds.store("APP_PW", VALUE)
        code = ("import os,sys,base64,urllib.parse as u; v=os.environ['PW']; sys.stdout.reconfigure(encoding='utf-8'); "
                "print(len(v), v, u.quote(v, safe=''), base64.b64encode(v.encode()).decode()); sys.exit(7)")
        rc, out = self.tool("run", "--env", "PW={APP_PW}", "--", sys.executable, "-c", code)
        self.assertEqual((rc, out.split()), (7, [str(len(VALUE)), "***", "***", "***"]))
        for bad in (["--env", "PW={NOPE}"], ["--env", "PW=x"], []):
            self.assertEqual(self.tool("run", *bad, "--", sys.executable, "-c", "print('ran')")[0], 1)

    def test_offer_gives_it_once_and_only_to_its_origin(self):
        ds.store("APP_PW", VALUE)
        got, site = [], "http://demo.localhost:8080"

        def ask(url, origin):
            try:
                with urllib.request.urlopen(urllib.request.Request(url, headers={"Origin": origin} if origin else {}), timeout=10) as r:
                    return r.read().decode()
            except urllib.error.HTTPError as e:
                return e.code

        def visit(url):
            for u, origin in ((url, "http://evil.example"), (url, None), (url + "x", site), (url, site)):
                got.append(ask(u, origin))
        threads = []
        with contextlib.redirect_stdout(io.StringIO()) as out:
            rc = ds.offer("APP_PW", site + "/login", 20, lambda url: threads.append(threading.Thread(target=visit, args=(url,))) or threads[0].start())
            threads[0].join()
        self.assertEqual((rc, got), (0, [404, 404, 404, VALUE]))
        self.assertNotIn(VALUE, out.getvalue())
        for bad in ("https://example.com", "http://localhost.evil.com", "file:///x", "localhost"):
            with self.subTest(bad=bad), self.assertRaises(ds.Fail):
                ds.check_origin(bad)

    def test_guard(self):
        def guard(text):
            return subprocess.run([sys.executable, GUARD], input=text.encode(), capture_output=True, timeout=20).returncode
        for args in ({"command": "cat ~/.config/dynamia-secrets/secrets.env"}, {"command": r"gc $HOME\.config\dynamia-secrets\secrets.env"},
                     {"file_path": r"C:\Users\x\.config\dynamia-secrets\secrets.env"}, {"path": "/home/x/.config/dynamia-secrets"}):
            with self.subTest(args=args):
                self.assertEqual(guard(json.dumps({"tool_input": args})), 2)
        for ok in (json.dumps({"tool_input": {"command": "python3 plugins/dynamia-secrets/bin/dev-secret list"}}), "", "[]", '{"tool_input": null}'):
            with self.subTest(ok=ok):
                self.assertEqual(guard(ok), 0)


if __name__ == "__main__":
    unittest.main()
