# dynamia: reference

Details for people who use or change the plugin. The short guide (the workflow, which skill does what, which ones need a workspace) is in the [README](README.md).

## Install without the plugin

`install.sh` (needs a clone) does the same linking without the skill, for use without the plugin or on a machine where you prefer a script:
- It is idempotent and uses symlinks, so this repo stays the single source of truth.
- Files that already exist are moved to `~/.claude/backups/my-claude-<timestamp>/`, never deleted. Your own `~/.claude/CLAUDE.md` is replaced by the one in this repo (backed up first).
- `--legacy` also links skills and agents into `~/.claude`, for use without the plugin (the skills then have no `dynamia:` prefix and the hooks come from `/dynamia:setup` without `--plugin-root`).
- `--uninstall` removes only links that point to this repo. `CLAUDE_HOME` and `BIN_DIR` redirect the targets (defaults `$CLAUDE_CONFIG_DIR` or `~/.claude`, and `~/.local/bin`; `ms-workspace` resolves the Claude config folder the same way; accounts that should not share usage data need their own `MS_CACHE_DIR`; make sure `BIN_DIR` is in your `PATH`).
## The batch workflow

Everything stays local until `ship`. Agents commit locally and never push.

| Step | Command | What happens |
|---|---|---|
| 1 | `batch new <batch> [--type T] [repos]` | One worktree per repo on `<type>/<batch>` (`T` is feat, fix, chore, refactor, docs, test or perf; default: the name's own `fix-`/`docs-`... prefix, else `feat`; batches made earlier keep `int/<batch>` and work the same), branched from the base branch (for example `next`). Ignored files a fresh worktree lacks (`.env`, secrets) are copied from the main checkout; tracked files never are |
| 2 | `agent new <batch> <task> [repos]` | Optional isolated worktree per parallel agent (`agent/<batch>/<task>`), so agents never touch the same files |
| 3 | `test t0` | Tests only what changed in the current repo. A pass is remembered by a hash of the code and command, so repeating it is instant (`--no-cache` forces a run) |
| 4 | `integrate <batch> [--dry-run]` | Merges the agent branches into the batch branch in dependency order and names conflicting files. `--dry-run` checks each branch against the batch branch only, not against each other |
| 5 | `test t1 <batch>` | Affected modules plus the repo's `critical` modules, for each changed repo |
| 6 | `plan <batch>` | Shows what would be sent: per repo the target branch, push mode, commit subjects and a diffstat. Refuses while agent branches are not integrated |
| 7 | `ship <batch>\|--branch [repo] --yes [--pr\|--direct]` | `--branch` ships the task branch checked out in a repo's own checkout (the plain-branch path of `/dynamia:batch`) with the same steps, and leaves the branch in place. Merges a moved base branch, re-runs t1, runs the `[e2e]` command (skipped with a note when none is configured, or with `--skip-e2e`), then pushes the batch branch to the base branch (`push = "direct"`) or opens a PR (`push = "pr"`, needs `gh`). `--pr` forces a PR for that run in every repo, whatever its `push` setting (`plan <batch> --pr` previews it); it is what "open a PR" means to `/dynamia:ship`. `--direct` forces a direct push the same way. With `push = "ask"` a repo has no default: `plan`/`ship` refuse until the run says `--pr` or `--direct`, so the agent asks you first. For a big change `plan`/`ship` print `RECOMMEND A PR` (defaults: 20 files, 800 lines or 10 new files, tunable in `[ship]`); it is advice only unless `[ship] recommended_action = "pr"` is set: then a repo that would push directly opens a PR whenever the recommendation fires (`PR chosen automatically` in the plan; `--direct` still wins and `plan --direct` previews it). The PR link is printed (`pushed <repo>: PR <url>`), logged and kept in the ship record. Never targets a `release` branch, never force-pushes |
| 8 | `merge <batch> [--yes] [--wait S] [--method merge\|squash\|rebase] [--no-checks-ok]` | The step after `ship --pr`: shows each PR with its checks; with `--yes` it first waits until **every** PR has its checks passing (default 600 s), and only then merges them, each pinned to the checked commit (`--match-head-commit`), with `gh pr merge` (`[ship] merge_method`, default a merge commit), and fast-forwards the repo's own checkout when it is clean and on the base branch. A gh error is never read as "green": it stops; a PR with no checks (or CI not started yet) also stops after `--wait` unless `--no-checks-ok`. gh runs from the repo's own clone, so it works after the batch worktree is gone. The guard asks before `--yes`; THANOS blocks it. Logged as `merge` |
| `contract <TypeName> [--repo R] [--max-lines N]` | Prints the declaration (file, line, fields) of a Kotlin/Java/Groovy/TypeScript DTO or type across every repo of the workspace; lists similar names when there is no exact one. Read-only; prunes `node_modules`, `target`, `build`, `dist` |
| `undo <batch> [--yes]` | Reverts the last ship: every `ship --yes` records what each base branch pointed to before and after. `undo` shows the plan; with `--yes` it pushes one new commit per repo that restores the previous tree (history kept, never a force-push). If someone else pushed in the meantime it refuses for that repo and prints the exact `git revert` commands; in `pr` mode it prints how to close the PR. Works after `clean` too |
| 9 | `clean [<batch>]` | Lists batches, or removes one whose branch is in its base branch **and** whose agent branches are all integrated; otherwise it refuses and names them (`--force` discards on purpose) |

`branch new <name> [repo] [--type T]` is the alternative to a worktree: a plain `<type>/<name>` branch in the repo's own checkout, cut from the freshly fetched base (it refuses a dirty checkout or an existing branch); publish it with `ship --branch`. `/dynamia:batch` asks which of the two you want before it creates anything.

`ms-workspace open <batch> [--ide code|idea] [--repo R] [--agent TASK] [--dry-run]` opens the batch's real worktree paths in an IDE and never touches Git (no checkout, commit, merge or push). VS Code gets one generated `<workspace>/ide/<batch>.code-workspace` (outside every repo, rewritten only when it changes), so search and Git see only that batch; IntelliJ opens each worktree as its own project, because it recognizes Maven/Gradle modules only from the opened directory's own `pom.xml`/`build.gradle` (use `--repo` for one window; ignore `.idea/` in the repo, or `ship` sees it as uncommitted). `--agent TASK` opens that agent's worktrees. The launcher is found on `PATH` (and the JetBrains Toolbox scripts), or set it in `workspace.toml`: `[ide]` with `default = "code"`, `code = "..."`, `idea = "..."`. `open` is in `ask` because it runs a configured command.

A repo can set `env = ["NAME=value", ...]` in `workspace.toml`; those variables are added to its `test`, `[e2e]` (the e2e repo's) and `env --setup` commands. A changed value invalidates the remembered test pass, a malformed entry stops with a clear error. The file is shared and committed, so keep secrets in `env_files` instead.

Names are validated, and a failed `batch new` or `agent new` rolls back what it created. `ms-workspace env [batch] [--setup] [--trust]` re-copies ignored files, runs each repo's `setup` command and marks worktrees as trusted so background agents skip the trust dialog.

## THANOS: autonomous missions

`/dynamia:thanos` runs a goal to the end with few interruptions, and uses everything above: it opens a batch (always a worktree, never your checkout), works one task at a time, and leaves integrating and shipping to you. It does not add permissions: it adds a stricter profile and a loop.

| Piece | What it does |
|---|---|
| `thanos start <batch> [--max-steps N] [--max-opus N] [--push-every N] [--deny-host H]` | Opens the mission: state in `<batch>/.thanos.json` (written only by the tool), the ledger `<batch>/THANOS.md` (goal, criteria, tasks `- [ ] [S\|M\|L] name`, decisions, failed attempts, blockers), and a pointer per session that the hooks and the status line read |
| `thanos estimate` | Open tasks as steps: S=2, M=4, L=8, unsized 3, plus 30 %. `start` warns when it is above the cap (default 30; `[thanos] max_steps` or `--max-steps`) |
| `thanos start <batch> --opus-used N --until-usage PCT` | `--opus-used` counts a review done before the mission existed (the plan review); `--until-usage` replaces the step cap with a plan-usage ceiling (5h or weekly, the higher): the mission pauses when it is reached, or when there is no usage data to enforce it |
| `thanos wait [MINUTES]` | Tells the Stop hook Claude only waits for a background agent: the next stop is silent and not counted as a step. It never skips the plan-usage checks (critical usage and `--until-usage` still pause the mission) and is limited to 30 uses per mission, so it cannot hide a stalled one |
| `thanos block [--task NAME] "<text>"` | Records a blocker in the ledger and, with `--task`, parks that task `[!]` |
| `thanos task start <name>` / `task done <name>` | A branch `agent/<batch>/<name>` per task inside the batch worktree; `done` merges it `--no-ff` into the batch branch, ticks the ledger and, every `push_every` tasks, pushes the batch branch to origin as a backup. A conflict leaves you on the task branch. The batch branch name is recorded in `<batch>/BRANCH`, so `ship`, `integrate` and `clean` keep working while the worktree sits on a task branch (and refuse to run until it is back) |
| `thanos block "<why>"`, `pause`, `resume`, `done [--force]`, `stop`, `status` | Bookkeeping; `done` refuses while tasks are open. Pausing writes the usual handoff |
| Stop hook (`thanos stop-hook`) | While tasks are open it answers `block` with the next task, so Claude keeps going. Each continuation is a **step**. It pauses (and lets Claude stop) at the step cap, at critical plan usage, or after three steps with no change in tasks or commits; it fails open on any error |
| SessionStart hook (`thanos context`) | After a compaction or a resume it re-injects goal, counters and the next open tasks |
| `thanosguard` (PreToolUse on Edit, Write, NotebookEdit and Agent) | Edits are approved without a prompt only inside the batch worktree (never `.git/` or `.thanos.json`). `dynamia:boss` (Opus) is allowed in the foreground `max_opus` times (3: before starting, at the end, one rescue), each one counted. The Haiku helpers (`scout`, `summarizer`, `test-triage`, `log-triage`, `pre-review`, `runner`, with or without the `dynamia:` prefix) are allowed in the foreground or the background without counting as Opus reviews, up to `[thanos] max_cheap` launches per mission (default 40, `cheap_used` in `.thanos.json`). Any other agent type is blocked |
| Strict Bash profile (inside `guard`) | During a working mission, **blocks**: any push except of the mission's own branches (see *Own branches* below), `ship`, `merge`, `clean`, `undo`, `promote`, `gh` that writes (read-only `gh issue|pr view|list|checks` and `gh run list` are allowed, but never with `--web`/`-w` or with variables that run commands such as `GH_BROWSER`, `GH_PAGER`, `PAGER`, `GIT_EXTERNAL_DIFF`, which are refused for any command), `ssh`/`scp`/`rsync`, `kubectl`, `terraform`, `ansible`, cloud CLIs, deploy and publish commands (`mvn deploy`, `npm publish`, `docker push`), `sudo`, `kill`/`pkill`/`killall`/`ms-workspace ps kill` of a process that is not the mission's own (see below), `rm -r` outside the batch, `git reset --hard`, `clean -f` and `checkout -- .` outside the mission's own worktree and branches, writes or redirections outside the batch, database clients against a non-local host or with drop/truncate/delete-all, `curl` that sends data, a download piped into a shell, `http run` against anything but `--env local`, and any command naming a `deny_hosts` entry. **Approves without a prompt** only a short known-safe list (git add/commit/switch/merge, `test`, `integrate`, mvn/gradle/pnpm/npm build and test, read-only tools). Everything else keeps the normal permissions. Same level of guarantee as the batch guard: it stops mistakes and realistic variants, not a determined adversary |
| Status line | `[THANOS IS WORKING]` in white on Thanos purple at the start of the line while the mission is attached to the session (amber `[THANOS PAUSED]`, green `[THANOS DONE]`); plain text with `NO_COLOR`; ignored when the pointer is 12 h old |
| Processes | A mission starts dev servers and watchers, so it may stop them: `kill <pid>`, `pkill -f <pattern>`, `killall <name>` and `ms-workspace ps kill <pid>` are approved only when every target is the user's own, is not this session or one of its parents, and works inside the batch (its cwd or command line is in the batch worktree). `$!` and `%N` (jobs of the same command) are fine. Anything else is blocked: pid 1, other users, a pattern that also matches a process outside the batch, `pkill -u`. Linux only (it reads `/proc`); elsewhere the normal permissions decide |
| Own branches | The mission is free on its own branches, the batch branch and every `agent/<batch>/*`, locally and on `origin`: `git push [-u] origin <branch>...` (also `HEAD` when it resolves to one of them), `--force`, `--force-with-lease`, `+branch`, `--delete`, `:branch`, and local `git branch -D/-m`, plus `reset --hard`, `clean -f` and `checkout -- .` while its worktree is on one of them. Everything else stays blocked: any other branch or remote, `--all`, `--mirror`, `--tags`, `-o`, URLs |
| `thanos run [--name N] -- <cmd>`, `procs`, `kill NAME\|PID\|--all` | Starts a background process (dev server, watcher) detached, with its log in the plugin cache, and records its process group in `.thanos.json`. The guard profile judges the command first (a build tool, a package manager or a runtime such as `node`, `java` or `python3` is accepted; anything it blocks is refused; an expansion like `$(...)` is refused). The recorded processes are the mission's own, so `kill` of them is always approved, and `pause`, `done` and `stop` stop them |
| `thanos new <slug> [repo...]` | Opens the mission's batch (`batch new thanos-<slug>`). With no workspace the arguments are repo paths (default: the repo of the current directory), registered in `~/.dynamia/thanos/repos.json` with their base branch (origin's HEAD, else main, master, next or develop), and the worktrees go under `~/.dynamia/thanos/working-trees/` (`MS_THANOS_HOME` moves it; an optional `thanos.toml` there holds the `[thanos]` keys). No `test`, `integrate` or `ship` without a workspace. Two repos with the same folder name cannot both be registered |
| `thanos launch <batch> [--brief FILE \| --goal T] [--max-steps N \| --until-usage PCT] [--yes]` | Runs the mission in a main session of its own: tmux session `thanos-<batch>` in the batch's first repo worktree, Claude Code with `/dynamia:thanos --from-brief <batch>/THANOS-BRIEF.md`, Remote Control on. Without `--yes` it only prints the plan and exits 1; with `--yes` the guard still asks the user to approve it. The tmux server is started from the workspace root, never from a worktree. A mission cannot launch another one |
| `thanos sessions [--lines N] [--json]` | The `thanos-*` tmux sessions with the mission summary and a guessed state; `needs-you` means a permission prompt waits on the screen |
| `thanos unblock <task>` | Puts a parked `[!]` task back to open (and notes it under Blockers) after what blocked it was allowed; `resume` continues a paused mission |
| `thanos allow-suggest [--json]` | The guard remembers each command it left to the normal permission prompt; this lists the `Bash(...)` rules that would have approved them, broad ones (interpreters, `npx`) apart. It never edits settings: add the accepted ones to `permissions.allow` yourself |
| `thanos extend <batch> --goal T [--check] [--skip-tests]` | Starts a new mission (generation N+1) on top of a **finished** one. It validates first and refuses unless: the mission is `done`, no task is open, every worktree is on the batch branch and clean, no task branch holds unmerged commits, and `test t1` of the batch passes (`--skip-tests` skips that and says so; `--check` only validates). It archives `THANOS.gN.md` and its report, writes a fresh ledger with the previous goal, what was done and parked, and carries Decisions and Failed attempts over. The batch must still exist (not cleaned) |
| Report | `thanos done` writes `<batch>/THANOS-REPORT.md`: goal, counters, criteria, tasks by state, commits and diffstat per repo against the base, decisions, failed attempts and blockers. The criteria still need their evidence in the final answer |
| Resume | `thanos resume` and the SessionStart hook say where each worktree stands (branch, uncommitted files) and name an interrupted task with the command to finish it. The no-progress counter also moves when a Failed attempt or Decision is added |
| Side panel (`thanos panel [--session ID]`, `/dynamia-thanos-panel`) | A pane (mod `hooks/thanos-panel.tsx`) with the mission's status, a progress bar and the tasks of `THANOS.md` (✓ done, ▶ running, ○ open, ✗ parked), plus the latest blockers and decisions. It opens by itself when `thanos start\|resume` runs, refreshes every 3 s while open and stops polling once closed; `/dynamia-thanos-panel` opens it by hand. It also shows plan usage, the mission's background processes (a ■ button stops one) and the last command the guard blocked. `thanos panel` only reads (JSON) and never writes |

The first hook that sees `ms-workspace thanos start|resume` is what ties the mission to the session, so the hooks must be installed (plugin or `/dynamia:setup`). The plan-usage and sign-in expiry of a long run are the user's to watch.

## Guardrails

- **Permissions are narrow on purpose.** `allow` covers read-only and local subcommands (`status`, `log`, `usage`, `plan`, `test`, `integrate`, `batch new`, ...). `undo`, `env`, `setup-hooks`, `docker clean`, `ps kill`, `notify` and `http run|bench` are in `ask`, so Claude Code always prompts before anything is undone or run from configuration. `ship` and `clean` are in `allow` on purpose: the guard hook decides, so there is one prompt only when it matters (below). Running `/dynamia:setup` on an older install moves them out of `ask` (an `ask` rule would beat the `allow` one). `setup-hooks` replaces an older broad `Bash(ms-workspace:*)` rule.
- **Auto mode.** The auto-mode classifier can block `ms-workspace ship` as a publish. After `/dynamia:ship` has shown the plan, add this to `autoMode` in `~/.claude/settings.json` (the plugin never edits it): `"allow": ["$defaults", "Bash(ms-workspace ship *) after /dynamia:ship showed the plan: it is the sanctioned way to publish"]`. The guard still asks for a direct push and still blocks `--skip-gate`.
- **The guard** (`ms-workspace guard`, a PreToolUse hook) has three outcomes. It **asks you** (Claude Code's permission prompt, hook decision `ask`) for a plain `git push [-u] origin <branch>` of the batch's own work branch (`HEAD`, or a branch name equal to the worktree's current branch or starting `int/` or `agent/`): this backs up or shares work in progress without touching the base branch, however many commits piled up. It **blocks** `git push` of anything else (the base or a release branch, `main`, `master`, `qa`..., force, `--delete`, `:branch`, `--all`, `--mirror`, tags, a URL as remote, a bare `git push`, a `-C` to another directory), `gh pr create|merge`, `gh api` writes, `ms-workspace undo|clean --force|setup-hooks` (plain `clean <batch>` is allowed: it only removes a batch already merged into origin), `ship --skip-gate`, `ps kill`, `docker clean` and `env --trust` **inside batch worktrees** (`env --setup` is allowed there so an agent can install dependencies with the repo's own `setup` command; it stays in `ask`, so the user approves it) (`ms-workspace ship` itself is allowed there: it is the sanctioned way to publish), including option variants, `bash -c`, `eval`, wrappers and `cd` into a batch from elsewhere. It fails closed: inside `working-trees/` (`.batches/` in older layouts) it decides from the command text alone, so a broken `workspace.toml` cannot open the gate. It stops mistakes and realistic variants, not a determined adversary. Blocked attempts are logged.

  Anywhere in the workspace (not only in batches) the same hook decides when `ship` and `clean` need your yes: **`ship --yes` asks** when it would push straight to a base branch (`--direct`, a repo with `push = "direct"`, or anything it cannot tell, such as an unknown batch) and **goes through** when it only opens pull requests (`--pr`, or every repo of the batch has `push = "pr"`, since a PR is reversible); a plan without `--yes` never asks; **`clean --force` asks** (it discards work), while a plain `clean <batch>` goes through because it refuses unless the work is already in the base branch on origin.
- **Plan usage.** Claude Code exposes the 5h session and weekly usage only to the status line, so `ms-statusline` (Python standard library only: no `jq`, works on Windows too) stores a snapshot and `ms-workspace usage` reads it: percent used and left, time to reset, pace, projection and a verdict. `usage --check` exits 0 ok, 1 warn, 2 critical, 3 no data, so skills and agents confirm with you before starting; `--need <pct|auto>` checks that a planned task fits (`auto` uses the median of past completed batches, at least 3). Thresholds come from `[usage]` in `workspace.toml` (default 70/90). Projections only influence the verdict above 50 % used. Pro/Max plans only; data appears after the first reply of a session.
- **Token-saving hooks.** `readguard` (PreToolUse on Read) tells Claude when it is about to re-read an unchanged file that is already in its context (files under 4 000 characters are ignored; a compaction or `/clear` resets the memory, because re-reading is legitimate then). `outguard` (PostToolUse on Bash) replaces a Bash output longer than 30 000 characters with its first and last 60 lines, saves the full text to a file it names, and keeps `stderr` and the output shape. Tune it with `[context] bash_output_max_chars`, `MS_OUTGUARD_MAX_CHARS`, or turn it off with `MS_OUTGUARD=off`. Neither hook can fail a session.
- **Memory.** The log says what happened; `ms-workspace memory` keeps what was learned: one markdown note per fact (`decision`, `lesson`, `gotcha`, `handoff`) with `add`, `list`, `search`, `show`, `forget`. If an agent must stop early it leaves a handoff for the next session; `context` shows only a count and the latest handoff of each active batch, so it costs a few tokens. Handoffs disappear with their batch.

## Observability

- **`context`** (SessionStart hook) injects a short briefing: active batches, open tasks, plan usage, memory and handoffs, last actions. It prints nothing outside a workspace.
- **`setupcheck`** (SessionStart hook, any folder) shows the user one line when the install is incomplete: no status line, a status line that points to a file that no longer exists (for example after a plugin update removed an old version), or a broken launcher in `~/.local/bin`. It only reads files, prints nothing when all is well or when another status line is configured on purpose, and `MS_NO_SETUP_NUDGE=1` turns it off.
- **`log [-n N] [--day D] [--action A]`**: one JSON line per action in `<workspace>/logs/` (`<workspace>` is `.dynamia/workspace/`; older layouts keep it in `.ms-workspace/logs/`), one file per day, pruned after `log_retention_days` (default 14). Test events carry duration, a code hash and the plan usage at that moment.
- **`budget [--top N] [--json]`**: what every session loads before you type anything, in tokens (estimate: characters / 4, an upper bound): global and workspace `CLAUDE.md` plus their imports, unscoped rules, the name and description of every skill and agent, Claude's auto-memory index and what `context` injects, with hints for the biggest items. Path-scoped rules are listed as on-demand, and MCP servers are counted but their tool schemas are not measurable from files.
- **`insights [--days N]`**: slow runs, flaky candidates (same code, both pass and fail), time per batch and an approximate plan cost per batch (usage jumps between a batch's events, so parallel work elsewhere is counted too).
- **`tokens [--days N]`**: reads Claude Code's local transcripts for sessions run inside the workspace and reports requests, new input, cache reads and output per batch or repo, the tools whose results were largest (characters divided by 4), repeated reads of one file, and hints. Everything stays local.
- **Pasted images.** Claude Code keeps chat images only as base64 inside the session transcript. `images capture` (Stop and SessionEnd hook) saves the new ones to `<workspace>/images/YYYY-MM-DD/HHMMSS_<session>_<n>.<ext>` with an `index.jsonl` (time, session, directory, the text sent with the image). Duplicates are skipped by hash, files older than `images_retention_days` (default 30) are pruned, `images [list]` shows recent ones and `images backfill` imports past sessions. They may contain sensitive data: they stay local, outside any repo.
- **`status [--fetch]`** (one line per repo), **`doctor`** (tools, versions, workspace, hooks, usage snapshot, resources), **`affected`** (changed modules and dependent repos).

## API checks

`ms-workspace http` runs requests described in `requests/*.http.toml` (in the workspace root, or any file path) with assertions, and logs every exchange. Copy `skills/workspace-init/references/requests/` as a starting point.

```bash
ms-workspace http run smoke --env local      # PASS/FAIL per request, exit 1 if anything failed
ms-workspace http run smoke --only login --var user=bob --tag smoke --fail-fast --json
ms-workspace http history                    # past runs
ms-workspace http show last [request]        # the failing exchanges (masked bodies, headers, timing)
ms-workspace http diff [runA] [runB]         # what changed vs the previous run: status, result, speed, JSON values
ms-workspace http bench smoke --name health -n 20   # min/avg/p50/p95/max; flags a p95 regression against the last bench
ms-workspace http list
```

- **Assertions** per request under `expect`: `status` (number or list), `max_ms`, `json` (dotted path to value, `items.0.id`), `json_exists`, `body_contains`, `body_not_contains`, `headers`. Without `status`, only 4xx and 5xx fail.
- **Chaining**: `capture = { token = "json:access_token" }` (also `header:`, `regex:`, `status`) feeds `{{token}}` into later requests. A request whose variable has no value is skipped, not guessed.
- **Variables**: `requests/env/<env>.toml` (committed, plain values), `--var k=v`, captured values, `{{env:NAME}}` from the process environment, `{{secret:NAME}}` from `requests/env/<env>.secrets` (dotenv, keep it out of git) or the environment.
- **Secrets stay out of logs and output**: `{{secret:...}}` values, sensitive headers (`Authorization`, `Cookie`, `*token*`, `*password*`, `*api-key*`), such JSON keys in request and response bodies, and such query parameters are replaced by `***`. The log is `<workspace>/http/YYYY-MM-DD.jsonl`; bodies are cut at 4 000 characters. Outside a workspace the log goes to `~/.cache/ms-workspace/http/`.
- **Safety**: an environment file with `confirm = true` (qa, prod) refuses to run without `--yes` and refuses `bench`. Redirects are not followed unless a request sets `follow_redirects = true`; `insecure = true` accepts self-signed certificates. Permissions: `list`, `history`, `show`, `diff` are allowed; `run` and `bench` always ask, because they send traffic.
- **Smoke checks before shipping**: `[http] smoke = "smoke"` and `smoke_env = "local"` in `workspace.toml` make `ship --yes` run that collection after t1 and before e2e; a failure blocks the push (`--skip-smoke` bypasses it deliberately). `plan` shows the line.

## Local tools: mock server, Docker, system, processes

**Mock server** (`ms-workspace mock`). A local stand-in for third-party APIs (payments, tax authority) that records every call, so you can test without the real service and then assert what your code sent. Definitions live in `mocks/*.mock.toml` (example: `skills/workspace-init/references/mocks/`).

```bash
ms-workspace mock start payments        # background server on 127.0.0.1 (free port, or port = N / --port N); --restart reloads the file
ms-workspace mock url payments          # feed it to the app, or: ms-workspace http run smoke --var base_url=$(ms-workspace mock url)
ms-workspace mock requests --unmatched  # what was received (masked); -n, --path, --method
ms-workspace mock assert --path /v1/payments --method POST --times 1 --json amount=100   # exit 1 with the closest candidates if it does not hold
ms-workspace mock status | list | stop [--all]
```

Routes match top to bottom (method, `{param}` or trailing `*` path, optional `match` on JSON body, query and headers). Responses: `status`, `json` or `body`, `headers`, `delay_ms`, and `sequence` for retries and flaky providers (the last step repeats, or cycles with `loop = true`). Templates `{{path.id}}`, `{{query.x}}`, `{{body.a.b}}`, `{{header.x}}`, `{{seq}}`, `{{uuid}}`, `{{now}}`; a value that is exactly one placeholder keeps its JSON type. Requests that match no route get a 404 and are recorded, so `assert --no-unmatched` catches calls you did not plan for. The log masks secrets like the `http` tool does.

**Docker** (`ms-workspace docker`), compact and read-only except `clean --yes`:

| Command | What it shows |
|---|---|
| `status [-a] [--project P]` | One line per container (image, state, short ports, compose project), plus unhealthy and stopped ones |
| `logs <c> [-n N] [--since 10m] [--errors]` | Last lines with timestamps stripped and repeats collapsed (`(x37)`); `--errors` keeps only error-like lines |
| `stats` | CPU and memory per container, heaviest first, flagged above 80 % |
| `disk` | Space by images, containers, volumes and build cache, and how much is reclaimable |
| `health <c...>` | Health state, last three check outputs, restarts, exit code, OOM kill |
| `ports`, `env <c>` | Published ports; environment variables with sensitive values masked |
| `wait <c...> [--timeout 120]` | Blocks until healthy (or running, when there is no healthcheck); exit 1 on failure or timeout |
| `clean [--until 24h] [--yes] [--volumes]` | Plan of stopped containers and dangling images; `--yes` prunes them; volumes only with `--volumes` |

**System** (`ms-workspace sys [--tools] [--json]`): OS, kernel, uptime, CPU and load per core, memory and swap, disks (root, `/tmp`, the workspace), network address, timezone, and with `--tools` the versions of git, gh, python, node, java, maven, gradle, docker and others. It adds a hint when memory is under 10 % available, swap is over half used, load per core is above 1.5 or a disk is nearly full. Linux first; macOS is best effort.

**Processes** (`ms-workspace ps`):

| Command | What it does |
|---|---|
| `ps [--top N] [--by cpu\|mem] [--mine] [--filter text]` | Heaviest processes (CPU is `ps`'s average since start) |
| `ps tree <pid\|text>`, `ps find <text>` | A process with its children; processes whose command contains the text |
| `ps ports [--port N] [--all]` | Listening TCP ports with their owner, and which workspace batch it runs in; `--port 8080` answers "who holds it" |
| `ps leftovers [--hours 4] [--limit 20]` | Dev processes (java, node, mvn, python, cloudflared...) that are old or orphaned, labelled with the batch they run in |
| `tmux ls [--json]`, `tmux status <session> [--lines N]` | Read-only: every tmux session with a guessed state (`working`, `idle`, `needs-you`, `exited`, `unknown`, read from the screen text, so a hint) and the last lines of one session, with secrets masked |
| `tmux send <session> <text...> [--force]` | Types a line into a session, only when it is `idle`. Blocked inside a THANOS mission |
| `ps kill <pid...> [--signal TERM] [--yes]` | Plan first. Refuses other users' processes, this session and its parents, pid 1, and protected ones (systemd, sshd, tmux, claude); `--yes` sends the signal and checks that it worked |

`clean` refuses to remove a batch while a process still runs inside it (`--force` overrides with a warning). On a shared server, `ps`, `docker` and `sys` only ever act on what the current user may touch.

## Safety, quality and knowledge tools

| Tool | What it does |
|---|---|
| `gate [batch]` | Scans the **added lines** of what would be sent for secrets (AWS, GitHub, Slack, Stripe, Google, JWT, private keys, credentials in URLs, hard-coded passwords and tokens), merge-conflict markers (only when both ends are present) and files over `max_file_kb`; debug leftovers (`console.log`, `debugger`, `.only(`, `System.out`, `printStackTrace`, `pdb`) are warnings, matched by language and spared in test files. Evidence is masked, placeholders and `word:word` values are not flagged, `ms-gate: allow` or `[gate] allow`/`ignore_paths` silence deliberate cases. `ship` runs it and stops on blocking findings (`--skip-gate` bypasses on purpose); works in a plain repo too |
| `junit [paths] [--since MIN]` | Summarizes JUnit-style XML (Surefire/Failsafe, Gradle, vitest/jest-junit, pytest): totals, failing tests grouped by message, the first stack frame that is not framework code. When a test run fails and fresh reports exist, `test` prints this instead of the log tail and keeps the full output in `<workspace>/tests/` (`reports = [globs]` per repo to override discovery) |
| `modules [deps\|rdeps <m>\|closure\|check]` | Reads the Maven reactor (modules declared at the top or inside profiles, inherited coordinates, `${properties}`): dependents of a change, the exact `closure` for `-pl` (also in `affected` and as `{closure}` in test commands), cycles, and `[[arch.rule]]` checks such as "depend on `api`, never on another module's `core`". On the real ERP it maps 131 modules in 0.2 s |
| `recall <words>` | Full-text search (SQLite FTS5) over Claude Code sessions run in the workspace, memory notes and the log: "where did we decide X?". Secrets are masked before indexing, the index refreshes itself incrementally, results point to `claude --resume <id>` |
| `handoff` | Writes the state needed to resume a batch (commits ahead, uncommitted files, unintegrated agent branches, open tasks, next step). Hooks write it by themselves before compaction and at session end, and on Stop when plan usage is high; one note per batch, unchanged state is not rewritten |
| `promote [repo] [--to BRANCH] [--yes] [--direct]` | Promotes the base branch to a release branch listed in `release = [...]`: a PR `base -> release` by default (needs `gh`), or with `--direct` a fast-forward push (refused when the release branch has commits the base lacks; never forced). Works on origin's refs only, no checkout or worktree is touched; plan only without `--yes`; `--to` is required when a repo has several release branches. The default PR body has a summary (commits, authors, diffstat, most touched folders), the commits by type with breaking changes first, and review notes; `--title` and `--body-file` override it. Local unpushed commits on the base are not promoted (the plan warns). Tests are not re-run (they passed at `ship`; the PR is where CI runs). No undo: revert with a PR. Blocked inside batch worktrees |
| `release status\|notes [repo]` | Per repo with `release = [...]`: commits waiting to be promoted from the base branch, grouped by conventional-commit type, authors, diffstat, breaking changes, and hotfix drift (commits that exist only on `qa`/`main`); `notes` prints markdown by type; `notes --ref BRANCH --since last-tag\|REF [--body]` prints the commits since the last tag, ready to be the body of a GitHub Release (`gh release create --notes-file`) |
| `notify <msg>` | ntfy, webhook or a local command from `[notify]`; as a Notification hook it forwards "Claude needs your attention", and `on = ["ship"]` announces ship results. Nothing is configured by default, secrets are masked, repeats within 30 s are sent once, only `http(s)` URLs are accepted. A public ntfy topic can be read by anyone who guesses it |

## The workspace

A workspace lives in a `.dynamia/` folder inside your project; the project folder keeps only `CLAUDE.md`:

```
<project>/
├── CLAUDE.md
├── api/  web/  ...         the repos (multi-repo workspace), in the project folder
└── .dynamia/
    ├── workspace.toml      config (see skills/workspace-init/references/workspace.example.toml for every key)
    └── workspace/          working-trees/ (the batches), logs/, images/, memory/ and the rest of the tool's files; never the repos
```

`/dynamia:workspace-init` first checks where you are (`ms-workspace project`):
- **Inside a git repo**: a one-repo workspace. The repo is the project folder (`path = "."` in `workspace.toml`), and `.dynamia/` is added to the repo's `.git/info/exclude` (`ms-workspace exclude`): local to this clone, nothing tracked, and shared by every worktree, so the repo and its batch worktrees stay clean in `git status`. A new clone needs `ms-workspace exclude` once.
- **Outside a repo**: a multi-repo workspace; the clones go to `<project>/<repo>`, next to `.dynamia/`, which only keeps the config and what the tool generates.
- **The repo's own `CLAUDE.md` is respected**: it is never edited unasked. The skill asks whether to add the workspace block at the end (`ms-workspace claude-md --append`); with a block already there, only the block is refreshed.

Older workspaces (`workspace.toml` and everything in one folder) and the clones that 0.4/0.5.0 left inside `.dynamia/workspace/`, and the `.batches/` and `.ms-workspace/` dot folders of 0.6.0, keep working; `ms-workspace migrate` shows the move and `migrate --yes` applies it (it refuses while batches are open, because worktrees store absolute paths).

Things to know in a one-repo workspace: `git clean -fdx` in the repo also deletes ignored files, so it would wipe `.dynamia/` (plain `-fd` is safe); and tools that scan the whole tree without reading `.git/info/exclude` (pytest, jest, an IDE indexer) can see the batch copies under `.dynamia/workspace/working-trees/`, so exclude that folder there.

```toml
name = "shop"
tasks = "local"                     # or "github" or "ask" (the agent asks where to keep them); a repo can override it
[repos.framework]
base = "next"
[repos.framework.test]
unit = "mvn -T1C -B test"
affected = "mvn -T1C -B test -pl {modules} -amd"
[repos.erp]
base = "next"
deps = ["framework"]
critical = ["sources/modulos/modulo-pagos"]   # always tested in t1
[e2e]
command = "docker compose -f e2e/docker-compose.yml up --abort-on-container-exit"
repo = "erp"
```

`ms-workspace claude-md` generates `<workspace>/CLAUDE.md` (repos in dependency order, agent rules, the flow, token and tool guidance, taken from `[tools]`). Only the block between the `ms-workspace:begin/end` markers is managed, so your notes around it survive every regeneration. The Tasks section also tells agents to use the DynamiaTasks MCP (`mcp__dynamia-tasks__*`, [dynamiatools/dynamia-tasks](https://github.com/dynamiatools/dynamia-tasks), in development) when it is available; without it nothing changes. Without `[tools] discovery` the tool list names only what is installed (the graph when `codebase-memory-mcp` is on `PATH`, then Grep/Glob/Read); the IDE tools appear only if you list them. `claude-md --refresh` (offered after installing or removing `codebase-memory`) rewrites the file only when it is entirely generated; a CLAUDE.md with your own text is never touched.

## Development environment variables

Local-development variables live in `.dynamia/workspace.toml`, in tables of their own (`[dev.env]` for every repo, `[repos.<r>.dev.env]` for one, which wins). They are applied to the commands the workspace runs: `test` (t0, t1, t2), the e2e command and `env --setup`. A changed value invalidates a cached passing test. Plain text, for local use only.

```bash
ms-workspace dev-env add API_URL=http://localhost:8080            # every repo
ms-workspace dev-env add DEBUG=1 --repo erp                        # one repo
ms-workspace dev-env list [--show|--json]  /  rm NAME [--repo R]   # names that look secret are shown as ***
```

Three ways in: `/dynamia:dev-env` (Claude asks which variables and registers them), the `ms-workspace` commands above, and the **dev-env panel**, a mod of this plugin: `/dynamia-env-panel` opens a pane (terminal and desktop, 110+ columns) with the current variables, fields for NAME and value, a repo picker and Add / remove buttons; `/dynamia-env-panel NAME=value [repo]`, `/dynamia-env-panel rm NAME [repo]` and `/dynamia-env-panel list` work everywhere, including the mobile app, which has no input fields yet. The mod is `hooks/register.tsx` (named in `hooks/hooks.json` under `modules`, next to the command hooks); it only calls `ms-workspace dev-env`, which stays the single writer of the file. Two more panels from the same mod (`hooks/panels.tsx`): `/dynamia-logs-panel` shows the latest `ms-workspace log` actions with a Refresh button, and `/dynamia-memory-panel` browses the memory notes, adds one (type + text) and forgets one with ✕.

## MySQL connection reference

A workspace, or one repo, can name a saved MySQL connection, so agents know which database belongs to the project. Only the name is stored in `.dynamia/workspace.toml`, never a host or a password: `[mysql] connection = "local_dev"` for every repo, `[repos.<r>.mysql] connection = "erp_local"` for one (wins). The connection itself is made with the `dynamia-mysql` plugin (`mysql-tool conn-add`, `/dynamia-mysql:connect`). This plugin does not check that the connection exists or that `dynamia-mysql` is installed: without it the reference is just a note, and nothing else changes. With a reference set, `ms-workspace context` prints it at session start.

```bash
ms-workspace mysql set local_dev               # every repo
ms-workspace mysql set erp_local --repo erp    # one repo
ms-workspace mysql list [--json]  /  show [--repo R]  /  rm [--repo R]
```

## Hooks

With the plugin, the hooks load from `hooks/hooks.json` (paths use `${CLAUDE_PLUGIN_ROOT}`), so nothing is copied into `settings.json` except the status line and permissions: `/dynamia:setup` (or `ms-workspace setup-hooks --plugin-root <plugin folder> [--dry-run] [--remove] [--project]`) does that, and removes an older copy of the hooks so they do not run twice. Without the plugin, `ms-workspace setup-hooks` merges `settings/hooks.example.json` instead: idempotent, keeps every other hook, permission and setting, keeps a status line someone else configured, writes a timestamped backup. It adds `handoff --hook` (PreCompact, Stop, SessionEnd), `notify --hook` (Notification), `guard` and `readguard` (PreToolUse on Bash and Read), `outguard` (PostToolUse on Bash), `images capture` (Stop, SessionEnd), `context` and `setupcheck` (SessionStart), `readguard --reset` (SessionStart after `/clear` or a compaction), `ms-statusline` and the permission rules above. `install.sh` never edits your `settings.json` by itself.

## Development

- Everything in the repo is in English; skills and agents have no prefix (the plugin name is it) and the command-line tools use `ms-`; no secrets or machine-specific paths.
- `ms-workspace` stays standard-library only. The CLI is the contract: `tests/` drives the real tool (bare remotes, worktrees, conflicts, hooks, usage snapshots, images, installer, skill frontmatter).

```bash
# from plugins/dynamia/
python3 -m unittest discover -s tests            # about 45 s; throwaway repos and a private HOME
python3 -m unittest tests.test_ms_workspace.TestShip -v
```

`MS_WORKSPACE_BIN` runs the suite against another build of the tool.

**Add a skill**: create `skills/<name>/SKILL.md` with `name` and `description` frontmatter (avoid an unquoted `: ` in values, the suite checks it), write clear trigger conditions in `description`, test it with `claude --plugin-dir .` (it reloads with `/reload-plugins`), run `claude plugin validate .`, commit. The plugin name is the prefix, so name it plainly (`test`, not `ms-test`). Agents are one file each in `agents/`, also without prefix. Hooks go in `hooks/hooks.json`; keep `settings/hooks.example.json` in step, the suite compares them.

## Roadmap

- [x] API checks (`ms-workspace http`) with assertions, masked logs, diff and bench
- [x] Local mock server, Docker views, system information and process tools
- [ ] First end-to-end run on real repos (Maven, pnpm, Gradle) and a live check of the image hook
- [x] Secret gate, JUnit summaries, Maven module graph with architecture rules, recall, automatic handoff, release view and notifications
- [ ] Exact integration plan across agents (merge-tree chain) instead of per-branch `--dry-run`
- [ ] `clean` recognising squash-merged PRs in `pr` mode
- [ ] Import the remaining personal skills and agents from `~/.claude`
