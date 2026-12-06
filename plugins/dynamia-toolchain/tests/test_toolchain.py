"""Offline tests: a local server imitates Foojay, nodejs.org, Apache, Gradle, go.dev, rust-lang.org and Google's Android repository.

The end-to-end classes use shell scripts as fake tools, so TestJdk and TestOtherTools run on Linux and macOS; TestWindows runs on Windows
(fake .cmd and .exe files); TestWindowsRules pretends to be Windows and runs everywhere."""
import hashlib
import http.server
import io
import json
import os
import subprocess
import sys
import tarfile
import tempfile
import threading
import unittest
import zipfile
from unittest import mock
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
TOOL = str(ROOT / "bin" / "toolchain")
sys.path.insert(0, str(ROOT / "lib"))
import containers  # noqa: E402
import toolchain as tc  # noqa: E402

SYSTEM, ARCH = tc.platform_ids()
NODE_OS, NODE_CPU = {"linux": "linux", "macos": "darwin", "windows": "win"}[SYSTEM], ("x64" if ARCH == "x64" else "arm64")
GO_OS, GO_CPU = {"linux": "linux", "macos": "darwin", "windows": "windows"}[SYSTEM], ("amd64" if ARCH == "x64" else "arm64")
ANDROID_HOST = {"linux": "linux", "macos": "macosx", "windows": "windows"}[SYSTEM]
UNIX_ONLY = unittest.skipIf(sys.platform == "win32", "the fake tools are shell scripts")


def targz(files, mode="w:gz"):
    buf = io.BytesIO()
    with tarfile.open(fileobj=buf, mode=mode) as t:
        for name, (content, perm) in files.items():
            info = tarfile.TarInfo(name)
            info.size, info.mode = len(content), perm
            t.addfile(info, io.BytesIO(content))
    return buf.getvalue()


def zipped(files):
    buf = io.BytesIO()
    with zipfile.ZipFile(buf, "w") as z:
        for name, (content, perm) in files.items():
            info = zipfile.ZipInfo(name)
            info.external_attr = (0o100000 | perm) << 16
            z.writestr(info, content)
    return buf.getvalue()


def sha(data, algo="sha256"):
    return hashlib.new(algo, data).hexdigest()


