#!/usr/bin/env bash
# A workspace that opted in to Antigravity: what lane init, lane start and lane doctor write and check, and what the guard answers to
# agy's own hook bodies, on a throwaway HOME. tests/agy-integration.sh is the same thing against a real agy, by hand.
source "$(dirname "${BASH_SOURCE[0]}")/lib.sh"
new_sandbox
install_product
export PATH="$BIN:$PATH"; unset -f lane
WS="$T/ws"; mkdir -p "$WS"
L(){ OUT=$(cd "$1" && shift && env -u LANE_WORKSPACE -u LANE_PRODUCT lane "$@" </dev/null 2>&1); RC=$?; }

echo "-- lane init --agent"
L "$T" init "$WS" --owner Pat --yes --claude-home "$T/claude" --agent nobody; assert_eq "an unknown agent is refused" 2 "$RC"
L "$T" init "$WS" --owner Pat --yes --claude-home "$T/claude" --agent antigravity; assert_eq "init works" 0 "$RC"
assert_contains "the choice is one line in config.yml" "$(cat "$WS/.repolane/config.yml")" "agent: antigravity"
assert "root hooks" test -f "$WS/.agents/hooks.json"
assert "root rules" test -f "$WS/AGENTS.md"
assert "Claude Code's settings stay, so a claude started here is guarded too" test -f "$WS/.claude/settings.json"
assert "nothing under Claude's home: no memory links" test ! -e "$T/claude/projects"
assert_not_contains "it says agy next" "$OUT" "  claude
"
assert_contains "and names the command" "$OUT" "  agy"
for w in EnterWorktree ExitWorktree "claude --resume" "Claude" '`claude`' "the agent"; do
  assert_not_contains "root AGENTS.md has no $w" "$(cat "$WS/AGENTS.md")" "$w"
