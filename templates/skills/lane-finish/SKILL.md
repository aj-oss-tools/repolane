---
name: lane-finish
description: Leave or close a lane in a Repolane workspace. Park it with a resume note (`lane park`), get each repo's branch pushed and its pull request opened in a merge order the owner agrees to (`lane-gh`), and finish it with `lane done` once everything is pushed. Use when the owner says park, stop for today, switch to something else, open the PRs, ship it, we are done, or clean this lane up.
---

# Park, ship or finish a lane

Every step that commits, pushes or removes something is proposed first, in one line with a recommendation; wait for
the owner's yes. Run the lane commands with the lane's own id.

## Park: leaving it for later
1. Draft a resume note from the conversation: where things stand, the next concrete step, and any blocker. At least
   ten characters; three short sentences is right.
2. Show it. On their yes (at once if they said "park it"), run:

       lane park <id> "<note>"

   It commits anything uncommitted in each worktree as a work-in-progress commit on the lane's branch (secret files
   such as `.env` are never committed, and it names any it left out), saves the note in the lane file and marks the
   lane parked. Say so in one line.
3. If the owner is switching to other work, {{leave}}. The next lane is started from the workspace root.

## Ship: plan the merge
4. Check each repo: `lane-brief <id>` shows dirty and unpushed counts and the latest commits.
5. Propose the order the pull requests should merge in, when one repo depends on another (for example: the API change
   before the web change that calls it), and anything to commit first. One line per repo. Wait.
6. On their yes, per repo and in that order:
   - commit what they agreed to: `git -C <repo> add <paths>` and `git -C <repo> commit -m "<message>"`;
   - push the lane's branch: `git -C <repo> push -u origin <branch>`. Never push to the default branch: that needs
     the owner's explicit word, and then the visible marker `ALLOW_DEFAULT_BRANCH_PUSH=1 git push …`;
   - open the pull request: `lane-gh <repo> pr create --fill` (or with `--title` and `--body`), and name the pull
     requests in the other repos that it depends on.
   Report each pull request's link as it is made. `lane-gh <repo> pr checks` shows how its checks are doing.
7. Nothing here merges a pull request. The owner merges them, in the agreed order.

## Finish: closing it out
8. Once every repo's work is pushed (merged or not), propose `lane done <id>` and wait. It removes the lane's folder,
   so a session working inside the lane should leave the run to the owner, in a terminal or from a session at the
   workspace root. At the root, on their yes, run it.
   - It checks every repo before it removes anything, and refuses while a repo is dirty, has unpushed commits, or
     holds a secret file that removing the worktree would delete. Report the reason it gives, in one sentence, and stop.
     Do not force it, and do not add `--discard-ignored` unless the owner asks for it.
   - It removes the worktrees and archives the lane file. Branches are kept; add `--delete-branches` only when the
     owner asks.
   - It asks what to do with the lane's past conversations where the agent keeps them per folder;
     `--keep-sessions` or `--delete-sessions` answers that up front. Ask the owner which.
9. A lane that turned out to be part of another one is joined, not finished: see the lane-cross-repo skill.
