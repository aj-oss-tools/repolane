"""Antigravity's files in a folder: .agents/hooks.json and AGENTS.md, at the workspace root, in each lane root and in every worktree.
Hooks silently do not load otherwise: agy does not walk up across a worktree boundary, or out of a folder that is not in a git repo.
A file that is not Repolane's is never overwritten."""
import json
import os
import re
import shlex
import subprocess
import sys

from agents.antigravity import HOOK_FILE, HOOK_NAME, MARKER, RULES_FILE, _is_ours
from agents.base import AgentRefusal

HOOK_ARGS = " hook --agent antigravity "


def launcher(product):
    """The `lane` that is doing the installing, by absolute path, for the hook commands. A hook that runs a bare `lane` depends on
    the PATH of whatever started the session, and a desktop app's PATH is not the shell's: if `lane` is missing there, every
    hook fails and the session runs unguarded; if another one comes first, that one judges. The package's launcher says
    which folder it is in (LANE_BIN); a clone's own dispatcher is the product's `lane`."""
    b = os.environ.get("LANE_BIN") or ""
    if b and os.path.isfile(os.path.join(b, "lane")) and os.access(os.path.join(b, "lane"), os.X_OK):
        return os.path.join(os.path.abspath(b), "lane")
    return os.path.join(os.path.abspath(product), "lane")


def hooks(lane="lane"):
    def h(event, timeout=30): return {"type": "command", "command": (lane if lane == "lane" else shlex.quote(lane)) + HOOK_ARGS + event, "timeout": timeout}
    def grouped(event): return [{"matcher": "*", "hooks": [h(event)]}]
    return {HOOK_NAME: {"SessionStart": [h("session-start", 60)], "PreToolUse": grouped("pre-tool-use"), "PostToolUse": grouped("post-tool-use"),
                        "PreInvocation": [h("user-prompt-submit")], "Stop": [h("turn-end")]}}


_HOOK_CMD = re.compile(r"(lane|/[^'\s]*/lane|'/[^']*/lane')" + re.escape(HOOK_ARGS) + r"([a-z-]+)")


def _launchers(have):
    """The `lane` each hook command in a hooks.json runs, as {launcher}, or None when a command is not one of Repolane's. Both forms
    count: a bare `lane` (what was written before) and an absolute path to one."""
    found = set()
    def walk(v):
        if isinstance(v, dict):
            for k, x in v.items():
                if k == "command" and isinstance(x, str):
                    m = _HOOK_CMD.fullmatch(x)
                    if not m: raise ValueError(x)
                    found.add(m.group(1).strip("'"))
                else: walk(x)
        elif isinstance(v, list):
            for x in v: walk(x)
    try: walk(have)
    except ValueError: return None
    return found


def _write(path, text):
    os.makedirs(os.path.dirname(path), exist_ok=True)
    tmp = f"{path}.tmp.{os.getpid()}"
    with open(tmp, "w") as fh: fh.write(text)
    os.replace(tmp, path)


def _tracked(folder, rel):
    if not os.path.exists(f"{folder}/.git"): return False
    return subprocess.run(["git", "-C", folder, "ls-files", "--error-unmatch", rel], capture_output=True).returncode == 0


def _ours_hooks(path):
    try:
        with open(path) as fh: d = json.load(fh)
    except (OSError, ValueError):
        return False
    return isinstance(d, dict) and set(d) == {HOOK_NAME}


REFUSE_HOOKS = ("{where} has its own .agents/hooks.json. Repolane has to write that file for the guard to load, and it does not guess at "
                "merging someone else's hooks, whose commands would run on this machine. Nothing was overwritten. "
                "Remove it from the branch, or keep this repo out of an Antigravity workspace.")


def check_repo(mirror, ref):
    """Before a worktree is made: why this ref cannot be one, or None."""
    r = subprocess.run(["git", "-C", mirror, "cat-file", "-e", f"{ref}:{HOOK_FILE}"], capture_output=True)
    return REFUSE_HOOKS.format(where=f"{os.path.basename(mirror)} at {ref}") if r.returncode == 0 else None


def rules_text(product, lane_id, layout):
    with open(f"{product}/templates/antigravity/{'LANE' if lane_id else 'AGENTS'}.md") as fh: text = fh.read()
    if lane_id:
        head = (f"# Lane {lane_id}\nLane file: `{layout.lanes_dir}/{lane_id}.md`. Lane folder: `{layout.ad}/lanes/{lane_id}/`. "
                f"Memory: `{layout.memory}/<repo>/MEMORY.md`. Preferences: `{layout.knowledge}/preferences.md`.\n\n")
        text = head + text
    return f"{MARKER}\n{text}"


