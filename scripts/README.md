# `scripts/` — the commands

Every Repolane command is a script in here. There is no framework and no build: `../lane` is a
dispatcher that maps a one-word command to one of these files and `exec`s it.

```
lane start ABC-123 web        →  scripts/lane-start ABC-123 web
```

The package installs each one under its long-form name (`lane-start`, `lane-run`, …) next to `lane`
(`[project.scripts]` in `pyproject.toml`); in a git clone, `../bin/` holds those names as symlinks. That is why the guard messages and the agent prompts
can tell you to type `lane-brief <id>` and have it work from any directory.

## What is in here

**The lane lifecycle**

| | |
|---|---|
| `lane-start` | create the branch, the worktree in each repo, and the registry file |
| `lane-resume` | recreate missing worktrees, refresh the guards, print the state |
| `lane-park` | wip-commit anything dirty, record the resume note, mark it parked |
| `lane-done` | verify every repo is clean and pushed, then remove and archive |
| `lane-with` | add a repo to a lane that already exists (`lane-start` on an existing id) |
| `lane-merge`, `lane-merge-plan` | join two lanes; the `-plan` twin can never change anything |

**Looking at things**

| | |
|---|---|
| `status-all` | repos, lanes and drift — what `lane status` runs |
| `lane-brief` | everything needed to pick one lane back up, with no model involved |
| `lane-board` | one line: hands over to `board/server.py` |
| `branch-audit` | writes `registry/branch-audit.md` — branches with no upstream or unpushed work |
| `lane-nested` | find (and with `--fix`, remove) worktrees sitting inside another worktree |
| `sessions` | past conversations for a repo, newest first, and how to pick each one up |
| `lane-find` | which lane touched a file, branch, commit or note — across every lane |

**Reaching into a repo without moving the session**

| | |
|---|---|
| `lane-run` | run a command in one repo of the lane |
| `lane-gh` | four lines; hands over to `lane-run … gh …` |

**Everything else**

| | |
|---|---|
| `init` | set a machine up — prerequisites, config, folders, hooks, status line |
| `lane-add` | bring a repo under management (`lane add`) |
| `copy-repo.sh` | adopt an existing checkout's `.git` instead of cloning it again |
| `lane-ref` | attach and detach outside references |
| `lane-memory` | the only way memories and preferences get written |
| `lane-import` | adopt past Claude conversations into a lane |
| `lane-workspace` | write editor workspace files for the active lanes |
| `lane-env-check` | are the mirror's env files linked into each worktree? names only |
| `lane-env-keys` | variable names in an env file, never the values |
| `leak-scan.py` | check a folder you are about to publish for anything identifying |
| `statusline.sh`, `wire-statusline.py` | the Claude Code status line |
| `session-start` | the `SessionStart` hook: what a new session is told |
| `hooks/` | the guard — see [`hooks/README.md`](hooks/README.md) |
| `agents/` | everything specific to the agent: Claude Code's hook format, settings, status line wiring, transcripts (see below) |
| `board/` | the web board — see [`board/README.md`](board/README.md) |

## `lib.sh`

Everything except the standalone helpers starts with the same line:

```bash
source "$(python3 -c 'import os,sys;print(os.path.dirname(os.path.realpath(sys.argv[1])))' "$0")/lib.sh"
```

That resolves through symlinks, so a script invoked as `~/.local/bin/lane-start` still finds its
siblings. `lib.sh` then sets `set -euo pipefail` and defines the shared vocabulary:

| | |
|---|---|
| `AD` | the control plane root |
| `LANES`, `REPOS`, `LANES_DIR` | `lanes/`, `repos/`, `registry/lanes/` |
| `OWNER` | the name from `registry/config.yml`, or "the user" |
| `die` | print to stderr and exit 1 |
| `repo_default <repo>` | the integration branch: `compare_branch`, then `default_branch`, then git |
| `repo_exists <repo>` | fail with a useful message if it is not registered |
| `lane_file <id>` | path to `registry/lanes/<id>.md` |
| `lane_get <id> <key>` | one value from the frontmatter |
| `lane_repos <id>` | the `repo branch` pairs in the lane |
| `lane_set_status <id> <status>` | rewrite `status:` and `updated:` |
| `lane_anchor <id>` | give the lane folder an empty git repo of its own (see below) |
| `write_guard <dir> <id> <mem>` | write the per-session `.claude/settings.local.json`, through the adapter |
| `refresh_guards` | rewrite every lane's guard, so new siblings are denied everywhere |
| `link_env <repo> <worktree>` | symlink the mirror's env files into a fresh worktree |
| `write_lane_claude <id>` | the small `CLAUDE.md` at the lane root, through the adapter |
| `lane_agent <action>` | ask the adapter something (`lane agent <action>` is the same) |

