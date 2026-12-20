#!/usr/bin/env python3
"""lane-mcp: Zero-dependency stdlib Python MCP stdio server + MCP App for Repolane.

Exposes the Repolane Side Pane (`aux_pane`) and Full-Page Sidebar (`global`) UI inside
Antigravity App & IDE, reading live workspace/lane/git/memory state with zero LLM token burn
for interactive UI refreshes.
"""
import argparse
import glob
import json
import os
import re
import subprocess
import sys
import time

sys.dont_write_bytecode = True
os.environ["GIT_OPTIONAL_LOCKS"] = "0"

HERE = os.path.dirname(os.path.realpath(__file__))
SCRIPTS = os.path.dirname(HERE)
PRODUCT = os.path.dirname(SCRIPTS)
sys.path.insert(0, SCRIPTS)
import roots as _roots  # noqa: E402
import agents as _agents  # noqa: E402
import context_state as _cs  # noqa: E402
sys.path.pop(0)

APP_URI = "ui://repolane/panel.html"
PLANES_JSON = os.path.expanduser("~/.local/share/lane/planes.json")
LANE_ID_RE = re.compile(r"^[A-Za-z0-9._-]+$")
PROTOCOL_VERSION = "2024-11-05"


def _sh(args, cwd=None, timeout=15):
    try:
        r = subprocess.run(args, cwd=cwd, capture_output=True, text=True, timeout=timeout)
        return r.returncode, r.stdout, r.stderr
    except (OSError, subprocess.TimeoutExpired) as e:
        return 124, "", str(e)


def _load_planes():
    try:
        with open(PLANES_JSON, encoding="utf-8") as fh:
            data = json.load(fh)
    except (OSError, ValueError):
        return {"planes": {}, "active": None}
    if not isinstance(data, dict):
        return {"planes": {}, "active": None}
    data.setdefault("planes", {})
    data.setdefault("active", None)
    return data


def _detect_context(start_path):
    """Given a starting folder (workspace root, lane dir, or worktree), return (workspace_root, active_lane_id)."""
    if not start_path:
        return None, None
    cur = os.path.realpath(start_path)
    p = cur
    while True:
        if os.path.isdir(os.path.join(p, ".repolane")):
            rel = os.path.relpath(cur, p)
            lane_id = None
            parts = rel.split(os.sep)
            if len(parts) >= 2 and parts[0] == "lanes" and LANE_ID_RE.match(parts[1]):
                lane_id = parts[1]
            return p, lane_id
        parent = os.path.dirname(p)
        if parent == p:
            break
        p = parent
    return None, None


def _parse_lane_md(path):
    """Parse a lane markdown spec (.repolane/registry/lanes/<id>.md)."""
    info = {
        "status": "active",
        "updated": "",
        "goal": "",
        "resume_note": "",
        "findings": [],
        "spec_repos": [],
    }
    try:
        text = open(path, encoding="utf-8", errors="replace").read()
    except OSError:
        return info

    for line in text.splitlines()[:25]:
        m = re.match(r"^\s*(?:-\s*)?status:\s*(\S+)", line, re.I)
        if m:
            info["status"] = m.group(1).strip().lower()
        m = re.match(r"^\s*(?:-\s*)?updated:\s*(.+)", line, re.I)
        if m:
            info["updated"] = m.group(1).strip()

    section = None
    buf = {"goal": [], "resume": [], "findings": []}
    in_placeholder = False
    for line in text.splitlines():
        h = re.match(r"^##\s+(.+)$", line)
        if h:
            in_placeholder = False
            name = h.group(1).strip().lower()
            if name.startswith("goal"):
                section = "goal"
            elif name.startswith("resume"):
                section = "resume"
            elif name.startswith("finding"):
                section = "findings"
            elif name.startswith("repo"):
                section = "repos"
            else:
                section = None
            continue
        if not section:
            continue
        stripped = line.strip()
        if not stripped or stripped.startswith("<!--"):
            continue
        # Skip Repolane's single-line or multi-line parenthetical template instructions
        if in_placeholder:
            if stripped.endswith(")"):
                in_placeholder = False
            continue
        if stripped.startswith("(") and any(
            k in stripped.lower()
            for k in ("written by ", "one sentence", "things learned", "stays true afterwards", "fill in", "short note")
        ):
            if not stripped.endswith(")"):
                in_placeholder = True
            continue
        if section == "goal":
            buf["goal"].append(stripped)
        elif section == "resume":
            buf["resume"].append(stripped)
        elif section == "findings":
            if stripped.startswith("- "):
                buf["findings"].append(stripped[2:].strip())
            else:
                buf["findings"].append(stripped)
        elif section == "repos":
            m = re.match(r"^-\s*([A-Za-z0-9._-]+)", stripped)
            if m:
                info["spec_repos"].append(m.group(1))

    info["goal"] = " ".join(buf["goal"]).strip()
    info["resume_note"] = " ".join(buf["resume"]).strip()
    info["findings"] = buf["findings"][:6]
    return info


