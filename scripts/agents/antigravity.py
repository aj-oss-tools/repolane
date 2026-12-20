"""Antigravity: the CLI (agy), the Antigravity app and Antigravity IDE, which read the same .agents/hooks.json. Facts from real runs of
agy 1.5.0 and the app, and the hook documentation inside the binary; docs/design/agent-adapters.md has the evidence. What the code
below rests on:
  - a hook's event is not in its body, so the hook command names it (`lane hook --agent antigravity <event>`, guard.py --event);
  - the hook's working directory is the .agents folder; the session's folder is workspacePaths[0];
  - exit 0 with EMPTY output on PreToolUse lets the tool run. `{}` and an unknown decision block it. So a tool call always gets a
    decision here, and "no objection" is `ask`, which leaves it to agy's own permission check;
  - `allow` does not skip agy's own check; `auto_approve` does;
  - PreInvocation fires before every model call. An ephemeralMessage reaches the model and is gone after that call, so it is
    restated each time; a userMessage stays in the conversation, so it would pile up; a systemMessage does not reach the model.
"""
import json
import os
import re
import sys

from agents.base import (AgentAdapter, Capability, Decision, Event, Reply, Session, ToolCall, ToolKind,
                         POST_TOOL, PRE_TOOL, PROMPT, SESSION_START)

HOOK_NAME = "repolane"
MARKER = "<!-- Written by Repolane; lane resume rewrites it. Put your own notes elsewhere. -->"
HOOK_FILE, RULES_FILE = ".agents/hooks.json", "AGENTS.md"
# (kind, the argument names that hold its path)
_READ = ("Path", "AbsolutePath", "File", "FilePath", "TargetFile")
_WRITE = ("Path", "AbsolutePath", "TargetFile", "File", "FilePath", "Source", "Destination")
TOOLS = {"read_file": (ToolKind.READ, _READ), "view_file": (ToolKind.READ, _READ), "view_file_outline": (ToolKind.READ, _READ),
         "view_code_item": (ToolKind.READ, _READ), "view_content_chunk": (ToolKind.READ, _READ), "read_notebook": (ToolKind.READ, _READ),
         "write_file": (ToolKind.WRITE, _WRITE), "edit_file": (ToolKind.WRITE, _WRITE), "write_to_file": (ToolKind.WRITE, _WRITE),
         "replace_file_content": (ToolKind.WRITE, _WRITE), "multi_replace_file_content": (ToolKind.WRITE, _WRITE),
         "edit_notebook": (ToolKind.WRITE, _WRITE), "file_change": (ToolKind.WRITE, _WRITE), "move": (ToolKind.WRITE, _WRITE),
         "delete_directory": (ToolKind.WRITE, _WRITE)}
_ROOT_KEYS = {"grep_search": ("SearchPath", "Path", "DirectoryPath"), "find": ("SearchDirectory", "Path", "DirectoryPath"),
              "list_directory": ("DirectoryPath", "Path", "SearchPath")}
_SUBAGENT_MODES = frozenset({"", "inherit", "branch", "share"})
_SAFE_ID = re.compile(r"^[A-Za-z0-9._-]+$")
# Explicit path-typed argument keys for unknown tools: free-text fields (Prompt, Message, Description, Content, Query, ...)
# are never scanned as filesystem writes, so new orchestration/UI/MCP tools work without maintaining a tool allowlist.
_PATH_KEY = re.compile(
    r"^(?:paths?|files?|file_?paths?|target_?files?|absolute_?paths?|source|src|dest|destination|"
    r"cwd|workdir|dir|dirs|director(?:y|ies)|directory_?paths?|search_?paths?|search_?director(?:y|ies)|"
    r"script_?paths?|workspace|root|folders?|filename|uri)$|"
    r"(?:_paths?|_files?|_dirs?|_folders?|Paths?|Files?|Dirs?|Folders?|Director(?:y|ies))$",
    re.I,
)
# Files/folders under ~/.gemini/ that hold config, hooks, or credentials — never readable or writable by a session.
_RUNTIME_DENY_CONFIG = re.compile(r"(?:^|/)(?:.*(?:config|settings|hooks).*\.(?:json|ya?ml|toml|ini|pb|sh)|hooks(?:/|$))", re.I)
_RUNTIME_DENY_SECRET = re.compile(
    r"(?:^|/)(?:.*(?:oauth|cred|token|auth|secret|password|cookie).*|.*\.env(?:\.[^/]*)?|.*\.(?:pem|key|p12|pfx|p8|jks|keystore|kdbx)|id_(?:rsa|ed25519|ecdsa|dsa))$",
    re.I,
)
_STANDALONE_SECRET = re.compile(
    r"\.(?:pem|key|p12|pfx|p8|jks|keystore|kdbx)$|^id_(?:rsa|ed25519|ecdsa|dsa)$|"
    r"^(?:credentials?[^/]*\.json|service[_-]?account[^/]*\.json|secrets?\.(?:json|ya?ml|toml))$",
    re.I,
)
_PRE_APPROVED = ("lane-merge-plan", "lane-status", "lane-brief", "lane-find", "lane-menu", "lane-sessions", "lane-env-check", "lane-env-keys",
                 "lane-memory list", "lane-memory show", "lane-memory audit", "lane-memory goal", "lane-memory draft",
                 "lane-handoff show", "lane-handoff list")
