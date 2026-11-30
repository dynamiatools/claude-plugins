"""Release view: what is waiting to be promoted from the integration branch to qa/main, and notes for it.

    ms-workspace release status [repo] [--fetch]
    ms-workspace release notes [repo] [--to qa] [--max 60]     markdown grouped by commit type
    ms-workspace release notes [repo] --ref main --since last-tag --body   notes for a GitHub Release

Release branches come from `release = ["qa", "main"]` in workspace.toml. Read-only apart from the optional fetch.
"""
from __future__ import annotations

import re

from .core import Workspace, die, git, git_ok, git_out

TYPES = [("feat", "Features"), ("fix", "Fixes"), ("perf", "Performance"), ("refactor", "Refactoring"), ("docs", "Documentation"),
         ("test", "Tests"), ("build", "Build"), ("ci", "CI"), ("chore", "Chores"), ("style", "Style"), ("revert", "Reverts")]
PREFIX = re.compile(r"^(\w+)(?:\(([^)]*)\))?(!)?:\s*(.*)$")


def ref(directory, name: str) -> str | None:
    for cand in (f"origin/{name}", name):
        if git_ok(directory, "rev-parse", "--verify", "--quiet", cand):
            return cand
    return None


def classify(subject: str) -> tuple[str, str, bool]:
    m = PREFIX.match(subject)
    if m and m.group(1).lower() in dict(TYPES):
        return m.group(1).lower(), m.group(4), bool(m.group(3))
    return "other", subject, False


def commits(directory, frm: str, to: str) -> list[dict]:
    fmt = "%h\x1f%an\x1f%cr\x1f%s\x1f%b\x1e"
    out = git_out(directory, "log", "--no-merges", f"--format={fmt}", f"{frm}..{to}")
    rows = []
    for rec in out.split("\x1e"):
        parts = rec.strip("\n").split("\x1f")
        if len(parts) >= 4 and parts[0].strip():
            kind, text, bang = classify(parts[3])
            rows.append({"hash": parts[0].strip(), "author": parts[1], "age": parts[2], "subject": parts[3], "kind": kind, "text": text,
                         "breaking": bang or "BREAKING CHANGE" in (parts[4] if len(parts) > 4 else "")})
    return rows


def targets(ws: Workspace, name: str | None) -> list[str]:
    repos = [name] if name else [r for r in ws.repo_names() if ws.repo_cfg(r).get("release")]
    for r in repos:
        if r not in ws.repo_names():
            die(f"unknown repo '{r}'")
    return repos


def cmd_status(ws: Workspace, args: list[str]) -> int:
    fetch = "--fetch" in args
    names = [a for a in args if not a.startswith("-")]
    repos = targets(ws, names[0] if names else None)
    if not repos:
        print("no repo has `release = [...]` in workspace.toml")
        return 0
    for r in repos:
        d, base = ws.repo_dir(r), ws.base(r)
        if fetch:
            git(d, "fetch", "origin", "--quiet")
        base_ref = ref(d, base)
        releases = ws.repo_cfg(r).get("release") or []
        if not releases:
            print(f"{r}: no release branches configured")
            continue
        for rel in releases:
            rel_ref = ref(d, rel)
            if not base_ref or not rel_ref:
                print(f"{r}: {base} -> {rel}: branch not found locally (try --fetch)")
                continue
            pending = commits(d, rel_ref, base_ref)
            drift = commits(d, base_ref, rel_ref)
            if not pending:
                print(f"{r}: {base} -> {rel}: up to date")
            else:
                kinds: dict[str, int] = {}
                for c in pending:
                    kinds[c["kind"]] = kinds.get(c["kind"], 0) + 1
                mix = ", ".join(f"{n} {k}" for k, n in sorted(kinds.items(), key=lambda kv: (-kv[1], kv[0])))
                stat = git(d, "diff", "--shortstat", f"{rel_ref}...{base_ref}").stdout.strip()
                print(f"{r}: {base} -> {rel}: {len(pending)} commit(s) waiting ({mix}), {len({c['author'] for c in pending})} author(s), oldest {pending[-1]['age']}"
                      + (f" | {stat}" if stat else ""))
                for c in pending[:5]:
                    print(f"    {c['hash']} {c['subject'][:90]}")
                if len(pending) > 5:
                    print(f"    ... and {len(pending) - 5} more")
                if any(c["breaking"] for c in pending):
                    print("    BREAKING: " + "; ".join(c["subject"][:60] for c in pending if c["breaking"])[:200])
            if drift:
                print(f"    WARNING {rel} has {len(drift)} commit(s) that {base} does not (hotfix drift): " + ", ".join(f"{c['hash']} {c['subject'][:40]}" for c in drift[:3]))
    return 0


