---
name: lane-resume
description: Pick work back up in a Repolane workspace. See which lanes exist (`lane-status`), catch up on one (`lane-brief`), bring back its worktrees (`lane resume`), find which lane touched a file or branch (`lane find`), and find a past conversation and how to reopen it (`lane-sessions`), whether it ran in a terminal, an app or an IDE. Use when the owner says continue, resume, pick up, where was I, what was I doing on X, or asks for an old conversation.
---

# Resume a lane

If you were given a lane id or a repo name, use it below; otherwise find the lane first.

## Find the lane
1. `lane-status` lists every repo and lane, with its state (active, parked) and any drift.
2. If the owner remembers a file, branch, commit or word but not the lane: `lane find <text>`
   (`--all` lists finished lanes too).
3. If more than one lane fits, list them in one line each and ask which, with a recommendation.

## Catch up
4. `lane-brief <id>` prints the goal, the resume note, the latest commits, dirty and unpushed counts per repo, and
   each repo's memory index. No model is involved; read it, then summarise it in five lines or fewer: the goal,
   where things stand, the next step the resume note names, and anything marked `!!`.
5. If a worktree is missing, or `lane-brief` says the lane is parked, run `lane resume <id>`. It recreates missing
   worktrees, links the env files back, refreshes the lane's guard, marks the lane active and prints the lane file and
   git state. Commits and existing branches are left as they are.
6. Ask whether to continue with the next step the note names, and wait.

To work in it from the workspace root, {{enter}}.

## Find an old conversation
7. `lane-sessions <id>` (or `lane-sessions <repo>`, which covers every lane that repo was in) lists past
   conversations, newest first, each with its id, its number of turns and how it began. `lane-sessions <repo|id> <n>`
   shows `n` of them.
8. To pick one back up, {{resume}}. Give the owner that one line and stop: a conversation cannot be reopened from
   inside another one.
9. A conversation from before the repo was under Repolane is counted on its own line, with `lane import` to bring
   it in, where the agent supports it. Leave that to the owner.

Report git state only from what these commands print. Never point at the mirrors under `.repolane/repos/` or at old
checkouts outside the workspace: the lane's worktrees are the only copies to work in.
