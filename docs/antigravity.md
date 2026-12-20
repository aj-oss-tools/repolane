# Using Repolane with Antigravity

Repolane drives Claude Code by default. A workspace can opt in to Antigravity as well, and the same guard then judges every
tool call Antigravity makes. Antigravity comes as three programs, and all three read the same `.agents/hooks.json`, so they are
guarded the same way:

| | How a session starts in a lane | Status |
|---|---|---|
| **Antigravity CLI** (`agy`) | `cd lanes/<id> && agy` | Run against `agy` 1.5.0 |
| **The Antigravity app** | `lane enter <id>` from the workspace root, or open `lanes/<id>/` | Run against the app: hooks enforce the lane boundary, `.env` reads are refused, and the lane's goal and state reach the model |
| **Antigravity IDE** | `lane enter <id>` from the workspace root, or open `lanes/<id>/` | Same hooks and per-conversation lane binding |

```sh
lane init --agent antigravity     # a new workspace, or an existing one
lane add <git-url>
lane start ABC-123 web api
cd lanes/ABC-123 && agy           # or open lanes/ABC-123/ in the app or the IDE
```

The choice is one line in `.repolane/config.yml`, `agent: antigravity`. It works in a workspace only. A session cannot
change it: the guard refuses writes to that file and refuses `lane init --agent`.

> **Turn off Antigravity's built-in Worktree mode** when opening a Repolane workspace (or a lane folder). Repolane already
> manages git worktrees under `lanes/<id>/<repo>/`. Starting a `--git` Repolane workspace in an Antigravity worktree
> (`~/.gemini/antigravity/worktrees/...`) checks out only tracked config/memory files — without `lanes/`, `.repolane/repos/`,
> or `.agents/hooks.json` (which are git-excluded), leaving the session both empty and unguarded. If `lane` is run inside
> such a worktree, it detects the clash and points you back to the real workspace.

## What gets written

`.agents/hooks.json` and `AGENTS.md` go in the workspace root, in each lane and in every worktree, because Antigravity does
not load hooks from further up. In a worktree they are kept out of git through `info/exclude`, so they never show in
`git status`. Repolane rewrites them when it is upgraded (`lane upgrade`) and when a lane is resumed, so keep your own notes
elsewhere.

Each hook runs the `lane` that wrote it by its absolute path, for example
`/Users/you/.local/bin/lane hook --agent antigravity pre-tool-use`. A desktop app does not always start with your shell's
`PATH`; a hook that ran a bare `lane` would fail there and leave the session unguarded, or reach a different install first.
`lane doctor` accepts a `hooks.json` with either form, and fails when the `lane` it names is gone.

`AGENTS.md` is written for Antigravity: how a session stays in its lane, how the owner opens a lane in a new session, and
what to do when Repolane blocks a call (say in one sentence what was blocked and why, offer the allowed route, and do not
try another way to do the same thing).

Repolane's [skills](skills.md) go in `.agents/skills/`, in the workspace root and in each lane, worded for Antigravity:
the owner opens a lane in a new session, and each past conversation is picked up where `lane sessions` says.

Claude Code's files (`CLAUDE.md`, `.claude/`, its skills in `.claude/skills/`) stay too, so a `claude` started in the same
workspace is guarded as well.

`lane doctor` checks those files in each folder and says what to run. A missing `hooks.json` means a session started there
runs unguarded, and Antigravity gives no sign of it. After opting in an existing workspace, `lane resume <lane>` wires a lane
that was already there.

## Dual-agent rules and custom instructions

Unlike Claude Code's `CLAUDE.md`, Antigravity does not support `@`-imports inside `AGENTS.md`, and Repolane rewrites `AGENTS.md`
on `lane upgrade`. If you run both Antigravity and Claude Code in the same workspace and have workspace-specific rules of your
own, split them across three files so nothing collides or duplicates:

- **`AGENTS.md`** — Repolane-managed Antigravity rules (rewritten on `lane upgrade`).
- **`GEMINI.md`** — your own custom workspace rules (loaded automatically by Antigravity, never touched by Repolane).
- **`CLAUDE.md`** — imports both:
  ```markdown
  @.repolane/REPOLANE.md
  @GEMINI.md
  ```

If you previously symlinked `.claude/skills` to `../.agents/skills` (or vice versa), `lane init` warns and `lane doctor --fix`
converts the directory symlink into a real directory with per-skill symlinks for your custom skills, so Claude Code and
Antigravity each keep their own copy of Repolane's skills without overwriting each other.

## Hybrid workspaces (`workspace_dirs` and `allow_read`)

If your workspace holds everyday non-repo folders alongside Repolane-managed repos (for example `notes/` or `ops/`), list them
in `.repolane/config.yml`:

```yaml
workspace_dirs:
  - notes
  - ops

allow_read:
  - ~/handbook
```