def _rel_time(ts):
    if not ts:
        return ""
    diff = max(0, int(time.time() - float(ts)))
    if diff < 60:
        return "just now"
    if diff < 3600:
        return f"{diff // 60}m ago"
    if diff < 86400:
        return f"{diff // 3600}h ago"
    return f"{diff // 86400}d ago"


def _recent_conversations(r, limit=8):
    ledger = os.path.join(r.cache, "conversations.jsonl")
    if not os.path.isfile(ledger):
        return []
    by_id = {}
    try:
        with open(ledger, encoding="utf-8", errors="replace") as fh:
            for line in fh:
                line = line.strip()
                if not line:
                    continue
                try:
                    d = json.loads(line)
                except ValueError:
                    continue
                cid = d.get("id")
                if not cid:
                    continue
                prev = by_id.get(cid)
                at = float(d.get("at") or 0)
                if not prev or at >= prev["at"]:
                    by_id[cid] = {
                        "id": cid,
                        "lane": d.get("lane") or "",
                        "folder": d.get("folder") or "",
                        "source": d.get("source") or "app",
                        "said": (d.get("said") or (prev["said"] if prev else "")).strip()[:90],
                        "at": at,
                    }
    except OSError:
        return []
    items = sorted(by_id.values(), key=lambda x: x["at"], reverse=True)[:limit]
    for it in items:
        it["ago"] = _rel_time(it["at"])
    return items


def _next_action(gs):
    if gs["dirty"] > 0:
        return {"kind": "dirty", "label": f"{gs['dirty']} uncommitted"}
    if gs["ahead"] > 0:
        return {"kind": "push", "label": f"{gs['ahead']} to push"}
    if gs["behind"] > 0:
        return {"kind": "pull", "label": f"{gs['behind']} behind"}
    return {"kind": "clean", "label": "clean"}


def _repo_git_state(wt_path):
    """Fast, lock-free git state for one worktree."""
    rc, branch, _ = _sh(["git", "-C", wt_path, "rev-parse", "--abbrev-ref", "HEAD"], timeout=5)
    branch = branch.strip() if rc == 0 else "?"
    rc, st, _ = _sh(["git", "-C", wt_path, "status", "--porcelain"], timeout=5)
    dirty = len([ln for ln in st.splitlines() if ln.strip()]) if rc == 0 else 0
    ahead, behind, has_origin = 0, 0, False
    rc, ab, _ = _sh(["git", "-C", wt_path, "rev-list", "--left-right", "--count", f"origin/{branch}...HEAD"], timeout=5)
    if rc == 0 and "\t" in ab:
        has_origin = True
        b, a = ab.strip().split("\t", 1)
        behind, ahead = int(b or 0), int(a or 0)
    else:
        rc2, ab2, _ = _sh(["git", "-C", wt_path, "rev-list", "--left-right", "--count", "@{u}...HEAD"], timeout=5)
        if rc2 == 0 and "\t" in ab2:
            has_origin = True
            b, a = ab2.strip().split("\t", 1)
            behind, ahead = int(b or 0), int(a or 0)
    gs = {"branch": branch, "dirty": dirty, "ahead": ahead, "behind": behind, "has_origin": has_origin}
    gs["next"] = _next_action(gs)
    return gs


