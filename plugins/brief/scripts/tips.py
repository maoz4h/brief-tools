#!/usr/bin/env python3
"""The guide's limits: which one tip may be offered now, and what was offered and answered before.

Usage (B is the Brief folder; HAVE is what this session can use, comma separated, words from options.py NEEDS):
  tips.py next --brief B --moment fits --have HAVE
        the options that are off, can work here and may be offered, each with when it is worth suggesting
  tips.py next --brief B --moment morning --have HAVE [--weekly]
        today's candidates for Morning: a new option, else the next step of the first weeks, else (--weekly)
        one weekly tip
  tips.py record --brief B --tip <id> --moment <fits|morning|news> --answer <offered|yes|no|later>
        writes one line to tips.md. "offered" is refused when a tip was already offered today
  tips.py seen --brief B --have HAVE      after Morning: remembers the tool versions whose new options were handled
  tips.py begin --brief B                 the end of onboarding: starts the first weeks' path
  tips.py stop | start --brief B          "stop the tips" and back
Also: --plugins <installed_plugins.json>, --config <tool>=<file> (as in options.py), --today YYYY-MM-DD,
--data <folder> (where tips.md lives; default: the plugin's data folder, see data_folder()).

`next` prints `none: <why>` or lines `<id> | <what> | <when it fits>`; the session offers at most one.
Ids: <tool>/<option name>, tool/<tool to add>, habit/<slug>, feature/<name>.
The limits live here, not in a prompt: one tip a day, only options whose needs are met and that are off, a "no" is
final unless the option changes, and nothing after "stop the tips". Everything is kept in tips.md in this plugin's
data folder on this computer, not in the Brief (any chat may write it, and only a chat working in the Brief may change
the Brief), and sent nowhere. Standard library only.
"""
import datetime
import hashlib
import json
import os
import re
import sys
import tempfile

sys.dont_write_bytecode = True
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import options  # noqa: E402
from tools_md import DEFAULT_PLUGINS, _read, clean, discover  # noqa: E402

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
FILE = "tips.md"
HEADER = """# Tips

What the guide offered me and what I said. It stays in this file. "stop the tips" ends them, "start the tips" brings them back.

"""
MOMENTS = ("fits", "morning", "news")
ANSWERS = ("offered", "yes", "no", "later")
AGAIN_DAYS = 14   # "later", or no answer: not before this many days
MAX_UNANSWERED = 2  # offered this many times with no answer: treated as a no
PATH_DAYS = 42    # the first weeks
WEEK = 6
ID = re.compile(r"[a-z0-9][a-z0-9-]*/[^\n|·]{1,60}")
LINE = re.compile(r"^- (\d{4}-\d{2}-\d{2}) · ([^\n·]+?) · (\S+) · (\w+) · (\w+)\s*$")


def data_folder(given=None):
    """Where tips.md lives: --data, else $CLAUDE_PLUGIN_DATA, else the plugin's data folder worked out from where this
    script is installed (<config>/plugins/cache/<marketplace>/<plugin>/<version>/ -> <config>/plugins/data/<plugin>-
    <marketplace>). None outside an install (a checkout): then the Brief folder, as before 0.12.1."""
    for value in (given, os.environ.get("CLAUDE_PLUGIN_DATA")):
        if value and not value.startswith("$"):
            return os.path.expanduser(value)
    m = re.match(r"^(.*)[/\\]plugins[/\\]cache[/\\]([^/\\]+)[/\\]([^/\\]+)[/\\][^/\\]+$", ROOT)
    return os.path.join(m.group(1), "plugins", "data", "%s-%s" % (m.group(3), m.group(2))) if m else None


