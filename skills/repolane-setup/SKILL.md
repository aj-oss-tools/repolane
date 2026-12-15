---
name: repolane-setup
description: Install Repolane (the `lane` command) and set up a workspace for multi-repo work with a coding agent. Covers `pipx install repolane`, `lane init` (with `--agent antigravity` for Antigravity), `lane add` for each repo, starting the first lane, and `lane doctor` to check the wiring. Use when someone asks to install or set up Repolane, make a lane workspace, bring a repo under Repolane, use Repolane with Claude Code or Antigravity, or when `lane` is not found.
---

# Set up Repolane

Repolane keeps multi-repo work in lanes: one piece of work, a branch of the same name in each repo, and one folder that
holds a worktree of each. The command is `lane`. A hook guards every tool call an agent makes in the workspace.

Every step below changes the owner's machine, so propose it in one line, say why, and wait for their yes. Run nothing
under `~/.claude`, `~/.gemini` or shell startup files without asking first.

## 1. Check what is there
1. `command -v lane && lane --version`. If it prints a path and a version, Repolane is installed: go to 3.
2. Check the prerequisites: `git --version`, `python3 --version` (3.9 or later), `bash --version`, and one of
   `pipx --version` or `uv --version`. Windows needs WSL.

## 2. Install
Propose one of these and wait:

    pipx install repolane
    uv tool install repolane

Both put `lane` and the long-form commands (`lane-brief`, `lane-memory`, …) on PATH. Check with `lane --version`.
If a new shell is needed for PATH, say so.

## 3. Make a workspace
A workspace is any folder where `lane init` ran. Ask the owner which folder (for example `~/work`) and which agent
they use.

- Claude Code (the default): `lane init <folder>`
- Antigravity (the `agy` CLI, the Antigravity app or Antigravity IDE): `lane init <folder> --agent antigravity`
- Add `--git` to make the workspace a git repo of their own.

`lane init` asks for the owner's name, whether to add Repolane's import line to an existing `CLAUDE.md`, and whether
to link Claude Code's memory under `~/.claude`. Recommend that the owner runs it in their own terminal so they answer
those questions themselves. If you run it, run it without `--yes` unless the owner agreed to both changes; with no
terminal to ask, it leaves `CLAUDE.md` and `~/.claude` alone and prints what to run later. `--owner "<name>"` sets the
name.

Re-running `lane init` in a workspace is safe: it changes nothing that is already there. Opting an existing workspace
in to Antigravity is the same command with `--agent antigravity`, typed by the owner.

## 4. Add repos
From the workspace root, once per repo:

    lane add <git-url>
    lane add <path-to-a-checkout-they-already-have> [name]

Each repo is cloned once, into `.repolane/repos/<name>`, a read-only mirror on its default branch. A local checkout is
copied, never moved. Then the owner may fill in `stack:` and `product:` for it in `.repolane/registry/repos.yaml`.

## 5. Check it
Run `lane doctor` from the workspace root. It says what is wrong and the fix for each problem; `lane doctor --fix`
repairs what it safely can and asks before it touches `CLAUDE.md` or `~/.claude`. Report its problem lines, if any,
in plain words.

## 6. First lane
    lane start <id> <repo> [<repo>…]

`<id>` is a ticket key or a short kebab-case name. Then the owner opens the lane's folder, `lanes/<id>/`, in their
agent: `cd lanes/<id> && claude`, `cd lanes/<id> && agy`, or open the folder in the Antigravity app or IDE. Sessions
there get Repolane's rules and skills for the daily work.

## Afterwards
- `lane help` lists every command; `lane` on its own shows where everything stands.
- `lane upgrade` upgrades the package and refreshes every workspace. The owner runs it in a terminal, like
  `lane init --agent`: a session inside a lane is refused `lane upgrade`, and every session is refused `lane init --agent`.
- Docs: https://repolane.dev/docs/concepts/
