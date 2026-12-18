"""Where everything is: the Python side of scripts/roots.sh (read that file's header first; the two must agree).

Imported by the guard and the board (with sys.dont_write_bytecode set, so the product never grows a __pycache__), and run
as a small command by the shell side:

  python3 -B roots.py refresh <product> <workspace>          rewrite the workspace's REPOLANE.md / LANE.md, migrate, record the version
  python3 -B roots.py make-workspace <product> <dir> [owner] an empty workspace layout (the guts of `lane init`, scripts/workspace.py)
  python3 -B roots.py paths [<start-dir>]                    the resolved roots and data paths, one `NAME=value` per line
  python3 -B roots.py lane-context <lane>                    what a session inside that lane is handed (LANE.md and its header)
  python3 -B roots.py words                                  stdin to stdout in the workspace's words (Roots.words)
"""
import os
import sys

# The data folders, by what they are called in a clone (and in every message, doc and rule): in a workspace each of them
# sits under .repolane/, and .cache/ is called cache/ there because nothing inside .repolane/ needs hiding.
DATA_DIRS = ("registry", "memory", "knowledge", "repos")


def find_workspace(start):
    """The nearest folder at or above `start` that holds a .repolane/ folder, or None."""
    try:
        d = os.path.realpath(start)
    except (OSError, ValueError):
        return None
    while True:
        if os.path.isdir(os.path.join(d, ".repolane")):
            return d
        up = os.path.dirname(d)
        if up == d:
            return None
        d = up