class Tips:
    """tips.md, read. A line that isn't in the expected shape is kept as it is and ignored. A file that is there but
    can't be read raises: treating it as empty would forget every "no" and "stop the tips"."""

    def __init__(self, brief, data=None):
        self.path = os.path.join(data or brief, FILE)
        self.text = ""
        old = os.path.join(brief, FILE)
        # 0.12.0 kept tips.md in the Brief: read it once, so no "no" or "stop the tips" is lost. The next write puts
        # it in the data folder; the old file is left for the person to delete.
        source = self.path if os.path.lexists(self.path) or not data else old
        if os.path.lexists(source):
            if os.path.islink(source):
                raise OSError("tips.md is a symlink")
            with open(source, encoding="utf-8", newline="") as f:
                self.text = f.read()
        self.eol = "\r\n" if "\r\n" in self.text else "\n"
        self.off = bool(re.search(r"^Tips:\s*off\s*$", self.text, re.M | re.I))
        self.log = []
        for raw in self.text.splitlines():
            m = LINE.match(raw)
            day = _day(m.group(1)) if m else None
            if day and m.group(5) in ANSWERS:
                self.log.append((day,) + m.groups()[1:])
        m = re.search(r"^Path started:[ \t]*(\S+)", self.text, re.M)
        self.path_started = _day(m.group(1)) if m else None
        m = re.search(r"^Versions seen:[ \t]*([^\r\n]*)", self.text, re.M)
        self.versions = dict(p.split(" ", 1) for p in re.findall(r"[a-z0-9-]+ \d+\.\d+\.\d+", m.group(1))) if m else {}
        # What the feature news (the start hook) knows from before the guide existed. Onboarding with the guide
        # fills the same line with what it only taught, and starts the path: then it says nothing about a no.
        news = _read(os.path.join(brief, ".brief-tools.md"))
        m = re.search(r"^Features offered:[ \t]*([^\r\n]*)", news, re.M)
        self.told = {"brief/" + n.strip().lower() for n in m.group(1).split(",")} if m and not self.path_started else set()
        self.no_news = bool(re.search(r"^Feature news:[ \t]*stopped\b", news, re.M)) \
            and not re.search(r"^Tips:", self.text, re.M | re.I)

    def field(self, name, value):
        line = "%s: %s" % (name, value)
        pat = re.compile(r"^%s:[^\r\n]*" % re.escape(name), re.M)
        text = self.text or HEADER
        if pat.search(text):
            self.text = pat.sub(lambda _: line, text, count=1)
        else:
            m = re.search(r"^- ", text, re.M)
            at = m.start() if m else len(text)
            gap = "" if text[:at].endswith("\n") else "\n"
            gap = gap and self.eol
            self.text = text[:at] + gap + line + self.eol + (self.eol if m else "") + text[at:]

    def add(self, line):
        text = self.text or HEADER
        self.text = text + ("" if text.endswith("\n") else self.eol) + line + self.eol

    def save(self):
        if os.path.islink(self.path):
            raise OSError("tips.md is a symlink")
        os.makedirs(os.path.dirname(self.path), mode=0o700, exist_ok=True)
        fd, tmp = tempfile.mkstemp(prefix=".tips.", dir=os.path.dirname(self.path))
        with os.fdopen(fd, "w", encoding="utf-8", newline="") as f:
            f.write(self.text)
        os.chmod(tmp, os.stat(self.path).st_mode & 0o7777 if os.path.exists(self.path) else 0o644)
        os.replace(tmp, self.path)

    def offered_on(self, day):
        return any(d == day and a == "offered" for d, _, _, _, a in self.log)

    def allowed(self, tip, mark, today):
        """May this tip be offered (again)? `mark` changes when the option itself changes."""
        if tip.lower() in self.told:
            return False
        # The same thing under another name (feature/x, brief/x, habit/x): its answer counts here too.
        kin = [(d, a) for d, t, _, _, a in self.log if t.lower() != tip.lower() and same_thing(t) == same_thing(tip)]
        if any(a in ("yes", "no") or (today - d).days < AGAIN_DAYS for d, a in kin):
            return False
        mine = [(d, a) for d, t, k, _, a in self.log if t.lower() == tip.lower() and k == mark]
        if any(a in ("yes", "no") for _, a in mine):
            return False
        if not mine:
            return True
        if mine[-1][1] == "offered":  # no answer to the last offer
            trailing = 0
            for _, a in reversed(mine):
                if a != "offered":
                    break
                trailing += 1
            if trailing >= MAX_UNANSWERED:
                return False
        return (today - max(d for d, _ in mine)).days >= AGAIN_DAYS


def same_thing(tip):
    kind, _, name = tip.lower().partition("/")
    return name if kind in ("feature", "brief", "habit") else tip.lower()


def _day(raw):
    try:
        return datetime.date.fromisoformat(raw)
    except (TypeError, ValueError):
        return None


def _version(root):
    m = re.search(r'"version":\s*"(\d+\.\d+\.\d+)"', _read(os.path.join(root, ".claude-plugin", "plugin.json")))
    return m.group(1) if m else None


def _num(v):
    return tuple(int(x) for x in v.split("."))


def mark_of(*parts):
    return hashlib.sha256("|".join(parts).encode("utf-8")).hexdigest()[:8]


def option_mark(o):
    return mark_of(o["does"], ",".join(sorted(o["needs"])))


