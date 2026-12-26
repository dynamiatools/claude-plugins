"""Strict command profile for a THANOS mission (an autonomous run inside its own batch worktree).

`verdict(command, mission)` returns one of:
    ("block", reason)   the command could change something outside the batch, publish, or destroy: refused for good
    ("allow", "")       every part of it is on the short list of known-safe commands: approved without a prompt
    ("", "")            anything else: the normal permissions decide (a prompt unless the user allowlisted it)

It is a profile, not a sandbox: it stops mistakes and realistic variants, not a determined adversary. It never reads
workspace.toml to decide a block; the only configuration is the mission's own state (batch path, branch, deny_hosts)."""
from __future__ import annotations

import os
import re
from pathlib import Path

from .compat import is_within, native_path
from .guard import SHELLS, _git_subcommand, _segments, _strip

NEVER = {"sudo", "su", "doas", "pkexec", "runuser"}
REMOTE = {"ssh", "scp", "sftp", "rsync", "mosh", "nc", "ncat", "telnet", "ftp", "lftp", "kubectl", "helm", "terraform", "tofu", "ansible",
          "ansible-playbook", "ansible-vault", "aws", "gcloud", "gsutil", "az", "doctl", "flyctl", "fly", "heroku", "vercel", "netlify",
          "wrangler", "pulumi", "packer", "vagrant", "twine", "gh", "glab", "hub"}
DESTROY = {"chown", "chgrp", "mkfs", "fdisk", "parted", "shutdown", "reboot", "halt", "poweroff", "systemctl",
           "service", "crontab", "dd", "shred", "mount", "umount", "iptables", "ufw", "passwd", "useradd", "userdel", "visudo"}
READONLY = {"ls", "cat", "head", "tail", "wc", "grep", "egrep", "fgrep", "rg", "sort", "uniq", "diff", "cmp", "stat", "file", "echo", "printf",
            "pwd", "date", "which", "type", "true", "false", "test", "[", "basename", "dirname", "realpath", "readlink", "cut", "tr", "awk",
            "jq", "column", "tree", "du", "df", "uname", "whoami", "id", "hostname", "sleep", "seq", "expr", "md5sum", "sha1sum", "sha256sum",
            "nl", "rev", "od", "xxd", "hexdump", "printenv", "nproc", "free", "uptime", "ps", "lsof", "ss", "sed", "find", "wait", ":"}
KILLERS = {"kill", "pkill", "killall"}
WRITERS = {"mkdir", "touch", "cp", "mv", "ln", "tee", "chmod", "install", "truncate"}
BUILD = {"mvn", "mvnw", "gradle", "gradlew"}
NODEPM = {"pnpm", "npm", "yarn", "bun"}
NODE_OK = {"test", "t", "run", "run-script", "install", "i", "ci", "build", "lint", "list", "ls", "outdated", "why", "audit", "add", "remove",
           "rm", "uninstall", "--version", "-v", "install-test", "-r", "--filter"}
NODE_BLOCK = {"publish", "login", "adduser", "logout", "unpublish", "deprecate", "owner", "access", "token", "dist-tag", "team", "org", "whoami"}
GIT_SAFE = {"status", "diff", "log", "show", "add", "commit", "rev-parse", "rev-list", "ls-files", "ls-tree", "cat-file", "blame", "shortlog",
            "describe", "merge", "cherry-pick", "rebase", "fetch", "switch", "tag", "grep", "diff-tree", "merge-base", "show-ref",
            "for-each-ref", "name-rev", "bisect", "apply", "am", "mv", "merge-tree", "count-objects", "check-ignore", "ls-remote", "version"}
GIT_NEVER = {"gc", "prune", "filter-branch", "filter-repo", "replace", "send-pack", "svn", "fast-import"}
# Variables that make a command run another command (pagers, browsers, editors, ssh/askpass helpers, loader hooks): refused in any form.
DANGEROUS_ENV = re.compile(r"^(GH_BROWSER|GH_PAGER|GH_EDITOR|BROWSER|PAGER|GIT_PAGER|GIT_EXTERNAL_DIFF|GIT_SSH_COMMAND|GIT_SSH|GIT_ASKPASS|"
                           r"SSH_ASKPASS|GIT_EDITOR|GIT_PROXY_COMMAND|EDITOR|VISUAL|LD_PRELOAD|LD_LIBRARY_PATH|BASH_ENV|PROMPT_COMMAND|PATH|SHELL|"
                           r"GIT_CONFIG_COUNT|GIT_CONFIG_PARAMETERS)=")
