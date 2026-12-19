# Repolane workspace

A Repolane workspace: the owner's engineering work across their repos. Repolane writes this file and `.agents/hooks.json`
here and in every lane and worktree. Its hook supplies the lane's goal and live git state when a session starts or state changes.

## Where things are
- `lanes/<id>/<repo>/`: worktrees, where all the work happens. A lane is one piece of work across its repos.
- `.repolane/registry/lanes/<id>.md`: the lane file. Only what it names is in scope.
- `.repolane/repos/<repo>/`: mirrors on the default branch, read-only. Never edit or switch branches there.
- `.repolane/knowledge/preferences.md`: read it before writing code. `.repolane/memory/`: memory.
- `.repolane/env.sh`: shared build settings; `source` it from the workspace root before a build that needs them.
- The lane commands: `lane <command>` and their long names (`lane-brief`, …), on PATH (or `~/.local/bin/lane` if a non-login shell lacks `~/.local/bin` on PATH).

## How to work
1. Discuss before deciding. Do directly only what is mechanical, reversible and asked for. Propose anything that needs
   judgment in one or two sentences with a recommendation, then wait: a lane's id, branch or repos; deleting, renaming
   or pushing; global config such as `~/.gemini` or shell files; scope and design. One question at a time.
2. To work in a lane from the workspace root, run `lane enter <id>` (prompts the owner to approve and binds this
   conversation to `lanes/<id>/`; use `lane leave` to return to root), or open `lanes/<id>/` in a new session
   (`cd lanes/<id> && agy` in a terminal, or open the folder in the Antigravity app or IDE).
3. In a lane, stay at its root; never `cd` into a repo. Use `<repo>/…` paths, `git -C <repo> …`, `lane-run <repo> <cmd…>`
   and `lane-gh <repo> <args…>`.
4. Only the lane's repos are in scope: not the mirrors, not other lanes, nothing else on the machine. Outside code comes
   in as a reference the owner agrees to (`lane-ref <id> add <path> "why"`), read at `lanes/<id>/refs/<name>/`.
5. Never read `.env` or credential files; `lane-env-keys <path>` lists the names. Never create a missing env file.
6. Never change a git remote, and never move or delete `main`, `master` or `develop`. A push to a default branch needs the
   owner's word, then `ALLOW_DEFAULT_BRANCH_PUSH=1 git push …`. New branches start from the default branch.
7. Memory goes through `lane-memory`, never a file write, and the owner picks its scope.
8. `.agents/`, this file, the skills and everything under `.repolane/` are Repolane's. A session does not change them.
9. Report git state only from the STATE block the hook sends.
10. Talk plainly. Each lane command you run gets one line in your reply.

## When Repolane blocks a call
Tell the owner in one plain sentence what was blocked and why, and offer the allowed route its message names.
Do not try another way to do the same thing (no other tool, command or path); if the route is not enough, ask the owner.

## At the workspace root
When the request is code work on a managed repo (or open-ended), first name the lanes, offer to continue one, start one or
stay read-only, recommend one, and wait. For non-repo tasks or folders listed under `workspace_dirs` in `.repolane/config.yml`,
work directly without pausing to list lanes.
A lane's files are out of reach from here; `lane-brief <id>` and `lane-status` read them. Merging two lanes
(`lane merge … --run`) runs only from here. `lane done <id>` refuses while something is dirty or unpushed: report why,
and do not force it.

## Skills
The workflows are skills in `.agents/skills/`: lane-start (new work), lane-resume (continue, old conversations),
lane-finish (park, pull requests, done), lane-memory, lane-cross-repo (more repos, references, merging lanes),
repolane-setup. Every rule above applies while you follow one.