def table(text):
    """[(tool, what it does, matches when, where it runs)] from tools-map.md."""
    out = []
    for raw in text.splitlines():
        cells = [c.strip() for c in raw.strip().strip("|").split("|")]
        if raw.startswith("|") and len(cells) == 6 and re.fullmatch(r"[a-z0-9][a-z0-9-]*", cells[0]):
            out.append((cells[0], cells[2], cells[1], cells[3]))
    return out


def habits(text):
    """[(slug, when, tip)] from habits.md: `- <slug> · <when it fits> · <the tip>`."""
    out = []
    for raw in text.splitlines():
        m = re.match(r"^- ([a-z0-9-]+) · ([^·]+) · (.+)$", raw)
        if m:
            out.append(tuple(p.strip() for p in m.groups()))
    return out


class World:
    """What is installed, what is off, and what this session has."""

    def __init__(self, brief, plugins_text, have, given):
        self.installed = {name: root for name, root, _ in discover(plugins_text)[0]}
        self.versions = {n: _version(r) for n, r in self.installed.items()}
        self.have = set(have) | {"plugin:" + n for n in self.installed}
        self.off, self.on, self.unknown = [], set(), []
        for tool, _, opts in options.collect(brief, plugins_text, given):
            self.off += [(tool, o) for o, st in opts if st == "off"]
            self.unknown += [(tool, o) for o, st in opts if st == "unknown"]
            self.on |= {(tool, o["name"].lower()) for o, st in opts if st == "on"}

    def can(self, tool, o):
        """Everything it needs is here, and the option of the same tool it builds on is already on."""
        return all((tool, n[7:].lower()) in self.on if n.startswith("option:") else n in self.have for n in o["needs"])

    def marks(self):
        """{tip id, lowercase: mark} for every tip that exists now."""
        out = {("%s/%s" % (t, o["name"])).lower(): option_mark(o) for t, o in self.off}
        out.update({"tool/" + n: "tool" for n, _, _, _ in table(_read(os.path.join(ROOT, "tools-map.md")))})
        out.update({"habit/" + s: mark_of(tip) for s, _, tip in habits(_read(os.path.join(ROOT, "habits.md")))})
        out.update({"feature/" + n: "feature" for n in
                    re.findall(r"^- ([a-z0-9-]+) ·", _read(os.path.join(ROOT, "features.md")), re.M)})
        return out


def new_options(tips, world, today):
    """Options that came in a version newer than the one last seen. A tool seen for the first time has none."""
    out = []
    for tool, o in world.off:
        seen = tips.versions.get(tool)
        if seen and _num(o["since"]) > _num(seen) and world.can(tool, o) \
                and tips.allowed("%s/%s" % (tool, o["name"]), option_mark(o), today):
            out.append((tool, o))
    return out


def blocked(brief, tips, today, moment):
    if tips.off:
        return "the tips are stopped"
    if moment == "morning" and tips.no_news:
        return "they said no to feature news twice, and never turned the tips on"
    if re.search(r"Setup: at step|Next lesson: [0-9]", _read(os.path.join(brief, ".onboarding.md"))):
        return "onboarding is still running"
    if tips.offered_on(today):
        return "one tip was already offered today"
    return None


def candidates(tips, world, today, moment, weekly=False):
    def usable():
        return [("%s/%s" % (t, o["name"]), o["does"], o["fits"]) for t, o in world.off
                if world.can(t, o) and tips.allowed("%s/%s" % (t, o["name"]), option_mark(o), today)]

    def addable():
        return [("tool/" + n, "%s (runs %s)" % (does, runs), when)
                for n, does, when, runs in table(_read(os.path.join(ROOT, "tools-map.md")))
                if n not in world.installed and tips.allowed("tool/" + n, "tool", today)]

    def better_use():
        return [("habit/" + s, tip, when) for s, when, tip in habits(_read(os.path.join(ROOT, "habits.md")))
                if tips.allowed("habit/" + s, mark_of(tip), today)]

    if moment == "fits":
        return usable() + better_use()
    new = [("%s/%s" % (t, o["name"]), "new: " + o["does"], o["fits"]) for t, o in new_options(tips, world, today)]
    if tips.path_started and 0 <= (today - tips.path_started).days <= PATH_DAYS:
        # Tools and options in turn, so the first weeks aren't five options of one tool.
        a, b, mixed = addable(), usable(), []
        for i in range(max(len(a), len(b))):
            mixed += a[i:i + 1] + b[i:i + 1]
        return new + mixed
    if weekly and not any(m == "morning" and a == "offered" and (today - d).days <= WEEK
                          for d, _, _, m, a in tips.log):
        return new + better_use() + usable()
    return new