class Roots:
    """PRODUCT, AD and every data path, decided exactly as lane_resolve_roots in roots.sh decides them. Real paths."""

    def __init__(self, product_default, env=None, start=None):
        env = os.environ if env is None else env
        self.product = os.path.realpath(env.get("LANE_PRODUCT") or product_default)
        ad = env.get("LANE_WORKSPACE") or None
        if not ad and env.get("LANE_PRODUCT"):
            if start is None:
                try: start = os.getcwd()
                except OSError: start = None
            ad = find_workspace(start) if start else None
        self.ad = os.path.realpath(ad or self.product)
        self.workspace = os.path.isdir(os.path.join(self.ad, ".repolane"))
        self.mode = "workspace" if self.workspace else "clone"
        self.data = f"{self.ad}/.repolane" if self.workspace else self.ad
        self.registry = f"{self.data}/registry"
        self.lanes_dir = f"{self.registry}/lanes"
        self.repos = f"{self.data}/repos"
        self.memory = f"{self.data}/memory"
        self.knowledge = f"{self.data}/knowledge"
        self.cache = f"{self.data}/cache" if self.workspace else f"{self.ad}/.cache"
        self.config = f"{self.data}/config.yml" if self.workspace else f"{self.registry}/config.yml"
        self.env_sh = f"{self.data}/env.sh" if self.workspace else f"{self.product}/scripts/env.sh"
        self.lanes = f"{self.ad}/lanes"

    def logical(self, rel):
        """A path relative to AD, renamed to what it is called in a clone, so one set of rules judges both layouts:
        .repolane/memory/x -> memory/x, .repolane/cache/x -> .cache/x, .repolane/config.yml -> registry/config.yml.
        Anything else under .repolane/ (REPOLANE.md, LANE.md, env.sh, version) keeps its name and is the plane's own."""
        if not self.workspace or not (rel == ".repolane" or rel.startswith(".repolane/")):
            return rel
        inner = rel[len(".repolane/"):] if rel != ".repolane" else ""
        top, _, rest = inner.partition("/")
        if top in DATA_DIRS:
            return inner
        if top == "cache":
            return ".cache" + (f"/{rest}" if rest else "")
        if inner == "config.yml":
            return "registry/config.yml"
        return rel

    def _config_list(self, keys):
        """Parse a simple YAML list (block, unindented block, or inline) for any of `keys` in config.yml."""
        import re
        try:
            lines = open(self.config).read().splitlines()
        except OSError:
            return []
        pat = re.compile(r"^(?:" + "|".join(re.escape(k) for k in keys) + r"):\s*(.*)$")
        out, in_list = [], False
        def strip_comment(line):
            q = None
            for i, ch in enumerate(line):
                if q:
                    if ch == q: q = None
                elif ch in ("'", '"'): q = ch
                elif ch == "#" and (i == 0 or line[i - 1].isspace()): return line[:i].rstrip()
            return line.rstrip()
        def add(raw):
            v = raw.strip().strip("\"'")
            if v and v not in out: out.append(v)
        for line in lines:
            s = strip_comment(line)
            if not s.strip(): continue
            m = pat.match(s)
            if m:
                rest = m.group(1).strip()
                if rest.startswith("[") and rest.endswith("]"):
                    for item in rest[1:-1].split(","): add(item)
                    in_list = False
                elif rest and rest != "[":
                    add(rest); in_list = False
                else:
                    in_list = True
                continue
            if in_list:
                st = s.lstrip()
                if st.startswith("- "):
                    add(st[2:])
                elif st == "]":
                    in_list = False
                elif line[0].isspace():
                    for item in st.rstrip(",").split(","): add(item)
                else:
                    in_list = False
        return out

    def workspace_dirs(self):
        """Optional unmanaged folders allowed directly at the workspace root (workspace_dirs: or unmanaged_dirs: in config.yml)."""
        cached = getattr(self, "_workspace_dirs", None)
        if cached is not None: return cached
        reserved = {"", ".", "..", ".repolane", "lanes", ".agents", ".claude", ".git"}
        out = []
        for raw in self._config_list(("workspace_dirs", "unmanaged_dirs")):
            v = raw.strip("/")
            parts = v.split("/")
            if v and parts[0] not in reserved and ".." not in parts and not raw.startswith("/") and v not in out:
                out.append(v)
        self._workspace_dirs = tuple(out)
        return self._workspace_dirs

    def allow_read(self):
        """Optional extra read-only paths configured in config.yml (allow_read:), resolved to realpaths and filtered."""
        cached = getattr(self, "_allow_read", None)
        if cached is not None: return cached
        home = os.path.realpath(os.path.expanduser("~"))
        sys_dirs = ("/etc", "/proc", "/sys", "/dev", "/boot", "/root", "/System", "/private/etc", "/var/root")
        cred_dirs = (".ssh", ".aws", ".gnupg", ".kube", ".docker", ".azure", ".config", ".claude", ".claude.json",
                     ".gemini", ".cursor", ".netrc", ".npmrc", ".pypirc", ".git-credentials", ".gitconfig",
                     ".password-store", "Library/Keychains")
        def under(p, base):
            if sys.platform == "darwin": p, base = p.lower(), base.lower()
            return p == base or p.startswith(base + "/")
        out = []
        for raw in self._config_list(("allow_read",)):
            p = os.path.expanduser(raw)
            if not os.path.isabs(p): p = os.path.join(self.ad, p)
            rp = os.path.realpath(p)
            if not rp or rp == "/" or under(home, rp): continue
            if any(under(rp, d) for d in sys_dirs): continue
            if any(under(rp, f"{home}/{d}") for d in cred_dirs): continue
            if rp not in out: out.append(rp)
        self._allow_read = tuple(out)
        return self._allow_read

    def owner(self):
        """Who the workspace belongs to: owner: name: in the config file, or a neutral word."""
        import re
        try:
            with open(self.config) as fh:
                m = re.search(r"^owner:\s*$.*?^\s+name:\s*(.+?)\s*$", fh.read(), re.M | re.S)
            name = m.group(1).strip().strip("\"'") if m else ""
            return name if name and name != "YOUR NAME" else "the user"
        except OSError:
            return "the user"

    def lane_context(self, lane):
        """What a session inside lane `lane` is handed, by the hook after EnterWorktree and at SessionStart in the lane:
        who the owner is, where its file is, and LANE.md. The owner's name and the paths are filled in here, at run
        time, so the text files themselves never carry them."""
        try:
            with open(f"{self.data}/LANE.md") as fh: rules = fh.read()
        except OSError:
            try:
                with open(f"{self.product}/templates/LANE.md") as fh: rules = fh.read()
            except OSError:
                rules = ""
        head = (f"## Repolane: this session is in lane '{lane}'\n"
                f"Owner: {self.owner()} (the rules below and REPOLANE.md call them \"the owner\").\n"
                f"Lane folder: {self.lanes}/{lane}/  ·  lane file: {self.lanes_dir}/{lane}.md (read it; set its Goal with "
                f"`lane-memory goal \"<text>\"`, never Edit/Write).\n"
                f"The lane-* commands are on PATH next to `lane`; call them by name. If one is not found, the owner runs "
                f"`lane doctor` in a terminal: it says what to put on PATH.\n")
        return head + "\n" + rules.strip() + "\n"

    def rel(self, path):
        """A data path as a session should see it written: relative to the workspace (.repolane/memory in a workspace,
        memory in a clone)."""
        return os.path.relpath(path, self.ad)

    def command(self, script):
        """How a session runs one of the product's scripts: by the name the package puts on PATH in a workspace
        (lane-brief, `lane status` for status-all), by its relative scripts/ path in a clone."""
        if not self.workspace:
            return f"scripts/{script}"
        if script in SCRIPT_COMMANDS:
            return SCRIPT_COMMANDS[script]
        return script

    def words(self, text):
        """Repolane's own messages (the guard's refusals, the hooks' context, the menu) are written in a clone's words:
        scripts/lane-with, registry/…, memory/…, repos/…, "the control plane". In a workspace the same text is rewritten
        with the workspace's real paths (from this resolver, so they cannot drift from where the data is) and the
        commands by the name on PATH. Only a relative path at the start of a word is rewritten: an absolute one is
        already right. A clone's text is returned unchanged."""
        if not self.workspace or not text:
            return text
        import re
        start = r"(?<![\w./~$<>-])"
        prod = re.escape(self.product) + r"/scripts/"
        name = r"(lane-[\w*<>-]*[\w*>]|<name>|" + "|".join(re.escape(k) for k in SCRIPT_COMMANDS) + r")(?![\w/-]|\.\w)"
        text = re.sub(prod + name, lambda m: self.command(m.group(1)), text)
        text = re.sub(start + r"scripts/env\.sh", self.rel(self.env_sh), text)
        text = re.sub(start + r"scripts/local/", self.rel(self.data) + "/scripts/local/", text)
        text = re.sub(start + r"scripts/" + name, lambda m: self.command(m.group(1)), text)
        text = re.sub(start + r"registry/config\.yml", self.rel(self.config), text)
        text = re.sub(start + r"\.cache/", self.rel(self.cache) + "/", text)
        dirs = {"registry": self.registry, "memory": self.memory, "knowledge": self.knowledge, "repos": self.repos}
        text = re.sub(start + r"(registry|memory|knowledge|repos)/", lambda m: self.rel(dirs[m.group(1)]) + "/", text)
        # where the rules are, when the text means the rules (a repo's own CLAUDE.md is named otherwise)
        text = re.sub(r"(details in |see )CLAUDE\.md\b", lambda m: m.group(1) + self.rel(self.data) + "/REPOLANE.md", text)
        text = re.sub(r"\b([Cc])ontrol[ -]plane\b", lambda m: "Workspace" if m.group(1) == "C" else "workspace", text)
        return text

    def paths(self):
        return {"PRODUCT": self.product, "AD": self.ad, "LANE_MODE": self.mode, "DATA": self.data, "REGISTRY": self.registry,
                "LANES_DIR": self.lanes_dir, "REPOS": self.repos, "MEMORY_DIR": self.memory, "KNOWLEDGE_DIR": self.knowledge,
                "CACHE_DIR": self.cache, "CONFIG_FILE": self.config, "ENV_SH": self.env_sh, "LANES": self.lanes}