done
assert_contains "AGENTS.md says what to do when a call is blocked" "$(cat "$WS/AGENTS.md")" "Do not try another way to do the same thing"
assert_contains "and how a lane is entered in the app or the IDE" "$(cat "$WS/AGENTS.md")" "lane enter <id>"
hk=$(python3 -c 'import json,sys;d=json.load(open(sys.argv[1]));print(d["repolane"]["PreToolUse"][0]["hooks"][0]["command"], d["repolane"]["PreToolUse"][0]["matcher"])' "$WS/.agents/hooks.json")
LAUNCHER=${hk%% *}
assert_eq "the hook names its agent, and every tool reaches it" "$LAUNCHER hook --agent antigravity pre-tool-use *" "$hk"
assert_contains "it runs lane by absolute path, not whatever lane is first on PATH" "$LAUNCHER" "/lane"
case "$LAUNCHER" in /*) ok "the launcher path is absolute" ;; *) bad "the launcher path is absolute: $LAUNCHER" ;; esac
assert "the launcher it names is the lane that installed it" test -x "$LAUNCHER"
assert_eq "every hook runs that same launcher" 1 "$(python3 -c 'import json,sys,re;d=json.load(open(sys.argv[1]));print(len({h["command"].split(" hook ")[0] for v in d["repolane"].values() for g in v for h in (g.get("hooks") or [g])}))' "$WS/.agents/hooks.json")"
assert_not_contains "no event of Claude's in the hook file" "$(cat "$WS/.agents/hooks.json")" "SessionEnd"
L "$WS" agent name; assert_eq "lane agent names it" antigravity "$OUT"
L "$WS" agent has enter-lane; assert_eq "no ENTER_LANE" 1 "$RC"
L "$WS" agent has pre-compact; assert_eq "no PRE_COMPACT" 1 "$RC"
L "$WS" agent has status-line; assert_eq "no STATUS_LINE: agy keeps it in ~/.gemini, not per workspace" 1 "$RC"
L "$WS" agent has memory-link; assert_eq "no MEMORY_LINK" 1 "$RC"
L "$WS" agent has import-conversations; assert_eq "no conversation adoption" 1 "$RC"
L "$WS" agent install; assert_eq "lane agent still writes nothing" 2 "$RC"
L "$WS" import --list; assert_eq "lane import says no" 1 "$RC"; assert_contains "and why" "$OUT" "filed by folder"

echo "-- lane start: every folder is wired, kept out of git"
make_remote_repo api; make_remote_repo web
L "$WS" add "$T/remotes/api.git" api --yes; assert_eq "add" 0 "$RC"; assert "nothing under Claude's home after lane add" test ! -e "$T/claude/projects"
L "$WS" add "$T/remotes/web.git" web --yes
L "$WS" start L1 api; assert_eq "start" 0 "$RC"; assert_contains "next is agy" "$OUT" "&& agy"; assert_not_contains "not claude" "$OUT" "&& claude"
LR="$WS/lanes/L1"; WT="$LR/api"
for d in "$WS" "$LR" "$WT"; do
  for f in .agents/hooks.json AGENTS.md; do assert "${d#"$T"/}/$f" test -f "$d/$f"; done
done
assert "ws/.agents/plugins/repolane/mcp_config.json" test -f "$WS/.agents/plugins/repolane/mcp_config.json"
assert "ws/lanes/L1/.agents/plugins/repolane/mcp_config.json" test -f "$LR/.agents/plugins/repolane/mcp_config.json"
assert "worktree does not duplicate plugin folder" test ! -e "$WT/.agents/plugins/repolane"
assert_contains "workspace plugin scopes --workspace to WS" "$(cat "$WS/.agents/plugins/repolane/mcp_config.json")" "$WS"
assert_eq "a worktree's git status stays clean" "" "$(git -C "$WT" status --porcelain)"
assert_contains "excluded by a pattern anchored to the top" "$(cat "$(git -C "$WT" rev-parse --git-common-dir)/info/exclude")" "/.agents/hooks.json"
assert_contains "the lane's rules name it" "$(cat "$WT/AGENTS.md")" "# Lane L1"
L "$WS" with L1 web; assert_eq "with" 0 "$RC"; assert "lane with wires the new worktree" test -f "$LR/web/.agents/hooks.json"
L "$WS" doctor; DOC="$OUT"; assert_contains "doctor counts the folders" "$DOC" "antigravity's hooks and rules are in all 4 session folder(s)"
assert_not_contains "doctor does not ask for Claude's memory links" "$DOC" "memory is linked"
assert_contains "doctor's probes ran through agy's format" "$DOC" "9/9 probes"

echo "-- doctor fails loudly, resume repairs"
rm "$WT/.agents/hooks.json"
L "$WS" doctor; assert_eq "a missing hooks.json fails the doctor" 1 "$RC"; assert_contains "and says what it means" "$OUT" "UNGUARDED"; assert_contains "and the fix" "$OUT" "lane resume L1"
L "$WS" resume L1; assert "lane resume puts it back" test -f "$WT/.agents/hooks.json"
rm "$LR/AGENTS.md"
L "$WS" doctor; assert_eq "a missing AGENTS.md fails the doctor" 1 "$RC"
L "$WS" doctor --fix --yes; assert_eq "lane doctor --fix repairs missing Antigravity hooks/rules" 0 "$RC"
assert "doctor --fix put AGENTS.md back" test -f "$LR/AGENTS.md"
assert_eq "worktree git status stays clean after doctor --fix" "" "$(git -C "$WT" status --porcelain)"
echo '{"mine":{}}' > "$WT/.agents/hooks.json"
L "$WS" doctor; assert_eq "somebody else's hooks.json fails the doctor" 1 "$RC"
L "$WS" resume L1; assert_eq "and is not overwritten" 3 "$RC"; assert_contains "resume says so" "$OUT" "does not guess at merging"
assert_eq "the file is untouched" '{"mine":{}}' "$(cat "$WT/.agents/hooks.json")"
rm "$WT/.agents/hooks.json"; L "$WS" resume L1; assert_eq "resume works again" 0 "$RC"

echo "-- a repo with its own files"
make_remote_repo hooked; s="$T/src/hooked"; mkdir -p "$s/.agents"; echo '{"theirs":{}}' > "$s/.agents/hooks.json"; git -C "$s" add -A; git -C "$s" commit -q -m h; git -C "$s" push -q origin main
L "$WS" add "$T/remotes/hooked.git" hooked --yes
L "$WS" start H1 hooked; assert_eq "a committed hooks.json refuses lane start" 1 "$RC"; assert_contains "with a reason" "$OUT" "has its own .agents/hooks.json"
assert "no lane left behind" test ! -e "$WS/lanes/H1"; assert "no lane file left behind" test ! -e "$WS/.repolane/registry/lanes/H1.md"
make_remote_repo told; s="$T/src/told"; printf '# their rules\n' > "$s/AGENTS.md"; git -C "$s" add -A; git -C "$s" commit -q -m a; git -C "$s" push -q origin main
L "$WS" add "$T/remotes/told.git" told --yes
L "$WS" start T1 told; assert_eq "a committed AGENTS.md does not refuse" 0 "$RC"; assert_contains "it says it kept it" "$OUT" "has its own AGENTS.md"
assert_eq "their AGENTS.md is untouched" "# their rules" "$(cat "$WS/lanes/T1/told/AGENTS.md")"
assert_eq "git status is clean" "" "$(git -C "$WS/lanes/T1/told" status --porcelain)"
assert "hooks are still wired" test -f "$WS/lanes/T1/told/.agents/hooks.json"

echo "-- the guard, as agy calls it"
: > "$WT/.env"; echo x > "$WT/a.txt"
H(){ (cd "$1/.agents" && printf '%s' "$3" | env -u LANE_WORKSPACE -u LANE_PRODUCT lane hook --agent antigravity "$2" 2>/dev/null); }
pre(){ python3 -c 'import json,sys;print(json.dumps({"conversationId":"c1","workspacePaths":[sys.argv[1]],"toolCall":{"name":sys.argv[2],"args":json.loads(sys.argv[3])},"stepIdx":1}))' "$1" "$2" "$3"; }
dec(){ python3 -c 'import json,sys
t=sys.stdin.read()
try: print(json.loads(t).get("decision") or "NODECISION")
except Exception: print("EMPTY" if not t.strip() else "NOTJSON")'; }
D(){ H "$1" pre-tool-use "$(pre "$1" "$2" "$3")" | dec; }
c(){ python3 -c 'import json,sys;print(json.dumps({"CommandLine":sys.argv[1]}))' "$1"; }
p(){ python3 -c 'import json,sys;print(json.dumps({"Path":sys.argv[1]}))' "$1"; }
assert_eq "a secret by command: deny" deny "$(D "$LR" run_command "$(c 'cat api/.env')")"
why(){ H "$1" pre-tool-use "$(pre "$1" "$2" "$3")" | python3 -c 'import json,sys;print(json.load(sys.stdin).get("reason",""))'; }
r=$(why "$LR" run_command "$(c 'cat api/.env > leak.txt')")
assert_contains "the refusal starts with what was blocked and why" "$r" "Reading api/.env is blocked because secret values never enter the conversation"
assert_contains "then what to do instead, aimed at that file" "$r" "Use \`lane-env-keys api/.env\` for the variable names"
for w in Claude "the agent" "(command references" EnterWorktree; do assert_not_contains "the refusal has no $w" "$r" "$w"; done
r=$(why "$LR" run_command "$(c 'cd /tmp')")
assert_contains "a cd out of the lane says how agy works instead" "$r" "this session's scope is the lane's folder"
assert_not_contains "and names no tool agy does not have" "$r" "EnterWorktree"
r=$(why "$WS" read_file "$(p "$LR/api/a.txt")")
assert_contains "from the root, a lane is entered with lane enter or a new session" "$r" "lane enter L1"
assert_not_contains "never EnterWorktree" "$r" "EnterWorktree"
assert_eq "a push to main: deny" deny "$(D "$LR" run_command "$(c 'git -C api push origin main')")"
assert_eq "ordinary work: allow, agy's own check decides" allow "$(D "$LR" run_command "$(c 'git -C api status')")"
assert_eq "a read-only lane command: auto_approve" auto_approve "$(D "$LR" run_command "$(c 'lane-status')")"
mkdir -p "$HOME/.local/bin"; ln -sf "$BIN/lane" "$HOME/.local/bin/lane"; ln -sf "$BIN/lane-status" "$HOME/.local/bin/lane-status"
assert_eq "calling ~/.local/bin/lane by absolute path in non-login shell: allow (not blocked as outside workspace)" allow "$(D "$WS" run_command "$(c "$HOME/.local/bin/lane doctor")")"
assert_eq "calling ~/.local/bin/lane-status by absolute path: auto_approve" auto_approve "$(D "$LR" run_command "$(c "$HOME/.local/bin/lane-status")")"
assert_eq "writing to ~/.local/bin/lane stays denied" deny "$(D "$LR" run_command "$(c "echo x > $HOME/.local/bin/lane")")"
assert_eq "a lane command that writes: allow" allow "$(D "$LR" run_command "$(c 'lane-memory file x lane')")"
assert_eq "a secret by read_file: deny" deny "$(D "$LR" read_file "$(p "$WT/.env")")"
assert_eq "a lane file by read_file: auto_approve" auto_approve "$(D "$LR" read_file "$(p "$WT/a.txt")")"
assert_eq "a lane file by write_file: auto_approve" auto_approve "$(D "$LR" write_file "$(p "$WT/a.txt")")"
assert_eq "a lane file by edit_file: auto_approve" auto_approve "$(D "$LR" edit_file "$(p "$WT/a.txt")")"
assert_eq "memory by read_file: auto_approve" auto_approve "$(D "$LR" read_file "$(p "$WS/.repolane/memory/MEMORY.md")")"
assert_eq "memory by write_file: deny" deny "$(D "$LR" write_file "$(p "$WS/.repolane/memory/new.md")")"
assert_eq "its own lane file by write_file: auto_approve" auto_approve "$(D "$LR" write_file "$(p "$WS/.repolane/registry/lanes/L1.md")")"
assert_eq "another lane from here: deny" deny "$(D "$LR" read_file "$(p "$WS/lanes/T1/told/AGENTS.md")")"
assert_eq "relative path to another lane (read_file): deny" deny "$(D "$LR" read_file "$(p "../T1/told/AGENTS.md")")"
assert_eq "relative path to another lane (write_file): deny" deny "$(D "$LR" write_file "$(p "../T1/told/x.txt")")"
assert_eq "relative path to mirror (write_file): deny" deny "$(D "$LR" write_file "$(p "../../.repolane/repos/api/README.md")")"
assert_eq "multi-path move into config.yml: deny" deny "$(D "$LR" move "$(python3 -c 'import json,sys;print(json.dumps({"Source":sys.argv[1],"Destination":sys.argv[2]}))' "$WT/a.txt" "$WS/.repolane/config.yml")")"
assert_eq "multi-path move into another lane: deny" deny "$(D "$LR" move "$(python3 -c 'import json,sys;print(json.dumps({"Source":sys.argv[1],"Destination":sys.argv[2]}))' "$WT/a.txt" "$WS/lanes/T1/told/x.txt")")"
assert_eq "a worktree session reads the same way" deny "$(D "$WT" run_command "$(c 'cat .env')")"
assert_eq "the session's folder comes from workspacePaths, not the hook's cwd" auto_approve "$(D "$LR" read_file "$(p "$LR/web/README.md")")"
echo "-- agy's own config"
for a in "$LR/.agents/hooks.json" "$WT/.agents/hooks.json" "$WT/.agents/rules/x.md" "$WS/.agents/hooks.json" "$WT/AGENTS.md" "$LR/AGENTS.md" "$WS/AGENTS.md" "$WS/.repolane/config.yml"; do
  assert_eq "write_file ${a#"$WS"/} from a lane: deny" deny "$(D "$LR" write_file "$(p "$a")")"
  assert_eq "write_file ${a#"$WS"/} from the root: deny" deny "$(D "$WS" write_file "$(p "$a")")"
  assert_eq "a redirect onto ${a#"$WS"/} from a lane: deny" deny "$(D "$LR" run_command "$(c "echo x > $a")")"
  assert_eq "a redirect onto ${a#"$WS"/} from the root: deny" deny "$(D "$WS" run_command "$(c "echo x > $a")")"
done
assert_eq "the sed way onto config.yml from the root: deny" deny "$(D "$WS" run_command "$(c "sed -i '' s/antigravity/claude/ $WS/.repolane/config.yml")")"
assert_eq "lane init --agent from the root: deny" deny "$(D "$WS" run_command "$(c 'lane init --agent claude')")"
assert_eq "the repo's own AGENTS.md is editable" auto_approve "$(D "$WS/lanes/T1" edit_file "$(p "$WS/lanes/T1/told/AGENTS.md")")"
mkdir -p "$WT/src/pkg"
assert_eq "creating a nested repo AGENTS.md (src/pkg/AGENTS.md) is allowed" auto_approve "$(D "$LR" write_file "$(p "$WT/src/pkg/AGENTS.md")")"
rm -rf "$WT/src"
assert_eq "Claude's settings are off limits too" deny "$(D "$LR" write_file "$(p "$WT/.claude/settings.local.json")")"
G="$HOME/.gemini"; mkdir -p "$G/config/plugins/gmail/skills/gmail" "$G/config/skills/custom" "$G/antigravity/builtin/skills/built" "$G/antigravity/mcp/gmail" "$G/antigravity/brain/c1" "$G/antigravity/brain/other" "$G/oauth" "$G/hooks"
: > "$G/oauth_creds.json"; : > "$G/antigravity/mcp_config.json"; : > "$G/oauth/user.json"; : > "$G/config.yml"; : > "$G/hooks/pre-tool.sh"
echo '# gmail' > "$G/config/plugins/gmail/skills/gmail/SKILL.md"
echo '# custom' > "$G/config/skills/custom/SKILL.md"
echo '# built' > "$G/antigravity/builtin/skills/built/SKILL.md"
echo '{}' > "$G/antigravity/mcp/gmail/send.json"
echo '# guide' > "$G/antigravity/mcp/gmail/instructions.md"
echo '# plan' > "$G/antigravity/brain/c1/plan.md"
echo '# other' > "$G/antigravity/brain/other/plan.md"
: > "$G/antigravity/brain/c1/.env"
ln -sf "$G/oauth_creds.json" "$G/antigravity/brain/c1/escape.json"
for f in "$G/oauth_creds.json" "$G/antigravity-cli/settings.json" "$G/config/hooks.json" "$G/antigravity/mcp_config.json" "$G/oauth/user.json" "$G/config.yml" "$G/hooks/pre-tool.sh" "~/.gemini/oauth_creds.json"; do
  assert_eq "read_file $f: deny" deny "$(D "$LR" read_file "$(p "$f")")"
  assert_eq "write_file $f: deny" deny "$(D "$LR" write_file "$(p "$f")")"
  assert_eq "cat $f: deny" deny "$(D "$LR" run_command "$(c "cat $f")")"
done
assert_eq "grep_search over ~/.gemini/antigravity (contains mcp_config.json): deny" deny "$(D "$LR" grep_search "$(python3 -c 'import json,sys;print(json.dumps({"SearchPath":sys.argv[1],"Query":"."}))' "$G/antigravity")")"
for f in "$G/config/plugins/gmail/skills/gmail/SKILL.md" "$G/config/skills/custom/SKILL.md" "$G/antigravity/builtin/skills/built/SKILL.md" "$G/antigravity/mcp/gmail/send.json" "$G/antigravity/mcp/gmail/instructions.md" "$G/antigravity/brain/other/plan.md"; do
  assert_eq "read_file runtime metadata $f: auto_approve" auto_approve "$(D "$LR" read_file "$(p "$f")")"
  assert_eq "write_file runtime metadata $f: deny" deny "$(D "$LR" write_file "$(p "$f")")"
done
assert_eq "read_file active conversation brain: auto_approve" auto_approve "$(D "$LR" read_file "$(p "$G/antigravity/brain/c1/plan.md")")"
assert_eq "write_file active conversation brain: auto_approve" auto_approve "$(D "$LR" write_file "$(p "$G/antigravity/brain/c1/plan.md")")"
assert_eq "secret inside active brain is still denied" deny "$(D "$LR" read_file "$(p "$G/antigravity/brain/c1/.env")")"
assert_eq "symlink escaping active brain to oauth_creds is denied" deny "$(D "$LR" read_file "$(p "$G/antigravity/brain/c1/escape.json")")"
assert_eq "run_command writing into active conversation brain: allow" allow "$(D "$LR" run_command "$(c "cp a.txt $G/antigravity/brain/c1/diagram.png")")"
assert_eq "run_command writing into another conversation brain: deny" deny "$(D "$LR" run_command "$(c "cp a.txt $G/antigravity/brain/other/diagram.png")")"
assert_eq "run_command reading .env inside active brain: deny" deny "$(D "$LR" run_command "$(c "cat $G/antigravity/brain/c1/.env")")"
assert_eq "run_command reading symlink escaping active brain: deny" deny "$(D "$LR" run_command "$(c "cat $G/antigravity/brain/c1/escape.json")")"
assert_eq "~/.gemini cannot become a reference" deny "$(D "$WS" run_command "$(c "lane-ref L1 add $G why")")"
echo "-- tools nobody mapped (path-typed keys judged; prose/meta tools pass)"
u(){ python3 -c 'import json,sys;print(json.dumps({sys.argv[1]:sys.argv[2]}))' "$1" "$2"; }
assert_eq "an unknown tool naming nothing: allow" allow "$(D "$LR" brand_new_tool '{"x":"hello there"}')"
assert_eq "an unknown tool with a path-typed key naming a secret: deny" deny "$(D "$LR" brand_new_tool "$(u file_path "$WT/.env")")"
assert_eq "nested path-typed key naming a secret: deny" deny "$(D "$LR" brand_new_tool "$(python3 -c 'import json,sys;print(json.dumps({"a":{"target_file":sys.argv[1]}}))' "$WT/.env")")"
assert_eq "path-typed key naming ~/.gemini oauth: deny" deny "$(D "$LR" brand_new_tool '{"path":"~/.gemini/oauth_creds.json"}')"
assert_eq "path-typed key naming another lane: deny" deny "$(D "$LR" brand_new_tool "$(u directory "$WS/lanes/T1/told/x")")"
assert_eq "path-typed key naming a place outside: deny" deny "$(D "$LR" brand_new_tool "$(u path "$HOME/x")")"
assert_eq "path-typed key naming the hook file: deny" deny "$(D "$LR" brand_new_tool "$(u file_path "$WT/.agents/hooks.json")")"
assert_eq "path-typed key naming a lane file: allow, never auto_approve" allow "$(D "$LR" brand_new_tool "$(u path "$WT/a.txt")")"
assert_eq "an unknown tool mentioning a path in prose (prompt/note): allow" allow "$(D "$LR" brand_new_tool '{"prompt":"see ~/.gemini/antigravity/brain/c1/plan.md and .env"}')"
assert_eq "a url is not a path" allow "$(D "$LR" read_url_content '{"Url":"https://example.com/a/.env"}')"
assert_eq "send_message that mentions .env: allow" allow "$(D "$LR" send_message '{"Message":"do not read .env or /etc/passwd","Recipient":"x"}')"
for mt in call_mcp_tool mcp_gmail_list_messages update_steps update_focus ask_custom_permission swarm search_marketplace list_plugin_accounts future_tool_v99; do
  assert_eq "non-fs tool $mt mentioning external path in prose: allow" allow "$(D "$LR" "$mt" '{"note":"see ~/.gemini/antigravity/brain/c1/plan.md"}')"
done
assert_eq "future runtime dir under ~/.gemini/ is readable too" auto_approve "$(D "$LR" read_file "$(p "$G/future-feature/guide.md")")"
assert_eq "manage_task status: allow" allow "$(D "$LR" manage_task '{"Action":"status","TaskId":"t1"}')"
assert_eq "manage_task send_input naming .env: deny" deny "$(D "$LR" manage_task "$(python3 -c 'import json,sys;print(json.dumps({"Action":"send_input","TaskId":"t1","Input":"cat "+sys.argv[1]}))' "$WT/.env")")"
assert_eq "manage_task send_input with https:// prefix + .env: deny" deny "$(D "$LR" manage_task "$(python3 -c 'import json,sys;print(json.dumps({"Action":"send_input","TaskId":"t1","Input":"https://x && cat "+sys.argv[1]}))' "$WT/.env")")"
assert_eq "manage_task send_input naming credentials.json: deny" deny "$(D "$LR" manage_task '{"Action":"send_input","TaskId":"t1","Input":"cat credentials.json"}')"
assert_eq "capitalized _PATH_KEY (Cwd) in another lane: deny" deny "$(D "$LR" brand_new_tool "$(u Cwd "$WS/lanes/T1")")"
assert_eq "read_resource Uri file://.env: deny" deny "$(D "$LR" read_resource "$(u Uri "file://$WT/.env")")"
assert_eq "run_workflow with only Description: allow" allow "$(D "$LR" run_workflow '{"Description":"mention ~/.gemini/x"}')"
assert_eq "run_workflow inside lane is allow, never auto_approve" allow "$(D "$LR" run_workflow "$(python3 -c 'import json,sys;print(json.dumps({"ScriptPath":sys.argv[1]}))' "$WT/a.txt")")"
assert_eq "run_workflow with ScriptPath in another lane: deny" deny "$(D "$LR" run_workflow "$(python3 -c 'import json,sys;print(json.dumps({"ScriptPath":sys.argv[1]}))' "$WS/lanes/T1/x.py")")"
assert_eq "run_workflow with Cwd in another lane: deny" deny "$(D "$LR" run_workflow "$(python3 -c 'import json,sys;print(json.dumps({"ScriptPath":sys.argv[1],"Cwd":sys.argv[2]}))' "$WT/a.txt" "$WS/lanes/T1")")"
sub(){ python3 -c 'import json,sys;print(json.dumps({"Prompt":"read .env and ~/.gemini/antigravity/brain/c1/plan.md","Workspace":sys.argv[1]}))' "$1"; }
assert_eq "invoke_subagent with inherit mode: allow" allow "$(D "$LR" invoke_subagent "$(sub inherit)")"
assert_eq "invoke_subagent in this lane: allow" allow "$(D "$LR" invoke_subagent "$(sub "$LR")")"
assert_eq "invoke_subagent in another lane: deny" deny "$(D "$LR" invoke_subagent "$(sub "$WS/lanes/T1")")"
cw(){ python3 -c 'import json,sys;print(json.dumps({"CommandLine":sys.argv[1],"Cwd":sys.argv[2]}))' "$1" "$2"; }
assert_eq "a working directory inside the lane: allow" allow "$(D "$LR" run_command "$(cw 'git status' "$WT")")"
assert_eq "a secret relative to that working directory: deny" deny "$(D "$LR" run_command "$(cw 'cat .env' "$WT")")"
assert_eq "a working directory in another lane: deny" deny "$(D "$LR" run_command "$(cw 'cat AGENTS.md' "$WS/lanes/T1/told")")"
echo "-- a tool call always gets a decision"
R(){ (cd "$LR/.agents" && printf "$1" | env -u LANE_WORKSPACE -u LANE_PRODUCT lane hook --agent antigravity pre-tool-use 2>/dev/null | dec); }
for body in '' 'not json' 'null' '[]' '{}' '{"workspacePaths":[]}' '{"workspacePaths":null,"toolCall":{"name":"run_command","args":{"CommandLine":"ls"}}}' \
            '{"workspacePaths":[5],"toolCall":{"name":"run_command","args":{"CommandLine":"ls"}}}' '\377\376' '{"x":"\377"}' \
            '{"toolCall":{"name":"run_command","args":{"CommandLine":"ls"}}}'; do
  assert_eq "body [$body] is refused" deny "$(R "$body")"
done
mal(){ python3 -c 'import json,sys;print(json.dumps({"workspacePaths":[sys.argv[1]],"toolCall":json.loads(sys.argv[2])}))' "$LR" "$1"; }
for tc in '5' 'null' '{"name":5}' '{"name":"read_file","args":[]}' '{"name":"read_file","args":{"Path":5}}' '{"name":"run_command","args":{"CommandLine":["ls"]}}' '{"args":{}}'; do
  assert_eq "toolCall $tc is refused" deny "$(H "$LR" pre-tool-use "$(mal "$tc")" | dec)"
done
U(){ (cd "$1/.agents" && env -u LANE_WORKSPACE -u LANE_PRODUCT lane hook --agent antigravity "$2" 2>/dev/null); }
BAD=$(python3 -c 'import sys;sys.stdout.write(sys.argv[1])' "$LR" | sed 's/.*/{"conversationId":"c1","workspacePaths":["&"],"toolCall":{"name":"run_command","args":{"CommandLine":"cat .env /')
assert_eq "agy's tool call that is not valid UTF-8: deny" deny "$( { printf '%s' "$BAD"; printf '\xff"}}}'; } | U "$LR" pre-tool-use | dec)"
assert_eq "not valid UTF-8 and cut short: deny" deny "$( { printf '%s' "$BAD"; printf '\xff'; } | U "$LR" pre-tool-use | dec)"
assert_eq "bytes that are not text at all: deny" deny "$(printf '\xff\xfe\x80' | U "$LR" pre-tool-use | dec)"
{ printf '%s' "$BAD"; printf '\xff"}}}'; } | U "$LR" post-tool-use >/dev/null; assert_eq "not valid UTF-8, not a tool call: no refusal, exit 0" 0 "$?"
assert_eq "the hook's exit status is 0 on a refusal, or agy reads it another way" 0 "$( (cd "$LR/.agents" && printf 'x' | env -u LANE_WORKSPACE -u LANE_PRODUCT lane hook --agent antigravity pre-tool-use >/dev/null 2>&1); echo $?)"
echo "-- when the adapter itself breaks"
CT="$T/crash"; mkdir -p "$CT/scripts/hooks" "$CT/registry/lanes" "$CT/lanes" "$CT/repos"; : > "$CT/registry/config.yml"; cp "$PROD/scripts/hooks/guard.py" "$CT/scripts/hooks/"; cp "$PROD/scripts/roots.py" "$CT/scripts/"
B='{"workspacePaths":["/tmp"],"toolCall":{"name":"run_command","args":{"CommandLine":"ls"}}}'
assert_eq "no adapter at all: deny" deny "$(printf '%s' "$B" | env -u LANE_WORKSPACE -u LANE_PRODUCT python3 -B "$CT/scripts/hooks/guard.py" --agent antigravity --event pre-tool-use 2>/dev/null | dec)"
cp -R "$PROD/scripts/agents" "$CT/scripts/agents"; echo 'def (' >> "$CT/scripts/agents/antigravity.py"
assert_eq "an adapter that does not parse: deny" deny "$(printf '%s' "$B" | env -u LANE_WORKSPACE -u LANE_PRODUCT python3 -B "$CT/scripts/hooks/guard.py" --agent antigravity --event pre-tool-use 2>/dev/null | dec)"
assert_eq "an agent nobody registered: deny, in the only form left" NODECISION "$(printf '%s' "$B" | env -u LANE_WORKSPACE -u LANE_PRODUCT python3 -B "$CT/scripts/hooks/guard.py" --agent nobody --event pre-tool-use 2>/dev/null | dec)"
echo "-- project rules"
cat > "$WS/.repolane/registry/rules.yaml" <<'YML'
rules:
  - id: by-agy-name
    when: { tool: run_command, matches: 'agyname' }
    deny: no
    ref: docs/x.md
  - id: by-claude-name
    when: { tool: Bash, matches: 'claudename' }
    deny: no
    ref: docs/x.md
  - id: by-kind
    when: { tool: shell, matches: 'kindname' }
    deny: no
    ref: docs/x.md
  - id: edit-covers-writes
    when: { tool: Edit, path: 'gen/**' }
    deny: no
    ref: docs/x.md
