"""Live context-size reader and ephemeral per-lane handoff store (zero LLM calls, stdlib only).

Reads token usage from the tail of Antigravity's `transcript.jsonl` (or Claude Code's `transcript_path`)
in <5ms by seeking from EOF, and maintains an ephemeral handoff under `.repolane/cache/handoff/<lane>.json`
separate from curated long-term memory under `.repolane/memory/`.

All transcript reads are strictly best-effort and fail-open so a schema change or missing file never
blocks or slows down hooks.
"""
import json
import os
import re
import time

DEFAULT_WARN_TOKENS = 140000
TAIL_BYTES = 131072
_LANE_RE = re.compile(r"^[A-Za-z0-9._-]+$")
_WARN_RE = re.compile(r"(?m)^\s*context_warn_tokens\s*:\s*(\d+)\s*(?:#.*)?$")


def warn_threshold(config_path):
    """Read `context_warn_tokens` from .repolane/config.yml (default 140000; 0 disables)."""
    try:
        text = open(config_path, encoding="utf-8", errors="replace").read()
    except OSError:
        return DEFAULT_WARN_TOKENS
    m = _WARN_RE.search(text)
    if not m:
        return DEFAULT_WARN_TOKENS
    try:
        return max(0, int(m.group(1)))
    except ValueError:
        return DEFAULT_WARN_TOKENS


def _tail_lines(path, max_bytes=TAIL_BYTES):
    try:
        with open(path, "rb") as fh:
            fh.seek(0, os.SEEK_END)
            sz = fh.tell()
            fh.seek(max(0, sz - max_bytes))
            raw = fh.read()
    except OSError:
        return []
    lines = raw.decode("utf-8", "replace").splitlines()
    if sz > max_bytes and len(lines) > 1:
        lines = lines[1:]  # drop partial first line
    return lines


def _extract_prompt_text(val):
    if isinstance(val, str):
        s = " ".join(val.split())
        return s[:160] if s else ""
    if isinstance(val, list):
        parts = []
        for item in val:
            if isinstance(item, str):
                parts.append(item)
            elif isinstance(item, dict) and isinstance(item.get("text"), str):
                parts.append(item["text"])
        s = " ".join(" ".join(parts).split())
        return s[:160] if s else ""
    if isinstance(val, dict) and isinstance(val.get("text"), str):
        return " ".join(val["text"].split())[:160]
    return ""


def antigravity_transcript_path(cid, app_data_dir=None):
    if not cid or not isinstance(cid, str):
        return None
    safe = os.path.basename(cid.strip())
    if not safe or safe in (".", ".."):
        return None
    base = app_data_dir or os.environ.get("ANTIGRAVITY_APP_DATA_DIR") or os.path.expanduser("~/.gemini/antigravity")
    return os.path.join(base, "brain", safe, ".system_generated", "logs", "transcript.jsonl")


def read_antigravity_context(cid, app_data_dir=None):
    """Return latest live context usage and recent prompts from an Antigravity transcript, or None."""
    path = antigravity_transcript_path(cid, app_data_dir=app_data_dir)
    if not path or not os.path.isfile(path):
        return None
    lines = _tail_lines(path)
    if not lines:
        return None
    latest = None
    prompts = []
    for ln in reversed(lines):
        if not ln.startswith("{"):
            continue
        try:
            d = json.loads(ln)
        except ValueError:
            continue
        if not isinstance(d, dict):
            continue
        if latest is None and d.get("type") == "PLANNER_RESPONSE":
            inp = d.get("input_tokens")
            cr = d.get("cache_read_tokens")
            if isinstance(inp, int) or isinstance(cr, int):
                inp_i = inp if isinstance(inp, int) else 0
                cr_i = cr if isinstance(cr, int) else 0
                out_i = d.get("output_tokens") if isinstance(d.get("output_tokens"), int) else 0
                latest = {
                    "tokens": inp_i + cr_i,
                    "input_tokens": inp_i,
                    "cache_read_tokens": cr_i,
                    "output_tokens": out_i,
                    "model": str(d.get("model") or ""),
                    "conversation_id": cid,
                    "updated_at": time.time(),
                }
        elif d.get("type") == "USER_INPUT" and len(prompts) < 4:
            txt = _extract_prompt_text(d.get("content"))
            if txt and not txt.startswith("## lane"):
                prompts.append(txt)
        if latest is not None and len(prompts) >= 4:
            break
    if latest is None:
        return None
    latest["recent_prompts"] = list(reversed(prompts))
    return latest


def read_claude_context(transcript_path, session_id=None):
    """Return latest live context usage and recent prompts from a Claude Code JSONL transcript, or None."""
    if not transcript_path or not os.path.isfile(transcript_path):
        return None
    lines = _tail_lines(transcript_path)
    if not lines:
        return None
    latest = None
    prompts = []
    for ln in reversed(lines):
        if not ln.startswith("{"):
            continue
        try:
            d = json.loads(ln)
        except ValueError:
            continue
        if not isinstance(d, dict):
            continue
        msg = d.get("message") if isinstance(d.get("message"), dict) else None
        if latest is None and msg and isinstance(msg.get("usage"), dict):
            u = msg["usage"]
            inp_i = u.get("input_tokens") if isinstance(u.get("input_tokens"), int) else 0
            cr_i = u.get("cache_read_input_tokens") if isinstance(u.get("cache_read_input_tokens"), int) else 0
            cc_i = u.get("cache_creation_input_tokens") if isinstance(u.get("cache_creation_input_tokens"), int) else 0
            out_i = u.get("output_tokens") if isinstance(u.get("output_tokens"), int) else 0
            total = inp_i + cr_i + cc_i
            if total > 0:
                latest = {
                    "tokens": total,
                    "input_tokens": inp_i,
                    "cache_read_tokens": cr_i,
                    "output_tokens": out_i,
                    "model": str(msg.get("model") or ""),
                    "conversation_id": session_id or "",
                    "updated_at": time.time(),
                }
        elif d.get("type") == "user" and len(prompts) < 4:
            txt = _extract_prompt_text((msg or d).get("content"))
            if txt and not txt.startswith("<"):
                prompts.append(txt)
        if latest is not None and len(prompts) >= 4:
            break
    if latest is None:
        return None
    latest["recent_prompts"] = list(reversed(prompts))
    return latest


