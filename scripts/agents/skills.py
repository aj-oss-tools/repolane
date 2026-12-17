"""Repolane's skills, in the open Agent Skills format: templates/skills/<name>/SKILL.md, written once and agent-neutral.

Each adapter installs them where its agent looks for a folder's skills (AgentAdapter.skills_dir), with the blanks filled in
from its phrases: what only that agent has (how a session gets into a lane, how a conversation is resumed). They go in the
workspace root and in each lane's root, the folders a session is started in; never in a worktree, which is the repo's own.

A skill folder is Repolane's when its SKILL.md says so in its frontmatter (metadata: written-by: repolane), or when it has none
yet. Only those are written, rewritten and removed; a skill of the same name without the mark (the user's, or a repo's) is
kept as it is. The guard refuses a session's writes to Repolane's (guard.py, skill_file_msg).
"""
import os
import re
import subprocess

TEMPLATES = "templates/skills"
MARK = "  written-by: repolane"
MARK_BLOCK = ("metadata:\n" + MARK + "\n"
              "  note: Repolane writes this skill and rewrites it when it is upgraded. Put a skill of your own under another name.\n")
_BLANK = re.compile(r"\{\{(\w+)\}\}")


def names(product):
    """The skills this version ships, by folder name."""
    d = f"{product}/{TEMPLATES}"
    try: found = sorted(os.listdir(d))
    except OSError: return []
    return [n for n in found if os.path.isfile(f"{d}/{n}/SKILL.md")]


def template(product, name):
    with open(f"{product}/{TEMPLATES}/{name}/SKILL.md", encoding="utf-8") as fh: return fh.read()


def frontmatter(text):
    """(the frontmatter's lines, the body), or (None, text) when the text does not start with one."""
    if not text.startswith("---\n"): return None, text
    end = text.find("\n---\n", 3)
    if end < 0: return None, text
    return text[4:end + 1].splitlines(), text[end + 5:]


def words(adapter):
    """What the blanks of a template are filled with, for this agent. A phrase is written as if for lane <id>, and the owner is
    named by their role: the rules call them that too."""
    out = {k: adapter.phrase(k, lane="<id>").replace("__OWNER__", "the owner") for k in adapter.phrases}
    out.update(agent=adapter.label, launch=adapter.launch, rules_file=adapter.rules_file)
    return out


def render(adapter, text):
    """A template, as this agent's copy: its blanks filled in and Repolane's mark in the frontmatter. A blank nobody fills is an
    error, never left in the text."""
    w = words(adapter)
    def fill(m):
        if m.group(1) not in w: raise ValueError(f"a skill template has a blank no adapter fills: {m.group(0)}")
        return w[m.group(1)]
    text = _BLANK.sub(fill, text)
    head, body = frontmatter(text)
    if head is None or any(l.startswith("metadata:") for l in head): raise ValueError("a skill template needs a frontmatter without metadata:")
    return "---\n" + "".join(l + "\n" for l in head) + MARK_BLOCK + "---\n" + body


def is_ours(path):
    """Is this SKILL.md Repolane's (or not there yet, so Repolane's to write)? A skill of the user's or a repo's is not."""
    try:
        with open(path, encoding="utf-8", errors="replace") as fh: head = fh.read(4096)
    except FileNotFoundError:
        return True
    except OSError:
        return False
    lines, _ = frontmatter(head)
    return bool(lines) and MARK in lines


def state(adapter, product, folder):
    """[(name, state)] for one folder, state one of:
      ours     the installed version's, word for word
      old      Repolane's, but not this version's text: a refresh rewrites it
      missing  not there: a refresh writes it
      mine     a skill of that name that is not Repolane's (the user's, or a repo's): kept
      retired  Repolane's, of a name this version no longer ships: a refresh removes it"""
    base, out = f"{folder}/{adapter.skills_dir}", []
    shipped = names(product)
    for n in shipped:
        p = f"{base}/{n}/SKILL.md"
        if not os.path.exists(p):
            # a folder of that name with other things in it and no SKILL.md is somebody else's, not a skill to fill in
            out.append((n, "missing" if not os.path.isdir(f"{base}/{n}") or not os.listdir(f"{base}/{n}") else "mine")); continue
        if not is_ours(p): out.append((n, "mine")); continue
        with open(p, encoding="utf-8", errors="replace") as fh: cur = fh.read()
        out.append((n, "ours" if cur == render(adapter, template(product, n)) else "old"))
    try: have = sorted(os.listdir(base))
    except OSError: have = []
    for n in have:
        if n not in shipped and os.path.isfile(f"{base}/{n}/SKILL.md") and is_ours(f"{base}/{n}/SKILL.md"): out.append((n, "retired"))
    return out


def _write(path, text):
    os.makedirs(os.path.dirname(path), exist_ok=True)
    tmp = f"{os.path.dirname(path)}/.{os.path.basename(path)}.{os.getpid()}"
    with open(tmp, "w", encoding="utf-8") as fh: fh.write(text)
    os.replace(tmp, path)   # an agent reading it never sees half a file


def install(adapter, product, folder):
    """Bring one folder's copies up to the installed version. Returns (written, kept): the names written or removed, and the
    names left alone because a skill of that name is not Repolane's."""
    if not adapter.skills_dir: return [], []
    base, written, kept = f"{folder}/{adapter.skills_dir}", [], []
    for n, st in state(adapter, product, folder):
        if st in ("missing", "old"):
            _write(f"{base}/{n}/SKILL.md", render(adapter, template(product, n))); written.append(n)
        elif st == "retired":
            os.remove(f"{base}/{n}/SKILL.md")
            try: os.rmdir(f"{base}/{n}")
            except OSError: pass
            written.append(n)
        elif st == "mine":
            kept.append(n)
    return written, kept


def exclude(folder, adapter, product):
    """In a folder that is a git repo of its own (a workspace made with --git): keep Repolane's skill folders out of git status,
    through info/exclude, one line per skill, so the user's own skills there can still be committed."""
    if not adapter.skills_dir or not os.path.exists(f"{folder}/.git"): return
    r = subprocess.run(["git", "-C", folder, "rev-parse", "--git-common-dir"], capture_output=True, text=True)
    gd = r.stdout.strip()
    if r.returncode or not gd: return
    ex = f"{os.path.join(folder, gd)}/info/exclude"
    os.makedirs(os.path.dirname(ex), exist_ok=True)
    try:
        with open(ex) as fh: raw = fh.read()
    except OSError:
        raw = ""
    have = raw.splitlines()
    ours = [n for n, st in state(adapter, product, folder) if st in ("ours", "old", "missing")]
    add = [f"/{adapter.skills_dir}/{n}/" for n in ours if f"/{adapter.skills_dir}/{n}/" not in have]
    if add:
        with open(ex, "a") as fh:
            if raw and not raw.endswith("\n"): fh.write("\n")
            fh.write("".join(x + "\n" for x in add))