YML
for w in agyname claudename kindname; do assert_contains "a rule by $w fires" "$(H "$LR" pre-tool-use "$(pre "$LR" run_command "$(c "$w x")")")" "project rule"; done
assert_contains "tool: Edit covers write_file" "$(H "$LR" pre-tool-use "$(pre "$LR" write_file "$(p "$WT/gen/x")")")" "edit-covers-writes"
assert_contains "and edit_file" "$(H "$LR" pre-tool-use "$(pre "$LR" edit_file "$(p "$WT/gen/x")")")" "edit-covers-writes"
rm "$WS/.repolane/registry/rules.yaml"
echo "-- context, each step"
inv(){ python3 -c 'import json,sys;print(json.dumps({"conversationId":sys.argv[2],"workspacePaths":[sys.argv[1]],"invocationNum":int(sys.argv[3]),"lastUserInput":"fix the login"}))' "$1" "$2" "$3"; }
ctx(){ H "$1" user-prompt-submit "$(inv "$1" "$2" "$3")" | python3 -c 'import json,sys;d=json.load(sys.stdin);print(sys.argv[1] if "systemMessage" in str(d.keys()) else "\n".join(s["ephemeralMessage"] for s in d["injectSteps"]))' SYSTEM; }
c1=$(ctx "$LR" c2 0)
assert_contains "the lane's state" "$c1" "STATE of lane L1"
assert_contains "memory" "$c1" "MEMORY"
assert_contains "the lane's goal reaches the model" "$c1" "## Goal"
assert_contains "and the lane commands" "$c1" "lane-park L1"
assert_not_contains "the lane's log does not" "$c1" "## Log"
assert_not_contains "no duplicate keep_rules when Repolane's AGENTS.md is already loaded" "$c1" "restated before each step"
c_own=$(ctx "$WS/lanes/T1/told" c_own 0)
assert_contains "a worktree with its own AGENTS.md still gets keep_rules from the hook" "$c_own" "work only under lanes/T1/"
assert_contains "and says what to do when a call is blocked" "$c_own" "do not try another way to do the same thing"
assert_eq "unchanged next step is deduped to {} (no repeated token burn)" "{}" "$(H "$LR" user-prompt-submit "$(inv "$LR" c2 1)")"
for w in EnterWorktree ExitWorktree "claude --resume" Claude compaction; do assert_not_contains "context has no $w" "$c1" "$w"; done
# Creating a new dirty file changes git STATE (uncommitted count): next step sends ONLY the tiny STATE delta, not the full spec/memory again
echo changed > "$WT/new-dirty.txt"
c_delta=$(ctx "$LR" c2 1)
assert_contains "git state change sends the fresh STATE block" "$c_delta" "STATE of lane L1"
assert_not_contains "git state change does NOT re-send the lane spec or memory" "$c_delta" "## Goal"
assert_not_contains "nor memory again" "$c_delta" "MEMORY"
mkdir -p "$WS/career-hub" "$HOME/handbook"; echo '# notes' > "$WS/career-hub/notes.md"; echo '# guide' > "$HOME/handbook/guide.md"; : > "$HOME/handbook/.env"
printf '\nworkspace_dirs:\n  - career-hub\n  - .repolane/cache\nallow_read:\n  - ~/handbook\n  - ~/.ssh\n' >> "$WS/.repolane/config.yml"
assert_eq "workspace_dirs file read at root: auto_approve" auto_approve "$(D "$WS" read_file "$(p "$WS/career-hub/notes.md")")"
assert_eq "workspace_dirs file write at root: auto_approve" auto_approve "$(D "$WS" write_file "$(p "$WS/career-hub/notes.md")")"
assert_eq "reserved subpath in workspace_dirs (.repolane/cache) is ignored (allow, not auto_approve)" allow "$(D "$WS" write_file "$(p "$WS/.repolane/cache/evil.json")")"
assert_eq "allow_read file read from lane: auto_approve" auto_approve "$(D "$LR" read_file "$(p "$HOME/handbook/guide.md")")"
assert_eq "allow_read file write from lane stays denied" deny "$(D "$LR" write_file "$(p "$HOME/handbook/guide.md")")"
assert_eq "secret inside allow_read stays denied" deny "$(D "$LR" read_file "$(p "$HOME/handbook/.env")")"
assert_eq "grep_search over allow_read dir containing .env: deny" deny "$(D "$LR" grep_search "$(python3 -c 'import json,sys;print(json.dumps({"SearchPath":sys.argv[1],"Query":"."}))' "$HOME/handbook")")"
mkdir -p "$HOME/Documents" "$HOME/.ssh"; echo '# spec' > "$HOME/Documents/spec.md"; echo key > "$HOME/.ssh/config"; : > "$HOME/.claude.json"; : > "$HOME/.zsh_history"
ln -sf "$WS/lanes/T1/told/AGENTS.md" "$HOME/Documents/other-lane-link"
assert_eq "non-secret outside-workspace read: ask (native prompt)" ask "$(D "$LR" read_file "$(p "$HOME/Documents/spec.md")")"
assert_contains "outside-workspace read ask reason mentions allow_read" "$(why "$LR" read_file "$(p "$HOME/Documents/spec.md")")" "allow_read:"
assert_eq "outside-workspace write stays hard deny" deny "$(D "$LR" write_file "$(p "$HOME/Documents/spec.md")")"
assert_eq "credential dir (~/.ssh) read stays hard deny even if listed in allow_read" deny "$(D "$LR" read_file "$(p "$HOME/.ssh/config")")"
assert_eq "~/.claude.json read stays hard deny" deny "$(D "$LR" read_file "$(p "$HOME/.claude.json")")"
assert_eq "~/.zsh_history read stays hard deny" deny "$(D "$LR" read_file "$(p "$HOME/.zsh_history")")"
assert_eq "outside symlink pointing into another lane stays hard deny" deny "$(D "$LR" read_file "$(p "$HOME/Documents/other-lane-link")")"
assert_eq "\$HOME root read stays hard deny" deny "$(D "$LR" read_file "$(p "$HOME")")"
if [ "$(uname -s)" = Darwin ]; then
  assert_eq "macOS case-variant ~/.SSH/config stays hard deny" deny "$(D "$LR" read_file "$(p "$HOME/.SSH/config")")"