# the product's scripts that a workspace runs as a `lane <command>` (the rest are lane-* names on PATH, as they are)
SCRIPT_COMMANDS = {"sessions": "lane sessions", "status-all": "lane status", "branch-audit": "lane audit", "menu": "lane menu",
                   "lane-sync": "lane sync", "lane-rules": "lane rules", "lane-upgrade": "lane upgrade",
                   "hooks/guard-check": "lane doctor", "init": "lane init"}


# ------------------------------------------------------------------------------------------- the agent's own files
# Claude Code's hooks, status line, slash commands and CLAUDE.md are behind the adapter (scripts/agents/claude_setup.py).
# The names stay reachable here for what calls them.
_AGENT_SETUP = ("HOOK_EVENTS", "HOOK_PREFIX", "workspace_hooks", "WORKSPACE_ALLOW", "is_repolane_hook", "repolane_hooks",
                "merge_settings", "STATUSLINE_CMD", "is_repolane_statusline", "statusline_state", "set_statusline",
                "CLAUDE_KINDS", "CLAUDE_RECORD", "claude_files", "claude_files_state", "install_claude_files",
                "CLAUDE_IMPORT", "has_import", "add_import")


def _agents():
    sys.dont_write_bytecode = True   # the product is never written to, not even a __pycache__
    sys.path.insert(0, os.path.dirname(os.path.realpath(__file__)))
    try:
        import agents
        return agents
    finally:
        sys.path.pop(0)


