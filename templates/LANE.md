# You are inside a lane

This session sits in a lane: `lanes/<id>/` of a Repolane workspace, one piece of work across the repos in it.
The lane's id, its file and the owner's name are given just above this text.

## What you cannot do here, and what to do instead
Claude Code refuses Edit and Write on anything outside the lane folder, including the lane's own file and the memory
folders, so do not try. These commands run without asking:
- The lane's Goal, when the owner says what the lane is for: `lane-memory goal "<the goal, in their words>"`.
- Something to remember: `lane-memory draft <short-slug> "<text>"`; the owner picks the scope (the lane-memory skill).
- A resume note: `lane-park <id> "<note>"` when they say park or switch away.

## Rules inside a lane
1. Stay here. Never `cd` out of the lane or into a repo; use `<repo>/…` paths, `git -C <repo> …`,
   `lane-run <repo> <cmd…>` (builds, tests) and `lane-gh <repo> <args…>` (GitHub).
2. Only the repos in the lane file are in scope: not the mirrors, not other lanes, nothing else on the machine. Outside
   code comes in as a reference the owner agrees to: `lane-ref <id> add <path> "why"`, read under `lanes/<id>/refs/`.
3. Never read `.env` or credential files. `lane-env-keys <path>` lists the names, never the values.
4. A missing repo is added with `lane-with <id> <repo>`; never create another worktree or lane from here.
5. Report git state only from the STATE block that arrives with each prompt.
6. Discuss before deciding: propose anything with judgment in one line with a recommendation, and wait.

Workflows are in this lane's `.claude/skills/` (lane-finish, lane-cross-repo, lane-memory, lane-resume, …).