Two of those are worth understanding:

**`lane_anchor`** gives `lanes/<id>/` an empty git repo whose `.gitignore` is `*`. Without it, git
walks up from the lane folder, decides it belongs to the control plane's own repository, and Claude
Code refuses to sit there. Nothing is ever committed to it; the real work is in the repo worktrees
beside it, each with its own `.git`.

**`write_guard`** is the belt to the hook's braces. Through `install_lane` in `agents/claude_setup.py`, it writes a `.claude/settings.local.json` that
denies `repos/**` and every *other* lane by absolute path, denies every env and key pattern, allows
the read-only `lane-*` commands, points `autoMemoryDirectory` at the right folder, and wires the
hooks. `refresh_guards` re-runs it everywhere, because starting a fourth lane has to teach the
other three that it exists.

## `agents/`

What is specific to the agent lives behind one adapter per agent, one level of inheritance, stdlib only. Claude Code is the
default (`agents/__init__.py`), and a workspace opts in to another with `lane init --agent`.

| | |
|---|---|
| `base.py` | the neutral types (`Event`, `ToolCall`, `Decision`, `Capability`) and the `AgentAdapter` base class, with its `phrases`: what only that agent has (how a session gets into a lane, leaves one), which the guard's messages ask for instead of naming a tool |
| `claude.py` | `ClaudeAdapter`: reads the hook body, writes the answer, knows the transcripts. The guard loads it on every tool call, so it stays small |
| `claude_setup.py` | Claude Code's files: hooks and approvals in the settings, status line, slash commands, `CLAUDE.md`, a lane's `settings.local.json`. Loaded only to install; `roots.py` passes its names on to the commands that use them |
| `cli.py` | `lane agent <action>`: what bash needs to ask. Read-only, because a session can run it |
| `install.py` | what `lib.sh` calls to write a lane's agent files. Not reachable through `lane agent` |
| `antigravity.py`, `antigravity_setup.py` | `AntigravityAdapter`, for a workspace with `agent: antigravity` in its config: the hook bodies and answers of `agy`, the Antigravity app and the IDE, which program ran a conversation, and `.agents/hooks.json` (running `lane` by absolute path) and `AGENTS.md` in every session folder |
| `skills.py` | Repolane's skills (`templates/skills/`), each adapter's copy: the blanks filled from its `phrases`, Repolane's mark in the frontmatter, written to its `skills_dir` in the workspace root and each lane's root, never over a skill that is not Repolane's |
| `translate.py` | a hook call written for Claude Code, put to the guard the way `agy` sends it. What lets the guard suite and `lane doctor`'s probes judge both |

## Adding a command

1. Write `scripts/lane-<name>`, `chmod +x`, source `lib.sh`, and keep the usage in a comment block
   at the top — several commands print it with `sed` when called wrong.
2. Symlink it: `ln -s ../scripts/lane-<name> bin/lane-<name>`.
3. Add a line to the `map()` case and to `ORDER` in `../lane`, so it appears in `lane help`.
4. Add it to `scripts/menu` if a person should discover it there.
5. If it only ever reads, add it to `READONLY_LANE` in `agents/claude_setup.py` so sessions may run it
   without a permission prompt.

Two conventions worth keeping. **Check everything before changing anything** — `lane-done` verifies
every repo before it removes any worktree, because the version that checked and removed in one pass
destroyed work. And **write through a temporary file rather than `sed -i`**, which needs an
argument on BSD and refuses one on GNU; `lane_set_status` shows the pattern.