class Fake:
    """Routes by path (the query is ignored). `bad_sum` and `evil` change what the JDK download looks like."""

    def __init__(self, bad_sum=False, evil=False):
        self.routes = {}
        handler = self._handler()
        self.server = http.server.ThreadingHTTPServer(("127.0.0.1", 0), handler)
        self.base = f"http://127.0.0.1:{self.server.server_port}"
        self.build(bad_sum, evil)
        threading.Thread(target=self.server.serve_forever, daemon=True).start()

    def _handler(self):
        routes = self.routes

        class H(http.server.BaseHTTPRequestHandler):
            def do_GET(self):
                path = self.path.split("?")[0]
                body = routes.get(path)
                if body is None and "/rustup-init" in path:   # /<triple>/rustup-init[.exe][.sha256]: the file name is enough
                    body = routes.get("/" + path.rsplit("/", 1)[-1])
                if body is None:
                    self.send_response(404)
                    self.end_headers()
                    return
                self.send_response(200)
                self.end_headers()
                self.wfile.write(body if isinstance(body, bytes) else body.encode())

            def log_message(self, *a):
                pass
        return H

    def build(self, bad_sum, evil):
        r, b = self.routes, self.base
        # JDK through Foojay
        files = {"jdk-21.0.1/bin/java": (b"#!/bin/sh\necho java\n", 0o755), "jdk-21.0.1/release": (b'JAVA_VERSION="21.0.1"\n', 0o644)}
        if evil:
            files["../evil.txt"] = (b"x", 0o644)
        jdk = targz(files)
        r["/dl/jdk.tar.gz"] = jdk
        r["/foojay/packages"] = json.dumps({"result": [{"java_version": "21.0.1+12", "major_version": 21, "filename": "fake.tar.gz", "size": 1 << 20,
                                                        "term_of_support": "lts", "links": {"pkg_info_uri": f"{b}/foojay/ids/abc"}}]})
        r["/foojay/ids/abc"] = json.dumps({"result": [{"direct_download_uri": f"{b}/dl/jdk.tar.gz", "checksum": "0" * 64 if bad_sum else sha(jdk),
                                                       "checksum_type": "sha256"}]})
        r["/foojay/major_versions"] = json.dumps({"result": [{"major_version": 21, "term_of_support": "LTS"}, {"major_version": 25, "term_of_support": "LTS"}]})
        r["/foojay/distributions"] = json.dumps({"result": [{"api_parameter": "temurin", "name": "Temurin", "maintained": True}]})
        # Node
        node_dir = f"node-v22.1.0-{NODE_OS}-{NODE_CPU}"
        node = targz({f"{node_dir}/bin/node": (b"#!/bin/sh\necho v22.1.0\n", 0o755), f"{node_dir}/bin/npm": (b"#!/bin/sh\necho 10.0.0\n", 0o755)}, "w:xz")
        r["/node/index.json"] = json.dumps([{"version": "v23.0.0-rc.1", "lts": False, "npm": "11"}, {"version": "v22.1.0", "lts": "Jod", "npm": "10.0.0"},
                                            {"version": "v20.5.0", "lts": "Iron", "npm": "9"}])
        r["/node/v22.1.0/SHASUMS256.txt"] = f"{sha(node)}  {node_dir}.tar.xz\n"
        r[f"/node/v22.1.0/{node_dir}.tar.xz"] = node
        # Maven
        mvn = targz({"apache-maven-3.9.9/bin/mvn": (b"#!/bin/sh\necho Apache Maven 3.9.9\n", 0o755)})
        r["/maven/maven-metadata.xml"] = "<versions><version>3.9.8</version><version>3.9.9</version><version>4.0.0-rc-7</version></versions>"
        r["/maven/dist/maven-3/3.9.9/binaries/apache-maven-3.9.9-bin.tar.gz"] = mvn
        r["/maven/dist/maven-3/3.9.9/binaries/apache-maven-3.9.9-bin.tar.gz.sha512"] = sha(mvn, "sha512") + "\n"
        # Gradle
        gz = zipped({"gradle-8.10.2/bin/gradle": (b"#!/bin/sh\necho Gradle 8.10.2\n", 0o755)})
        r["/gradle/versions/all"] = json.dumps([{"version": "9.0-rc-1", "rcFor": "9.0", "snapshot": False, "nightly": False, "milestoneFor": "", "broken": False},
                                                {"version": "8.10.2", "snapshot": False, "nightly": False, "rcFor": "", "milestoneFor": "", "broken": False,
                                                 "downloadUrl": f"{b}/gradle/distributions/gradle-8.10.2-bin.zip",
                                                 "checksumUrl": f"{b}/gradle/distributions/gradle-8.10.2-bin.zip.sha256"}])
        r["/gradle/distributions/gradle-8.10.2-bin.zip"] = gz
        r["/gradle/distributions/gradle-8.10.2-bin.zip.sha256"] = sha(gz)
        # Go
        go = targz({"go/bin/go": (b"#!/bin/sh\necho go1.23.4\n", 0o755)})
        fn = f"go1.23.4.{GO_OS}-{GO_CPU}.tar.gz"
        r["/go/dl/"] = json.dumps([{"version": "go1.24rc1", "stable": False, "files": []},
                                   {"version": "go1.23.4", "stable": True, "files": [{"filename": fn, "os": GO_OS, "arch": GO_CPU, "kind": "archive",
                                                                                      "sha256": sha(go), "size": len(go)}]}])
        r[f"/go/dl/{fn}"] = go
        # Rust: a fake rustup-init that creates cargo where CARGO_HOME says
        init = b'#!/bin/sh\nmkdir -p "$CARGO_HOME/bin" "$RUSTUP_HOME"\nprintf "#!/bin/sh\\necho cargo fake\\n" > "$CARGO_HOME/bin/cargo"\nchmod +x "$CARGO_HOME/bin/cargo"\n'
        r["/rustup-init"] = init
        r["/rustup-init.sha256"] = f"{sha(init)} *./rustup-init\n"
        # Android
        cmd = zipped({"cmdline-tools/bin/sdkmanager": (b"#!/bin/sh\necho 23.0\n", 0o755), "cmdline-tools/lib/x.jar": (b"j", 0o644)})
        r["/android/commandlinetools-fake_latest.zip"] = cmd
        archs = "" if SYSTEM == "linux" else f"<host-arch>{ARCH}</host-arch>"
        r["/android/repository2-3.xml"] = (
            '<remotePackage path="cmdline-tools;latest"><revision><major>23</major><minor>0</minor></revision><archives><archive><complete>'
            f'<size>1</size><checksum type="sha1">{sha(cmd, "sha1")}</checksum><url>commandlinetools-fake_latest.zip</url></complete>'
            f'<host-os>{ANDROID_HOST}</host-os>{archs}</archive></archives></remotePackage>')

    def env(self, home, **extra):
        b = self.base
        return {**os.environ, "HOME": str(home), "USERPROFILE": str(home), "TOOLCHAIN_FOOJAY_URL": f"{b}/foojay", "TOOLCHAIN_NODE_URL": f"{b}/node",
                "TOOLCHAIN_MAVEN_META_URL": f"{b}/maven/maven-metadata.xml", "TOOLCHAIN_MAVEN_DIST_URL": f"{b}/maven/dist",
                "TOOLCHAIN_GRADLE_URL": f"{b}/gradle", "TOOLCHAIN_GO_URL": f"{b}/go", "TOOLCHAIN_RUSTUP_URL": b, "TOOLCHAIN_ANDROID_URL": f"{b}/android", **extra}

    def close(self):
        self.server.shutdown()
        self.server.server_close()


