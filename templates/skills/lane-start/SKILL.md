---
name: lane-start
description: Start a new lane: propose its id, repos and base branch, run `lane start`, save its goal. Use when the owner asks for work no lane covers, says start a lane or new ticket, or names a ticket with no lane.
---

# Start a lane

A lane is one piece of work across one or more repos: a branch of the same name in each repo, and a folder,
`lanes/<id>/`, holding a worktree of each. Start one from the workspace root.

**Inside a lane already?** Do not start another. If this work needs one more repo, add it with `lane-with <id> <repo>`
(see the lane-cross-repo skill). If the owner asks for separate, unrelated work, park this lane first (the lane-finish
skill), then {{leave}}, and start the new one from the workspace root.

## Steps
1. **Check what exists.** Run `lane-status` (it lists repos and lanes). If a lane already covers this work, offer to
   continue it instead (the lane-resume skill). If a repo is not registered, it has to be added first:
   `lane add <git-url|path>`.
2. **Propose, in one line, and wait:**
   - the id: the ticket key if there is one (`ABC-123`), otherwise a short kebab-case slug (`promo-banner`);
   - the repos, by their names in `.repolane/registry/repos.yaml`;
   - the base: each repo's default branch, unless the owner said otherwise or the work clearly builds on another branch.
   Example: "Start lane `ABC-123` in `web` and `api`, both from their default branch. Go?"
3. **On their yes, start it:**

       lane start <id> <repo>[:<branch>][@<base>] [<repo>…]

   The branch defaults to `<id>`; `:<branch>` picks another (an existing branch is checked out as it is), and
   `@<base>` branches from something other than the default branch (`--base <ref>` sets it for every repo). Show
   its output. If it refuses, report the reason in one sentence; do not work around it.
4. **Record the goal.** Draft it from what the owner said: one short paragraph of what done looks like. Show it, and
   on their yes save it:

       lane-memory goal <id> "<the goal>"

   For long text, `lane-memory goal <id> -` reads it from stdin.
5. **Get into the lane.** To work on it, {{enter}}.
   Tell the owner how a session is opened there: {{open_lane}}.

## In the lane
The session works from the lane's root, never from inside a repo. Reach a repo with `<repo>/…` paths,
`git -C <repo> …`, `lane-run <repo> <cmd…>` for builds and tests, and `lane-gh <repo> <args…>` for GitHub.
Read `.repolane/knowledge/preferences.md` and the lane file before writing code. The memory indexes of the lane's
repos arrive with the first prompt; open the memory files that match the work.