def __getattr__(name):
    if name in _AGENT_SETUP:
        _agents()
        from agents import claude_setup
        return getattr(claude_setup, name)
    raise AttributeError(name)


# ------------------------------------------------------------------------------------ the rule files and migrations
RULE_FILES = ("REPOLANE.md", "LANE.md")


def product_version(product):
    try:
        with open(f"{product}/VERSION") as fh: return fh.read().strip() or "unknown"
    except OSError:
        return "unknown"


def _write(path, text):
    tmp = f"{os.path.dirname(path)}/.{os.path.basename(path)}.{os.getpid()}"
    with open(tmp, "w") as fh: fh.write(text)
    os.replace(tmp, path)   # a session reading it never sees half a file


# (applies(recorded, installed) -> bool, step(workspace)) pairs, run in order when the recorded version differs. A step changes the
# layout of the user's data; it may add and move, never overwrite or drop what the user wrote. None is needed yet.
MIGRATIONS = []


def rules_current(product, ad):
    """Are the workspace's rule files the installed version's, word for word? (what `lane doctor` checks)"""
    data = f"{ad}/.repolane"
    try:
        with open(f"{data}/version") as fh: have = fh.read().strip()
    except OSError:
        return False
    if have != product_version(product): return False
    for f in RULE_FILES:
        try:
            with open(f"{data}/{f}") as a, open(f"{product}/templates/{f}") as b:
                if a.read() != b.read(): return False
        except OSError:
            return False
    return True


def refresh(product, ad, force=False):
    """Bring a workspace's product-owned files up to the installed version: run the data migrations its recorded version
    needs, rewrite REPOLANE.md and LANE.md from the product's templates, then record the version. Everything else in the
    workspace is the user's and is left alone. Returns True when something was rewritten. `force` rewrites the rule files
    even at the same version (`lane doctor --fix`, after one was edited by hand)."""
    data = f"{ad}/.repolane"
    if not os.path.isdir(data): return False
    want = product_version(product)
    try:
        with open(f"{data}/version") as fh: have = fh.read().strip()
    except OSError:
        have = ""
    if force and rules_current(product, ad): return False
    if not force and have == want and all(os.path.isfile(f"{data}/{f}") for f in RULE_FILES): return False
    for applies, step in MIGRATIONS:
        if applies(have, want): step(ad)
    for f in RULE_FILES:
        with open(f"{product}/templates/{f}") as fh: _write(f"{data}/{f}", fh.read())
    for a in _agents_of(ad): a.refresh_workspace(product, ad)
    install_skills(product, ad)
    _write(f"{data}/version", want + "\n")
    return True


def install_skills(product, ad):
    """Repolane's skills in the workspace root, each agent's copy where it looks (agents/skills.py), kept out of git. Returns
    the labels of what was written."""
    from agents import skills
    ags = _agents_of(ad)
    skip = {la.name for la, _, _, _ in skills.shared_dir_collisions(ags, ad)}
    made = []
    for a in ags:
        if a.name in skip: continue
        written, _ = a.install_skills(product, ad)
        skills.exclude(ad, a, product)
        if written: made.append(f"{a.skills_dir}/ (Repolane's skills: {', '.join(written)})")
    return made


# ------------------------------------------------------------------------------------------- an empty workspace
def _agents_of(ad):
    """Claude Code's adapter, and the one this workspace opted in to, if any."""
    a = _agents()
    extra = a.configured(f"{ad}/.repolane/config.yml")
    return [a.get()] + ([a.get(extra)] if extra and extra != a.DEFAULT else [])


