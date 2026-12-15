---
name: lane-cross-repo
description: Work across several repos in one Repolane lane without moving the session. Add a missing repo to the lane (`lane with`), run builds, tests and git in each repo from the lane's root (`lane-run`, `lane-gh`, `git -C`), attach outside code or docs as a read-only reference (`lane ref`), and join two lanes that turned out to be one piece of work (`lane-merge-plan`, `lane merge`). Use when a change spans more than one repo, a repo the work needs is not in the lane, the owner points at code outside the lane, or two lanes overlap.
---

# Work across repos

A lane holds a worktree of each of its repos, side by side under `lanes/<id>/`. The session stays at the lane's root
and reaches every repo from there. Never `cd` into a repo or out of the lane; {{no_hop}}

## Reach each repo from the lane's root
- Files: edit and read `<repo>/path/to/file` directly.
- git: `git -C <repo> status`, `git -C <repo> log --oneline -5`, `git -C <repo> diff`.
- Anything that has to run inside a repo (builds, tests, package managers): `lane-run <repo> <cmd…>`, for example
  `lane-run api npm test`. From the workspace root, name the lane: `lane-run --lane <id> <repo> <cmd…>`.
- GitHub: `lane-gh <repo> <gh args…>`, for example `lane-gh web pr view`.
These are shortcuts, not a way around the rules: what they run is judged as if typed directly.

## Plan a change that spans repos
1. Name the repos it touches and the order the changes have to land in (a shared type or API first, its callers
   after), in a few lines. Check the plan with the owner before writing code.
2. Make the change repo by repo, and keep each repo's commits about that repo.
3. When the work is ready, the lane-finish skill opens the pull requests in that order.

## A repo the work needs is not in the lane
Propose it in one line, then on a yes:

    lane-with <id> <repo>[:<branch>][@<base>]

It adds a worktree of that repo to this lane on the lane's branch. A repo that is not under Repolane at all is added
first, from the workspace root: `lane add <git-url|path>`. Never create another worktree or lane for it.

## Code or docs outside the lane's repos
Nothing outside the workspace is read directly. Propose a reference when the owner mentions such a folder, then on a
yes:

    lane-ref <id> add <path> "<why>"          read-only
    lane-ref <id> add <path> "<why>" --rw     editable, only when the owner says so

Read it at `lanes/<id>/refs/<name>/…`, never at its real path. `lane-ref <id> list` shows them;
`lane-ref <id> rm <path|name>` detaches one (the folder itself is never touched). The home folder, credential folders
and secret files cannot be attached.

## Two lanes that are one piece of work
1. Preview, which changes nothing and runs anywhere:

       lane-merge-plan <a> <b>                     b keeps its branches; a's commits are merged into them
       lane-merge-plan <a> <b> --new-branch <name> every repo moves onto one new branch
       lane-merge-plan <a> <b> --as <new-id>       a new lane; a and b are both archived

2. Show the plan and let the owner choose the mode.
3. The merge itself moves worktrees, so it runs only from the workspace root: `lane merge <a> <b> [options] --run`.
   A session inside a lane is refused it. It stops at a conflict and leaves the worktree for the owner to resolve.