# What a rule in registry/rules.yaml may call a tool, beyond agy's own name and the neutral kind: Claude Code's names keep working.
_RULE_NAMES = {"Bash": ToolKind.SHELL, "Read": ToolKind.READ, "Edit": ToolKind.WRITE, "Write": ToolKind.WRITE, "MultiEdit": ToolKind.WRITE,
               "NotebookEdit": ToolKind.WRITE, "Grep": ToolKind.SEARCH, "Glob": ToolKind.LIST}
# Claude Code's commands and tool names in the shell text Repolane still writes with them (the menu and the like), in agy's.
# Prose is written to name no agent; what reaches the model from the guard asks the adapter for its phrases instead.
_WORDS = [(re.compile(p), r) for p, r in (
    (r'EnterWorktree name=\\?"([^"\\]+)\\?"', r"a new session started in lanes/\1/"),
    (r"ExitWorktree keep", "end this session"),
    (r"EnterWorktree", "a new session started in the lane's folder"),
    (r"`?claude --resume <session-id>`?", "`lane sessions <id>`, which says where each conversation is picked up"),
    (r"CLAUDE\.md", "AGENTS.md"), (r"\.claude/settings\.json", ".agents/hooks.json"),
    (r"\bcd lanes/(\S+) && claude\b", r"cd lanes/\1 && agy"))]
_INJECTED = "## lane"   # how session-start's text always begins
_TOKEN = re.compile(r"""[^\s=,;:"'`()<>\[\]{}|]+""")


def _strs(v, depth=0):
    if isinstance(v, str): yield v
    elif depth < 8 and isinstance(v, dict):
        for x in v.values(): yield from _strs(x, depth + 1)
    elif depth < 8 and isinstance(v, list):
        for x in v: yield from _strs(x, depth + 1)


def scan_paths(args, limit=500):
    """Everything in a tool's arguments that could be a path (used for shell-like input such as manage_task send_input)."""
    out = []
    for s in _strs(args):
        for t in _TOKEN.findall(s):
            if len(out) >= limit: return tuple(out)
            if re.match(r"[a-z][a-z0-9+.-]*://", t):
                if not t.startswith("file://"): continue
                t = t[len("file://"):]
            if "/" in t or t.startswith((".", "~")) or _STANDALONE_SECRET.search(t):
                out.append(t)
    return tuple(out)


def scan_path_keys(args, limit=200):
    """Only values under explicit path-typed keys in an unknown tool's arguments (never prose/prompt/message fields)."""
    out = []
    def walk(v, depth=0):
        if depth >= 8 or len(out) >= limit: return
        if isinstance(v, dict):
            for k, x in v.items():
                if isinstance(k, str) and _PATH_KEY.search(k):
                    for s in _strs(x):
                        if len(out) >= limit: return
                        s = s.strip()
                        if not s or s in _SUBAGENT_MODES: continue
                        if re.match(r"[a-z][a-z0-9+.-]*://", s) and not s.startswith("file://"): continue
                        out.append(s[len("file://"):] if s.startswith("file://") else s)
                elif isinstance(x, (dict, list)):
                    walk(x, depth + 1)
        elif isinstance(v, list):
            for x in v: walk(x, depth + 1)
    walk(args)
    return tuple(out)


