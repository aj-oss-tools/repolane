---
name: lane-memory
description: Save what is worth remembering in a Repolane workspace, through `lane-memory` only. Covers a lane's goal (`lane-memory goal`), and memories drafted with `lane-memory draft` then filed with `lane-memory file` in the scope the owner picks (lane, repo, cross, pref), plus listing, moving and auditing them. Use when the owner says remember this, note that, from now on, always, never, set the goal, or when something learned should outlast this conversation. Never write memory or preference files directly.
---

# Memory and notes

Memory files are never written directly, and the hook refuses it: which scope a memory belongs to is the owner's
decision. Everything goes through `lane-memory`, which runs from any folder.

## Pick the scope by how long it stays true
| scope | means | lands in |
|---|---|---|
| `lane` | only while this lane is live; archived with it | `## Findings` of the lane file |
| `repo <repo>` | true for one repo, still true after this work ships | `.repolane/memory/<repo>/` |
| `cross` | true in every repo | `.repolane/memory/` |
| `pref` | how to work with the owner, always | `.repolane/knowledge/preferences.md` |

Ask: does it stay true after this ticket ships? After leaving this repo? Recommend the narrowest scope that passes.

## Save a memory
1. Write a draft, as one argument or on stdin:

       lane-memory draft <short-slug> "<what to remember>"
       lane-memory draft <short-slug> - <<'EOF'
       <longer text>
       EOF

2. Ask the owner in one line: what it says, and which scope, with your recommendation. Wait.
3. File it:

       lane-memory file <short-slug> lane [<id>]
       lane-memory file <short-slug> repo <repo>
       lane-memory file <short-slug> cross
       lane-memory file <short-slug> pref

   `repo` and `cross` add the index line to the right `MEMORY.md`. Say in one line where it went.

## The lane's goal
When the owner says what a lane is for, save it in their words, after showing it:

    lane-memory goal <id> "<the goal>"

It replaces the `## Goal` section of the lane file. Inside a lane, only that lane's goal can be set. Long text:
`lane-memory goal <id> -` and the text on stdin. The resume note is written by `lane park` (the lane-finish skill).

## Look after them
- `lane-memory list` shows pending drafts; `lane-memory show <slug>` one draft; `lane-memory drop <slug>` discards it.
- `lane-memory audit` lists memories whose scope looks wrong. Re-scope one with
  `lane-memory move <name> repo <repo>|cross|pref`, once the owner agrees.
- `lane-memory rm <name> [repo <repo>]` deletes a memory and its index line: only when the owner asks.
- Read before writing code: `.repolane/knowledge/preferences.md`, and the `MEMORY.md` index of each repo in the lane.
  Open only the memory files whose index line matters to the work.