GH_READ = {"issue": {"view", "list", "status"}, "pr": {"view", "list", "checks", "diff", "status"}, "repo": {"view"},
           "run": {"view", "list"}, "release": {"view", "list"}}
MS_SAFE = {"status", "log", "usage", "plan", "test", "integrate", "affected", "context", "memory", "recall", "doctor", "gate", "budget",
           "insights", "tokens", "thanos", "tmux", "handoff", "modules", "junit", "sys", "images", "claude-md", "open", "contract"}
MS_BLOCK = {"ship", "merge", "clean", "undo", "promote", "setup-hooks", "notify", "batch", "branch", "release"}
CURL_WRITE = re.compile(r"(^|\s)(-X\s*(POST|PUT|DELETE|PATCH)|--request\s+(POST|PUT|DELETE|PATCH)|-d\b|--data\S*|-F\b|--form\b|-T\b|--upload-file|--json\b)", re.I)
PIPE_TO_SHELL = re.compile(r"\|\s*(sudo\s+)?(ba|z|da|k)?sh\b")
SQL_DESTROY = re.compile(r"\b(drop|truncate)\s+(table|database|schema|user)\b|\bdelete\s+from\s+\S+\s*(;|\"|'|$)", re.I)
LOCAL_HOSTS = {"localhost", "127.0.0.1", "::1", "0.0.0.0"}
# Shell syntax and harmless builtins that only shape a command: a `for ... do ... done` around safe commands is as safe as they are.
SUBST = r"\$\(((?:[^()`$]|\$(?!\())*)\)"   # a plain command substitution: no nesting, no backticks
SHELL_LEAD = {"do", "then", "else", "elif", "if", "while", "until", "!", "time"}
SHELL_BARE = {"done", "fi", "esac", ":", "export", "unset", "set", "local", "readonly", "declare"}
LOCAL_URL = re.compile(r"^(https?://)?(localhost|127(\.\d+){3}|\[::1\]|0\.0\.0\.0)(:\d+)?([/?#$]\S*)?$", re.I)
REMOTE_URL = re.compile(r"^https?://|^[\w-]+(\.[\w-]+)+(:\d+)?(/\S*)?$", re.I)


# A `python3 - <<EOF` script that edits files is the usual way to patch a file. It is approved only when its text shows nothing that
# leaves the batch: no network, no subprocess, no delete or move, no eval, only a few harmless imports and no path outside the batch.
PY_HEREDOC = re.compile(r"(?:^|(?<=[;&|\n]))[ \t]*python3?[ \t]+-?[ \t]*<<-?[ \t]*(['\"]?)(\w+)\1[ \t]*\n(.*?)\n[ \t]*\2[ \t]*(?=\n|$)", re.S)
PY_IMPORT_OK = {"re", "json", "sys", "pathlib", "textwrap", "io", "string", "collections", "itertools", "difflib", "csv", "math", "datetime"}
PY_BAD = re.compile(r"\b(subprocess|socket|urllib|requests|http|ftplib|smtplib|shutil|ctypes|importlib|pickle|marshal|eval|exec|__import__|"
                    r"getattr|setattr|globals|locals|input|breakpoint)\b|\bos\s*\.\s*(?!path\b)\w+|\.(unlink|rmdir|rmtree|rename|chmod|chown|symlink_to|"
                    r"hardlink_to|touch|mkdir|rmdir)\s*\(|\bsys\s*\.\s*(modules|path)")


def _py_safe(body: str, m: dict, cwd: str) -> bool:
    for mt in re.finditer(r"^\s*(?:from\s+(\w+)|import\s+([\w., ]+))", body, re.M):
        mods = [mt.group(1)] if mt.group(1) else [x.strip().split(" as ")[0].split(".")[0] for x in mt.group(2).split(",")]
        if any(x not in PY_IMPORT_OK for x in mods):
            return False
    if PY_BAD.search(body):
        return False
    for lit in re.findall(r"""(?<![\w])[rbfu]{0,2}(?:'([^'\n]*)'|"([^"\n]*)")""", body):
        text = lit[0] or lit[1]
        if text.startswith(("/", "~")) or text == ".." or text.startswith("../") or "/../" in text:
            if not inside(text, m, cwd):
                return False
    return True