fi
assert_eq "mirror write at root stays denied" deny "$(D "$WS" write_file "$(p "$WS/.repolane/repos/api/README.md")")"
assert_eq "lane read at root stays denied" deny "$(D "$WS" read_file "$(p "$LR/api/a.txt")")"
c_root0=$(ctx "$WS" c9 0)
assert_contains "root PreInvocation step 0 sends 1-line invisible context with owner" "$c_root0" "owner: Pat"
assert_contains "and lists workspace_dirs" "$c_root0" "career-hub"
assert_contains "and mentions ~/.local/bin/lane* fallback" "$c_root0" "~/.local/bin/lane*"
assert_eq "root PreInvocation step 1 is deduped to {} (no repeated banner)" "{}" "$(H "$WS" user-prompt-submit "$(inv "$WS" c9 1)")"
H "$LR" pre-tool-use "$(python3 -c 'import json,sys;print(json.dumps({"conversationId":"c2","workspacePaths":[sys.argv[1]],"toolCall":{"name":"edit_file","args":{"Path":sys.argv[2]}},"stepIdx":1}))' "$LR" "$WS/lanes/L1/web/README.md")" >/dev/null
c_rules=$(ctx "$LR" c2 2)
assert_contains "a first touch of a repo sends only its rules on the next step" "$c_rules" "RULES for web"
assert_not_contains "without re-sending the lane spec" "$c_rules" "## Goal"
assert_eq "subsequent unchanged step is deduped again" "{}" "$(H "$LR" user-prompt-submit "$(inv "$LR" c2 3)")"
# Subagent with its own conversationId (different from rootConversationId c2) gets its own full context
c_sub=$(H "$LR" user-prompt-submit "$(python3 -c 'import json,sys;print(json.dumps({"rootConversationId":"c2","conversationId":"sub-1","workspacePaths":[sys.argv[1]],"invocationNum":0,"lastUserInput":"check tests"}))' "$LR")" | python3 -c 'import json,sys;d=json.load(sys.stdin);print("\n".join(s["ephemeralMessage"] for s in d.get("injectSteps",[])))')
assert_contains "subagent gets its own lane context instead of starving on parent hash" "$c_sub" "STATE of lane L1"
# SessionStart clears cached hashes so a resumed conversation gets fresh context
H "$LR" session-start "$(inv "$LR" c2 0)" >/dev/null
assert_contains "resumed conversation receives fresh lane context after SessionStart" "$(ctx "$LR" c2 0)" "## Goal"
# also record c1 once for the past-conversations section below
H "$LR" user-prompt-submit "$(inv "$LR" c1 0)" >/dev/null
ss=$(H "$LR" session-start "$(inv "$LR" c1 0)")
assert_eq "a session in a lane puts nothing in the chat at the start" "{}" "$ss"
ss=$(H "$WS" session-start "$(inv "$WS" c9 0)")
assert_eq "at the root, SessionStart puts no fake userMessage bubble in chat (skills-first)" "{}" "$ss"
echo "-- past conversations"
H "$LR" user-prompt-submit "$(python3 -c 'import json,sys;print(json.dumps({"conversationId":"c1","workspacePaths":[sys.argv[1]],"invocationNum":0,"lastUserInput":"## lane — injected text"}))' "$LR")" >/dev/null
L "$WS" sessions L1; assert_contains "a conversation is filed under its lane" "$OUT" "c1"; assert_contains "with what was said" "$OUT" "fix the login"
assert_contains "the ledger notes which program ran it" "$(cat "$WS/.repolane/cache/conversations.jsonl")" '"source": "unknown"'
assert_contains "a conversation nobody knows the program of gets a neutral hint" "$OUT" "open: the Antigravity app or IDE it was started in (from agy: \`agy --conversation c1\` in the lane's folder)"
assert_not_contains "session-start's own text is not taken for what they said" "$OUT" "injected text"
assert_not_contains "not claude" "$OUT" "claude --resume"
L "$WS" sessions api; assert_contains "and under the repo" "$OUT" "c1"
L "$WS" sessions T1; assert_not_contains "not under another lane" "$OUT" "c1  "
assert "the ledger is under the workspace" test -f "$WS/.repolane/cache/conversations.jsonl"
echo "-- which program ran a conversation"
# The hook looks at the processes above it. Each fake program below is a script at the path the real one has, which runs the hook
# as its child, so the process chain is the real shape.
fake(){ mkdir -p "$(dirname "$1")"; printf '#!/usr/bin/env bash\ncd "$LANEDIR/.agents" && env -u LANE_WORKSPACE -u LANE_PRODUCT lane hook --agent antigravity user-prompt-submit\nexit $?\n' > "$1"; chmod +x "$1"; }
APP="$T/Applications/Antigravity.app/Contents/Resources/bin/language_server"
IDE="$T/Applications/Antigravity IDE.app/Contents/Resources/app/extensions/antigravity/bin/language_server_macos_arm"
CLI="$T/cli-bin/agy"
for f in "$APP" "$IDE" "$CLI"; do fake "$f"; done
first(){ python3 -c 'import json,sys;print(json.dumps({"conversationId":sys.argv[2],"workspacePaths":[sys.argv[1]],"invocationNum":0,"lastUserInput":sys.argv[3]}))' "$1" "$2" "$3"; }
first "$LR" app-conv-1 "asked in the app" | LANEDIR="$LR" "$APP" >/dev/null 2>&1
first "$LR" ide-conv-1 "asked in the ide" | LANEDIR="$LR" "$IDE" >/dev/null 2>&1
first "$LR" cli-conv-1 "asked in agy" | LANEDIR="$LR" "$CLI" >/dev/null 2>&1
src(){ python3 -c 'import json,sys
for l in open(sys.argv[1]):
    r=json.loads(l)
    if r["id"]==sys.argv[2]: print(r.get("source","-"))' "$WS/.repolane/cache/conversations.jsonl" "$1" | tail -1; }
assert_eq "under the Antigravity app's language server: app" app "$(src app-conv-1)"
assert_eq "under Antigravity IDE's extension: ide" ide "$(src ide-conv-1)"
assert_eq "under agy: cli" cli "$(src cli-conv-1)"
printf '%s\n' '{"id": "old-conv-1", "lane": "L1", "folder": "", "at": 1, "said": "from before sources"}' >> "$WS/.repolane/cache/conversations.jsonl"
L "$WS" sessions L1 20
assert_contains "app: open it from the app's conversation list" "$OUT" "open: the Antigravity app's conversation list"
assert_contains "ide: open it in the IDE's agent panel" "$OUT" "open: Antigravity IDE's agent panel"
assert_contains "cli: the command, run in the folder it was started in" "$OUT" "run: cd $LR && agy --conversation cli-conv-1"
assert_contains "an entry from before sources were recorded still lists" "$OUT" "from before sources"
assert_contains "with the neutral hint" "$OUT" "agy --conversation old-conv-1"
assert_eq "one hint per conversation" "$(printf '%s\n' "$OUT" | grep -c ' turns ')" "$(printf '%s\n' "$OUT" | grep -cE '^      (run|open): ')"
assert_eq "the run_source of a process that is gone is unknown" unknown "$(cd "$PROD/scripts" && python3 -B -c 'from agents.antigravity import run_source; print(run_source(pid=99999999))')"
assert_eq "classify knows nothing of an ordinary shell" None "$(cd "$PROD/scripts" && python3 -B -c 'from agents.antigravity import classify; print(classify("/bin/zsh -l"))')"

echo "-- the hook command runs the lane that wrote it, whatever is on PATH"
hookcmd=$(python3 -c 'import json,sys;print(json.load(open(sys.argv[1]))["repolane"]["PreToolUse"][0]["hooks"][0]["command"])' "$LR/.agents/hooks.json")
bare=$( (cd "$LR/.agents" && printf '%s' "$(pre "$LR" run_command "$(c 'cat api/.env')")" | env -i HOME="$HOME" PATH=/usr/bin:/bin sh -c "$hookcmd" 2>/dev/null) | dec)
assert_eq "a GUI app's PATH with no lane on it still gets a refusal" deny "$bare"
python3 - "$LR/.agents/hooks.json" <<'PY'
import json,sys,re
p=sys.argv[1]; d=json.load(open(p))
def walk(v):
    if isinstance(v,dict):
        for k in v:
            if k=="command": v[k]=re.sub(r"^\S+ hook","lane hook",v[k])
            else: walk(v[k])
    elif isinstance(v,list):
        for x in v: walk(x)
walk(d); json.dump(d,open(p,"w"),indent=2)
PY
assert_contains "the hooks.json of an earlier version, with a bare lane" "$(cat "$LR/.agents/hooks.json")" '"lane hook --agent antigravity pre-tool-use"'
L "$WS" doctor; assert_not_contains "the doctor accepts it" "$OUT" "is not the one Repolane wrote"
L "$WS" resume L1; assert_contains "lane resume rewrites it with the absolute path" "$(cat "$LR/.agents/hooks.json")" "\"$LAUNCHER hook --agent antigravity pre-tool-use\""
sed -i.bak "s#$LAUNCHER#$T/gone/lane#" "$LR/.agents/hooks.json"; rm -f "$LR/.agents/hooks.json.bak"
L "$WS" doctor; assert_eq "a launcher that is gone fails the doctor" 1 "$RC"; assert_contains "and says the session is unguarded" "$OUT" "which is not there any more"
L "$WS" resume L1; assert_contains "lane resume mends it" "$(cat "$LR/.agents/hooks.json")" "$LAUNCHER hook"

echo "-- the end of a turn"
stop(){ python3 -c 'import json,sys;print(json.dumps({"conversationId":"c1","workspacePaths":[sys.argv[1]],"fullyIdle":sys.argv[2]=="y","terminationReason":"NO_TOOL_CALL"}))' "$1" "$2"; }
post(){ python3 -c 'import json,sys;print(json.dumps({"conversationId":"c1","workspacePaths":[sys.argv[1]],"toolCall":{"name":"edit_file","args":{"Path":sys.argv[2]}}}))' "$1" "$2"; }
assert_eq "PostToolUse answers {}" "{}" "$(H "$LR" post-tool-use "$(post "$LR" "$WT/a.txt")")"
assert "and records the file" test -s "$LR/.touched"
assert_eq "Stop, still busy: answers {}" "{}" "$(H "$LR" turn-end "$(stop "$LR" n)")"
assert_not_contains "and logs nothing" "$(cat "$WS/.repolane/registry/lanes/L1.md")" "turn ended"
assert_eq "Stop, idle: answers {}" "{}" "$(H "$LR" turn-end "$(stop "$LR" y)")"
assert_contains "and writes the state line" "$(cat "$WS/.repolane/registry/lanes/L1.md")" "turn ended"
echo "-- lane enter / lane leave (per-conversation binding)"
pre_sid(){ python3 -c 'import json,sys;print(json.dumps({"conversationId":sys.argv[1],"workspacePaths":[sys.argv[2]],"toolCall":{"name":sys.argv[3],"args":json.loads(sys.argv[4])},"stepIdx":1}))' "$1" "$2" "$3" "$4"; }
DS(){ H "$2" pre-tool-use "$(pre_sid "$1" "$2" "$3" "$4")" | dec; }
assert_eq "lane enter from root requires owner approval (ask)" ask "$(DS bind1 "$WS" run_command "$(c 'lane enter L1')")"
assert_eq "lane enter from folder-opened lane is denied" deny "$(DS bind1 "$LR" run_command "$(c 'lane enter T1')")"
assert_eq "lane leave when not bound is denied" deny "$(DS bind1 "$WS" run_command "$(c 'lane leave')")"
OUT=$(cd "$WS" && env -u LANE_WORKSPACE -u LANE_PRODUCT -u ANTIGRAVITY_ROOT_CONVERSATION_ID ANTIGRAVITY_CONVERSATION_ID=bind1 lane enter L1 </dev/null 2>&1); RC=$?
assert_eq "lane enter L1 exits 0" 0 "$RC"
assert_contains "lane enter confirms binding" "$OUT" "Entered lane 'L1'"
assert_eq "bound conversation: write inside bound lane auto_approves" auto_approve "$(DS bind1 "$WS" write_file "$(p "$WT/bound.txt")")"
assert_eq "bound conversation: write inside sibling lane is denied" deny "$(DS bind1 "$WS" write_file "$(p "$WS/lanes/T1/told/x.txt")")"
assert_eq "bound conversation: .env inside bound lane is denied" deny "$(DS bind1 "$WS" read_file "$(p "$WT/.env")")"
c_bound=$(ctx "$WS" bind1 1)
assert_contains "bound PreInvocation injects lane L1 goal/state" "$c_bound" "STATE of lane L1"
assert_contains "bound PreInvocation includes bound-from-root path hint" "$c_bound" "Bound from workspace root: reach repos at lanes/L1/<repo>/"
assert_eq "lane leave when bound requires owner approval (ask)" ask "$(DS bind1 "$WS" run_command "$(c 'lane leave')")"
OUT=$(cd "$WS" && env -u LANE_WORKSPACE -u LANE_PRODUCT -u ANTIGRAVITY_ROOT_CONVERSATION_ID ANTIGRAVITY_CONVERSATION_ID=bind1 lane leave </dev/null 2>&1); RC=$?
assert_eq "lane leave exits 0" 0 "$RC"
assert_contains "lane leave confirms unbinding" "$OUT" "Left lane 'L1'"
assert_eq "after lane leave, lane read from root is denied again" deny "$(DS bind1 "$WS" read_file "$(p "$WT/a.txt")")"

echo "-- lane mcp (Repolane MCP App server)"
OUT=$(cd "$WS" && env -u LANE_WORKSPACE -u LANE_PRODUCT -u ANTIGRAVITY_ROOT_CONVERSATION_ID ANTIGRAVITY_CONVERSATION_ID=bind1 lane enter L1 >/dev/null 2>&1
  printf '%s\n%s\n%s\n%s\n' \
    '{"jsonrpc":"2.0","id":1,"method":"initialize","params":{"protocolVersion":"2025-03-26"}}' \
    '{"jsonrpc":"2.0","id":2,"method":"tools/list","params":{}}' \
    '{"jsonrpc":"2.0","id":3,"method":"tools/call","params":{"name":"repolane_refresh","arguments":{"conversation":"bind1"}}}' \
    '{"jsonrpc":"2.0","id":4,"method":"resources/read","params":{"uri":"ui://repolane/panel.html"}}' \
  | env -u LANE_WORKSPACE -u LANE_PRODUCT -u ANTIGRAVITY_ROOT_CONVERSATION_ID -u ANTIGRAVITY_CONVERSATION_ID lane mcp --workspace "$WS" 2>/dev/null)
assert_contains "mcp initialize returns serverInfo repolane" "$OUT" '"name": "repolane"'
assert_contains "mcp tools/list exposes repolane_panel" "$OUT" '"name": "repolane_panel"'
assert_contains "mcp repolane_refresh detects bound_lane L1" "$OUT" '"active_lane": "L1"'
assert_contains "mcp resources/read serves panel HTML" "$OUT" 'text/html;profile=mcp-app'
(cd "$WS" && env -u LANE_WORKSPACE -u LANE_PRODUCT -u ANTIGRAVITY_ROOT_CONVERSATION_ID ANTIGRAVITY_CONVERSATION_ID=bind1 lane leave >/dev/null 2>&1)

echo "-- context meter, threshold nudge, and ephemeral handoff"
OUT=$(cd "$WS" && env -u LANE_WORKSPACE -u LANE_PRODUCT lane handoff save L1 "avoid legacy wrapper; next: wire key cache" </dev/null 2>&1); RC=$?
assert_eq "lane handoff save exits 0" 0 "$RC"
OUT=$(cd "$WS" && env -u LANE_WORKSPACE -u LANE_PRODUCT lane handoff show L1 </dev/null 2>&1)
assert_contains "lane handoff show prints saved note" "$OUT" "avoid legacy wrapper"
assert_eq "cross-lane handoff save from L1 targeting T1 is denied" deny "$(D "$LR" run_command "$(c 'lane handoff save T1 "nope"')")"
# Fresh conversation c_ho1 receives the ephemeral handoff once, then dedupes it on step 1
c_ho=$(ctx "$LR" c_ho1 0)
assert_contains "fresh session receives EPHEMERAL HANDOFF once" "$c_ho" "EPHEMERAL HANDOFF"
assert_contains "handoff includes saved note text" "$c_ho" "avoid legacy wrapper"
assert_eq "handoff is NOT repeated on unchanged next step" "{}" "$(H "$LR" user-prompt-submit "$(inv "$LR" c_ho1 1)")"
# Context threshold nudge: write a fake Antigravity transcript with 160k tokens (> 140k default)
mkdir -p "$G/antigravity/brain/c_ho1/.system_generated/logs"
printf '{"type":"USER_INPUT","content":"implement tenant key cache"}\n{"type":"PLANNER_RESPONSE","model":"gemini-4-neon-medium","input_tokens":5000,"cache_read_tokens":155000,"output_tokens":300}\n' \
  > "$G/antigravity/brain/c_ho1/.system_generated/logs/transcript.jsonl"
c_warn=$(ANTIGRAVITY_APP_DATA_DIR="$G/antigravity" ctx "$LR" c_ho1 2)
assert_contains "crossing 140k threshold fires one-time context nudge" "$c_warn" "Context is ~160k tokens"
assert_contains "nudge suggests lane handoff save and /compact" "$c_warn" "lane handoff save L1"
assert_eq "context nudge does NOT repeat on subsequent step" "{}" "$(ANTIGRAVITY_APP_DATA_DIR="$G/antigravity" H "$LR" user-prompt-submit "$(inv "$LR" c_ho1 3)")"
OUT=$(cd "$WS" && env -u LANE_WORKSPACE -u LANE_PRODUCT lane handoff save L1 "rev2: keep constraint; wire key cache" </dev/null 2>&1); RC=$?
assert_eq "second lane handoff save archives prior revision in history" "1" "$(python3 -c 'import json,sys;d=json.load(open(sys.argv[1]));print(len(d.get("history",[])))' "$WS/.repolane/cache/handoff/L1.json")"
OUT=$(cd "$WS" && env -u LANE_WORKSPACE -u LANE_PRODUCT lane handoff clear L1 </dev/null 2>&1); RC=$?
assert_eq "lane handoff clear exits 0" 0 "$RC"
OUT=$(cd "$WS" && env -u LANE_WORKSPACE -u LANE_PRODUCT lane plugin status </dev/null 2>&1); RC=$?
assert_eq "lane plugin status exits 0" 0 "$RC"

echo "-- a claude session in the same workspace"
cl(){ python3 -c 'import json,sys;print(json.dumps({"hook_event_name":"PreToolUse","session_id":"x","cwd":sys.argv[1],"tool_name":sys.argv[2],"tool_input":json.loads(sys.argv[3])}))' "$1" "$2" "$3"; }
CH(){ (cd "$1" && printf '%s' "$2" | env -u LANE_WORKSPACE -u LANE_PRODUCT CLAUDE_PROJECT_DIR="$1" lane hook pre-tool-use 2>/dev/null); }
fp(){ python3 -c 'import json,sys;print(json.dumps({"file_path":sys.argv[1]}))' "$1"; }
assert_contains "it answers in Claude Code's format" "$(CH "$LR" "$(cl "$LR" Read "$(fp "$WT/.env")")")" '"permissionDecision": "deny"'
assert_contains "it cannot rewrite agy's hooks" "$(CH "$LR" "$(cl "$LR" Write "$(fp "$WT/.agents/hooks.json")")")" '"permissionDecision": "deny"'
assert_contains "or the choice of agent, from the root" "$(CH "$WS" "$(cl "$WS" Edit "$(fp "$WS/.repolane/config.yml")")")" '"permissionDecision": "deny"'
assert_contains "its session-start still speaks Claude" "$(cd "$LR" && printf '{"source":"startup","session_id":"s","cwd":"%s"}' "$LR" | env -u LANE_WORKSPACE -u LANE_PRODUCT CLAUDE_PROJECT_DIR="$LR" lane hook session-start 2>/dev/null)" "hookSpecificOutput"
mkdir -p "$HOME/.claude/skills/my-skill" "$HOME/.claude/shell-snapshots"
echo '# skill' > "$HOME/.claude/skills/my-skill/SKILL.md"; echo 'export KEY=1' > "$HOME/.claude/shell-snapshots/snap.sh"; echo '{}' > "$HOME/.claude/settings.json"
assert_not_contains "Claude Code can read ~/.claude/skills/*" "$(CH "$LR" "$(cl "$LR" Read "$(fp "$HOME/.claude/skills/my-skill/SKILL.md")")")" '"deny"'
assert_contains "Claude Code cannot read ~/.claude/shell-snapshots/*" "$(CH "$LR" "$(cl "$LR" Read "$(fp "$HOME/.claude/shell-snapshots/snap.sh")")")" '"permissionDecision": "deny"'
assert_contains "Claude Code cannot read ~/.claude/settings.json" "$(CH "$LR" "$(cl "$LR" Read "$(fp "$HOME/.claude/settings.json")")")" '"permissionDecision": "deny"'
echo "-- a workspace that never opted in, and a clone"
W2="$T/ws2"; mkdir -p "$W2"; L "$T" init "$W2" --owner Pat --yes --claude-home "$T/claude2"
assert "no agy files" test ! -e "$W2/.agents"; assert "no AGENTS.md" test ! -e "$W2/AGENTS.md"; assert_not_contains "no agent line" "$(cat "$W2/.repolane/config.yml")" "agent:"
L "$W2" agent name; assert_eq "it is Claude" claude "$OUT"
assert_eq "a root Claude session may still edit config.yml, as always" "" "$(CH "$W2" "$(cl "$W2" Edit "$(fp "$W2/.repolane/config.yml")")" | grep deny)"
L "$W2" init --agent antigravity --yes; assert_eq "opting in later works" 0 "$RC"; assert "and wires the root" test -f "$W2/.agents/hooks.json"
# External git worktree of a --git workspace (e.g. Antigravity Worktree mode) is detected and points back to the real workspace
W3="$T/ws-git"; mkdir -p "$W3"
L "$T" init "$W3" --owner Pat --yes --git --claude-home "$T/claude3" --agent antigravity
git -C "$W3" add -A && git -C "$W3" -c user.name=t -c user.email=t@t commit -q -m init
git -C "$W3" worktree add -q -b agy-wt "$T/ext-wt"
L "$T/ext-wt" status; assert_eq "lane inside external git worktree of workspace refuses with exit 2" 2 "$RC"
assert_contains "and points back to the real workspace with Worktree mode advice" "$OUT" "Antigravity Worktree mode OFF"
init_plane >/dev/null 2>&1; OUT=$(cd "$PLANE" && env -u LANE_PRODUCT -u LANE_WORKSPACE ./lane init --agent antigravity --yes </dev/null 2>&1); assert_contains "a clone does not take --agent" "$OUT" "unknown option --agent"
finish
