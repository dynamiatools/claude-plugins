"""The name of a saved MySQL connection, related to the workspace or to one repo in workspace.toml.

    [mysql]                   every repo
    connection = "local_dev"
    [repos.erp.mysql]         one repo; wins over [mysql]
    connection = "erp_local"

Only the name is stored, never a host or a password. The connection itself is made and kept by the dynamia-mysql
plugin (`mysql-tool conn-add`); this plugin does not check that it exists or that dynamia-mysql is installed, so
without it the reference is just a note. Only these tables are edited, the rest of the file stays as it is.
"""
from __future__ import annotations

import json
import re

from .core import Workspace, die
from .devenv import edit

CONN = re.compile(r"[\w.-]+")


def header(repo: str | None) -> str:
    return f"repos.{repo}.mysql" if repo else "mysql"


def connection(ws: Workspace, repo: str | None = None) -> str | None:
    """The connection name for a repo (its own, else the workspace's), or for the workspace when repo is None."""
    own = (ws.repo_cfg(repo).get("mysql") or {}).get("connection") if repo else None
    name = own or (ws.get("mysql", default={}) or {}).get("connection")
    return str(name) if name else None


def collect(ws: Workspace) -> list[tuple[str, str]]:
    rows = []
    if (ws.get("mysql", default={}) or {}).get("connection"):
        rows.append(("all", str(ws.get("mysql")["connection"])))
    for r in ws.repo_names():
        c = (ws.repo_cfg(r).get("mysql") or {}).get("connection")
        if c:
            rows.append((r, str(c)))
    return rows


def context_lines(ws: Workspace) -> list[str]:
    """For `context`: tells the agent which saved connection belongs to the workspace, so it can use /dynamia-mysql:* with it."""
    rows = collect(ws)
    if not rows:
        return []
    return ["MySQL connections (names saved with dynamia-mysql; use them with its skills if installed): "
            + ", ".join(f"{s}={n}" for s, n in rows)]


def write(ws: Workspace, repo: str | None, value: str | None) -> None:
    import tomllib
    path = ws.cfg_path
    before = path.read_text()
    after = edit(before, repo, "connection", value, header(repo))
    if after == before:
        return
    try:
        data = tomllib.loads(after)
    except tomllib.TOMLDecodeError as e:
        die(f"could not edit {path} safely ({e}); edit it by hand under [{header(repo)}]")
    node = data
    for key in (["repos", repo] if repo else []) + ["mysql"]:
        node = node.get(key, {}) if isinstance(node, dict) else {}
    if (node.get("connection") if isinstance(node, dict) else None) != value:
        die(f"could not edit {path} safely (the result does not hold the change); edit it by hand under [{header(repo)}]")
    path.write_text(after)


def cmd_mysql(ws: Workspace, args: list[str]) -> int:
    sub, rest = (args[0], args[1:]) if args else ("list", [])
    repo = None
    if "--repo" in rest:
        i = rest.index("--repo")
        if i + 1 >= len(rest):
            die("--repo needs a repo name")
        repo = rest[i + 1]
        rest = rest[:i] + rest[i + 2:]
        if repo not in ws.repo_names():
            die(f"unknown repo '{repo}' (known: {', '.join(ws.repo_names()) or 'none'})")
    scope = repo or "all repos"
    if sub == "list":
        if "--json" in rest:
            print(json.dumps({"repos": ws.repo_names(), "connections": [{"scope": s, "connection": n} for s, n in collect(ws)]}))
            return 0
        rows = collect(ws)
        for s, n in rows:
            print(f"{s:<14} {n}")
        if not rows:
            print("(no MySQL connection related; add one with: ms-workspace mysql set NAME [--repo R])")
        return 0
    if sub == "set":
        if not rest or not CONN.fullmatch(rest[0]):
            die("usage: mysql set NAME [--repo R]   (NAME: letters, digits, _ . -; a connection saved with mysql-tool conn-add)")
        write(ws, repo, rest[0])
        ws.log("mysql", "ok", repo or "", "", f"set {rest[0]}")
        print(f"set      {rest[0]} for {scope} in {ws.cfg_path}")
        print("         the connection itself lives in dynamia-mysql (mysql-tool conn-list); nothing was checked here")
        return 0
    if sub in ("rm", "remove"):
        if not any(s == (repo or "all") for s, _ in collect(ws)):
            print(f"absent   no connection for {scope}")
            return 0
        write(ws, repo, None)
        ws.log("mysql", "ok", repo or "", "", "removed")
        print(f"removed  the connection for {scope}")
        return 0
    if sub == "show":
        name = connection(ws, repo)
        print(name or "")
        return 0 if name else 1
    die("usage: mysql [list [--json] | set NAME [--repo R] | rm [--repo R] | show [--repo R]]")