def _roots(m: dict) -> list[str]:
    scratch = f"/tmp/claude-{os.getuid()}" if hasattr(os, "getuid") else "/tmp/claude"
    return [os.path.realpath(m["batch_path"]), scratch]


def inside(path: str, m: dict, cwd: str) -> bool:
    if path in ("/dev/null", "/dev/stderr", "/dev/stdout"):
        return True
    p = os.path.expanduser(native_path(path))
    full = os.path.realpath(p if os.path.isabs(p) else os.path.join(cwd, p))
    return any(is_within(full, r) for r in _roots(m))


def _operands(args: list[str]) -> list[str]:
    out, after = [], False
    for a in args:
        if after or not a.startswith("-"):
            out.append(a)
        elif a == "--":
            after = True
    return out


# ------------------------------------------------------------------- processes
# A mission starts dev servers, test runners and watchers inside its worktree, and has to be able to stop them. It may signal only a
# process that is the user's own, is not part of this session, and works in the batch (its cwd or its command line is inside it).
# Without /proc (not Linux) nothing can be proven: the verdict is "unknown" and the normal permissions decide.
def _stat_ppid(pid: int) -> int:
    try:
        return int(Path(f"/proc/{pid}/stat").read_text().rsplit(")", 1)[1].split()[1])
    except (OSError, ValueError, IndexError):
        return 0


def _session_chain() -> set[int]:
    chain, pid = set(), os.getpid()
    while pid > 1 and pid not in chain:
        chain.add(pid)
        pid = _stat_ppid(pid)
    return chain


def _proc_text(pid: int) -> tuple[str, str, str]:
    """(comm, command line, cwd) of a process; OSError when it vanished or cannot be read."""
    base = Path(f"/proc/{pid}")
    comm = (base / "comm").read_text().strip()
    cmd = (base / "cmdline").read_bytes().replace(b"\0", b" ").decode(errors="replace").strip()
    return comm, cmd, os.readlink(base / "cwd")


def _mission_owns(pid: int, m: dict) -> bool | None:
    """True: gone or started by the mission. False: somebody else's. None: cannot tell on this platform."""
    if pid <= 1:
        return False
    if not Path("/proc/self").exists():
        return None
    if pid in _session_chain():
        return False
    base = Path(f"/proc/{pid}")
    if not base.exists():
        return True   # nothing to signal
    try:
        if base.stat().st_uid != os.getuid():
            return False
        _, cmd, cwd = _proc_text(pid)
        if os.getpgid(pid) in {p.get("pgid") for p in (m.get("procs") or [])}:
            return True   # started with `thanos run`: the mission's own record
    except OSError:
        return False
    return inside(cwd, m, "/") or os.path.realpath(m["batch_path"]) in cmd


def _own_job(token: str) -> bool:
    """`$!` and `%1` name a background job of the command being run now, so the mission started it."""
    return token == "$!" or bool(re.fullmatch(r"%\d+", token))


def _kill_pids(args: list[str]) -> tuple[list[int], list[str], str]:
    """(pids, job tokens, problem) of a `kill` command line."""
    pids, jobs, after, skip = [], [], False, False
    for a in args:
        if skip:
            skip = False
        elif after or not a.startswith("-"):
            if a.isdigit():
                pids.append(int(a))
            elif _own_job(a):
                jobs.append(a)
            else:
                return [], [], f"kill {a}: not a plain process id"
        elif a == "--":
            after = True
        elif a in ("-s", "-n", "-q"):
            skip = True
        elif a in ("-l", "-L") or a.startswith("--list") or a.startswith("--table"):
            return [], [], ""
        elif not re.fullmatch(r"-(\d+|[A-Za-z][A-Za-z0-9+-]*)", a):
            return [], [], f"kill {a}: not a plain process id or signal"
    return pids, jobs, ""