def main(argv):
    opts, args, given, i = {}, [], {}, 1
    while i < len(argv):
        a = argv[i]
        if a == "--weekly":
            opts[a] = True
        elif a.startswith("--"):
            if i + 1 >= len(argv) or a not in ("--brief", "--moment", "--have", "--tip", "--answer", "--plugins",
                                               "--config", "--today", "--data"):
                print("PROBLEM: don't know %s" % clean(a, 30))
                return 2
            i += 1
            if a == "--config":
                tool, _, path = argv[i].partition("=")
                given[tool] = path
            else:
                opts[a] = argv[i]
        else:
            args.append(a)
        i += 1
    brief = os.path.expanduser(opts.get("--brief", ""))
    today = _day(opts["--today"]) if "--today" in opts else datetime.date.today()
    if len(args) != 1 or args[0] not in ("next", "record", "seen", "begin", "stop", "start") or not today:
        print(__doc__.strip(), file=sys.stderr)
        return 2
    if not brief or not os.path.isfile(os.path.join(brief, "CONTEXT.md")):
        print("PROBLEM: no Brief folder there")
        return 2
    try:
        tips, cmd = Tips(brief, data_folder(opts.get("--data"))), args[0]
    except (OSError, UnicodeDecodeError):
        print("PROBLEM: can't read tips.md, so no tips; nothing changed. Fix or move the file")
        return 2
    have = [h.strip() for h in opts.get("--have", "").split(",") if h.strip()]
    if set(have) - set(options.NEEDS):
        print("PROBLEM: --have takes only: %s" % ", ".join(sorted(options.NEEDS)))
        return 2
    try:
        if cmd in ("stop", "start"):
            tips.field("Tips", "off" if cmd == "stop" else "on")
            tips.save()
            print("tips are %s" % ("off" if cmd == "stop" else "on"))
            return 0
        if cmd == "begin":
            if not tips.path_started:
                tips.field("Path started", today.isoformat())
                tips.save()
            print("the first weeks' path is on")
            return 0
        world = World(brief, _read(opts.get("--plugins", DEFAULT_PLUGINS)), have, given)
        moment = opts.get("--moment")
        if cmd == "next":
            if moment not in ("fits", "morning"):
                print("PROBLEM: --moment is fits or morning")
                return 2
            why = blocked(brief, tips, today, moment)
            found = [] if why else candidates(tips, world, today, moment, opts.get("--weekly", False))
            if not found:
                print("none: %s" % (why or "nothing fits the limits now"))
                return 0
            first = {}
            for p in found:  # a new option is also one that is off: once, as new
                first.setdefault(p[0], p)
            print("\n".join(" | ".join(p) for p in first.values()))
            return 0
        if cmd == "seen":
            waiting = {t for t, _ in new_options(tips, world, today)}
            now = dict(tips.versions)  # a tool that can't be seen today keeps what was known
            now.update({n: v for n, v in world.versions.items() if v})
            # Its settings weren't given or found this time, so its news can't be judged yet.
            waiting |= {t for t, o in world.unknown if t in tips.versions and _num(o["since"]) > _num(tips.versions[t])}
            for n in waiting:  # still has a new option to mention, another day
                now[n] = tips.versions[n]
            if now != tips.versions:
                tips.field("Versions seen", ", ".join("%s %s" % p for p in sorted(now.items())))
                tips.save()
            print("ok")
            return 0
        tip, answer = opts.get("--tip", ""), opts.get("--answer")
        if answer not in ANSWERS or moment not in MOMENTS or not ID.fullmatch(tip):
            print("PROBLEM: record needs --tip <tool>/<name>, --moment %s and --answer %s"
                  % ("|".join(MOMENTS), "|".join(ANSWERS)))
            return 2
        if answer == "offered":
            why = blocked(brief, tips, today, moment)
            mark = world.marks().get(tip.lower())
            if not why and not mark:
                why = "there is no such tip, or it is already on"
            if not why and not tips.allowed(tip, mark, today):
                why = "it was already answered, or offered too recently"
            if why:
                print("PROBLEM: don't offer it: %s" % why)
                return 2
        else:  # the answer belongs to the last offer, even if the option was turned on meanwhile
            mine = [k for _, t, k, _, a in tips.log if t.lower() == tip.lower() and a == "offered"]
            if not mine:
                print("PROBLEM: it was never offered, so there is no answer to record")
                return 2
            mark = mine[-1]
        tips.add("- %s · %s · %s · %s · %s" % (today, tip, mark, moment, answer))
        tips.save()
        print("recorded")
        return 0
    except OSError as err:
        print("PROBLEM: can't write tips.md: %s" % err)
        return 2


if __name__ == "__main__":
    sys.exit(main(sys.argv))