def _set_agent(ad, name):
    """The workspace's choice: one line in config.yml, which a session cannot write (the guard refuses it)."""
    import re
    p = f"{ad}/.repolane/config.yml"
    with open(p) as fh: text = fh.read()
    line = f"agent: {name}\n"
    text = re.sub(r"^agent:.*\n?", line, text, flags=re.M) if re.search(r"^agent:", text, re.M) else text + ("" if text.endswith("\n") or not text else "\n") + line
    _write(p, text)


def make_workspace(product, ad, owner="", agent=""):
    """Create the workspace layout in `ad` (made if missing), filling only what is absent: it is safe to run again over a
    workspace in use, and never overwrites the user's data. CLAUDE.md is the user's file: a small one is written when there
    is none, and an existing one is never edited here (`lane init` and `lane doctor --fix` ask before adding the import
    line). Returns the list of what was made, by its path in the workspace: empty when everything was already there."""
    ad = os.path.realpath(ad)
    data = f"{ad}/.repolane"
    made = []
    for d in (f"{data}/registry/lanes", f"{data}/memory", f"{data}/knowledge", f"{data}/repos", f"{data}/cache", f"{ad}/lanes"):
        if not os.path.isdir(d):
            os.makedirs(d, exist_ok=True); made.append(os.path.relpath(d, ad) + "/")

    def seed(path, text, label=""):
        if not os.path.exists(path): _write(path, text); made.append(os.path.relpath(path, ad) + label)

    def template(name):
        with open(f"{product}/templates/{name}") as fh: return fh.read()

    seed(f"{data}/config.yml", template("config.yml").replace("{{owner}}", owner or "YOUR NAME"))
    seed(f"{data}/registry/repos.yaml", "# Source of truth for what this workspace manages.\n"
                                        "# Add repos with:  lane add <git-url> [name]\n# status: active | archived\nrepos:\n")
    seed(f"{data}/memory/MEMORY.md", "# Memory Index — applies everywhere (per-repo memory lives in the subfolders)\n")
    try:
        with open(f"{product}/knowledge/preferences.md.example") as fh: seed(f"{data}/knowledge/preferences.md", fh.read())
    except OSError:
        pass
    seed(f"{data}/env.sh", template("env.sh"))
    if agent and agent != "claude": _set_agent(ad, agent)
    for a in _agents_of(ad): made += a.install_workspace(product, ad, seed)
    made += install_skills(product, ad)
    if refresh(product, ad):
        made.append(f".repolane/REPOLANE.md, .repolane/LANE.md (version {product_version(product)})")
    return made


def main(argv):
    cmd = argv[1] if len(argv) > 1 else ""
    if cmd == "refresh" and len(argv) == 4:
        refresh(os.path.realpath(argv[2]), os.path.realpath(argv[3])); return 0
    if cmd == "make-workspace" and len(argv) in (4, 5):
        make_workspace(os.path.realpath(argv[2]), argv[3], argv[4] if len(argv) == 5 else ""); print(os.path.realpath(argv[3])); return 0
    if cmd == "agent" and len(argv) == 2:
        here = os.path.dirname(os.path.dirname(os.path.realpath(__file__)))
        print(_agents().configured(Roots(here).config)); return 0
    if cmd == "workspace-dirs" and len(argv) == 2:
        here = os.path.dirname(os.path.dirname(os.path.realpath(__file__)))
        print(" ".join(Roots(here).workspace_dirs())); return 0
    if cmd == "lane-context" and len(argv) == 3:
        here = os.path.dirname(os.path.dirname(os.path.realpath(__file__)))
        sys.stdout.write(Roots(here).lane_context(argv[2])); return 0
    if cmd == "words" and len(argv) == 2:
        here = os.path.dirname(os.path.dirname(os.path.realpath(__file__)))
        r = Roots(here); text = r.words(sys.stdin.read())
        a = _agents()   # a hook says whose session it is; otherwise it is the person, and the workspace's choice
        sys.stdout.write(a.get(os.environ.get("LANE_HOOK_AGENT") or a.configured(r.config) or a.DEFAULT).say(text)); return 0
    if cmd == "paths" and len(argv) in (2, 3):
        here = os.path.dirname(os.path.dirname(os.path.realpath(__file__)))
        for k, v in Roots(here, start=argv[2] if len(argv) == 3 else None).paths().items(): print(f"{k}={v}")
        return 0
    sys.stderr.write(__doc__)
    return 2


if __name__ == "__main__":
    sys.exit(main(sys.argv))