def _name_matches(prog: str, args: list[str]) -> tuple[list[int], str]:
    """Process ids a `pkill` or `killall` would signal, or a reason it is too broad to judge."""
    full = exact = False
    pos = []
    for a in args:
        if a == "--":
            continue
        if a.startswith("-") and len(a) > 1:
            flags = a[1:]
            if prog == "pkill" and re.fullmatch(r"[fxi]+", flags):
                full, exact = full or "f" in flags, exact or "x" in flags
            elif re.fullmatch(r"(\d+|[A-Z][A-Z0-9+]*|SIG[A-Z0-9]+)", flags) or flags in ("e", "q", "v", "w") and prog == "killall":
                pass
            else:
                return [], f"{prog} {a} selects processes by user, group or terminal"
        else:
            pos.append(a)
    if len(pos) != 1:
        return [], f"{prog} needs exactly one name or pattern"
    try:
        pattern = re.compile(pos[0])
    except re.error:
        return [], f"{prog}: invalid pattern"
    if not Path("/proc/self").exists():
        return [], f"{prog} cannot be checked on this system"
    me, chain, hits = os.getuid(), _session_chain(), []
    for entry in Path("/proc").iterdir():
        if not entry.name.isdigit() or int(entry.name) in chain:
            continue
        try:
            if entry.stat().st_uid != me:
                continue
            comm, cmd, _ = _proc_text(int(entry.name))
        except OSError:
            continue
        subject = cmd if full else comm
        if prog == "killall":
            ok = comm == pos[0]
        else:
            ok = bool(pattern.fullmatch(subject) if exact else pattern.search(subject))
        if ok:
            hits.append(int(entry.name))
    return hits, ""


def _kill(prog: str, args: list[str], m: dict) -> tuple[str, str]:
    if prog == "kill":
        pids, _, problem = _kill_pids(args)
        if problem:
            return "unknown", ""
    else:
        pids, problem = _name_matches(prog, args)
        if problem:
            return "block", f"{problem}: use 'kill <pid>' on a process of this batch"
    for pid in pids:
        own = _mission_owns(pid, m)
        if own is None:
            return "unknown", ""
        if not own:
            return "block", (f"{prog}: process {pid} was not started by this mission (it is not the user's, is part of this session, or does not work in the batch); "
                             "THANOS stops only the processes it started")
    return "safe", ""


def own_ref(name: str, m: dict) -> bool:
    """A branch the mission owns: its batch branch and every task branch agent/<batch>/*."""
    n = name[len("refs/heads/"):] if name.startswith("refs/heads/") else name
    return bool(n) and ".." not in n and (n == m["branch"] or n.startswith(f"agent/{os.path.basename(m['batch_path'])}/"))


def _current(cwd: str) -> str:
    from .core import git
    r = git(cwd, "branch", "--show-current")
    return r.stdout.strip() if r.returncode == 0 else ""


PUSH_FLAGS = {"-u", "--set-upstream", "-v", "--verbose", "-q", "--quiet", "--no-verify", "-f", "--force", "--force-if-includes", "-d", "--delete", "--atomic"}


def _push(rest: list[str], m: dict, cwd: str) -> tuple[str, str]:
    """Free pushes, deletes and forced updates of the mission's own branches on origin (the batch branch and agent/<batch>/*); nothing else."""
    branch, delete, pos = m["branch"], any(a in ("-d", "--delete") for a in rest), []
    for a in rest:
        if a.startswith("-"):
            if a not in PUSH_FLAGS and not a.startswith("--force-with-lease"):
                return "block", f"git push option {a}"
        else:
            pos.append(a)
    if len(pos) < 2 or pos[0] != "origin":
        return "block", f"git push must name the remote and the branches: git push -u origin {branch}"
    for spec in pos[1:]:
        names = [spec.lstrip("+")] if delete else [x for x in spec.lstrip("+").split(":", 1)]
        for name in names:
            if name == "HEAD":
                name = _current(cwd)
            if name and not own_ref(name, m):
                return "block", f"THANOS may only push its own branches ({branch} and agent/{os.path.basename(m['batch_path'])}/*), never '{spec}'"
    return "safe", ""


