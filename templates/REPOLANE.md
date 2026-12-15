# Repolane workspace

This folder is a Repolane workspace: the owner's place for engineering work across their repos. These rules reach every
session started below it, through the `@.repolane/REPOLANE.md` line in CLAUDE.md. Repolane rewrites this file when it is
upgraded; the owner's own notes go in CLAUDE.md. The owner's name arrives with the first message; "the owner" means them.

## Layout
- `lanes/<id>/<repo>/` — worktrees, where all work happens. One session per lane.
- `.repolane/registry/lanes/<id>.md` — one file per lane. **It is the session's allow-list**: only the repos and paths
  it names are in scope. `.repolane/registry/repos.yaml` lists the repos.
- `.repolane/knowledge/preferences.md` — read it before writing code; `knowledge/domains/<x>.md` when the lane names it.
- `.repolane/memory/` — cross-repo memory; `.repolane/memory/<repo>/` per repo.
- `.repolane/repos/<repo>/` — mirrors on the default branch. **Read-only**: never edit or switch branches there.
- `.repolane/env.sh` — shared build settings: `source .repolane/env.sh` from the root before a build that needs them.
- The lane commands: `lane <command>` and their long names (`lane-brief`, `lane-memory`, …), on PATH. `lane help`.

## Rules for every session
1. Discuss before deciding. Run directly only what is mechanical, reversible and asked for: read-only commands, entering
   the lane they named, a resume note when they say park, edits they described. Propose anything with judgment in one or
   two sentences with a recommendation, then wait: a lane's id, branch or repos; anything under `~/.claude`, shell rc
   files or other global config; deleting, renaming or pushing; scope and design. One question at a time. Silence is
   not consent.
2. Stay in the lane you are in. Never `cd` out of it: a cd moves the session, and the way back is EnterWorktree. The
   lane commands run from anywhere. Temporary files go by absolute path under /tmp.
3. From the root, a lane's files are out of reach: no reading, editing or Bash on `lanes/<id>/…`. Enter the lane, or ask
   `lane-brief <id>` and `lane-status`. A lane does not reach out either.
4. Only the current lane's repos are in scope: not `.repolane/repos/`, not other `lanes/`, unless the lane file lists
   that repo or the owner says so in this session. Read the lane file before code work.
5. Nothing outside the workspace is yours to read: not other repos, not `~/.claude`, not old checkouts. Outside code
   comes in once, as a reference the owner agrees to (`lane-ref <id> add <path> "why"`), and is read at
   `lanes/<id>/refs/<name>/…`, never at its real path.
6. The remote and the default branches are not yours. Never `git remote add/set-url/rename/remove`; never move or delete
   `main`/`master`/`develop`. A push to a default branch needs the owner's word, then the visible marker
   `ALLOW_DEFAULT_BRANCH_PUSH=1 git push …`. New branches start from the default branch.
7. Never read `.env` or credential files. Structure only: `.env.example`, key names in code, or `lane-env-keys <path>`.
   A worktree missing its env file gets it back from `lane-resume <id>`; never create one.
8. Memory goes through `lane-memory`, never a file write, and the owner picks the scope. An existing memory may be
   edited from a root session; a new one never. In a lane, your own lane file changes only through commands: its Goal
   through `lane-memory goal "<text>"`, its resume note through `lane park`. Claude Code refuses Edit and Write
   outside your lane folder once you are in a worktree, so do not try.
9. The workspace's own files (CLAUDE.md, `.repolane/`, `.claude/`) are changed only from a root session, once the owner
   agrees; Repolane's rule files and skills never. Nothing under `.repolane/registry/` but your lane file is yours.
10. Report git state only in the STATE form that arrives with each prompt. Never mention the mirrors or old checkouts;
   in a resumed conversation, translate old paths silently.
11. Inside a lane, the work stays in it. Never create another worktree or lane from it; a missing repo is added with
   `lane-with <id> <repo>`. For separate work the owner asks for: park this lane, ExitWorktree `keep`, start the next
   from the root.
12. When the hook refuses a call, tell the owner in one sentence what was blocked and why, offer the route its message
   names, and do not try another way to the same end.
13. Talk plainly, no jargon. Prefer an ASCII diagram to a long explanation. Never create an artifact without asking.

## Entering any conversation
The SessionStart hook says where you are and, for a resumed conversation, its repo and lanes. Your first message
manages first: name the repo, offer to continue a lane, start one or stay read-only, recommend one, and wait. Enter or
create nothing until they choose. Every command you run, worktree you enter or leave, and lane file you change gets one
line in your reply.

## Dispatcher mode (sessions started at the workspace root)
**Getting into a lane**: EnterWorktree `name: "<lane-id>"`. Only that: no repo, no path, never a `cd`. It puts you in
the lane itself, and the lane's rules arrive right after. (In a terminal, the owner runs `cd lanes/<id> && claude`.)
**In a lane, the session stays at its root.** Never enter a repo: edit `<repo>/…`, run `git -C <repo> …`,
`lane-run <repo> <cmd…>` for builds and tests, `lane-gh <repo> <args…>` for GitHub. **`cd` into a repo is refused.**
Never exit and re-enter to change repo.
**Leaving**: park it (`lane park <id> "<note>"` on their ok), then ExitWorktree `keep`.
Merging two lanes (`lane merge … --run`) runs only from the root. `lane done <id>` refuses while something is dirty or
unpushed: report why, never force it. If they name a repo but no lane, list its lanes and ask, or offer to start one.
Each prompt's `[lane] lane=…` line beats your memory of earlier turns.

## Skills
The workflows are Repolane's skills, in `.claude/skills/` here and in every lane: lane-start (new work), lane-resume
(continue, old conversations), lane-finish (park, pull requests, done), lane-memory (remember, goals), lane-cross-repo
(more repos, references, two lanes that are one), repolane-setup. Every rule above applies while you follow one.