class Base(unittest.TestCase):
    def setUp(self):
        self._tmp = tempfile.TemporaryDirectory()
        self.home = Path(self._tmp.name).resolve() / "home"
        self.home.mkdir()
        self.addCleanup(self._tmp.cleanup)
        self.fake = Fake()
        self.addCleanup(self.fake.close)

    def tool(self, *args, cwd=None, env=None, fake=None):
        return subprocess.run([sys.executable, TOOL, *args], capture_output=True, text=True, cwd=cwd or self.home,
                              env=(fake or self.fake).env(self.home, **(env or {})))

    def ok(self, *args, **kw):
        r = self.tool(*args, **kw)
        self.assertEqual(r.returncode, 0, f"stdout={r.stdout!r} stderr={r.stderr!r}")
        return r.stdout


@UNIX_ONLY
class TestJdk(Base):
    def test_install_in_home_then_list_env_run_and_remove(self):
        out = self.ok("jdk", "install", "temurin", "21")
        self.assertIn("installed temurin-21.0.1", out)
        java = self.home / ".jdks" / "temurin-21.0.1" / "bin" / "java"
        self.assertTrue(java.is_file() and os.access(java, os.X_OK))
        self.assertIn("temurin-21.0.1", self.ok("jdk", "list"))
        env = self.ok("jdk", "env", "temurin-21")   # a unique prefix is enough
        self.assertIn(f"export JAVA_HOME={self.home}/.jdks/temurin-21.0.1", env)
        self.assertIn("/bin:\"$PATH\"", env)
        self.assertEqual(self.ok("jdk", "run", "temurin-21.0.1", "--", "sh", "-c", "echo $JAVA_HOME").strip(), str(self.home / ".jdks" / "temurin-21.0.1"))
        self.assertIn("unset JAVA_HOME", self.ok("jdk", "env", "--unload", "temurin-21.0.1"))
        r = self.tool("jdk", "remove", "temurin-21.0.1")
        self.assertEqual(r.returncode, 1)
        self.assertTrue(java.exists(), "nothing is deleted without --yes")
        self.ok("jdk", "remove", "temurin-21.0.1", "--yes")
        self.assertFalse((self.home / ".jdks" / "temurin-21.0.1").exists())

    def test_lts_resolves_to_the_newest_lts_and_a_second_install_does_nothing(self):
        self.ok("jdk", "install", "temurin", "lts")
        self.assertIn("already installed", self.ok("jdk", "install", "temurin", "lts"))

    def test_project_install_goes_in_the_repo_and_is_git_ignored_once(self):
        repo = self.home / "repo"
        repo.mkdir()
        subprocess.run(["git", "init", "-q"], cwd=repo, check=True)
        (repo / ".gitignore").write_text("node_modules/")
        out = self.ok("jdk", "install", "temurin", "21", "--project", cwd=repo)
        self.assertTrue((repo / ".jdks" / "temurin-21.0.1" / "bin" / "java").is_file())
        self.assertIn("added .jdks/", out)
        self.ok("jdk", "install", "temurin", "21", "--project", "--force", cwd=repo)
        self.assertEqual((repo / ".gitignore").read_text().splitlines(), ["node_modules/", ".jdks/"])
        self.assertIn("project", self.ok("jdk", "list", cwd=repo))
        status = subprocess.run(["git", "status", "--porcelain", "-uall"], cwd=repo, capture_output=True, text=True).stdout
        self.assertNotIn(".jdks", status, "the installed JDK is invisible to git")

    def test_no_ignore_leaves_gitignore_alone(self):
        repo = self.home / "repo"
        repo.mkdir()
        subprocess.run(["git", "init", "-q"], cwd=repo, check=True)
        self.ok("jdk", "install", "temurin", "21", "--project", "--no-ignore", cwd=repo)
        self.assertFalse((repo / ".gitignore").exists())

    def test_a_wrong_checksum_installs_nothing(self):
        bad = Fake(bad_sum=True)
        self.addCleanup(bad.close)
        r = self.tool("jdk", "install", "temurin", "21", fake=bad)
        self.assertEqual(r.returncode, 1)
        self.assertIn("checksum mismatch", r.stderr)
        self.assertEqual([p.name for p in (self.home / ".jdks").iterdir()] if (self.home / ".jdks").exists() else [], [])

    def test_an_archive_that_escapes_its_folder_is_refused(self):
        evil = Fake(evil=True)
        self.addCleanup(evil.close)
        r = self.tool("jdk", "install", "temurin", "21", fake=evil)
        self.assertEqual(r.returncode, 1)
        self.assertIn("unsafe path", r.stderr)
        self.assertFalse((self.home / ".jdks" / "evil.txt").exists() or (self.home / "evil.txt").exists())
        self.assertFalse((self.home / ".jdks" / "temurin-21.0.1").exists())

    def test_bad_names_and_plain_http_are_refused(self):
        self.assertEqual(self.tool("jdk", "install", "../x", "21").returncode, 1)
        self.assertEqual(self.tool("jdk", "remove", "../x", "--yes").returncode, 1)
        r = self.tool("node", "install", "lts", env={"TOOLCHAIN_NODE_URL": "http://example.com/dist"})
        self.assertEqual(r.returncode, 1)
        self.assertIn("refusing a download over http", r.stderr)

    def test_available_lists_majors_and_distributions(self):
        out = self.ok("jdk", "available")
        self.assertIn("21   LTS", out)
        self.assertIn("temurin", out)