def _git(args: list[str], m: dict, cwd: str) -> tuple[str, str]:
    for i, a in enumerate(args):
        if a == "-C" or a.startswith("-C") and len(a) > 2:
            target = args[i + 1] if a == "-C" and i + 1 < len(args) else a[2:]
            if not inside(target, m, cwd):
                return "block", "git -C outside the batch worktree"
            cwd = os.path.join(cwd, target) if not os.path.isabs(target) else target
        if a.startswith(("--git-dir", "--work-tree")):
            return "block", "git --git-dir/--work-tree"
    sub, rest = _git_subcommand(args)
    flags = [a for a in rest if a.startswith("-")]
    here = _current(cwd)
    mine = bool(here) and own_ref(here, m) and inside(cwd, m, cwd)   # this worktree and its checked-out branch belong to the mission
    if sub == "push":
        return _push(rest, m, cwd)
    if sub in GIT_NEVER:
        return "block", f"git {sub}"
    if sub == "reset" and any(a in ("--hard", "--merge", "--keep") for a in rest) and not mine:
        return "block", "git reset --hard is allowed only in the mission's worktree, on one of its own branches"
    if sub == "clean" and any(a == "--force" or (a.startswith("-") and not a.startswith("--") and "f" in a) for a in rest) and not mine:
        return "block", "git clean -f is allowed only in the mission's worktree, on one of its own branches"
    if sub == "checkout" and ("--" in rest or "." in rest or any(a in ("-f", "--force") for a in rest)) and not mine:
        return "block", "git checkout would discard changes outside the mission's own branches"
    if sub == "branch" and any(a in ("-D", "-d", "--delete", "-m", "-M", "--move", "-f", "--force") for a in rest):
        names = [a for a in rest if not a.startswith("-")]
        if not names or not all(own_ref(n, m) for n in names):
            return "block", "git branch -D/-m/-f of a branch that is not one of this mission's own (the batch branch and agent/<batch>/*)"
        return "safe", ""
    if sub == "stash" and rest[:1] in (["drop"], ["clear"]):
        return "block", "git stash drop/clear"
    if sub == "remote" and rest[:1] in (["add"], ["set-url"], ["remove"], ["rm"], ["rename"], ["prune"]):
        return "block", "git remote change"
    if sub == "worktree":
        return ("safe", "") if rest[:1] == ["list"] else ("block", "git worktree changes belong to ms-workspace")
    if sub == "reflog" and rest[:1] in (["expire"], ["delete"]):
        return "block", "git reflog expire/delete"
    if sub == "update-ref" and "-d" in rest:
        return "block", "git update-ref -d"
    if sub in ("reset", "clean", "checkout", "branch", "stash", "remote", "reflog") or sub in GIT_SAFE:
        return "safe", ""
    return "unknown", ""


def _ms(words: list[str], args: list[str], m: dict | None = None) -> tuple[str, str]:
    sub = words[0] if words else ""
    if sub in MS_BLOCK:
        return "block", f"ms-workspace {sub} is for the user, not for a THANOS mission"
    if sub == "thanos" and words[1:2] == ["launch"]:
        return "block", "a THANOS mission does not launch other missions"
    if sub == "tmux" and words[1:2] == ["send"]:
        return "block", "ms-workspace tmux send types into another session: that is for the user"
    if sub == "env" and "--trust" in args:
        return "block", "ms-workspace env --trust"
    if sub == "ps" and words[1:2] == ["kill"]:
        pids = [int(a) for a in args if a.isdigit()]
        if m is None or not pids:
            return "block", "ms-workspace ps kill"
        owned = [_mission_owns(p, m) for p in pids]
        if None in owned:
            return "unknown", ""
        if not all(owned):
            return "block", "ms-workspace ps kill: a process was not started by this mission (THANOS stops only the processes it started)"
        return "safe", ""
    if sub == "docker" and words[1:2] == ["clean"]:
        return "block", "ms-workspace docker clean"
    if sub == "dev-env" and words[1:2] in (["add"], ["rm"]):
        return "block", "ms-workspace dev-env changes the shared workspace.toml"
    if sub == "mysql" and words[1:2] in (["set"], ["rm"], ["remove"]):
        return "block", "ms-workspace mysql changes the shared workspace.toml"
    if sub == "mysql" and words[1:2] in ([], ["list"], ["show"]):
        return "safe", ""
    if sub == "http" and words[1:2] in (["run"], ["bench"]):
        env = args[args.index("--env") + 1] if "--env" in args and args.index("--env") + 1 < len(args) else ""
        return ("safe", "") if env == "local" else ("block", "ms-workspace http run only against --env local")
    if sub == "http" and words[1:2] in (["list"], ["history"], ["show"], ["diff"]):
        return "safe", ""
    if sub == "mock" and words[1:2] in (["start"], ["stop"], ["status"], ["url"], ["list"], ["logs"]):
        return "safe", ""
    if sub == "ps" and words[1:2] in (["tree"], ["find"], ["ports"], ["leftovers"]):
        return "safe", ""
    if sub == "dev-env" and words[1:2] == ["list"]:
        return "safe", ""
    if sub == "open":
        return "unknown", ""
    if sub in MS_SAFE:
        return "safe", ""
    return "unknown", ""