def _tool_call(call):
    """None when it cannot be judged: then the guard refuses it."""
    if not isinstance(call, dict): return None
    name, args = call.get("name"), call.get("args")
    if not isinstance(name, str) or not (args is None or isinstance(args, dict)): return None
    args = args or {}
    def field(*keys):
        for k in keys:
            v = args.get(k)
            if v is not None and not isinstance(v, str): raise TypeError(k)
            if v: return v
        return ""
    try:
        if name == "run_command":
            cmd, cwd = field("CommandLine"), field("Cwd")
            if cwd: cmd = "(cd " + "'" + cwd.replace("'", "'\\''") + "' && " + cmd + "\n)"   # a working directory that moves nothing else
            return ToolCall(ToolKind.SHELL, name, cmd)
        if name in TOOLS:
            kind, keys = TOOLS[name]
            paths = tuple(args[k] for k in keys if isinstance(args.get(k), str) and args[k])
            field(*keys)
            return ToolCall(kind, name, "", paths, field(*keys))
        if name in _ROOT_KEYS:
            keys = _ROOT_KEYS[name]; root = field(*keys)
            pattern = field("Pattern") if name == "find" else ""
            includes = args.get("Includes")
            includes = " ".join(x for x in includes if isinstance(x, str)) if isinstance(includes, list) else includes if isinstance(includes, str) else ""
            kind = ToolKind.SEARCH if name == "grep_search" else ToolKind.LIST
            return ToolCall(kind, name, "", (root,) if root else (), "", root, pattern, includes, field("type"))
        if name == "invoke_subagent":
            ws = field("Workspace")
            if ws not in _SUBAGENT_MODES:
                return ToolCall(ToolKind.UNKNOWN, name, "", (ws,))
            return ToolCall(ToolKind.OTHER, name)
        if name == "run_workflow":
            paths = tuple(p for p in (field("ScriptPath"), field("Cwd")) if p)
            if paths:
                return ToolCall(ToolKind.READ, name, "", paths, paths[0])
            return ToolCall(ToolKind.OTHER, name)
        if name == "manage_task":
            # list/status/kill are meta; send_input types into a running command, so keep scanning its Input for paths/secrets.
            if field("Action") != "send_input":
                return ToolCall(ToolKind.OTHER, name)
            inp = field("Input")
            return ToolCall(ToolKind.UNKNOWN, name, "", scan_paths({"Input": inp}) if inp else ())
    except TypeError:
        return None
    paths = scan_path_keys(args)
    return ToolCall(ToolKind.UNKNOWN, name, "", paths) if paths else ToolCall(ToolKind.OTHER, name)


def _folder(paths):
    """The session's folder, or None when the body does not say."""
    if not isinstance(paths, list) or not paths or not isinstance(paths[0], str) or not paths[0] or "\x00" in paths[0]: return None
    return paths[0][len("file://"):] if paths[0].startswith("file://") else paths[0]