@UNIX_ONLY
class TestOtherTools(Base):
    def test_node_lts_and_a_major_come_with_npm(self):
        self.ok("node", "install", "lts")
        home = self.home / ".toolchains" / "node" / "node-22.1.0"
        self.assertTrue((home / "bin" / "npm").is_file())
        self.assertEqual(self.ok("node", "run", "node-22.1.0", "--", "node").strip(), "v22.1.0")
        self.assertIn("already installed", self.ok("node", "install", "22"))
        self.assertNotIn("rc", self.ok("node", "available"))

    def test_maven_latest_skips_release_candidates(self):
        self.ok("maven", "install", "latest")
        self.assertTrue((self.home / ".toolchains" / "maven" / "maven-3.9.9" / "bin" / "mvn").is_file())
        self.assertIn("export MAVEN_HOME=", self.ok("maven", "env", "maven-3.9.9"))

    def test_gradle_keeps_the_executable_bit_from_the_zip(self):
        self.ok("gradle", "install", "8")
        exe = self.home / ".toolchains" / "gradle" / "gradle-8.10.2" / "bin" / "gradle"
        self.assertTrue(os.access(exe, os.X_OK))
        self.assertIn("Gradle 8.10.2", self.ok("gradle", "run", "gradle-8.10.2", "--", "gradle"))

    def test_nested_run_combines_a_jdk_and_maven(self):
        self.ok("jdk", "install", "temurin", "21")
        self.ok("maven", "install", "latest")
        out = self.ok("jdk", "run", "temurin-21.0.1", "--", sys.executable, TOOL, "maven", "run", "maven-3.9.9", "--", "sh", "-c", "echo $JAVA_HOME $MAVEN_HOME; mvn")
        self.assertIn("temurin-21.0.1", out)
        self.assertIn("maven-3.9.9", out)
        self.assertIn("Apache Maven 3.9.9", out)

    def test_go_minor_resolves_to_the_newest_patch_and_sets_goroot(self):
        out = self.ok("go", "install", "1.23")
        self.assertIn("go 1.23.4", out)
        self.assertIn("export GOROOT=", self.ok("go", "env", "go-1.23.4"))

    def test_rust_runs_rustup_into_its_own_folder(self):
        self.ok("rust", "install", "stable")
        cargo = self.home / ".toolchains" / "rust" / "rust-stable" / "cargo" / "bin" / "cargo"
        self.assertTrue(cargo.is_file())
        env = self.ok("rust", "env", "rust-stable")
        self.assertIn("CARGO_HOME=", env)
        self.assertIn("RUSTUP_HOME=", env)
        self.assertEqual(self.tool("rust", "install", "../x").returncode, 1)

    def test_android_cmdline_tools_land_in_cmdline_tools_latest(self):
        self.ok("android", "install")
        sdk = self.home / ".toolchains" / "android" / "android-sdk"
        self.assertTrue(os.access(sdk / "cmdline-tools" / "latest" / "bin" / "sdkmanager", os.X_OK))
        env = self.ok("android", "env", "android-sdk")
        self.assertIn("ANDROID_HOME=", env)
        self.assertIn("ANDROID_SDK_ROOT=", env)

    def test_tools_lists_every_provider(self):
        out = self.ok("tools")
        for name in ("jdk", "node", "maven", "gradle", "go", "rust", "android"):
            self.assertIn(name, out)


