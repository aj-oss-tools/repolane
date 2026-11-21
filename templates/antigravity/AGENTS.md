# Repolane workspace

This folder is a Repolane workspace: the owner's place for engineering work across their repos. Repolane writes this file
and `.agents/hooks.json` here, in every lane and in every worktree, and rewrites them when it is upgraded. Before each step
its hook tells you where you are, the owner's name, the lane's goal and state, and the rules that apply there.

## Where things are
- `lanes/<id>/<repo>/`: worktrees, where all the work happens. A lane is one piece of work across its repos.
- `.repolane/registry/lanes/<id>.md`: the lane file, with its goal, repos and notes. Only what it names is in scope.
- `.repolane/repos/<repo>/`: mirrors, always on the default branch and read-only. Never edit or switch branches there.
- `.repolane/knowledge/preferences.md`: how the owner likes to work. Read it before writing code.
- `.repolane/memory/`: memory for every repo, and `.repolane/memory/<repo>/` for one.
- `.repolane/env.sh`: shared build settings. `source` it from the workspace root before a build that needs them.
- The lane commands: `lane <command>` and their long names (`lane-brief`, `lane-memory`, …), all on PATH. `lane help` lists them.

## How to work
1. Discuss before deciding. Do directly only what is mechanical, reversible and asked for. Propose anything that needs
   judgment in one or two sentences with a recommendation, then wait: a lane's id, branch or repos; deleting, renaming
   or pushing; global config such as `~/.gemini` or shell files; scope and design. One question at a time.
2. A session stays in the folder it was started in. To work in a lane, the owner starts a new session in its folder:
   `cd lanes/<id> && agy` in a terminal, or open `lanes/<id>/` in the Antigravity app or IDE.
3. In a lane, stay at the lane's root and never `cd` into a repo. Reach the repos with `<repo>/…` paths,
   `git -C <repo> …`, `lane-run <repo> <cmd…>` for builds and tests, and `lane-gh <repo> <args…>` for GitHub.
4. Only the lane's repos are in scope: not the mirrors, not other lanes, nothing else on the machine. Outside code or docs
   come in as a reference once the owner agrees: `lane-ref <id> add <path> "why"`, then read `lanes/<id>/refs/<name>/`.
   Temporary files go under /tmp.
5. Never read `.env` or credential files. `lane-env-keys <path>` lists the variable names, and `.env.example` shows the
   shape. If a worktree is missing its env file, `lane-resume <id>` links it back; never create one.
6. Never change a git remote, and never move or delete `main`, `master` or `develop`. New branches start from the default
   branch. A push to a default branch needs the owner's word; then run it as `ALLOW_DEFAULT_BRANCH_PUSH=1 git push …`.
7. Memory goes through `lane-memory`. Write a draft with `lane-memory draft <slug> "<text>"`, ask the owner which scope it
   belongs to (`lane`, `repo <repo>`, `cross`, `pref`) with a recommendation, then `lane-memory file <slug> <scope>`.
   A lane's goal is set with `lane-memory goal "<text>"`.
8. `.agents/`, this file and everything under `.repolane/` are Repolane's. A session does not change them; the owner does.
9. Report git state only from the STATE block the hook sends.
10. Talk plainly, in short sentences. Every lane command you run and every lane file you change gets one line in your reply.

## When Repolane blocks a call
The hook refuses some tool calls, and its message says why and what is allowed instead. When that happens:
- Tell the owner in one plain sentence what was blocked and why.
- Offer the allowed route the message names, such as `lane-env-keys <path>` for a secret file.
- Do not try another way to do the same thing: no other tool, command or path to the same end. If the allowed route is
  not enough, ask the owner.

## At the workspace root
Your first message names the lanes, offers to continue one, start one or stay read-only, recommends one, and waits.
- New work: propose the id, the repos and the base branch in one line, and wait. On a yes, run
  `lane start <id> <repo>[:<branch>][@<base>] …`, draft the goal from what they said, save it with
  `lane-memory goal "<text>"` once they agree, and tell them how to open the lane (rule 2).
- Add a repo to a lane: `lane with <id> <repo>`. Bring a new repo under management: `lane add <git-url|path>`.
- A lane's files are out of reach from here. `lane-brief <id>` and `lane-status` read them for you.
- Past conversations: `lane sessions <repo|id>` lists them and says where each one is picked up. Pass that on.
- Two lanes that are one piece of work: preview with `lane plan <a> <b>`. The merge itself, `lane merge … --run`, runs
  only from here.
- Leaving a lane: draft a resume note, and on their ok run `lane park <id> "<note>"`. Finishing: `lane done <id>`. It
  refuses while something is dirty or unpushed; report why, and do not force it.
