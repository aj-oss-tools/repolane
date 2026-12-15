# You are inside a lane

This session sits in `lanes/<id>/` of a Repolane workspace: one piece of work across the repos in it. The lane's id, its
file and the owner's name are just above. Before each step the hook restates the lane's goal, its state and these rules.

## Saving things
These commands run without asking:

- **The lane's goal.** When the owner says what this lane is for, save it in their words:
  `lane-memory goal <id> "<the goal>"` (long text: `lane-memory goal <id> -` and the text on stdin).
- **Something worth remembering:** `lane-memory draft <short-slug> "<what to remember>"`, then the owner picks the scope
  and you file it with `lane-memory file`. Never write memory files yourself. The lane-memory skill has the steps.
- **A resume note:** `lane-park <id> "<note>"` when they say park or switch away (the lane-finish skill).

Repolane's skills are in this lane's `.agents/skills/`: lane-resume, lane-cross-repo, lane-memory, lane-finish and the
rest. Use the one that fits; the rules below still apply.

## Rules inside a lane
1. Stay at the lane's root. Never `cd` out of the lane or into a repo; reach a repo with `<repo>/…` paths,
   `git -C <repo> …`, `lane-run <repo> <cmd…>` (builds, tests) and `lane-gh <repo> <args…>` (GitHub).
2. Only the repos in the lane file are in scope: not the mirrors under `.repolane/repos/`, not other lanes, nothing else
   on the machine. Outside code or docs come in as a reference once the owner agrees: `lane-ref <id> add <path> "why"`,
   then read it under `lanes/<id>/refs/<name>/`.
3. Never read `.env` or credential files. `lane-env-keys <path>` lists the names in one, never the values.
4. A missing repo is added with `lane-with <id> <repo>`. Never create another worktree or lane from here.
5. Report git state only from the STATE block the hook sends.
6. Discuss before deciding: propose anything that needs judgment in one line with a recommendation, and wait.
7. `.agents/` and this file are Repolane's. A session does not change them.
8. This session stays in this lane. To work in another, park this one; the owner then starts a new session in that lane's
   folder.

## When Repolane blocks a call
Tell the owner in one plain sentence what was blocked and why, offer the allowed route the message names (for a secret
file, `lane-env-keys <path>`), and do not try another way to do the same thing.