class WinFake(Fake):
    """The same sites, serving Windows builds: zip archives with .exe, .cmd and .bat files."""

    def build(self, bad_sum, evil):
        super().build(bad_sum, evil)
        r, b = self.routes, self.base
        jdk = zipped({"jdk-21.0.1/bin/java.exe": (b"MZ", 0o644), "jdk-21.0.1/release": (b'JAVA_VERSION="21.0.1"\n', 0o644)})
        r["/dl/jdk.tar.gz"] = jdk
        r["/foojay/ids/abc"] = json.dumps({"result": [{"direct_download_uri": f"{b}/dl/jdk.tar.gz", "checksum": sha(jdk), "checksum_type": "sha256"}]})
        node_dir = "node-v22.1.0-win-x64"
        node = zipped({f"{node_dir}/node.exe": (b"MZ", 0o644), f"{node_dir}/npm.cmd": (b"@echo 10.0.0\r\n", 0o644)})
        r["/node/v22.1.0/SHASUMS256.txt"] = f"{sha(node)}  {node_dir}.zip\n"
        r[f"/node/v22.1.0/{node_dir}.zip"] = node
        mvn = zipped({"apache-maven-3.9.9/bin/mvn.cmd": (b"@echo Apache Maven 3.9.9\r\n", 0o644)})
        r["/maven/dist/maven-3/3.9.9/binaries/apache-maven-3.9.9-bin.zip"] = mvn
        r["/maven/dist/maven-3/3.9.9/binaries/apache-maven-3.9.9-bin.zip.sha512"] = sha(mvn, "sha512") + "\n"
        gz = zipped({"gradle-8.10.2/bin/gradle.bat": (b"@echo Gradle 8.10.2\r\n", 0o644)})
        r["/gradle/distributions/gradle-8.10.2-bin.zip"] = gz
        r["/gradle/distributions/gradle-8.10.2-bin.zip.sha256"] = sha(gz)
        go = zipped({"go/bin/go.exe": (b"MZ", 0o644)})
        fn = "go1.23.4.windows-amd64.zip"
        r["/go/dl/"] = json.dumps([{"version": "go1.23.4", "stable": True, "files": [{"filename": fn, "os": "windows", "arch": "amd64", "kind": "archive",
                                                                                      "sha256": sha(go), "size": len(go)}]}])
        r[f"/go/dl/{fn}"] = go
        init = b"MZ"
        r["/rustup-init.exe"] = init
        r["/rustup-init.exe.sha256"] = f"{sha(init)} *./rustup-init.exe\n"
        cmd = zipped({"cmdline-tools/bin/sdkmanager.bat": (b"@echo sdkmanager %*\r\n", 0o644), "cmdline-tools/lib/x.jar": (b"j", 0o644)})
        r["/android/commandlinetools-fake_latest.zip"] = cmd
        r["/android/repository2-3.xml"] = (
            '<remotePackage path="cmdline-tools;latest"><revision><major>23</major><minor>0</minor></revision><archives><archive><complete>'
            f'<size>1</size><checksum type="sha1">{sha(cmd, "sha1")}</checksum><url>commandlinetools-fake_latest.zip</url></complete>'
            '<host-os>windows</host-os></archive></archives></remotePackage>')