def _workspace_snapshot(ws_path, active_lane=None, selected_lane=None):
    r = _roots.Roots(PRODUCT, env={"LANE_WORKSPACE": ws_path})
    agent_name = _agents.configured(r.config) if r.workspace else _agents.DEFAULT
    ws_dirs = list(r.workspace_dirs()) if hasattr(r, "workspace_dirs") else []

    lanes = []
    if os.path.isdir(r.lanes_dir):
        for spec_path in sorted(glob.glob(os.path.join(r.lanes_dir, "*.md"))):
            lid = os.path.splitext(os.path.basename(spec_path))[0]
            if not LANE_ID_RE.match(lid):
                continue
            meta = _parse_lane_md(spec_path)
            lane_dir = os.path.join(r.lanes, lid)
            repos = []
            refs = []
            if os.path.isdir(lane_dir):
                for entry in sorted(os.listdir(lane_dir)):
                    full = os.path.join(lane_dir, entry)
                    if entry == "refs" and os.path.isdir(full):
                        for ref_name in sorted(os.listdir(full)):
                            if ref_name.startswith("."):
                                continue
                            rp = os.path.join(full, ref_name)
                            refs.append({"name": ref_name, "target": os.path.realpath(rp)})
                        continue
                    if entry.startswith(".") or not os.path.isdir(full):
                        continue
                    if os.path.exists(os.path.join(full, ".git")):
                        gs = _repo_git_state(full)
                        repos.append({"name": entry, "path": full, **gs})
            total_dirty = sum(x["dirty"] for x in repos)
            total_ahead = sum(x["ahead"] for x in repos)
            total_behind = sum(x["behind"] for x in repos)
            ho_raw = _cs.load_handoff(r.cache, lid)
            ho = None
            if ho_raw:
                ho_auto = ho_raw.get("auto") if isinstance(ho_raw.get("auto"), dict) else {}
                ho = {
                    "note": (ho_raw.get("note") or "").strip(),
                    "note_updated_at": ho_raw.get("note_updated_at") or "",
                    "auto_updated_at": ho_auto.get("updated_at") or "",
                    "tokens": int(ho_auto.get("tokens") or 0),
                    "touched": ho_auto.get("touched") or [],
                }
            lanes.append({
                "id": lid,
                "status": meta["status"],
                "updated": meta["updated"],
                "goal": meta["goal"],
                "resume_note": meta["resume_note"],
                "findings": meta["findings"],
                "handoff": ho,
                "path": lane_dir,
                "spec_path": spec_path,
                "repos": repos,
                "refs": refs,
                "dirty": total_dirty,
                "ahead": total_ahead,
                "behind": total_behind,
                "is_current": lid == active_lane,
            })

    # Sort: current lane first, then active by updated desc, then parked by updated desc
    lanes.sort(key=lambda x: (0 if x["is_current"] else 1, 0 if x["status"] == "active" else 1, x["updated"] or ""), reverse=False)
    active_lanes = [x for x in lanes if x["status"] != "parked"]
    parked_lanes = [x for x in lanes if x["status"] == "parked"]
    active_lanes.sort(key=lambda x: (1 if x["is_current"] else 0, x["updated"] or ""), reverse=True)
    parked_lanes.sort(key=lambda x: x["updated"] or "", reverse=True)
    lanes = active_lanes + parked_lanes

    # Pending memory drafts
    drafts = []
    drafts_dir = os.path.join(r.memory, "drafts")
    if os.path.isdir(drafts_dir):
        for dp in sorted(glob.glob(os.path.join(drafts_dir, "*.md"))):
            fname = os.path.basename(dp)
            try:
                body = open(dp, encoding="utf-8", errors="replace").read().strip()
            except OSError:
                body = ""
            preview = " ".join(ln.strip() for ln in body.splitlines() if ln.strip())[:180]
            drafts.append({"file": fname, "path": dp, "preview": preview})

    # Managed repos list
    managed_repos = []
    if os.path.isdir(r.repos):
        for entry in sorted(os.listdir(r.repos)):
            if not entry.startswith(".") and os.path.isdir(os.path.join(r.repos, entry)):
                managed_repos.append(entry)

    conversations = _recent_conversations(r)
    # Live context meter: check the current/most-recent conversation's transcript (best-effort, <5ms)
    thresh = _cs.warn_threshold(r.config)
    live_ctx = {"tokens": 0, "threshold": thresh, "over_threshold": False, "model": "", "conversation_id": ""}
    cand_cids = []
    for c in conversations[:3]:
        if c.get("id") and c["id"] not in cand_cids:
            cand_cids.append(c["id"])
    for cid in cand_cids:
        info = _cs.read_antigravity_context(cid)
        if info and info.get("tokens"):
            toks = int(info["tokens"])
            live_ctx = {
                "tokens": toks,
                "threshold": thresh,
                "over_threshold": bool(thresh > 0 and toks >= thresh),
                "model": info.get("model") or "",
                "conversation_id": cid,
            }
            break
    # Pick spotlight lane
    focus_id = selected_lane or active_lane or (active_lanes[0]["id"] if active_lanes else (lanes[0]["id"] if lanes else None))

    return {
        "workspace": {
            "name": os.path.basename(ws_path),
            "path": ws_path,
            "agent": agent_name,
            "workspace_dirs": ws_dirs,
            "managed_repos": managed_repos,
            "active_lane": active_lane,
        },
        "context": live_ctx,
        "focus_lane_id": focus_id,
        "lanes": lanes,
        "conversations": conversations,
        "counts": {
            "active": len(active_lanes),
            "parked": len(parked_lanes),
            "drafts": len(drafts),
            "repos": len(managed_repos),
            "sessions": len(conversations),
        },
        "drafts": drafts,
        "generated_at": time.strftime("%H:%M:%S"),
    }