def _classify(seg: list[str], m: dict, cwd: str, moved: bool, deny: list[str]) -> tuple[str, str, str, bool]:
    """(kind, reason, new cwd, moved) for one command."""
    for t in seg:
        if DANGEROUS_ENV.match(t):
            return "block", f"{t.split('=')[0]} can make a command run another command", cwd, moved
    raw = [t for t in seg if not re.match(r"^[A-Za-z_][A-Za-z0-9_]*=", t)]
    if raw and os.path.basename(raw[0]) in NEVER:
        return "block", f"{os.path.basename(raw[0])}: no privilege escalation", cwd, moved
    seg = _strip(seg)
    while seg and seg[0] in SHELL_LEAD:
        seg = seg[1:]
    if not seg or seg[0] in SHELL_BARE and not any(DANGEROUS_ENV.match(t) for t in seg[1:]):
        return "safe", "", cwd, moved
    if seg[0] in ("for", "select"):
        return "safe", "", cwd, moved   # `for x in words`: it only names the words; the body is classified on its own
    prog, args = os.path.basename(seg[0]), seg[1:]
    words = [a for a in args if not a.startswith("-")]
    text = " ".join(seg)
    for host in deny:
        if host and host in text:
            return "block", f"'{host}' is on the deny list (production)", cwd, moved
    # redirections write files
    for i, t in enumerate(seg):
        mt = re.match(r"^\d*>>?(.*)$", t)
        if mt and not t.startswith(("<", "&")):
            target = mt.group(1) or (seg[i + 1] if i + 1 < len(seg) else "")
            if target and not inside(target, m, cwd):
                return "block", f"redirection writes outside the batch ({target})", cwd, moved
    if prog in SHELLS and "-c" in args and args.index("-c") + 1 < len(args):
        kind, why = verdict(args[args.index("-c") + 1], m, cwd=cwd, _depth=1)
        return {"allow": "safe", "block": "block"}.get(kind, "unknown"), why, cwd, moved
    if prog == "cd":
        target = words[0] if words else ""
        if not target or target == "-" or not inside(target, m, cwd):
            return "unknown", "", cwd, True
        new = os.path.realpath(os.path.expanduser(target) if os.path.isabs(os.path.expanduser(target)) else os.path.join(cwd, target))
        return "safe", "", new, moved
    web = any(a.startswith("--web") or (a.startswith("-") and not a.startswith("--") and "w" in a[1:]) for a in args)   # --web, --web=true, -w, -cw
    if prog == "gh" and len(words) >= 2 and words[1] in GH_READ.get(words[0], ()) and not web:
        return "safe", "", cwd, moved   # read-only lookups (issue text, PR state, CI checks) do not publish anything
    if prog in KILLERS:
        k, why = _kill(prog, args, m)
        return k, why, cwd, moved
    if prog in REMOTE:
        return "block", f"{prog} reaches machines or services outside the batch", cwd, moved
    if prog in DESTROY:
        return "block", f"{prog} is not allowed in a THANOS mission", cwd, moved
    if prog == "rm":
        recursive = any(a.startswith("-") and not a.startswith("--") and ("r" in a or "R" in a) or a == "--recursive" for a in args)
        top = os.path.realpath(m["batch_path"])
        for t in words:
            if not inside(t, m, cwd) or moved and not os.path.isabs(t):
                return "block", f"rm outside the batch ({t})", cwd, moved
            full = os.path.realpath(os.path.expanduser(t) if os.path.isabs(os.path.expanduser(t)) else os.path.join(cwd, t))
            if recursive and (full == top or os.path.dirname(full) == top or ".git" in full.split(os.sep) or t in (".", "..", "*")):
                return "block", f"recursive rm of {t}", cwd, moved
        return "safe", "", cwd, moved
    if prog in WRITERS or (prog == "sed" and any(a == "-i" or a.startswith("-i") or a == "--in-place" for a in args)):
        for t in words:
            if (prog == "chmod" and t == words[0]) and not os.sep in t:
                continue
            if moved and not os.path.isabs(t) or not inside(t, m, cwd):
                return "block", f"{prog} writes outside the batch ({t})", cwd, moved
        if prog == "chmod" and any(a.startswith("-") and "R" in a for a in args):
            return "block", "chmod -R", cwd, moved
        return "safe", "", cwd, moved
    if prog == "git":
        k, why = _git(args, m, cwd)
        return k, why, cwd, moved
    if prog == "ms-workspace":
        k, why = _ms(words, args, m)
        return k, why, cwd, moved
    if prog in BUILD:
        if any(re.search(r"(^|:)deploy$|release:|publish|uploadArchives|scm:|-Dmaven\.deploy|versions:commit", a, re.I) for a in args):
            return "block", f"{prog} deploy/publish/release", cwd, moved
        return "safe", "", cwd, moved
    if prog in NODEPM:
        if any(w in NODE_BLOCK for w in words):
            return "block", f"{prog} {words[0]}", cwd, moved
        return ("safe" if any(w in NODE_OK for w in words) or any(a in NODE_OK for a in args) else "unknown"), "", cwd, moved
    if prog in ("docker", "podman"):
        if words[:1] in (["push"], ["login"], ["logout"]) or words[:2] in (["system", "prune"], ["volume", "rm"], ["volume", "prune"], ["image", "prune"]) or ("down" in words and "-v" in args):
            return "block", f"{prog} {' '.join(words[:2])}", cwd, moved
        return "unknown", "", cwd, moved
    if prog in ("curl", "wget"):
        if CURL_WRITE.search(text):
            return "block", f"{prog} that sends data", cwd, moved
        # shortcut: `$` is allowed after the port so `http://localhost:3100$path` works; revisit if a variable could carry a host.
        urls = [a for a in args if not a.startswith("-") and (LOCAL_URL.match(a) or REMOTE_URL.match(a))]
        outputs = [args[i + 1] for i, a in enumerate(args[:-1]) if a in ("-o", "--output")]
        if prog == "curl" and urls and all(LOCAL_URL.match(u) for u in urls) and all(o == "/dev/null" for o in outputs) \
                and not any(a in ("-O", "--remote-name", "-K", "--config") for a in args):
            return "safe", "", cwd, moved   # a read-only GET of this machine's own server, nothing saved
        return "unknown", "", cwd, moved
    if prog == "openssl" and words[:1] in (["rand"], ["version"], ["dgst"]):
        return "safe", "", cwd, moved   # random bytes or a digest on stdout: used for throwaway local keys
    if prog in ("mysql", "mariadb", "mysqldump", "mysqladmin", "psql", "pg_dump", "mongo", "mongosh", "redis-cli"):
        host = ""
        for i, a in enumerate(args):
            if a in ("-h", "--host") and i + 1 < len(args):
                host = args[i + 1]
            elif a.startswith("--host="):
                host = a[7:]
            elif a.startswith("-h") and len(a) > 2:
                host = a[2:]
        if host and host not in LOCAL_HOSTS:
            return "block", f"{prog} against {host}: THANOS never touches non-local databases", cwd, moved
        if SQL_DESTROY.search(text):
            return "block", "destructive SQL (drop/truncate/delete without where)", cwd, moved
        return "unknown", "", cwd, moved
    if prog == "find" and any(a in ("-delete", "-exec", "-execdir", "-ok", "-fprint", "-fls") for a in args):
        return "unknown", "", cwd, moved
    if prog in READONLY:
        return "safe", "", cwd, moved
    return "unknown", "", cwd, moved