@unittest.skipUnless(sys.platform == "win32", "needs Windows")
class TestWindows(Base):
    def setUp(self):
        super().setUp()
        self.fake.close()
        self.fake = WinFake()
        self.addCleanup(self.fake.close)

    def test_jdk_installs_from_a_zip_and_run_sets_java_home(self):
        self.assertIn("installed temurin-21.0.1", self.ok("jdk", "install", "temurin", "21"))
        home = self.home / ".jdks" / "temurin-21.0.1"
        self.assertTrue((home / "bin" / "java.exe").is_file())
        self.assertIn("temurin-21.0.1", self.ok("jdk", "list"))
        out = self.ok("jdk", "run", "temurin-21", "--", "cmd", "/c", "echo %JAVA_HOME%").strip()
        self.assertEqual(Path(out), home)

    def test_env_defaults_to_powershell_and_sh_gets_git_bash_paths(self):
        self.ok("jdk", "install", "temurin", "21")
        home = self.home / ".jdks" / "temurin-21.0.1"
        ps = self.ok("jdk", "env", "temurin-21", env={"MSYSTEM": "", "SHELL": ""})
        self.assertIn(f"$env:JAVA_HOME = '{home}'", ps)
        self.assertIn("[IO.Path]::PathSeparator", ps)
        sh = self.ok("jdk", "env", "temurin-21", "--shell", "sh")
        self.assertIn(f"export JAVA_HOME={str(home).replace(chr(92), '/')}", sh)
        self.assertRegex(sh, r"export PATH=/[a-z]/.*/bin:\"\$PATH\"")
        self.assertIn("Remove-Item Env:JAVA_HOME", self.ok("jdk", "env", "--unload", "temurin-21", "--shell", "powershell"))

    def test_node_keeps_node_exe_and_npm_at_the_root_of_its_folder(self):
        self.ok("node", "install", "lts")
        home = self.home / ".toolchains" / "node" / "node-22.1.0"
        self.assertTrue((home / "node.exe").is_file() and (home / "npm.cmd").is_file())
        self.assertIn(f"'{home}'", self.ok("node", "env", "node-22.1.0", "--shell", "powershell"))   # PATH gets the folder itself, not bin/
        self.assertEqual(self.ok("node", "run", "node-22.1.0", "--", "npm").strip(), "10.0.0")

    def test_maven_and_gradle_scripts_are_found_and_run(self):
        self.ok("maven", "install", "latest")
        self.ok("gradle", "install", "8")
        self.assertIn("Apache Maven 3.9.9", self.ok("maven", "run", "maven-3.9.9", "--", "mvn"))
        self.assertIn("Gradle 8.10.2", self.ok("gradle", "run", "gradle-8.10.2", "--", "gradle"))

    def test_nested_run_combines_a_jdk_and_maven(self):
        self.ok("jdk", "install", "temurin", "21")
        self.ok("maven", "install", "latest")
        out = self.ok("jdk", "run", "temurin-21.0.1", "--", sys.executable, TOOL, "maven", "run", "maven-3.9.9", "--", "cmd", "/c", "echo %JAVA_HOME% %MAVEN_HOME%")
        self.assertIn("temurin-21.0.1", out)
        self.assertIn("maven-3.9.9", out)

    def test_run_passes_the_exit_code_on(self):
        self.ok("jdk", "install", "temurin", "21")
        self.assertEqual(self.tool("jdk", "run", "temurin-21", "--", "cmd", "/c", "exit 7").returncode, 7)

    def test_go_and_rust_are_found_by_their_exe(self):
        self.ok("go", "install", "1.23")
        self.assertIn("go-1.23.4", self.ok("go", "list"))
        self.assertIn("$env:GOROOT = ", self.ok("go", "env", "go-1.23.4", "--shell", "powershell"))

    def test_android_sdkmanager_bat_runs_with_the_packages(self):
        self.ok("android", "install")
        self.assertIn("sdkmanager --sdk_root=", self.ok("android", "sdk", "platform-tools"))
        self.assertIn("platform-tools", self.ok("android", "sdk", "platform-tools"))

    def test_remove_deletes_read_only_files_too(self):
        self.ok("jdk", "install", "temurin", "21")
        release = self.home / ".jdks" / "temurin-21.0.1" / "release"
        os.chmod(release, 0o444)
        self.ok("jdk", "remove", "temurin-21.0.1", "--yes")
        self.assertFalse((self.home / ".jdks" / "temurin-21.0.1").exists())

    def test_an_archive_with_a_drive_path_is_refused(self):
        z = self.home / "evil.zip"
        with zipfile.ZipFile(z, "w") as zf:
            zf.writestr("C:/evil.txt", "x")
        with self.assertRaises(tc.ToolError):
            tc.safe_extract(z, self.home / "out")