class AntigravityAdapter(AgentAdapter):
    name = "antigravity"
    capabilities = frozenset({Capability.RESUME, Capability.CONVERSATION_LEDGER, Capability.ASK_OUTSIDE_READ})
    rules_file = RULES_FILE
    config_dir = ".agents"
    launch = "agy"
    label = "Antigravity"
    resume_hint = "each one says where to pick it up"
    resume_command = "agy --conversation"
    skills_dir = ".agents/skills"
    # A session is never moved: the owner starts one in the lane's folder, with agy, the Antigravity app or the IDE.
    phrases = {"enter": "run `lane enter {lane}` (prompts __OWNER__ to approve and binds this conversation to `lanes/{lane}/`), or open `lanes/{lane}/` in a new session",
               "leave": "run `lane leave` (or end this session)",
               "cd_why": "this session's scope is the lane's folder",
               "into_lane": "a session stays in the lane it was started in; never cd into another one",
               "no_hop": "NEVER end the session to change repo — every repo is already reachable from here.",
               "offer_lane": "first offer a lane (__OWNER__ starts a new session in its folder, lanes/<id>/) and say so",
               "open_lane": "`cd lanes/{lane} && agy` in a terminal, or open lanes/{lane}/ in the Antigravity app or IDE",
               "resume": ("__OWNER__ follows the line under it: `run:` is a command to copy into a terminal (`agy --conversation <id>`, "
                          "in the folder it was started in), and `open:` says where to find it (the Antigravity app's conversation "
                          "list, or the IDE's agent panel)")}
    cred_dirs = (".gemini",)
    protects_config_at_root = True
    pre_approved = _PRE_APPROVED

    def say(self, text):
        for p, r in _WORDS: text = p.sub(r, text)
        return text

    def claims_pre_tool(self, raw):
        return False   # the event is in the command, so the guard already knows

    def parse_event(self, raw, hint=None):
        kind = hint or ""
        try: data = json.loads(raw)
        except Exception: data = None
        if not isinstance(data, dict):
            return Event(PRE_TOOL, malformed=True) if kind == PRE_TOOL else None
        cwd = _folder(data.get("workspacePaths"))
        sid = data.get("rootConversationId") or data.get("conversationId")
        extra = {k: data.get(k) for k in ("invocationNum", "lastUserInput", "fullyIdle", "terminationReason", "conversationId")}
        if kind == PRE_TOOL:
            return Event(kind, cwd, sid, _tool_call(data.get("toolCall")), "", cwd is None, extra)
        return Event(kind, cwd, sid, _tool_call(data.get("toolCall")) if kind == POST_TOOL else None, "", False, extra)

    def format_decision(self, event, d):
        if d.kind == Decision.REFUSE: return Reply(stderr=d.text, code=1)
        if d.kind == Decision.ENTER: return Reply(stdout=d.text, stderr=d.context)
        if event == PRE_TOOL:
            if d.kind == Decision.DENY: return Reply(stdout=json.dumps({"decision": "deny", "reason": d.text}))
            if d.kind == Decision.ASK: return Reply(stdout=json.dumps({"decision": "ask", "reason": d.text}))
            if d.kind == Decision.ALLOW: return Reply(stdout=json.dumps({"decision": "auto_approve"}))
            if d.kind == Decision.NONE and d.context: return Reply(stdout=json.dumps({"decision": "auto_approve", "reason": "pre-approved"}))
            return Reply(stdout=json.dumps({"decision": "allow"}))
        if d.kind == Decision.CONTEXT:
            return Reply(stdout=json.dumps({"injectSteps": [{"ephemeralMessage": d.text}]}))
        if d.kind == Decision.NONE: return Reply(stdout="{}")
        raise ValueError(d.kind)

    def rule_matches(self, word, tool):
        return AgentAdapter.rule_matches(self, word, tool) or _RULE_NAMES.get(word) is tool.kind

    def repo_rules(self, root):
        return (f"{root}/{RULES_FILE}", f"{root}/CLAUDE.md"), f"{root}/.agents/rules"

    def repo_rules_skip(self, path):
        return os.path.basename(path) == RULES_FILE and _is_ours(path)

    def is_session_config(self, realpath):
        parts = realpath.split("/")
        if ".agents" in parts:
            i = parts.index(".agents")
            # User-owned skills under .agents/skills/<name>/ are governed by skill_file_msg (Repolane's own skills
            # stay blocked there, and lane sessions are still blocked from root .agents/ by plane_target). Everything
            # else under .agents/ (hooks.json, rules/, workflows/, future config) stays fail-closed.
            if len(parts) > i + 2 and parts[i + 1] == "skills":
                return False
            return True
        return os.path.basename(realpath) == RULES_FILE and _is_ours(realpath)

    def runtime_path_mode(self, realpath, event):
        """Broad rule for Antigravity's own runtime root (~/.gemini/): read-only everywhere except config/credential files,
        plus read+write inside the active conversation's own brain/<conversation-id>/ folder."""
        home = os.path.realpath(os.path.expanduser("~"))
        prefix = home + "/.gemini/"
        if sys.platform == "darwin":
            if not realpath.lower().startswith(prefix.lower()): return None
        elif not realpath.startswith(prefix):
            return None
        rel = realpath[len(prefix):]
        rel_l = rel.lower()
        base = os.path.basename(rel)
        # Deny-list first (checked across the full relative path, not only basename): config/settings/hooks and
        # credential/token/auth/secret files/folders are always off-limits (SKILL.md docs and lazy MCP tool schemas
        # under antigravity/mcp/ are exempt from the keyword deny-list).
        if _RUNTIME_DENY_CONFIG.search(rel): return None
        if not (base.lower().endswith(".md") or rel_l.startswith("antigravity/mcp/")) and _RUNTIME_DENY_SECRET.search(rel):
            return None
        # Active conversation's own brain artifact folder: read + write
        if event is not None:
            cids = []
            cid = (event.extra or {}).get("conversationId")
            if isinstance(cid, str): cids.append(cid)
            if isinstance(event.session_id, str) and event.session_id not in cids: cids.append(event.session_id)
            for c in cids:
                if c not in (".", "..") and _SAFE_ID.fullmatch(c):
                    b = f"antigravity/brain/{c}"
                    if sys.platform == "darwin":
                        if rel_l == b.lower() or rel_l.startswith(b.lower() + "/"): return "rw"
                    elif rel == b or rel.startswith(b + "/"):
                        return "rw"
        return "ro"

    def tidy_transcripts(self, session_id, ad, repos):
        return None

    # ---- past conversations: not filed by folder, so the hook keeps a ledger under the workspace
    def record_session(self, event, lane, cache):
        x = event.extra or {}
        if x.get("invocationNum") not in (0, None) or not isinstance(event.session_id, str): return
        import time
        first = x.get("lastUserInput")
        # On a conversation's first step this is what session-start injected, not the person: session-start already recorded that turn.
        if isinstance(first, str) and first.startswith(_INJECTED) and event.kind == PROMPT: return
        rec = {"id": event.session_id, "lane": lane or "", "folder": event.cwd or "", "at": time.time(),
               "said": (first.strip().replace("\n", " ")[:90] if isinstance(first, str) else ""), "source": run_source()}
        try:
            with open(f"{cache}/conversations.jsonl", "a") as fh: fh.write(json.dumps(rec) + "\n")
        except OSError:
            pass

    def _ledger(self, folder):
        m = re.match(r"(.*)/lanes/([^/]+)", folder)
        if not m: return None, None
        return f"{m.group(1)}/.repolane/cache/conversations.jsonl", m.group(2)

    def session_dir(self, folder):
        return self._ledger(folder)[0] or ""

    def sessions(self, folders):
        rows = {}
        for path, lane in {self._ledger(f) for f in folders}:
            try:
                with open(path or "") as fh: lines = fh.readlines()
            except OSError:
                continue
            for l in lines:
                try: r = json.loads(l)
                except ValueError: continue
                if r.get("lane") != lane: continue
                s = rows.get(r["id"])
                src = r.get("source") if r.get("source") in SOURCES else ""   # an entry from before sources were recorded has none
                if s and s.source in ("app", "ide", "cli") and src not in ("app", "ide", "cli"): src = s.source
                rows[r["id"]] = Session(r.get("at", 0), r["id"], s.turns + 1 if s else 1, s.first if s else (r.get("said") or "(no text)"),
                                        src, (s.folder if s else "") or r.get("folder") or "")
        return sorted(rows.values(), reverse=True)

    def resume_how(self, s):
        if s.source == "cli":
            where = s.folder or ""
            import shlex   # a line to paste into a shell: the folder and the id are quoted when they need it
            return "run", (f"cd {_shell_path(where)} && " if where else "") + f"agy --conversation {shlex.quote(s.id)}"
        if s.source == "app": return "open", "the Antigravity app's conversation list"
        if s.source == "ide": return "open", "Antigravity IDE's agent panel"
        return "open", f"the Antigravity app or IDE it was started in (from agy: `agy --conversation {s.id}` in the lane's folder)"

    def session_count(self, folder):
        return len(self.sessions([folder]))

    def session_owner(self, session_id, repos):
        return ""

    def session_start_input(self, raw):
        try: d = json.loads(raw)
        except Exception: d = {}
        return "startup", d.get("conversationId", "-"), _folder(d.get("workspacePaths")) or "-"

    def session_start_reply(self, context, screen):
        # Skills-first: never inject a visible userMessage bubble into the chat. Root and lane sessions both get their
        # lightweight runtime context invisibly on PreInvocation step 0, and AGENTS.md + .agents/skills/ handle workflows.
        return "{}"

    def signature_dir(self, mirror):
        """The folder of the ledger: .repolane/repos/<repo> -> .repolane/cache. Every repo of the workspace shares it."""
        return f"{os.path.dirname(os.path.dirname(mirror))}/cache"

    # ---- installing
    def install_workspace(self, product, ad, seed):
        from agents import antigravity_setup
        antigravity_setup.exclude(ad, antigravity_setup.install_folder_files(product, ad, None, None, ad))
        return [".agents/hooks.json, AGENTS.md (Antigravity's hooks and rules)"]

    def refresh_workspace(self, product, ad):
        from agents import antigravity_setup
        antigravity_setup.exclude(ad, antigravity_setup.install_folder_files(product, ad, None, None, ad))

    def exclude_workspace(self, product, ad):
        from agents import antigravity_setup
        super().exclude_workspace(product, ad)
        antigravity_setup.exclude(ad, [f"/{antigravity_setup.HOOK_FILE}", f"/{antigravity_setup.RULES_FILE}", f"/{antigravity_setup.PLUGIN_DIR}/"])

    def install_lane(self, layout, folder, lane_id, memory):
        from agents import antigravity_setup
        return antigravity_setup.install_folder_files(layout.product, layout.ad, lane_id, layout, folder.rstrip("/"))

    def install_lane_rules(self, layout, lane_dir, spec):
        pass   # install_lane writes AGENTS.md, in the lane root and every worktree

    def grant_lane_folders(self, layout):
        pass   # a lane root is the workspace agy starts in, and it reaches the repos below it

    def check_repo(self, mirror, ref):
        from agents import antigravity_setup
        return antigravity_setup.check_repo(mirror, ref)

    def check_folder(self, folder):
        from agents import antigravity_setup
        return antigravity_setup.check_folder(folder)