PLUGIN_DIR = ".agents/plugins/repolane"


def install_plugin(product, target_dir, workspace_path=None):
    """Write Repolane's Antigravity MCP App plugin files (plugin.json, mcp_config.json, assets/logo.svg)."""
    tpl_dir = os.path.join(product, "templates", "antigravity", "plugin")
    if not os.path.isdir(tpl_dir):
        return False
    with open(os.path.join(tpl_dir, "plugin.json"), encoding="utf-8") as fh:
        plugin_json = fh.read()
    with open(os.path.join(tpl_dir, "assets", "logo.svg"), encoding="utf-8") as fh:
        logo_svg = fh.read()
    args = ["mcp", "--workspace", os.path.abspath(workspace_path)] if workspace_path else ["mcp"]
    mcp_cfg = {"mcpServers": {"repolane": {"command": launcher(product), "args": args}}}
    _write(os.path.join(target_dir, "plugin.json"), plugin_json)
    _write(os.path.join(target_dir, "assets", "logo.svg"), logo_svg)
    _write(os.path.join(target_dir, "mcp_config.json"), json.dumps(mcp_cfg, indent=2) + "\n")
    return True


def install_folder_files(product, ad, lane_id, layout, folder):
    hp, rp = f"{folder}/{HOOK_FILE}", f"{folder}/{RULES_FILE}"
    if _tracked(folder, HOOK_FILE) or (os.path.exists(hp) and not _ours_hooks(hp)):
        raise AgentRefusal(REFUSE_HOOKS.format(where=folder))
    _write(hp, json.dumps(hooks(launcher(product)), indent=2) + "\n")
    # A repo's own AGENTS.md stays as it is. Its session still gets Repolane's rules, each turn, from the hook.
    if not _tracked(folder, RULES_FILE) and _is_ours(rp):
        _write(rp, rules_text(product, lane_id, layout))
    else:
        print(f"note: {folder} has its own {RULES_FILE}, which is kept. A session there gets Repolane's rules from the hook, each step, "
              f"and not up front.", file=sys.stderr)
    rels = [f"/{HOOK_FILE}", f"/{RULES_FILE}"]
    is_ws_or_lane_root = (lane_id is None) or (os.path.realpath(folder) == os.path.realpath(f"{ad}/lanes/{lane_id}"))
    if is_ws_or_lane_root and not _tracked(folder, f"{PLUGIN_DIR}/mcp_config.json"):
        if install_plugin(product, f"{folder}/{PLUGIN_DIR}", workspace_path=folder):
            rels.append(f"/{PLUGIN_DIR}/")
    return rels


def exclude(folder, rels):
    """Keep them out of git status, in a folder that is a repo of its own (a lane or worktree does this in lib.sh)."""
    if not os.path.exists(f"{folder}/.git"): return
    r = subprocess.run(["git", "-C", folder, "rev-parse", "--git-common-dir"], capture_output=True, text=True)
    gd = r.stdout.strip()
    if r.returncode or not gd: return
    ex = f"{os.path.join(folder, gd)}/info/exclude"
    os.makedirs(os.path.dirname(ex), exist_ok=True)
    try:
        with open(ex) as fh: have = fh.read().splitlines()
    except OSError:
        have = []
    with open(ex, "a") as fh:
        for x in rels:
            if x not in have: fh.write(x + "\n")


def check_folder(folder):
    """What is wrong with this folder's wiring, as sentences. Hooks that are not there fail silently, so this is the only alarm."""
    out = []
    hp, rp = f"{folder}/{HOOK_FILE}", f"{folder}/{RULES_FILE}"
    if not os.path.exists(hp):
        out.append(f"{HOOK_FILE} is missing: a session started here runs UNGUARDED")
    else:
        try:
            with open(hp) as fh: have = json.load(fh)
        except (OSError, ValueError):
            have = None
        runs = _launchers(have)
        if len(runs or ()) != 1 or have != hooks(next(iter(runs))):
            out.append(f"{HOOK_FILE} is not the one Repolane wrote: a session started here may run unguarded")
        else:
            lane = next(iter(runs))
            if lane != "lane" and not (os.path.isfile(lane) and os.access(lane, os.X_OK)):
                out.append(f"{HOOK_FILE} runs {lane}, which is not there any more: a session started here runs UNGUARDED")
    if not os.path.exists(rp): out.append(f"{RULES_FILE} is missing: a session started here does not get Repolane's rules up front")
    return out