def _all_workspaces(default_ws):
    data = _load_planes()
    out = []
    seen = set()
    if default_ws and os.path.isdir(os.path.join(default_ws, ".repolane")):
        rp = os.path.realpath(default_ws)
        seen.add(rp)
        out.append({"name": os.path.basename(rp), "path": rp, "is_default": True})
    for name, info in sorted(data.get("planes", {}).items()):
        p = info.get("path")
        if not p or not os.path.isdir(p):
            continue
        rp = os.path.realpath(p)
        if rp in seen:
            continue
        if not os.path.isdir(os.path.join(rp, ".repolane")):
            continue
        seen.add(rp)
        out.append({"name": name, "path": rp, "is_default": False})
    for p in sorted(data.get("workspaces", {}).keys()):
        if not p or not os.path.isdir(p):
            continue
        rp = os.path.realpath(p)
        if rp in seen:
            continue
        if not os.path.isdir(os.path.join(rp, ".repolane")):
            continue
        seen.add(rp)
        out.append({"name": os.path.basename(rp), "path": rp, "is_default": False})
    return out


def _detect_bound_lane(ws_path, conversation_id=None):
    """Return a lane id bound via `lane enter <id>` for this conversation (or most recent bound session)."""
    sess_dir = os.path.join(ws_path, ".repolane", "cache", "sessions")
    if not os.path.isdir(sess_dir):
        return None
    lanes_dir = os.path.join(ws_path, "lanes")

    def _valid(bl):
        return isinstance(bl, str) and bool(LANE_ID_RE.match(bl)) and os.path.isdir(os.path.join(lanes_dir, bl))

    def _read_bound(path):
        try:
            with open(path, encoding="utf-8") as fh:
                data = json.load(fh)
            bl = data.get("bound_lane") if isinstance(data, dict) else None
            return bl if _valid(bl) else None
        except (OSError, ValueError):
            return None

    cand_sids = [
        conversation_id,
        os.environ.get("ANTIGRAVITY_ROOT_CONVERSATION_ID"),
        os.environ.get("ANTIGRAVITY_CONVERSATION_ID"),
    ]
    for sid in cand_sids:
        if not sid:
            continue
        safe = re.sub(r"[^A-Za-z0-9_.-]", "_", str(sid))[:120]
        p = os.path.join(sess_dir, f"{safe}.json")
        if os.path.isfile(p):
            return _read_bound(p)

    # Fallback when MCP server is shared across conversations: pick the most recently modified bound session.
    best = None
    best_mtime = -1.0
    try:
        for entry in os.scandir(sess_dir):
            if not entry.name.endswith(".json") or not entry.is_file():
                continue
            try:
                mt = entry.stat().st_mtime
            except OSError:
                continue
            if mt <= best_mtime:
                continue
            bl = _read_bound(entry.path)
            if bl:
                best = bl
                best_mtime = mt
    except OSError:
        return None
    return best


