# You are inside a lane

This session sits in `lanes/<id>/` of a Repolane workspace: one piece of work across the repos in it. The lane's id, its
file and the owner's name are just above. Before each step the hook restates the lane's goal, its state and these rules.

## Rules inside a lane
1. Stay at the lane's root. Never `cd` out of the lane or into a repo; use `<repo>/…` paths, `git -C <repo> …`,
   `lane-run <repo> <cmd…>` (builds, tests) and `lane-gh <repo> <args…>` (GitHub).
2. Only the repos in the lane file are in scope: not the mirrors, not other lanes, nothing else on the machine. Outside
   code comes in as a reference the owner agrees to: `lane-ref <id> add <path> "why"`, read under `lanes/<id>/refs/`.
3. Never read `.env` or credential files. `lane-env-keys <path>` lists the names, never the values.
4. A missing repo is added with `lane-with <id> <repo>`. Never create another worktree or lane from here.
5. Memory and the lane's goal go through `lane-memory`, never a file write: `lane-memory goal <id> "<the goal, in their
   words>"`, and a draft the owner scopes (the lane-memory skill). A resume note: `lane-park <id> "<note>"`.
6. Report git state only from the STATE block the hook sends.
7. Discuss before deciding: propose anything that needs judgment in one line with a recommendation, and wait.
8. `.agents/`, this file and the skills are Repolane's. A session does not change them.
9. This session stays in this lane. To work in another, park this one; the owner starts a new session in that folder.

## When Repolane blocks a call
Tell the owner in one sentence what was blocked and why, offer the allowed route the message names, and do not try
another way to do the same thing.

Workflows are in this lane's `.agents/skills/` (lane-finish, lane-cross-repo, lane-memory, lane-resume, …).