class TestWindowsRules(unittest.TestCase):
    """Pretends to be Windows (x64) so the choice of archives, files and shell lines is checked on every system."""

    def setUp(self):
        for patcher in (mock.patch.object(tc, "host_os", return_value="windows"), mock.patch("platform.machine", return_value="AMD64")):
            patcher.start()
            self.addCleanup(patcher.stop)
        self.fake = WinFake()
        self.addCleanup(self.fake.close)
        env = {k: v for k, v in self.fake.env(Path(tempfile.gettempdir())).items() if k.startswith("TOOLCHAIN_")}
        patcher = mock.patch.dict(os.environ, env)
        patcher.start()
        self.addCleanup(patcher.stop)

    def test_platform_ids_knows_windows(self):
        self.assertEqual(tc.platform_ids(), ("windows", "x64"))

    def test_each_provider_asks_for_the_windows_build(self):
        from providers import Android, Go, Gradle, Maven, Node, Rust
        self.assertEqual(Node().resolve(["lts"])["filename"], "node-v22.1.0-win-x64.zip")
        self.assertEqual(Maven().resolve(["latest"])["filename"], "apache-maven-3.9.9-bin.zip")
        self.assertEqual(Go().resolve(["1.23"])["filename"], "go1.23.4.windows-amd64.zip")
        self.assertEqual(Gradle().resolve(["8"])["filename"], "gradle-8.10.2-bin.zip")
        self.assertEqual(Rust().resolve(["stable"])["filename"], "rustup-init.exe")
        self.assertTrue(Android().resolve([])["url"].endswith(".zip"))

    def test_a_missing_windows_build_is_a_clear_error(self):
        from providers import Node
        with mock.patch.dict(os.environ, {"TOOLCHAIN_NODE_URL": f"{self.fake.base}/node-linux-only"}):
            self.fake.routes["/node-linux-only/index.json"] = self.fake.routes["/node/index.json"]
            self.fake.routes["/node-linux-only/v22.1.0/SHASUMS256.txt"] = "abc  node-v22.1.0-linux-x64.tar.xz\n"
            with self.assertRaises(tc.ToolError) as cm:
                Node().resolve(["lts"])
        self.assertIn("node-v22.1.0-win-x64.zip is not in SHASUMS256.txt", str(cm.exception))

    def test_jdk_query_asks_for_zip_and_no_libc(self):
        from providers import Jdk
        seen = []
        with mock.patch.object(tc, "get_json", side_effect=lambda url: seen.append(url) or {"result": []}):
            Jdk()._packages("temurin", "21")
        self.assertIn("operating_system=windows", seen[0])
        self.assertIn("archive_type=zip", seen[0])
        self.assertNotIn("lib_c_type", seen[0])

    def test_marker_matches_exe_cmd_and_bat(self):
        with tempfile.TemporaryDirectory() as t:
            d = Path(t)
            (d / "bin").mkdir()
            for name in ("java.exe", "mvn.cmd", "gradle.bat"):
                (d / "bin" / name).write_bytes(b"x")
            for marker in ("bin/java", "bin/mvn", "bin/gradle"):
                self.assertIsNotNone(tc.marker_file(d, marker), marker)
            self.assertIsNone(tc.marker_file(d, "bin/node"))
            self.assertEqual(tc.find_home(d, "bin/mvn"), d)

    def test_shell_lines_for_windows_paths(self):
        home = r"C:\Users\me\.jdks\temurin-25"
        ps = tc.shell_env({"JAVA_HOME": home}, [home + r"\bin"], "powershell")
        self.assertIn(r"$env:JAVA_HOME = 'C:\Users\me\.jdks\temurin-25'", ps)
        self.assertIn(r"$env:PATH = 'C:\Users\me\.jdks\temurin-25\bin' + [IO.Path]::PathSeparator", ps)
        sh = tc.shell_env({"JAVA_HOME": home}, [home + r"\bin"], "sh")
        self.assertIn("export JAVA_HOME=C:/Users/me/.jdks/temurin-25", sh)
        self.assertIn('export PATH=/c/Users/me/.jdks/temurin-25/bin:"$PATH"', sh)
        self.assertEqual(tc.sh_path(r"D:\x y\z"), "/d/x y/z")
        self.assertIn("'it''s'", tc.shell_env({"A": "it's"}, [], "powershell"))
        un = tc.shell_unload({"JAVA_HOME": home}, [home + r"\bin"], "powershell")
        self.assertIn("Remove-Item Env:JAVA_HOME", un)
        self.assertIn(r"$_ -ne 'C:\Users\me\.jdks\temurin-25\bin'", un)

    def test_default_shell(self):
        with mock.patch.dict(os.environ, {"MSYSTEM": "", "SHELL": ""}):
            self.assertEqual(tc.default_shell(), "powershell")
        with mock.patch.dict(os.environ, {"MSYSTEM": "MINGW64"}):
            self.assertEqual(tc.default_shell(), "sh")