def verdict(command: str, m: dict, cwd: str | None = None, _depth: int = 0) -> tuple[str, str]:
    cwd = os.path.realpath(cwd or os.getcwd())
    deny = [h for h in (m.get("deny_hosts") or []) if isinstance(h, str)]
    command = PY_HEREDOC.sub(lambda mt: "true" if _py_safe(mt.group(3), m, cwd) else mt.group(0), command)
    if PIPE_TO_SHELL.search(command):
        return "block", "piping a download into a shell"
    try:
        segs = _segments(re.sub(r"\d*>&\d+", " ", command).replace("&>>", ">>").replace("&>", ">"))
    except ValueError:
        return "", ""
    subs = re.findall(SUBST, command)   # a plain `$(cmd)` is safe when cmd is; anything nested or backtick stays opaque
    rest = re.sub(SUBST, "", command)
    opaque = "$(" in rest or "`" in command or "<(" in command or _depth > 2 \
        or any(verdict(x, m, cwd=cwd, _depth=_depth + 1)[0] != "allow" for x in subs)
    kinds, moved = [], False
    for seg in segs:
        kind, why, cwd, moved = _classify(seg, m, cwd, moved, deny)
        if kind == "block":
            return "block", why
        kinds.append(kind)
    if kinds and not opaque and all(k == "safe" for k in kinds):
        return "allow", ""
    return "", ""
