# Skills

Repolane ships its workflows as skills, in the open [Agent Skills](https://agentskills.io) format: a folder per skill
with a `SKILL.md` whose frontmatter gives its `name` and a `description` of when to use it. An agent reads the
descriptions up front and opens a skill when the work calls for it, so a session knows how to start a lane, resume one
or ship one without the steps sitting in its rules all the time.

The rules stay where they were. `REPOLANE.md`, `LANE.md` and `AGENTS.md` keep every safety rule, and the guard
enforces them on every tool call whether a skill is in use or not. A skill is advice on how to do the work; it never
grants anything the rules forbid.

## The skills

| skill | when an agent uses it |
|---|---|
| `lane-start` | the owner asks for new work that no lane covers: propose an id, repos and base, `lane start`, save the goal with `lane-memory goal`, get into the lane |
| `lane-resume` | continue, resume, "where was I": `lane-status`, `lane find`, `lane-brief`, `lane resume`, and `lane-sessions` to find a past conversation and how to reopen it, in a terminal, the app or the IDE |
| `lane-finish` | park, switch away, open the pull requests, finish: `lane park` with a resume note, a merge order for the repos, `lane-gh <repo> pr create`, then `lane done` |
| `lane-memory` | remember this, from now on, set the goal: `lane-memory draft`, the owner picks the scope, `lane-memory file`; `lane-memory goal`, `list`, `audit`, `move` |
| `lane-cross-repo` | a change across repos, a missing repo, outside code, two lanes that are one: `lane with`, `lane-run`, `lane-gh`, `git -C`, `lane ref`, `lane-merge-plan`, `lane merge` |
| `repolane-setup` | installing Repolane and making a workspace: `pipx install repolane`, `lane init` (with `--agent antigravity`), `lane add`, `lane doctor`, the first lane |

## Where each agent gets them

The skills are written once, in the package's `templates/skills/`, with no agent's name in them. Each agent's copy is
written where that agent looks, with the few words only it has filled in: how a session gets into a lane, how it leaves
one, and how a past conversation is picked back up.

| | Claude Code | Antigravity (`agy`, the app, the IDE) |
|---|---|---|
| folder | `.claude/skills/<name>/SKILL.md` | `.agents/skills/<name>/SKILL.md` |
| into a lane | the session enters it with `EnterWorktree` | the owner starts a new session in `lanes/<id>/` |
| an old conversation | `claude --resume <session-id>` | the line `lane sessions` prints for it: `agy --conversation <id>`, the app's conversation list or the IDE's agent panel |

They are installed in the workspace root and in every lane's folder, `lanes/<id>/`: the folders a session starts in.
Claude Code looks for project skills up to the repository root, and a lane's folder is a git repo of its own, so the
root's copy does not reach a session started in a lane. A worktree gets none: it is the repo's own checkout, a session
never starts there, and a repo's own skills there stay as they are.

Claude Code's copy is always written, because Claude Code's files stay in every workspace. A workspace that opted in to
Antigravity gets both copies.

A git clone of Repolane used as its own control plane gets no skills.

## Kept up to date, and out of your way

- `lane init` writes them. `lane upgrade` rewrites them everywhere; the first `lane` command after the installed
  version changes rewrites the root's; `lane start`, `lane with` and `lane resume` rewrite a lane's.
- Repolane's copy carries a mark in its frontmatter, `metadata: written-by: repolane`. Only a skill with that mark, or
  none yet, is ever written, rewritten or removed. A skill of your own by the same name is kept, and `lane init` and
  `lane doctor` say so. A skill Repolane stops shipping is removed on the next refresh.
- `lane doctor` checks every copy in the root and every lane, and `lane doctor --fix` writes what is missing or out of
  date.
- In a workspace made with `lane init --git`, each of Repolane's skill folders is listed in `.git/info/exclude`, so it
  never shows in `git status`, while a skill of your own in `.claude/skills/` can still be committed.

To change how a workflow goes for you, write a skill of your own under another name: Repolane's are rewritten on
upgrade.

## What the guard does with them

Every session may read Repolane's skills. A session in a lane reads its lane's copy, and in Antigravity a read of a
skill runs without a prompt. No session may change them, at the workspace root included: a write, an edit, a redirect
or an `rm` aimed at one of Repolane's skill folders is refused, because a session does not rewrite its own
instructions. A skill of your own, or one a repo keeps in its worktree, is judged like any other file.

## Claude Code's slash commands

`/lane-start` and `/lane-resume` share their names with a skill, and Claude Code runs the skill. Their files in
`.claude/commands/` point at the same skill, for a Claude Code that still prefers the command. The other commands
(`/status`, `/lane-brief`, `/lane-help`, `/lane-sessions`, `/lane-park`, `/lane-done`) run their `lane` command and
show its output, as before.

## Adding `repolane-setup` to any agent

`repolane-setup` stands on its own: it has no blanks to fill and works outside a workspace, before Repolane is
installed. The repo keeps a copy to share at
[`skills/repolane-setup/SKILL.md`](../skills/repolane-setup/SKILL.md). Put the folder where your agent reads skills:

```sh
# Claude Code, for every project
mkdir -p ~/.claude/skills/repolane-setup
curl -fsSL https://raw.githubusercontent.com/aj-oss-tools/repolane/main/skills/repolane-setup/SKILL.md \
  -o ~/.claude/skills/repolane-setup/SKILL.md
```

| agent | for every project | for one project |
|---|---|---|
| Claude Code | `~/.claude/skills/repolane-setup/` | `.claude/skills/repolane-setup/` |
| Antigravity | `~/.gemini/config/skills/repolane-setup/` | `.agents/skills/repolane-setup/` |
| another agent that reads Agent Skills | its skills folder | its skills folder |

Then ask the agent to set up Repolane. It proposes each step and waits for a yes before it installs anything or
changes a file outside the workspace.
