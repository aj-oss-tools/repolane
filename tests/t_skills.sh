#!/usr/bin/env bash
# Repolane's skills (templates/skills/<name>/SKILL.md, agents/skills.py): valid Agent Skills, written once and agent-neutral; each
# adapter installs its own copy where its agent looks, in the workspace root and in every lane's root, never in a worktree; kept
# out of git; rewritten on refresh; a skill of the same name that is not Repolane's is never overwritten; the guard lets every
# session read them and none write them. On a throwaway HOME.
source "$(dirname "${BASH_SOURCE[0]}")/lib.sh"
new_sandbox
install_product
export PATH="$BIN:$PATH"; unset -f lane
L(){ OUT=$(cd "$1" && shift && env -u LANE_WORKSPACE -u LANE_PRODUCT lane "$@" </dev/null 2>&1); RC=$?; }
TPL="$PROD/templates/skills"
NAMES="lane-cross-repo lane-finish lane-memory lane-resume lane-start repolane-setup"
# py <code> [args…]: python with the installed product's scripts/ importable, the adapters as C and A
py(){ local c="$1"; shift; (cd "$PROD/scripts" && python3 -B -c "import sys,json,os; sys.path.insert(0,'.'); import agents; from agents import skills
C=agents.get('claude'); A=agents.get('antigravity')
$c" "$@"); }

echo "-- the templates"
assert_eq "the skills shipped" "$NAMES" "$(ls "$TPL" | tr '\n' ' ' | sed 's/ $//')"
for n in $NAMES; do
  f="$TPL/$n/SKILL.md"
  fm=$(py 'h,_=skills.frontmatter(open(sys.argv[1]).read())
d={l.split(":",1)[0]:l.split(":",1)[1].strip() for l in h if ":" in l and not l.startswith(" ")}
print(sorted(d)); print(d.get("name","")); print(len(d.get("description","")))' "$f")
  assert_eq "$n: frontmatter has exactly name and description" "['description', 'name']" "$(printf '%s\n' "$fm" | sed -n 1p)"
  assert_eq "$n: its name is its folder's" "$n" "$(printf '%s\n' "$fm" | sed -n 2p)"
  len=$(printf '%s\n' "$fm" | sed -n 3p)
  assert "$n: a short description, read by every session (80 to 250 characters, has $len)" test "$len" -ge 80 -a "$len" -le 250
  assert_contains "$n: the description says when" "$(sed -n 3p "$f")" "Use when"
  assert "$n: a name the spec allows" python3 -c 'import re,sys; sys.exit(0 if re.fullmatch(r"[a-z0-9]+(-[a-z0-9]+)*", sys.argv[1]) and len(sys.argv[1]) <= 64 else 1)' "$n"
  for w in EnterWorktree ExitWorktree AskUserQuestion TodoWrite "Bash(" "Edit(" "Read(" "allowed-tools" '$ARGUMENTS' "claude --resume" \
           "agy --conversation" ".claude/skills" ".agents/skills" "__OWNER__"; do
    assert_not_contains "$n: the shared text names no one agent's tool ($w)" "$(cat "$f")" "$w"
  done
done
assert_eq "repolane-setup has no blanks: it stands on its own" "" "$(grep -o '{{[a-z_]*}}' "$TPL/repolane-setup/SKILL.md")"
assert "the copy to publish is the template, byte for byte" cmp -s "$PRODUCT/skills/repolane-setup/SKILL.md" "$PRODUCT/templates/skills/repolane-setup/SKILL.md"
assert_eq "skills/ holds only that one" "repolane-setup" "$(ls "$PRODUCT/skills")"
assert_eq "every blank is one every adapter fills" "" "$(py '
for a in (C, A):
    for n in skills.names(sys.argv[1]):
        t = skills.render(a, skills.template(sys.argv[1], n))
        if "{{" in t or "__OWNER__" in t: print(a.name, n)' "$PROD")"
assert_eq "a blank nobody fills is an error, not text" ValueError "$(py '
try: skills.render(C, "---\nname: x\ndescription: y\n---\n{{nobody}}\n")
except ValueError: print("ValueError")')"
assert_eq "both adapters have a skills folder" ".claude/skills .agents/skills" "$(py 'print(C.skills_dir, A.skills_dir)')"

echo "-- lane init and lane start: a Claude Code workspace"
W1="$T/ws1"; mkdir -p "$W1"
L "$T" init "$W1" --owner Pat --yes --git --claude-home "$T/claude"; assert_eq "init" 0 "$RC"
assert_contains "init says it wrote them" "$OUT" ".claude/skills/ (Repolane's skills:"
for n in $NAMES; do
  assert "root: .claude/skills/$n/SKILL.md" test -f "$W1/.claude/skills/$n/SKILL.md"
  assert_eq "root: $n is the rendered template" "$(py 'print(skills.render(C, skills.template(sys.argv[1], sys.argv[2])), end="")' "$PROD" "$n")" "$(cat "$W1/.claude/skills/$n/SKILL.md")"
done
assert_contains "Repolane's mark is in the frontmatter" "$(sed -n '1,/^---$/p' "$W1/.claude/skills/lane-start/SKILL.md" | tail -n +2; sed -n '2,8p' "$W1/.claude/skills/lane-start/SKILL.md")" "written-by: repolane"
assert_contains "the Claude copy says how Claude Code enters a lane" "$(cat "$W1/.claude/skills/lane-start/SKILL.md")" 'EnterWorktree name="<id>"'
assert_contains "and how a conversation is resumed" "$(cat "$W1/.claude/skills/lane-resume/SKILL.md")" 'claude --resume <session-id>'
assert "no Antigravity copy in a Claude-only workspace" test ! -e "$W1/.agents"
make_remote_repo api; make_remote_repo web
L "$W1" add "$T/remotes/api.git" api --yes; L "$W1" add "$T/remotes/web.git" web --yes
L "$W1" start L1 api web; assert_eq "start" 0 "$RC"
for n in $NAMES; do assert "lane root: .claude/skills/$n" test -f "$W1/lanes/L1/.claude/skills/$n/SKILL.md"; done
assert "never in a worktree: it is the repo's own" test ! -e "$W1/lanes/L1/api/.claude/skills"
assert_eq "a worktree's git status stays clean" "" "$(git -C "$W1/lanes/L1/api" status --porcelain)"
assert_eq "the workspace repo does not show them" "" "$(git -C "$W1" status --porcelain -uall | grep 'skills/' || true)"
mkdir -p "$W1/.claude/skills/team-skill"; printf -- '---\nname: team-skill\ndescription: ours\n---\nx\n' > "$W1/.claude/skills/team-skill/SKILL.md"
assert_contains "a skill of the user's own there can still be committed" "$(git -C "$W1" status --porcelain -uall)" ".claude/skills/team-skill/SKILL.md"
L "$W1" doctor; assert_contains "doctor counts them" "$OUT" "Repolane's skills are in place (12 copies in 2 folder(s)"

echo "-- an Antigravity workspace: each agent gets its own copy"
W2="$T/ws2"; mkdir -p "$W2"
L "$T" init "$W2" --owner Pat --yes --claude-home "$T/claude2" --agent antigravity; assert_eq "init" 0 "$RC"
assert_contains "init names both" "$OUT" ".agents/skills/ (Repolane's skills:"
L "$W2" add "$T/remotes/api.git" api --yes; L "$W2" start L1 api; assert_eq "start" 0 "$RC"
for d in "$W2" "$W2/lanes/L1"; do for n in $NAMES; do
  assert "${d#"$T"/}: .agents/skills/$n and .claude/skills/$n" test -f "$d/.agents/skills/$n/SKILL.md" -a -f "$d/.claude/skills/$n/SKILL.md"
done; done
assert "never in a worktree" test ! -e "$W2/lanes/L1/api/.agents/skills"
AG=$(cat "$W2"/.agents/skills/*/SKILL.md)
for w in EnterWorktree ExitWorktree "claude --resume" ".claude/" "__OWNER__"; do assert_not_contains "the Antigravity copies have no $w" "$AG" "$w"; done
assert_contains "Antigravity's way into a lane" "$(cat "$W2/.agents/skills/lane-start/SKILL.md")" 'run `lane enter <id>` (prompts the owner to approve and binds this conversation to `lanes/<id>/`)'
assert_contains "in the app and the IDE too" "$(cat "$W2/.agents/skills/lane-start/SKILL.md")" "open lanes/<id>/ in the Antigravity app or IDE"
assert_contains "and how each conversation is picked up" "$(cat "$W2/.agents/skills/lane-resume/SKILL.md")" "the Antigravity app's conversation list"
L "$W2" doctor; assert_contains "doctor counts both agents' copies" "$OUT" "Repolane's skills are in place (24 copies in 2 folder(s)"

echo "-- a skill of the same name that is not Repolane's is never overwritten"
W3="$T/ws3"; mkdir -p "$W3/.claude/skills/lane-start"; printf -- '---\nname: lane-start\ndescription: mine\n---\nmy own way\n' > "$W3/.claude/skills/lane-start/SKILL.md"
mkdir -p "$W3/.claude/skills/lane-memory"; echo notes > "$W3/.claude/skills/lane-memory/notes.md"
L "$T" init "$W3" --owner Pat --yes --claude-home "$T/claude3"; assert_eq "init over it" 0 "$RC"
assert "a folder of that name with no SKILL.md is not filled in" test ! -e "$W3/.claude/skills/lane-memory/SKILL.md"
assert_contains "the user's own is kept" "$(cat "$W3/.claude/skills/lane-start/SKILL.md")" "my own way"
assert_contains "init says so" "$OUT" ".claude/skills/lane-start is yours: kept"
assert "the rest are installed" test -f "$W3/.claude/skills/lane-finish/SKILL.md"
L "$W3" doctor; assert_contains "doctor notes it, and does not fail on it" "$OUT" ".claude/skills/lane-start is your own skill"
assert_not_contains "no problem line for it" "$OUT" "lane-start is missing"
L "$W3" doctor --fix --yes; assert_contains "doctor --fix keeps it too" "$(cat "$W3/.claude/skills/lane-start/SKILL.md")" "my own way"
mkdir -p "$W1/lanes/L1/.claude/skills/lane-finish"; printf -- '---\nname: lane-finish\ndescription: mine\n---\nmine\n' > "$W1/lanes/L1/.claude/skills/lane-finish/SKILL.md"
L "$W1" resume L1; assert_eq "lane resume" 0 "$RC"
assert_contains "one in a lane's root is kept by lane resume" "$(cat "$W1/lanes/L1/.claude/skills/lane-finish/SKILL.md")" "mine"
make_remote_repo own; s="$T/src/own"; mkdir -p "$s/.claude/skills/lane-start"; printf -- '---\nname: lane-start\ndescription: repo\n---\nthe repo'"'"'s\n' > "$s/.claude/skills/lane-start/SKILL.md"
git -C "$s" add -A; git -C "$s" commit -q -m skill; git -C "$s" push -q origin main
L "$W1" add "$T/remotes/own.git" own --yes; L "$W1" with L1 own; assert_eq "lane with a repo that has its own skill" 0 "$RC"
assert_contains "a repo's own skill in its worktree is untouched" "$(cat "$W1/lanes/L1/own/.claude/skills/lane-start/SKILL.md")" "the repo's"
assert_eq "and its git status stays clean" "" "$(git -C "$W1/lanes/L1/own" status --porcelain)"

echo "-- rewritten on refresh and on upgrade"
S1="$W1/.claude/skills"
python3 - "$S1" <<'PY'
import sys
s = sys.argv[1]
def put(rel, text): open(f"{s}/{rel}", "w").write(text)
put("lane-memory/SKILL.md", "---\nname: lane-memory\ndescription: old\nmetadata:\n  written-by: repolane\n---\nan earlier version's text\n")
import os; os.makedirs(f"{s}/lane-gone", exist_ok=True)
put("lane-gone/SKILL.md", "---\nname: lane-gone\ndescription: dropped\nmetadata:\n  written-by: repolane\n---\nx\n")
PY
rm -r "$S1/lane-resume"
L "$W1" doctor
assert_eq "doctor fails while they are out of date" 1 "$RC"
assert_contains "it names the earlier version's" "$OUT" ".claude/skills/lane-memory is an earlier version's"
assert_contains "the missing one" "$OUT" ".claude/skills/lane-resume is missing"
assert_contains "and the one no longer shipped" "$OUT" ".claude/skills/lane-gone is no longer shipped"
echo 0.0.1 > "$W1/.repolane/version"   # an older version recorded: the next lane command refreshes the workspace
L "$W1" status
assert_eq "the earlier version's is rewritten" "$(cat "$W1/lanes/L1/.claude/skills/lane-start/SKILL.md")" "$(cat "$S1/lane-start/SKILL.md")"
assert_not_contains "with this version's text" "$(cat "$S1/lane-memory/SKILL.md")" "an earlier version's text"
assert "the missing one is written" test -f "$S1/lane-resume/SKILL.md"
assert "the dropped one is removed" test ! -e "$S1/lane-gone"
assert "the user's own skill is still there" test -f "$S1/team-skill/SKILL.md"
printf 'an edit\n' >> "$W1/lanes/L1/.claude/skills/lane-cross-repo/SKILL.md"; rm -r "$W1/lanes/L1/.claude/skills/lane-memory"
L "$W1" upgrade --refresh-only --yes; assert_eq "lane upgrade --refresh-only" 0 "$RC"
assert_not_contains "upgrade rewrites a lane's copy" "$(cat "$W1/lanes/L1/.claude/skills/lane-cross-repo/SKILL.md")" "an edit"
assert "and puts a missing one back" test -f "$W1/lanes/L1/.claude/skills/lane-memory/SKILL.md"
rm -r "$W1/lanes/L1/.claude/skills/lane-memory"
L "$W1" doctor; assert_contains "doctor names a lane's missing copy" "$OUT" "lanes/L1/.claude/skills/lane-memory is missing"
L "$W1" doctor --fix --yes; assert "doctor --fix puts it back" test -f "$W1/lanes/L1/.claude/skills/lane-memory/SKILL.md"
L "$W1" doctor; assert_contains "and is satisfied" "$OUT" "Repolane's skills are in place"

echo "-- the guard: every session reads them, none writes them"
H(){ (cd "$1/.agents" && printf '%s' "$3" | env -u LANE_WORKSPACE -u LANE_PRODUCT lane hook --agent antigravity "$2" 2>/dev/null); }
pre(){ python3 -c 'import json,sys;print(json.dumps({"conversationId":"c1","workspacePaths":[sys.argv[1]],"toolCall":{"name":sys.argv[2],"args":{"Path":sys.argv[3]}}}))' "$1" "$2" "$3"; }
dec(){ python3 -c 'import json,sys;print(json.load(sys.stdin).get("decision"))'; }
D(){ H "$1" pre-tool-use "$(pre "$1" "$2" "$3")" | dec; }
LR="$W2/lanes/L1"
assert_eq "agy in a lane reads its skill without a prompt" auto_approve "$(D "$LR" read_file "$LR/.agents/skills/lane-start/SKILL.md")"
assert_eq "agy at the root reads the root's" auto_approve "$(D "$W2" read_file "$W2/.agents/skills/lane-start/SKILL.md")"
assert_eq "agy in a lane cannot write its lane's" deny "$(D "$LR" write_file "$LR/.agents/skills/lane-start/SKILL.md")"
assert_eq "nor edit Claude Code's copy there" deny "$(D "$LR" edit_file "$LR/.claude/skills/lane-start/SKILL.md")"
assert_eq "agy at the root cannot write the root's" deny "$(D "$W2" write_file "$W2/.agents/skills/lane-finish/SKILL.md")"
assert_eq "nor Claude Code's" deny "$(D "$W2" write_file "$W2/.claude/skills/lane-finish/SKILL.md")"
assert_eq "agy at the root CAN write a user-owned skill under .agents/skills/" allow "$(D "$W2" write_file "$W2/.agents/skills/career-inbox-sync/SKILL.md")"
assert_eq "agy in a lane still cannot write root .agents/skills/ (plane gate)" deny "$(D "$LR" write_file "$W2/.agents/skills/career-inbox-sync/SKILL.md")"
why=$(H "$W2" pre-tool-use "$(pre "$W2" write_file "$W2/.claude/skills/lane-finish/SKILL.md")" | python3 -c 'import json,sys;print(json.load(sys.stdin).get("reason",""))')
assert_contains "the refusal says why" "$why" "it is one of Repolane's"
assert_not_contains "and names the owner, not a placeholder" "$why" "__OWNER__"
cl(){ python3 -c 'import json,sys;print(json.dumps({"hook_event_name":"PreToolUse","session_id":"x","cwd":sys.argv[1],"tool_name":sys.argv[2],"tool_input":{"file_path":sys.argv[3]}}))' "$1" "$2" "$3"; }
CH(){ (cd "$1" && printf '%s' "$2" | env -u LANE_WORKSPACE -u LANE_PRODUCT CLAUDE_PROJECT_DIR="$1" lane hook pre-tool-use 2>/dev/null); }
assert_not_contains "Claude Code at the root reads a skill" "$(CH "$W1" "$(cl "$W1" Read "$W1/.claude/skills/lane-start/SKILL.md")")" '"deny"'
assert_contains "Claude Code at the root cannot rewrite one" "$(CH "$W1" "$(cl "$W1" Write "$W1/.claude/skills/lane-start/SKILL.md")")" '"permissionDecision": "deny"'
assert_not_contains "but writes a skill of its own name" "$(CH "$W1" "$(cl "$W1" Write "$W1/.claude/skills/team-skill/SKILL.md")")" '"deny"'
assert_contains "Claude Code in a lane reads its lane's" "$(CH "$W1/lanes/L1" "$(cl "$W1/lanes/L1" Read "$W1/lanes/L1/.claude/skills/lane-start/SKILL.md")")" '"permissionDecision": "allow"'
assert_contains "and cannot write it" "$(CH "$W1/lanes/L1" "$(cl "$W1/lanes/L1" Edit "$W1/lanes/L1/.claude/skills/lane-start/SKILL.md")")" '"permissionDecision": "deny"'
assert_not_contains "a repo's own skill in its worktree stays the repo's to edit" "$(CH "$W1/lanes/L1" "$(cl "$W1/lanes/L1" Edit "$W1/lanes/L1/own/.claude/skills/lane-start/SKILL.md")")" '"deny"'

echo "-- lane init --git: nothing Repolane writes for an agent at the root shows in git status"
for ag in claude antigravity; do
  W="$T/git-$ag"; mkdir -p "$W"
  L "$T" init "$W" --owner Pat --yes --git --claude-home "$T/claude-git-$ag" $([ $ag = antigravity ] && echo --agent antigravity)
  assert_eq "$ag: init --git" 0 "$RC"
  st=$(git -C "$W" status --porcelain -uall)
  for x in .agents/ AGENTS.md .claude/skills/; do assert_not_contains "$ag: $x is not in git status" "$st" "$x"; done
  printf '%s\n' "$st" | sed 's/^?? //' > "$T/st-$ag"
  git -C "$W" add -A; git -C "$W" -c user.name=t -c user.email=t@t commit -q -m ws
  L "$W" doctor; L "$W" status
  assert_eq "$ag: committed, it stays clean through lane commands" "" "$(git -C "$W" status --porcelain -uall)"
done
assert_eq "Antigravity adds nothing to commit at the root" "$(cat "$T/st-claude")" "$(cat "$T/st-antigravity")"

echo "-- symlinked .claude/skills -> ../.agents/skills is detected and split by doctor --fix"
W4="$T/ws4"; mkdir -p "$W4/.agents/skills/my-custom" "$W4/.claude"
printf -- '---\nname: my-custom\ndescription: custom user skill\n---\nkeep me\n' > "$W4/.agents/skills/my-custom/SKILL.md"
ln -s ../.agents/skills "$W4/.claude/skills"
L "$T" init "$W4" --owner Pat --yes --claude-home "$T/claude4" --agent antigravity; assert_eq "init over symlinked skills" 0 "$RC"
assert_contains "init warns about symlinked skills dir" "$OUT" "is a symlink to .agents/skills"
L "$W4" doctor; assert_eq "doctor fails on symlinked skills dir" 1 "$RC"
assert_contains "doctor names the symlink collision" "$OUT" ".claude/skills is a symlink to .agents/skills"
assert_contains "doctor suggests --fix" "$OUT" "per-skill symlinks"
L "$W4" doctor --fix --yes; assert_eq "doctor --fix splits it" 0 "$RC"
assert ".claude/skills is now a real directory" test -d "$W4/.claude/skills" -a ! -L "$W4/.claude/skills"
assert "custom skill is preserved as a per-skill symlink" test -L "$W4/.claude/skills/my-custom"
assert_contains "custom skill content is intact" "$(cat "$W4/.claude/skills/my-custom/SKILL.md")" "keep me"
assert_contains "Claude copy has Claude wording" "$(cat "$W4/.claude/skills/lane-start/SKILL.md")" 'EnterWorktree name="<id>"'
assert_contains "Antigravity copy has Antigravity wording" "$(cat "$W4/.agents/skills/lane-start/SKILL.md")" 'run `lane enter <id>`'
L "$W4" doctor; assert_eq "doctor passes cleanly after fix" 0 "$RC"

echo "-- dangling .claude/skills -> ../.agents/skills does not crash lane init --git, and doctor --fix keeps git clean"
W5="$T/ws5"; mkdir -p "$W5/.claude"
ln -s ../.agents/skills "$W5/.claude/skills"
L "$T" init "$W5" --owner Pat --yes --git --claude-home "$T/claude5" --agent antigravity; assert_eq "init over dangling skills symlink" 0 "$RC"
assert_contains "init warns about dangling symlink" "$OUT" "is a symlink to .agents/skills"
L "$W5" doctor --fix --yes; assert_eq "doctor --fix repairs dangling symlink" 0 "$RC"
assert_eq "repaired skills stay excluded from git status" "" "$(git -C "$W5" status --porcelain -uall | grep 'skills/' || true)"
L "$W5" doctor; assert_eq "doctor passes after dangling symlink fix" 0 "$RC"

echo "-- a clone gets none"
init_plane >/dev/null 2>&1
assert "a git clone's own .claude/ gets no skills" test ! -e "$PLANE/.claude/skills"
finish