(`unmanaged_dirs:` is accepted as an alias for `workspace_dirs:`.) Root sessions can read and write `workspace_dirs` directly
without pausing to list lanes, and any session can read paths under `allow_read` (secret checks still apply, and writes stay
blocked). `.repolane/repos/*`, `lanes/*`, `.repolane/*`, and `.agents/*` remain strictly gated.

## Antigravity runtime metadata (`~/.gemini/`)

Repolane applies one broad rule for Antigravity's runtime directory: read-only access under `~/.gemini/` (covering installed
plugin/global/built-in skills, lazy MCP tool schemas, conversation transcripts, and future runtime folders), plus read/write
inside the active conversation's own `~/.gemini/antigravity/brain/<id>/` folder. A strict deny-list keeps config and
credential files (`*config*.json`, `*settings*.json`, `*hooks*.json`, `*oauth*`, `*cred*`, `*token*`, `*auth*`, `*secret*`,
`.env*`, `*.key`, etc.) blocked from both reads and writes.

## Entering a lane in place (`lane enter` / `lane leave`)

When you start an Antigravity conversation at the workspace root, you do not have to close it and reopen a new window in `lanes/<id>/` to work on a lane. Run:

```sh
lane enter <id>    # binds this conversation to lanes/<id>/ (requires your approval)
lane leave         # unbinds this conversation and returns to the workspace root
```

`lane enter <id>` is gated by an explicit `ask` approval prompt so an agent can never silently switch lanes. Once approved, `bound_lane` is stored in `.repolane/cache/sessions/<conversation-id>.json`, and every hook in that conversation immediately enforces the exact same guardrails as a folder-opened lane session: writes inside `lanes/<id>/` are auto-approved, sibling lanes and secrets stay denied, and `PreInvocation` injects the lane's Goal, `STATE`, and a `lanes/<id>/<repo>/` path hint. A session opened directly inside `lanes/<id>/` cannot switch lanes with `lane enter`.

## Repolane Side Panel (`lane mcp` & auto-wired plugin)

Repolane ships a zero-dependency stdio MCP App server (`lane mcp`) and bundles the Antigravity plugin manifest (`plugin.json`, `mcp_config.json`, `assets/logo.svg`). `lane init --agent antigravity`, `lane start`, `lane resume`, and `lane upgrade` automatically install the workspace-scoped plugin into `.agents/plugins/repolane/` at the workspace root and every lane root — scoped to that folder with `--workspace` and kept out of git — so Antigravity App and IDE discover the **Repolane** side panel automatically with zero manual setup. To also add Repolane to Antigravity's global left sidebar across all workspaces, run `lane plugin install`.

The panel displays the active lane, clamped Goal (with inline editing), Next Step & Resume Note, **live Context Meter** (turns ochre past `context_warn_tokens`, default `140000`), **Ephemeral Handoff** card (with merge-aware **Summarize**, **Edit**, and **Clear**), per-repo branch/dirty/ahead status, pending memory drafts, an inline workspace switcher, and an **Enter lane** button — adapting to Antigravity's Light/Dark theme, auto-refreshing silently every 4 seconds (zero LLM tokens), and syncing live with `lane enter <id>` / `lane leave`.

## Context meter, threshold nudge, and ephemeral handoff (`lane handoff`)

Long conversations quietly drift into 200k–400k+ tokens and lose temporary working constraints on `/compact` or a fresh thread. Repolane adds a zero-LLM two-tier workflow (supported on both Antigravity and Claude Code):

- **Live context tracking & one-time nudge:** Reads token usage from the tail of the active transcript (<5ms, fail-open, 0 LLM tokens). Once live context crosses `context_warn_tokens` in `.repolane/config.yml` (default `140000`; `0` disables), Repolane injects a **single** deduped nudge suggesting saving an ephemeral handoff and running `/compact` or opening a fresh thread.
- **Ephemeral handoff (`lane handoff`):** Separate from curated `.repolane/memory/`, stored under `.repolane/cache/handoff/<lane>.json` (auto-updated deterministically on `Stop` / `PreCompact`, with up to 3 prior note revisions kept locally as a safety net, and auto-cleared on `lane done`). Injected once on the first turn of a fresh session or after compaction.

## What is shared

Lanes, worktrees, the registry, `.repolane/registry/rules.yaml`, memory and preferences, the lane commands and the board
all work the same way. In `rules.yaml`, `tool:` can be Antigravity's tool name, a neutral kind (`shell`, `read`, `write`,
`search`, `list`) or Claude Code's name. In Antigravity, `Edit` means the whole write kind, so it is stricter there.

The guard's refusals name no agent. Each one says what was blocked and why, then what to do instead, so it reads the same
after Antigravity's own "tool call denied by pre-tool hook:" as it does in Claude Code:

```
Reading .env is blocked because secret values never enter the conversation, even with permission. Use
`lane-env-keys .env` for the variable names or .env.example for the structure; to check behaviour, run the app
and read its output.
```

## What is different