def _workspace_activity_mtime(ws_path):
    """Latest mtime across conversation ledger, session state files, and lane specs."""
    best = 0.0
    cache_dir = os.path.join(ws_path, ".repolane", "cache")
    for p in (os.path.join(cache_dir, "conversations.jsonl"),):
        try:
            mt = os.path.getmtime(p)
            if mt > best:
                best = mt
        except OSError:
            pass
    for sub in (os.path.join(cache_dir, "sessions"), os.path.join(ws_path, ".repolane", "registry", "lanes")):
        try:
            for entry in os.scandir(sub):
                if not entry.is_file():
                    continue
                try:
                    mt = entry.stat().st_mtime
                    if mt > best:
                        best = mt
                except OSError:
                    continue
        except OSError:
            pass
    return best


class RepolaneMcpServer:
    def __init__(self, start_workspace, html_path):
        self.default_ws, self.active_lane = _detect_context(start_workspace or os.getcwd())
        self.html_path = html_path

    def _resolve_workspace(self, requested=None):
        workspaces = _all_workspaces(self.default_ws)
        if requested:
            for w in workspaces:
                if w["name"] == requested or w["path"] == requested:
                    return w["path"], (self.active_lane if w["path"] == self.default_ws else None), workspaces
        if self.default_ws:
            return self.default_ws, self.active_lane, workspaces
        if workspaces:
            best_w = max(workspaces, key=lambda w: _workspace_activity_mtime(w["path"]))
            return best_w["path"], None, workspaces
        return None, None, []

    def _build_state(self, workspace=None, lane=None, conversation=None):
        ws_path, active_lane, workspaces = self._resolve_workspace(workspace)
        if not ws_path:
            return {
                "error": "No Repolane workspace found. Run `lane init --agent antigravity` in a project folder.",
                "workspaces": [],
                "lanes": [],
                "drafts": [],
                "counts": {"active": 0, "parked": 0, "drafts": 0, "repos": 0},
                "generated_at": time.strftime("%H:%M:%S"),
            }
        if not active_lane:
            active_lane = _detect_bound_lane(ws_path, conversation_id=conversation)
        snap = _workspace_snapshot(ws_path, active_lane=active_lane, selected_lane=lane)
        snap["workspaces"] = workspaces
        return snap

    def _tools(self):
        return [
            {
                "name": "repolane_panel",
                "title": "Repolane",
                "description": "Open or refresh the Repolane workspace & active lane status panel showing the active lane, goal, resume note, per-repo git status, and memory drafts.",
                "inputSchema": {
                    "type": "object",
                    "properties": {
                        "workspace": {"type": "string", "description": "Optional registered workspace name or path."},
                        "lane": {"type": "string", "description": "Optional lane id to focus in the panel."},
                    },
                },
                "_meta": {
                    "ui": {"resourceUri": APP_URI},
                    "com.google.antigravity/ui": {
                        "entrypoints": [
                            {"type": "aux_pane", "title": "Repolane"},
                            {"type": "global", "title": "Repolane"},
                        ]
                    },
                },
            },
            {
                "name": "repolane_refresh",
                "title": "Refresh Repolane state",
                "description": "App-only refresh of Repolane workspace, lane, git, and draft state.",
                "inputSchema": {
                    "type": "object",
                    "properties": {
                        "workspace": {"type": "string"},
                        "lane": {"type": "string"},
                        "conversation": {"type": "string"},
                    },
                },
                "_meta": {"ui": {"visibility": ["app"]}},
            },
            {
                "name": "repolane_set_goal",
                "title": "Update lane goal",
                "description": "App-only update of a lane's Goal text via lane-memory.",
                "inputSchema": {
                    "type": "object",
                    "properties": {
                        "workspace": {"type": "string"},
                        "lane": {"type": "string"},
                        "goal": {"type": "string"},
                    },
                    "required": ["lane", "goal"],
                },
                "_meta": {"ui": {"visibility": ["app"]}},
            },
            {
                "name": "repolane_discard_draft",
                "title": "Discard memory draft",
                "description": "App-only removal of a pending memory draft file.",
                "inputSchema": {
                    "type": "object",
                    "properties": {
                        "workspace": {"type": "string"},
                        "file": {"type": "string"},
                    },
                    "required": ["file"],
                },
                "_meta": {"ui": {"visibility": ["app"]}},
            },
            {
                "name": "repolane_save_handoff",
                "title": "Save ephemeral lane handoff",
                "description": "App-only save of a temporary per-lane handoff note (separate from curated memory).",
                "inputSchema": {
                    "type": "object",
                    "properties": {
                        "workspace": {"type": "string"},
                        "lane": {"type": "string"},
                        "note": {"type": "string"},
                    },
                    "required": ["lane", "note"],
                },
                "_meta": {"ui": {"visibility": ["app"]}},
            },
            {
                "name": "repolane_clear_handoff",
                "title": "Clear ephemeral lane handoff",
                "description": "App-only removal of a lane's temporary handoff note.",
                "inputSchema": {
                    "type": "object",
                    "properties": {
                        "workspace": {"type": "string"},
                        "lane": {"type": "string"},
                    },
                    "required": ["lane"],
                },
                "_meta": {"ui": {"visibility": ["app"]}},
            },
        ]

    def _call_tool(self, name, args):
        args = args or {}
        if name in ("repolane_panel", "repolane_refresh"):
            state = self._build_state(args.get("workspace"), args.get("lane"), args.get("conversation"))
            ws = state.get("workspace") or {}
            summary = (
                f"Repolane workspace '{ws.get('name', '?')}' "
                f"(active lane: {ws.get('active_lane') or 'root'}, "
                f"{state['counts']['active']} active, {state['counts']['parked']} parked, "
                f"{state['counts']['drafts']} drafts)."
            )
            return {
                "content": [{"type": "text", "text": summary}],
                "structuredContent": state,
            }

        if name == "repolane_set_goal":
            lid = args.get("lane", "")
            goal = (args.get("goal") or "").strip()
            if not LANE_ID_RE.match(lid) or not goal:
                return {"isError": True, "content": [{"type": "text", "text": "Invalid lane id or empty goal."}]}
            ws_path, _, _ = self._resolve_workspace(args.get("workspace"))
            if not ws_path:
                return {"isError": True, "content": [{"type": "text", "text": "Workspace not found."}]}
            env = os.environ.copy()
            env["LANE_WORKSPACE"] = ws_path
            env["LANE_PRODUCT"] = PRODUCT
            r = subprocess.run(
                [os.path.join(SCRIPTS, "lane-memory"), "goal", lid, goal],
                cwd=ws_path, env=env, capture_output=True, text=True, timeout=15,
            )
            if r.returncode != 0:
                return {"isError": True, "content": [{"type": "text", "text": (r.stderr or r.stdout or "Failed to update goal").strip()}]}
            state = self._build_state(ws_path, lid)
            return {"content": [{"type": "text", "text": f"Updated goal for {lid}."}], "structuredContent": state}

        if name == "repolane_discard_draft":
            fname = args.get("file", "")
            if not fname or "/" in fname or "\\" in fname or fname.startswith(".") or not fname.endswith(".md"):
                return {"isError": True, "content": [{"type": "text", "text": "Invalid draft filename."}]}
            ws_path, _, _ = self._resolve_workspace(args.get("workspace"))
            if not ws_path:
                return {"isError": True, "content": [{"type": "text", "text": "Workspace not found."}]}
            r = _roots.Roots(PRODUCT, env={"LANE_WORKSPACE": ws_path})
            target = os.path.join(r.memory, "drafts", fname)
            if os.path.isfile(target):
                os.remove(target)
            state = self._build_state(ws_path)
            return {"content": [{"type": "text", "text": f"Discarded draft {fname}."}], "structuredContent": state}

        if name == "repolane_save_handoff":
            lid = args.get("lane", "")
            note = (args.get("note") or "").strip()
            if not LANE_ID_RE.match(lid) or not note:
                return {"isError": True, "content": [{"type": "text", "text": "Invalid lane id or empty handoff note."}]}
            ws_path, _, _ = self._resolve_workspace(args.get("workspace"))
            if not ws_path:
                return {"isError": True, "content": [{"type": "text", "text": "Workspace not found."}]}
            r = _roots.Roots(PRODUCT, env={"LANE_WORKSPACE": ws_path})
            _cs.save_handoff_note(r.cache, lid, note)
            state = self._build_state(ws_path, lid)
            return {"content": [{"type": "text", "text": f"Saved ephemeral handoff for {lid}."}], "structuredContent": state}

        if name == "repolane_clear_handoff":
            lid = args.get("lane", "")
            if not LANE_ID_RE.match(lid):
                return {"isError": True, "content": [{"type": "text", "text": "Invalid lane id."}]}
            ws_path, _, _ = self._resolve_workspace(args.get("workspace"))
            if not ws_path:
                return {"isError": True, "content": [{"type": "text", "text": "Workspace not found."}]}
            r = _roots.Roots(PRODUCT, env={"LANE_WORKSPACE": ws_path})
            _cs.clear_handoff(r.cache, lid)
            state = self._build_state(ws_path, lid)
            return {"content": [{"type": "text", "text": f"Cleared ephemeral handoff for {lid}."}], "structuredContent": state}

        return {"isError": True, "content": [{"type": "text", "text": f"Unknown tool: {name}"}]}

    def handle(self, req):
        method = req.get("method")
        rid = req.get("id")
        params = req.get("params") or {}

        if method == "notifications/initialized" or rid is None:
            return None

        if method == "initialize":
            try:
                ver = open(os.path.join(PRODUCT, "VERSION"), encoding="utf-8").read().strip()
            except OSError:
                ver = "0.15.0"
            return {
                "jsonrpc": "2.0",
                "id": rid,
                "result": {
                    "protocolVersion": params.get("protocolVersion") or PROTOCOL_VERSION,
                    "capabilities": {"tools": {}, "resources": {}},
                    "serverInfo": {"name": "repolane", "version": ver},
                },
            }

        if method == "ping":
            return {"jsonrpc": "2.0", "id": rid, "result": {}}

        if method == "tools/list":
            return {"jsonrpc": "2.0", "id": rid, "result": {"tools": self._tools()}}

        if method == "tools/call":
            res = self._call_tool(params.get("name"), params.get("arguments"))
            return {"jsonrpc": "2.0", "id": rid, "result": res}

        if method == "resources/list":
            return {
                "jsonrpc": "2.0",
                "id": rid,
                "result": {
                    "resources": [
                        {
                            "uri": APP_URI,
                            "name": "Repolane Panel",
                            "description": "Live Repolane workspace & active lane panel",
                            "mimeType": "text/html;profile=mcp-app",
                            "_meta": {"ui": {"prefersBorder": False}},
                        }
                    ]
                },
            }

        if method == "resources/read":
            uri = params.get("uri")
            if uri != APP_URI:
                return {"jsonrpc": "2.0", "id": rid, "error": {"code": -32602, "message": f"Unknown resource: {uri}"}}
            try:
                html = open(self.html_path, encoding="utf-8").read()
            except OSError as e:
                return {"jsonrpc": "2.0", "id": rid, "error": {"code": -32603, "message": f"Could not read panel HTML: {e}"}}
            return {
                "jsonrpc": "2.0",
                "id": rid,
                "result": {
                    "contents": [
                        {
                            "uri": APP_URI,
                            "mimeType": "text/html;profile=mcp-app",
                            "text": html,
                            "_meta": {"ui": {"prefersBorder": False}},
                        }
                    ]
                },
            }

        return {"jsonrpc": "2.0", "id": rid, "error": {"code": -32601, "message": f"Method not found: {method}"}}


def main():
    ap = argparse.ArgumentParser(description="Repolane MCP App server (stdio)")
    ap.add_argument("--workspace", default=os.environ.get("LANE_WORKSPACE") or os.getcwd())
    ap.add_argument("--html", default=os.environ.get("REPOLANE_PANEL_HTML") or os.path.join(HERE, "panel.html"))
    args = ap.parse_args()

    srv = RepolaneMcpServer(args.workspace, args.html)
    for raw in sys.stdin:
        raw = raw.strip()
        if not raw:
            continue
        try:
            req = json.loads(raw)
        except ValueError:
            continue
        resp = srv.handle(req)
        if resp is not None:
            sys.stdout.write(json.dumps(resp) + "\n")
            sys.stdout.flush()


if __name__ == "__main__":
    main()