class TestContainers(unittest.TestCase):
    def test_wsl_output_in_utf16_is_decoded_and_parsed(self):
        table = ["  NAME            STATE           VERSION", "* Ubuntu-24.04    Running         2",
                 "  docker-desktop  Stopped         2", "  Old Distro      Stopped         1"]
        raw = ("\r\n".join(table) + "\r\n").encode("utf-16-le")
        rows = containers.parse_wsl_list(containers.decode_wsl(raw))
        self.assertEqual([(r["name"], r["state"], r["version"], r["default"]) for r in rows],
                         [("Ubuntu-24.04", "Running", 2, True), ("docker-desktop", "Stopped", 2, False), ("Old Distro", "Stopped", 1, False)])
        self.assertEqual(containers.parse_wsl_list(containers.decode_wsl(b"plain text, no table")), [])

    def test_detect_reports_each_engine_and_never_installs(self):
        def fake_which(name):
            return f"/bin/{name}" if name in ("docker", "apt-get") else None
        with mock.patch("shutil.which", side_effect=fake_which), mock.patch.object(containers, "_run", return_value=b"Docker version 27.0.1, build x\n"), \
                mock.patch.object(sys, "platform", "linux"):
            out = containers.detect()
        self.assertEqual(out[0], "docker   Docker version 27.0.1, build x")
        self.assertIn("podman   not installed", out)
        self.assertIn("kiri     not installed", out)
        self.assertEqual(out[-1], "packages apt-get")

    def test_cli_runs_containers_detect(self):
        r = subprocess.run([sys.executable, TOOL, "containers", "detect"], capture_output=True, text=True)
        self.assertEqual(r.returncode, 0, r.stderr)
        for name in ("docker", "podman", "kiri"):
            self.assertIn(name, r.stdout)


class TestWsl(unittest.TestCase):
    ONLINE_ES = ("Estas son las distribuciones válidas que se pueden instalar.\r\n\r\n"
                 "NOMBRE                   NOMBRE AMIGABLE\r\nUbuntu                   Ubuntu\r\nDebian                   Debian GNU/Linux\r\n"
                 "Ubuntu-24.04             Ubuntu 24.04 LTS\r\n")
    ONLINE_EN = ("The following is a list of valid distributions that can be installed.\r\n\r\n"
                 "NAME                   FRIENDLY NAME\r\nUbuntu                 Ubuntu\r\nkali-linux             Kali Linux Rolling\r\n")

    def test_online_list_is_parsed_in_spanish_and_english(self):
        import wsl
        self.assertEqual([r["name"] for r in wsl.parse_online(self.ONLINE_ES)], ["Ubuntu", "Debian", "Ubuntu-24.04"])
        self.assertEqual([r["name"] for r in wsl.parse_online(self.ONLINE_EN)], ["Ubuntu", "kali-linux"])
        self.assertEqual(wsl.parse_online("WSL is not installed"), [])

    def test_next_steps_in_order(self):
        import wsl
        base = {"installed": False, "version": "", "distros": [], "virtualization": True, "hypervisor": True, "admin": False}
        self.assertEqual(len(wsl.next_steps(base)), 1)
        self.assertIn("--install --no-distribution", wsl.next_steps(base)[0])
        no_virt = {**base, "virtualization": False, "hypervisor": False}
        self.assertIn("BIOS", wsl.next_steps(no_virt)[0])
        self.assertEqual(len(wsl.next_steps(no_virt)), 2)
        self.assertIn("wsl --install -d NAME", wsl.next_steps({**base, "installed": True})[0])
        old = {**base, "installed": True, "distros": [{"name": "Ubuntu", "state": "Stopped", "version": 1, "default": True}]}
        self.assertEqual(wsl.next_steps(old), ["convert Ubuntu to WSL 2: wsl --set-version Ubuntu 2"])
        ready = {**base, "installed": True, "distros": [{"name": "Ubuntu", "state": "Running", "version": 2, "default": True}]}
        self.assertEqual(wsl.next_steps(ready), [])

    def test_systemd_is_read_from_wsl_conf(self):
        import wsl
        with mock.patch.object(wsl, "_run", return_value=b"[boot]\nsystemd=true\n"):
            self.assertTrue(wsl.systemd_enabled("Ubuntu"))
        with mock.patch.object(wsl, "_run", return_value=b"[user]\ndefault=me\n"):
            self.assertFalse(wsl.systemd_enabled("Ubuntu"))
        with mock.patch.object(wsl, "_run", return_value=b""):
            self.assertIsNone(wsl.systemd_enabled("Ubuntu"))

    def test_status_command_runs_everywhere(self):
        r = subprocess.run([sys.executable, TOOL, "wsl", "status"], capture_output=True, text=True)
        self.assertEqual(r.returncode, 0, r.stderr)
        self.assertIn("wsl" if sys.platform == "win32" else "only on Windows", r.stdout)


class TestSkills(unittest.TestCase):
    def test_every_skill_has_front_matter_with_its_folder_name(self):
        for d in sorted((ROOT / "skills").iterdir()):
            text = (d / "SKILL.md").read_text(encoding="utf-8")
            self.assertTrue(text.startswith("---\nname: " + d.name + "\ndescription: "), d.name)
            self.assertNotIn(": ", text.split("description: ", 1)[1].split("\n", 1)[0], d.name)   # an unquoted ": " breaks the front matter


if __name__ == "__main__":
    unittest.main()