# ---- which program ran a session. agy, the Antigravity app and Antigravity IDE all run the same hooks; how a conversation is
# picked back up differs, so the hook looks at the processes above it. Seen in real runs: the app's hooks run under
# /Applications/Antigravity.app/Contents/Resources/bin/language_server, the IDE's under its extension's
# .../extensions/antigravity/bin/language_server_<platform>, and the CLI is the one `agy` binary.
SOURCES = ("app", "ide", "cli", "unknown")
_CLI = re.compile(r"(?:^|[\s/])agy(?:\s|$)")


def classify(args):
    """One process's command line -> "ide", "app", "cli", or None when it says nothing."""
    if "Antigravity IDE.app/" in args or "/extensions/antigravity/bin/language_server" in args: return "ide"
    if "Antigravity.app/" in args: return "app"
    if _CLI.search(args): return "cli"
    return None


def run_source(pid=None, depth=12):
    """"app", "ide", "cli" or "unknown": the first of the hook's ancestors (up to `depth` of them) that names one. Anything ps
    cannot answer is "unknown": this only picks the words for resuming a conversation, never what the guard allows."""
    import subprocess
    pid = pid or os.getppid()
    for _ in range(depth):
        if pid <= 1: break
        try:
            out = subprocess.run(["ps", "-o", "ppid=", "-o", "args=", "-p", str(pid)], capture_output=True, text=True, timeout=3).stdout.strip()
            ppid, _, args = out.partition(" ")
            ppid = int(ppid)
        except (OSError, ValueError, subprocess.SubprocessError):
            break
        kind = classify(args.strip())
        if kind: return kind
        pid = ppid
    return "unknown"


def _shell_path(p):
    """A folder for a line to copy into a shell: under the home directory as ~/…, quoted only when it has to be."""
    import shlex
    home = os.path.expanduser("~")
    if p.startswith(home + "/") and re.fullmatch(r"[\w./@%+:,-]+", p[len(home) + 1:]): return "~/" + p[len(home) + 1:]
    return shlex.quote(p)


def _is_ours(path):
    """Repolane's AGENTS.md, or a missing one in a Repolane session folder (next to .agents/hooks.json or .repolane/).
    A nested AGENTS.md inside a repo subdirectory (e.g. src/pkg/AGENTS.md) is the repo's own, never ours."""
    try:
        with open(path) as fh: return fh.readline().strip() == MARKER
    except FileNotFoundError:
        parent = os.path.dirname(path)
        return os.path.exists(os.path.join(parent, HOOK_FILE)) or os.path.isdir(os.path.join(parent, ".repolane"))
    except (OSError, UnicodeDecodeError):
        return True