| | With Antigravity |
|---|---|
| Three-tier decision model | **`auto_approve`**: in-scope lane/workspace `read_file`/`write_file`/`edit_file`, `read_file` on safe `~/.gemini/` runtime metadata and `allow_read:`, read/write in active `brain/<id>/` and root `workspace_dirs:`, and pre-approved read-only lane commands. **`allow`**: pass-through to Antigravity's own policy when Repolane has no objection (built-in orchestration tools, search/list, ordinary shell commands). **`ask`**: non-secret outside-workspace reads and `lane enter`/`lane leave` (Antigravity's native confirmation prompt). **`deny`**: hard security and repo gates (`.env`/secrets, outside writes, mirrors, cross-lane, hooks/config, credential dirs, unapproved default-branch pushes). Note: `allow_read:` and `~/.gemini/` runtime allowances apply to file tools only, not `run_command` shell commands |
| A tool Repolane does not know | Only explicit path-typed keys (`path`, `file_path`, `cwd`, `directory`, …) are judged; free-text fields (`prompt`, `message`, `description`, …) and pure metadata/UI/MCP tools pass to Antigravity's own check automatically |
| Rules | Up front from `AGENTS.md`, and injected by the hook inside a lane only when the lane context or git state changes (deduped per conversation so repeated tool steps send `{}`). At the workspace root, skills-first: `SessionStart` sends no chat bubble, and step 0 gets a single invisible 1-line context (`owner`, `workspace_dirs`) |
| The lane's goal, note and findings | Sent by the hook inside a lane on the first step and whenever state/spec/rules change, kept out of the chat. At the workspace root, `.agents/skills/` (`lane-resume`, `lane-start`, …) fetch lane state on demand via `lane-status` / `lane-brief` |
| Past conversations | Antigravity does not file them by folder, so the hook records each one in `.repolane/cache/conversations.jsonl`, with the program that ran it. `lane sessions` and the board list them, and say where each is picked up: `agy --conversation <id>` in the folder it started in, the app's conversation list, or the IDE's agent panel |
| A `cd` | Refused the same way as in Claude Code, although in `agy` a `cd` does not last between commands |

## Which program ran a conversation

The hook looks at the processes above it, up to twelve of them, with `ps`. The app runs its hooks under
`Antigravity.app/…/language_server`, the IDE under its extension's `extensions/antigravity/bin/language_server_<platform>`, and
the CLI is the one `agy` binary. When none of them is found, or `ps` cannot say, the conversation is recorded as unknown, and
`lane sessions` gives a hint that covers all three. A conversation recorded before Repolane noted the program is listed the
same way. This only picks the words for resuming a conversation; it never changes what the guard allows.

## A repo with its own files

- **A committed `.agents/hooks.json`:** `lane start` refuses the branch. Repolane has to write that file for the guard to
  load, and does not merge someone else's hooks, whose commands would run on your machine.
- **A committed `AGENTS.md`:** kept, and still editable. A session there gets Repolane's rules from the hook before each
  step, not up front.

## What is not supported

- **Antigravity in a workspace that did not opt in:** no hooks are there, so nothing guards it, and Repolane cannot detect it.
- **Status line:** `agy` only reads that setting from `~/.gemini` or per session, and Repolane does not change `~/.gemini`.
- **Memory links and `lane import`:** both depend on Claude Code keeping things in a folder per project. Memory stays in
  `.repolane/memory/` and is reached directly.
- **Conversation clean-up:** `lane done` does not delete Antigravity's conversations.
- **Listing both agents:** an Antigravity workspace lists only Antigravity's conversations, so a `claude` session there does
  not show on the board or in `lane sessions`.

## What real sessions show

Tested in interactive sessions with `agy` 1.5.0:

- **Default mode:** an ordinary shell command prompts you, with "Repolane has no objection to this call." A write Repolane
  pre-approves runs with no prompt.
- **Auto mode:** a shell command the guard refuses is refused. Edits and commands nothing objects to run with no prompt,
  and a read outside the workspace still prompts. `agy` saves this mode in its own settings, so it carries over to later
  sessions.
- **Always allow, for this conversation:** a longer command that starts the same way is still refused by the guard, and
  does not run. The option that saves to your settings was not tried.
- **`/btw` side questions:** `agy`'s changelog says these do not run hooks, but a `/btw` read of a file refused by a
  workspace rule came back as "tool call denied by pre-tool hook" with the rule's message, and no contents. Only
  `read_file` was tested.

Tested in the Antigravity app 2.34.0: the hooks ran with the app's own process as their parent, `cat .env > leak.txt` was
refused and did not run, and the lane's id and goal reached the model.

## What is not known

- **Antigravity IDE in a real session:** it reads the same `hooks.json`, but no session has been run in it yet.
- **`--dangerously-skip-permissions`:** not tested. Do not rely on your rules in that mode.
- **Compaction, and `SessionStart` on a resumed conversation:** not observed in a real run.
