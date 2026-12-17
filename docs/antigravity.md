# Using Repolane with Antigravity

Repolane drives Claude Code by default. A workspace can opt in to Antigravity as well, and the same guard then judges every
tool call Antigravity makes. Antigravity comes as three programs, and all three read the same `.agents/hooks.json`, so they are
guarded the same way:

| | How a session starts in a lane | Status |
|---|---|---|
| **Antigravity CLI** (`agy`) | `cd lanes/<id> && agy` | Run against `agy` 1.5.0 |
| **The Antigravity app** | open the folder `lanes/<id>/` | Run against the app 2.34.0: the hooks ran, a read of `.env` was refused, and the lane and its goal reached the model |
| **Antigravity IDE** | open the folder `lanes/<id>/` | Same hooks; not yet verified in a real session |

```sh
lane init --agent antigravity     # a new workspace, or an existing one
lane add <git-url>
lane start ABC-123 web api
cd lanes/ABC-123 && agy           # or open lanes/ABC-123/ in the app or the IDE
```

The choice is one line in `.repolane/config.yml`, `agent: antigravity`. It works in a workspace only. A session cannot
change it: the guard refuses writes to that file and refuses `lane init --agent`.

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
| A tool call nothing objects to | Left to Antigravity's own permission check. What Repolane pre-approves runs without it |
| A tool Repolane does not know | Judged by every path in its arguments, as if it wrote them, then left to Antigravity's check |
| Rules | Up front from `AGENTS.md`, and restated by the hook before each model call |
| The lane's goal, note and findings | Sent by the hook before each model call, and kept out of the chat. There is no automatic brief at the start of a session. At the workspace root, the board shows in the chat once, as if you had typed it |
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
- **Moving a session into a lane by name:** start a new session in the lane's folder.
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