def _handoff_path(cache_dir, lane_id):
    if not lane_id or not _LANE_RE.match(lane_id):
        return None
    d = os.path.join(cache_dir, "handoff")
    os.makedirs(d, exist_ok=True)
    return os.path.join(d, f"{lane_id}.json")


def load_handoff(cache_dir, lane_id):
    """Load the ephemeral handoff record for a lane, or {} if none."""
    if not lane_id or not _LANE_RE.match(lane_id):
        return {}
    p = os.path.join(cache_dir, "handoff", f"{lane_id}.json")
    try:
        with open(p, encoding="utf-8") as fh:
            data = json.load(fh)
        return data if isinstance(data, dict) else {}
    except (OSError, ValueError):
        return {}


def _save_json(path, data):
    tmp = f"{path}.tmp.{os.getpid()}"
    with open(tmp, "w", encoding="utf-8") as fh:
        json.dump(data, fh, indent=2)
    os.replace(tmp, path)


def update_auto_handoff(cache_dir, lane_id, *, tokens=0, model="", conversation_id="", touched=None, recent_prompts=None):
    """Update the deterministic auto-snapshot portion of a lane's ephemeral handoff (preserves curated note)."""
    p = _handoff_path(cache_dir, lane_id)
    if not p:
        return None
    cur = load_handoff(cache_dir, lane_id)
    cur["lane"] = lane_id
    cur["auto"] = {
        "updated_at": time.strftime("%Y-%m-%d %H:%M"),
        "ts": time.time(),
        "tokens": int(tokens or 0),
        "model": str(model or ""),
        "conversation_id": str(conversation_id or ""),
        "touched": list(touched or [])[:12],
        "recent_prompts": list(recent_prompts or [])[:4],
    }
    _save_json(p, cur)
    return cur


def save_handoff_note(cache_dir, lane_id, note, *, conversation_id="", tokens=0):
    """Save an explicit ephemeral handoff note (archiving up to 3 prior revisions locally, never injected)."""
    p = _handoff_path(cache_dir, lane_id)
    if not p:
        return None
    cur = load_handoff(cache_dir, lane_id)
    new_note = str(note or "").strip()
    old_note = (cur.get("note") or "").strip()
    if old_note and old_note != new_note:
        hist = cur.get("history") if isinstance(cur.get("history"), list) else []
        hist.append({"note": old_note, "updated_at": cur.get("note_updated_at") or ""})
        cur["history"] = hist[-3:]
    cur["lane"] = lane_id
    cur["note"] = new_note
    cur["note_updated_at"] = time.strftime("%Y-%m-%d %H:%M")
    cur["note_ts"] = time.time()
    if conversation_id:
        cur["note_conversation_id"] = str(conversation_id)
    if tokens:
        cur["note_tokens"] = int(tokens)
    _save_json(p, cur)
    return cur


def clear_handoff(cache_dir, lane_id):
    """Remove the ephemeral handoff for a lane. Returns True if removed."""
    if not lane_id or not _LANE_RE.match(lane_id):
        return False
    p = os.path.join(cache_dir, "handoff", f"{lane_id}.json")
    try:
        os.remove(p)
        return True
    except OSError:
        return False


def format_handoff_for_prompt(cache_dir, lane_id, current_cid=""):
    """Format a compact ephemeral handoff block for a new session or post-compaction turn.

    Skips injection if the handoff was written by the exact same active conversation and no
    compaction has occurred (caller clears `handoff_sent` on compaction / new session).
    """
    data = load_handoff(cache_dir, lane_id)
    if not data:
        return ""
    note = (data.get("note") or "").strip()
    auto = data.get("auto") if isinstance(data.get("auto"), dict) else {}
    # If the note is from the exact same conversation (not a fresh session), don't echo it back unnecessarily
    # unless caller explicitly asks (current_cid="" after compaction).
    if current_cid and not note and auto.get("conversation_id") == current_cid:
        return ""
    lines = []
    if note:
        ts = data.get("note_updated_at") or ""
        head = f"EPHEMERAL HANDOFF ({ts}) — temporary context from previous session (clear with `lane handoff clear {lane_id}` once superseded):"
        lines.append(head)
        lines.append(note[:900])
    elif auto:
        touched = auto.get("touched") or []
        prompts = auto.get("recent_prompts") or []
        if not touched and not prompts:
            return ""
        ts = auto.get("updated_at") or ""
        lines.append(f"AUTO HANDOFF ({ts}, from prior session):")
        if touched:
            lines.append("  Recent files: " + ", ".join(touched[:8]))
        if prompts:
            lines.append("  Recent asks: " + " | ".join(p[:90] for p in prompts[-3:]))
    return "\n".join(lines)


def format_tokens(n):
    n = int(n or 0)
    if n >= 1000:
        return f"{round(n / 1000)}k"
    return str(n)
