import json
import os
import subprocess
import sys
import tempfile
import unittest

from _env import HERE, Home, load

tool = load("mysql-tool")
GUARD = os.path.join(HERE, "..", "bin", "mysql-guard")
FAKE = os.path.join(HERE, "fake_client.py")


def add_profiles(home, text):
    with open(os.path.join(home.dir.name, "profiles.toml"), "a") as fh:
        fh.write(text)


def profile(name, host):
    return '[profiles.%s]\nhost="%s"\nuser="dba"\nsecret="PROD_PW"\nclient="%s"\n' % (name, host, FAKE)


class ExecUpdateTool(unittest.TestCase):
    def setUp(self):
        self.h = Home()
        add_profiles(self.h, profile("loc", "localhost") + profile("loc6", "::1") + profile("remote", "db.example.com"))

    def tearDown(self):
        self.h.close()

    def run_tool(self, name, sql):
        return tool.main(["exec-update", name, sql])

    def test_runs_an_update_with_where_on_a_local_connection(self):
        for name in ("loc", "loc6"):
            self.assertEqual(self.run_tool(name, "UPDATE shop.orders SET status='x' WHERE id = 5"), 0)
        self.assertEqual(self.run_tool("loc", "update t set a=(select max(b) from u where c=1) where id in (1,2)"), 0)
        self.assertEqual(len(self.h.calls()), 3)
        self.assertNotIn("--init-command=SET SESSION TRANSACTION READ ONLY", self.h.calls()[0]["args"])

    def test_refuses_a_remote_connection(self):
        self.assertNotEqual(self.run_tool("remote", "UPDATE t SET a=1 WHERE id=1"), 0)
        self.assertEqual(self.h.calls(), [])

    def test_refuses_missing_or_trivial_where_and_other_sql(self):
        for sql in ("UPDATE t SET a=1", "UPDATE t SET a=(SELECT 1 FROM u WHERE x=1)", "UPDATE t SET a=1 WHERE 1",
                    "UPDATE t SET a=1 WHERE 1=1", "UPDATE t SET a=1 WHERE true", "UPDATE t SET a=1 WHERE id=1; UPDATE u SET b=2 WHERE id=2",
                    "UPDATE mysql.user SET a=1 WHERE id=1", "UPDATE t JOIN u ON t.a=u.a SET t.b=1 WHERE u.id=1",
                    "UPDATE t SET a='@@ENV:PROD_PW@@' WHERE id=1", "DELETE FROM t WHERE id=1", "SELECT 1", "UPDATE t SET a=sleep(5) WHERE id=1"):
            with self.subTest(sql=sql):
                self.assertNotEqual(self.run_tool("loc", sql), 0)
        self.assertEqual(self.h.calls(), [])


class ExecUpdateGuard(unittest.TestCase):
    def setUp(self):
        self.dir = tempfile.TemporaryDirectory()

    def tearDown(self):
        self.dir.cleanup()

    def run_guard(self, cmd):
        env = {**os.environ, "DYNAMIA_MYSQL_HOME": self.dir.name}
        p = subprocess.run([sys.executable, GUARD], input=json.dumps({"tool_name": "Bash", "tool_input": {"command": cmd}}),
                           capture_output=True, text=True, env=env)
        if p.returncode == 2:
            return "deny", p.stderr
        return (json.loads(p.stdout)["hookSpecificOutput"]["permissionDecision"] if p.stdout.strip() else "none"), p.stdout

    def test_update_asks_and_shows_the_statement(self):
        kind, out = self.run_guard('mysql-tool exec-update loc "UPDATE t SET a=1 WHERE id=7"')
        self.assertEqual(kind, "ask")
        self.assertIn("UPDATE t SET a=1 WHERE id=7", out)
        self.assertEqual(self.run_guard("python3 /x/bin/mysql-tool exec-update loc 'UPDATE t SET a=1 WHERE id=7' --db shop")[0], "ask")

    def test_update_without_where_or_with_extras_is_denied(self):
        for cmd in ('mysql-tool exec-update loc "UPDATE t SET a=1"', 'mysql-tool exec-update loc "UPDATE t SET a=1 WHERE id=1" && rm x',
                    'mysql-tool exec-update loc "UPDATE t SET a=1 WHERE id=1" > out', 'mysql-tool exec-update loc "UPDATE t SET a=1 WHERE id=1" -pSecret',
                    'mysql -e "UPDATE t SET a=1 WHERE id=1"'):
            with self.subTest(cmd=cmd):
                kind = self.run_guard(cmd)[0]
                self.assertIn(kind, ("deny", "ask") if "mysql -e" in cmd else ("deny",))
        self.assertEqual(self.run_guard('mysql-tool exec-update loc "UPDATE t SET a=1"')[0], "deny")

    def test_read_only_queries_are_allowed_without_asking(self):
        for cmd in ("mysql-tool query loc 'SELECT * FROM `orders` WHERE total > 10 AND created < NOW()'",
                    'mysql-tool query loc "SELECT * FROM orders WHERE total > 10 AND created < \'2026-01-01\'"',
                    "python3 /x/bin/mysql-tool query loc 'SELECT 1' --json", "mysql-tool inspect loc", "mysql-tool profiles"):
            with self.subTest(cmd=cmd):
                self.assertEqual(self.run_guard(cmd)[0], "allow")

    def test_a_shell_trick_around_a_query_is_not_allowed_silently(self):
        for cmd in ('mysql-tool query loc "SELECT 1" > out', 'mysql-tool query loc "SELECT $(id)"', 'mysql-tool query loc "SELECT 1" && rm x',
                    'mysql-tool query loc "SELECT 1" | tee o'):
            with self.subTest(cmd=cmd):
                self.assertNotEqual(self.run_guard(cmd)[0], "allow")


if __name__ == "__main__":
    unittest.main()