def areas(directory, frm: str, to: str, top: int = 6) -> list[tuple[str, int]]:
    """Top-level folders touched by frm..to with their file counts (a cheap map of where the change is)."""
    out = git_out(directory, "diff", "--name-only", f"{frm}...{to}")
    counts: dict[str, int] = {}
    for line in out.splitlines():
        key = line.split("/", 1)[0] if "/" in line else "(root)"
        counts[key] = counts.get(key, 0) + 1
    return sorted(counts.items(), key=lambda kv: (-kv[1], kv[0]))[:top]


def render(rows: list[dict], limit: int, level: str = "###") -> list[str]:
    """Breaking changes first, then one section per commit type; every type gets a share of the lines."""
    out: list[str] = []
    if any(c["breaking"] for c in rows):
        out += [f"{level} Breaking changes", ""] + [f"- {c['subject']} ({c['hash']})" for c in rows if c["breaking"]] + [""]
    groups = [(title, [c for c in rows if c["kind"] == kind]) for kind, title in TYPES + [("other", "Other")]]
    groups = [(t, g) for t, g in groups if g]
    per_group = max(3, limit // max(1, len(groups)))
    for title, group in groups:
        out += [f"{level} {title} ({len(group)})", ""] + [f"- {c['text']}{' **BREAKING**' if c['breaking'] else ''} ({c['hash']})" for c in group[:per_group]]
        if len(group) > per_group:
            out.append(f"- ... and {len(group) - per_group} more")
        out.append("")
    return out


def cmd_notes(ws: Workspace, args: list[str]) -> int:
    """release notes [repo] [--to BRANCH] [--max N] | [--since last-tag|REF --ref BRANCH] [--body]

    Default: what waits to go from the base to a release branch. With --since, the commits in REF..--ref (default the
    base), which is what a GitHub Release needs: --ref main --since last-tag. --body prints only the markdown.
    """
    to, since, head, limit, body, names, it = None, None, None, 60, False, [], iter(args)
    for a in it:
        if a in ("--to", "--since", "--ref"):
            v = next(it, None)
            if v is None:
                die(f"release notes: {a} needs a value")
            if a == "--to":
                to = v
            elif a == "--since":
                since = v
            else:
                head = v
        elif a == "--max":
            try:
                limit = int(next(it))
            except (StopIteration, ValueError):
                die("--max needs a number")
        elif a == "--body":
            body = True
        elif a.startswith("-"):
            die(f"release notes: unknown option {a}")
        else:
            names.append(a)
    repos = targets(ws, names[0] if names else None)
    for r in repos:
        d, base = ws.repo_dir(r), ws.base(r)
        if since:
            top = ref(d, head or base)
            if not top:
                die(f"{r}: cannot find {head or base}")
            frm = since
            if since == "last-tag":
                frm = git_out(d, "describe", "--tags", "--abbrev=0", top)
                if not frm:
                    die(f"{r}: no tag reachable from {top}; pass --since <ref>")
            elif not git_ok(d, "rev-parse", "--verify", "--quiet", since):
                die(f"{r}: unknown ref '{since}'")
            title, lo, hi = f"{r}: {frm} -> {head or base}", frm, top
        else:
            rel = to or (ws.repo_cfg(r).get("release") or [None])[0]
            if not rel:
                print(f"{r}: no release branch configured")
                continue
            base_ref, rel_ref = ref(d, base), ref(d, rel)
            if not base_ref or not rel_ref:
                die(f"{r}: cannot find {base} or {rel}")
            title, lo, hi = f"{r}: {base} -> {rel}", rel_ref, base_ref
        pending = commits(d, lo, hi)
        if not body:
            print(f"## {title} ({len(pending)} change(s))")
        if not pending:
            print("Nothing to promote." if not since else "No commits since that point.")
            continue
        stat = git_out(d, "diff", "--shortstat", f"{lo}...{hi}")
        where = ", ".join(f"{k} ({n})" for k, n in areas(d, lo, hi))
        authors = sorted({c["author"] for c in pending})
        print(f"{len(pending)} commit(s) by {len(authors)} author(s)" + (f", {stat.strip()}" if stat else "") + ".")
        if where:
            print(f"Most touched: {where}.")
        print()
        print("\n".join(render(pending, limit)).rstrip())
    return 0


def cmd_release(ws: Workspace, args: list[str]) -> int:
    sub, rest = (args[0], args[1:]) if args else ("status", [])
    if sub == "status":
        return cmd_status(ws, rest)
    if sub == "notes":
        return cmd_notes(ws, rest)
    die("usage: release status [repo] [--fetch] | release notes [repo] [--to BRANCH | --since last-tag|REF [--ref BRANCH]] [--max N] [--body]")
