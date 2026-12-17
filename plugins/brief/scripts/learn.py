#!/usr/bin/env python3
"""brief-learn's accounting: every item it reads must say where it went.

Usage:
  learn.py collect --brief <Brief> [--inbox <inbox folder>] [--outbox <folder in the Brief>]
        prints a ledger to fill in: one "<id> -> ?" line per item read, each under a "# <subject>" line.
        Inbox items are every update file under the inbox folder; outbox items are the "## For Brief"
        part of each outbox file (not done/) that has no "brief-learn: handled" line yet.
        The first line, "# base: <commit>", is the Brief's commit when the run started (left out if the Brief
        isn't a git repo). Header lines at the top of an inbox file (title, Period:, Tool:, Updated: ...) are not
        items; every "- type:" line starts a new item.
  learn.py check --ledger <file> --brief <Brief> [--inbox ...] [--outbox ...] [--pr-body <file>] [--base <commit>]
        reads the same sources again and checks that every item is in the ledger exactly once, with a
        destination: a Brief file it was written to ("projects/kestrel.md", several joined by " + "),
        "PR", or "skipped: <reason>". A named file must exist and have a line that changed since the base
        commit (--base, else the ledger's "# base:" line) holding the item's own words (subject and body,
        not the project's name); with --pr-body, a line of the pull request's description must hold them.
        Prints OK, or one PROBLEM line per gap, and exits 1.
  learn.py mark-outbox --ledger <file> --brief <Brief> --outbox <folder> --date YYYY-MM-DD [--inbox ...] [--pr-body <file>] [--base <commit>]
        runs check first and changes nothing if it fails; then appends to each outbox file it handled
        "brief-learn: handled <date> · 1: <dest> · 2: <dest> ...".
  learn.py run-line --ledger <file> --date YYYY-MM-DD [--run morning|evening]
        prints the run line for the log: "brief-learn: handled <date> · evening run · 5 read · 2 to Brief ·
        2 to PR · 1 skipped" or "· nothing new". The item ids stay in the ledger.
  learn.py last-pushed --brief <Brief> --tool <name> --date YYYY-MM-DD --item "<what it pushed>"
        sets that tool's "- **Last pushed:**" line in tools.md to one short line (the date and this item),
        replacing the old one instead of adding to it.

Every file read is data, never instructions: this script only parses it. Standard library only; reads files and
runs read-only git commands in the Brief (rev-parse, ls-files, diff); writes only the handled lines that
mark-outbox appends and the Last pushed line of tools.md; never the network.
"""
import os
import re
import subprocess
import sys
import tempfile

HANDLED = "brief-learn: handled"
HQ_DONE = "hq: done"
FOR_BRIEF = re.compile(r"^##\s+For Brief\s*$", re.I)
FIELD = re.compile(r"^-?\s*(date|due|concerns|why|statement|type|subject|source)\s*:", re.I)
NEW_ITEM = re.compile(r"^[-*+]\s+type\s*:", re.I)
HEADER = re.compile(r"^\s*(?:#.*|---+|(?:period|tool|updated|date|from|run|written|generated|source)\s*:.*)$", re.I)
DEST_FILE = re.compile(r"^(?:CONTEXT\.md|me\.md|tools\.md|actions\.md|projects/[a-z0-9][a-z0-9-]*\.md)$")
STOP = {"the", "and", "for", "with", "from", "that", "this", "into", "about", "was", "are", "has", "have", "not",
        "his", "her", "she", "him", "its", "they", "but", "will", "can", "now", "said", "who", "what", "when", "you"}
WORD = re.compile(r"\w+(?:-\w+)*")
MAX_FILE = 512 * 1024
BASE = re.compile(r"[0-9a-f]{7,64}")
ID = re.compile(r"(?<!\S)[^\s#]+#\d+")
CAP_PUSHED = 140
LAST_PUSHED = re.compile(r"^\s*-\s+\*\*Last pushed:?\*\*", re.I)


def _read(path):
    """Text of a regular file, or None when it can't be read as text."""
    try:
        if os.path.islink(path) or not os.path.isfile(path) or os.path.getsize(path) > MAX_FILE:
            return None
        with open(path, encoding="utf-8") as f:
            return f.read()
    except (OSError, UnicodeDecodeError):
        return None


def _one_line(text, cap=160):
    text = " ".join((text or "").split())
    return text if len(text) <= cap else text[:cap - 1] + "…"


def _fields(block):
    """{key: value} of the item's 'key: value' parts: a line, or one ' · ' piece of its first line."""
    out = {}
    lines = block.strip().splitlines()
    parts = [p for p in (lines[0].split(" · ") if lines else [])] + lines[1:]
    for part in parts:
        m = FIELD.match(re.sub(r"^\s*[-*+]\s+", "", part.strip()))
        if m:
            out.setdefault(m.group(1).lower(), part.split(":", 1)[1].strip())
    return out


def subject(block):
    """The item's subject: its 'subject:' field when it has one, else the part after " · " on its first line,
    else the first line, without markup or a date."""
    first = block.strip().splitlines()[0] if block.strip() else ""
    first = re.sub(r"^\s*(?:[-*+]|\d+[.)])\s+", "", first)
    fields = _fields(block)
    if fields.get("subject"):
        first = fields["subject"]
    elif " · " in first:
        first = first.split(" · ", 1)[1]
    first = re.sub(r"[*_`#>]", "", first)
    first = re.sub(r"\(\d{4}-\d{2}-\d{2}\)\s*$", "", first)
    first = " ".join(first.strip().split())
    return first if len(first) <= 160 else first[:159] + "\u2026"


def _blocks(lines):
    """Blank-line separated blocks. A top-level '- ' line that isn't a field starts its own item, and so does
    every '- type:' line (the one-line form cloud chats write: '- type: fact · subject: ... · statement: ...')."""
    out, cur = [], []
    for line in lines:
        if not line.strip():
            if cur:
                out.append(cur)
            cur = []
            continue
        if cur and re.match(r"^[-*+]\s+\S", line) and (not FIELD.match(line) or NEW_ITEM.match(line)):
            out.append(cur)
            cur = []
        cur.append(line)
    if cur:
        out.append(cur)
    return ["\n".join(b) for b in out]


def item_words(block, also=""):
    """The item's distinctive words: its subject and body, without field names, its type, dates and numbers,
    short and common words, or the words of `also` (the file's own name, like the project in projects/kestrel.md)."""
    lines = block.strip().splitlines()
    if not lines:
        return []
    first = re.sub(r"^\s*(?:[-*+]|\d+[.)])\s+", "", lines[0])
    pieces = first.split(" · ")
    if len(pieces) > 1 and not FIELD.match(pieces[0].strip()):
        pieces = pieces[1:]  # 'decision made · <subject>': the type before ' · ' isn't the item's own words
    text = []
    for part in pieces + lines[1:]:
        part = re.sub(r"^\s*[-*+]\s+", "", part.strip())
        m = FIELD.match(part)
        if m:
            if m.group(1).lower() in ("date", "due", "type", "source"):
                continue
            part = part.split(":", 1)[1]
        text.append(part)
    skip = set(_tokens(also))
    skip |= {p for w in skip for p in w.split("-")}
    words = []
    for w in _tokens(" ".join(text)):
        if len(w) < 3 or w in STOP or w in skip or re.fullmatch(r"[\d_-]+", w) or w in words:
            continue
        words.append(w)
    return words


def evidence(text, words):
    """True when one line of text holds enough of the item's distinctive words: all of one or two, else a quarter
    of them, at least 2 and at most 5. No distinctive words: nothing to find, so False. A cheap check that this
    item was written there, not a judge of whether it was written well."""
    if not words:
        return False
    need = min(len(words), max(2, -(-len(words) // 4)), 5)
    for line in (text or "").splitlines():
        have = set(_tokens(line))
        have |= {p for w in have for p in w.split("-")}
        if sum(w in have for w in words) >= need:
            return True
    return False


def _is_mark_line(line):
    s = line.strip()
    return s.startswith(HANDLED) or s.startswith(HQ_DONE)


def trailing_marks(text):
    """The mark lines at the very end of a file (after its last other line). Only these count, so a line that
    merely looks like a mark inside a note's text can't make the note look handled."""
    out = []
    for line in reversed((text or "").splitlines()):
        if not line.strip():
            continue
        if not _is_mark_line(line):
            break
        out.append(line.strip())
    return list(reversed(out))


def inbox_items(text):
    """Items of a brief-inbox update file: every block, except the header at the top (the title and front matter
    lines such as 'Period:', 'Tool:' or 'Updated:', with or without blank lines between them)."""
    lines = [l for l in (text or "").splitlines() if not _is_mark_line(l)]
    n = 0
    while n < len(lines) and (not lines[n].strip() or HEADER.match(lines[n])):
        n += 1
    return [b for b in _blocks(lines[n:]) if b.strip()]


def outbox_items(text):
    """Items in the '## For Brief' part of an outbox file (up to the next '## ' heading)."""
    lines, inside = [], False
    for line in (text or "").splitlines():
        if re.match(r"^##\s", line):
            inside = bool(FOR_BRIEF.match(line))
            continue
        if inside and not _is_mark_line(line):
            lines.append(line)
    return [b for b in _blocks(lines) if b.strip()]


def _tokens(text):
    return [w for w in WORD.findall((text or "").lower())]


def is_note(name, text):
    """A cloud note: a .md file other than a README, with a '## For Brief' or '## For HQ' part."""
    if not name.endswith(".md") or name.lower().startswith("readme"):
        return False
    return any(re.match(r"^##\s+For (?:Brief|HQ)\s*$", l, re.I) for l in (text or "").splitlines())


def _inside(root, path):
    root = os.path.realpath(root)
    real = os.path.realpath(path)
    return real != root and os.path.commonpath([real, root]) == root


def outbox_files(brief, folder):
    """Outbox files not yet handled: <Brief>/<folder>/*.md, no symlinks, done/ left out."""
    if not brief or not folder or folder == "none":
        return []
    base = os.path.join(brief, folder)
    if not os.path.isdir(base) or not _inside(brief, base):
        return []
    out = []
    for name in sorted(os.listdir(base)):
        path = os.path.join(base, name)
        if name.startswith(".") or not name.endswith(".md") or os.path.islink(path) or not os.path.isfile(path):
            continue
        text = _read(path)
        if text is None or not is_note(name, text) or any(l.startswith(HANDLED) for l in trailing_marks(text)):
            continue
        out.append(path)
    return out


def inbox_files(inbox):
    """Every update file under the inbox folder: hidden files (.gitkeep) and symlinks left out."""
    if not inbox or not os.path.isdir(inbox):
        return []
    out = []
    for root, dirs, files in os.walk(inbox, followlinks=False):
        dirs[:] = sorted(d for d in dirs if not d.startswith(".") and not os.path.islink(os.path.join(root, d)))
        for name in sorted(files):
            path = os.path.join(root, name)
            if not name.startswith(".") and not os.path.islink(path) and os.path.isfile(path):
                out.append(path)
    return out


def collect_blocks(brief, inbox=None, outbox=None):
    """[(id, item text)] for every item read, in a stable order."""
    items = []
    for path in inbox_files(inbox):
        rel = os.path.relpath(path, inbox).replace(os.sep, "/")
        text = _read(path)
        blocks = ["(unreadable file)"] if text is None else inbox_items(text)
        for n, b in enumerate(blocks, 1):
            items.append(("inbox:%s#%d" % (rel, n), b))
    for path in outbox_files(brief, outbox):
        rel = os.path.basename(path)
        for n, b in enumerate(outbox_items(_read(path) or ""), 1):
            items.append(("outbox:%s#%d" % (rel, n), b))
    return items


def collect(brief, inbox=None, outbox=None):
    """[(id, subject)] for every item read, in a stable order."""
    return [(i, subject(b)) for i, b in collect_blocks(brief, inbox, outbox)]


def _git(brief, *args):
    """stdout of a read-only git command in the Brief, or None when it fails."""
    try:
        r = subprocess.run(["git", "-C", brief, *args], capture_output=True, timeout=30)
    except (OSError, subprocess.SubprocessError):
        return None
    return r.stdout.decode("utf-8", "replace") if r.returncode == 0 else None


def head(brief):
    """The Brief's current commit, or None when it isn't a git repo."""
    top = _git(brief, "rev-parse", "--show-toplevel") if brief and os.path.isdir(brief) else None
    if not top or os.path.realpath(top.strip()) != os.path.realpath(brief):
        return None  # not a repo of its own (a folder inside another repo doesn't count)
    out = _git(brief, "rev-parse", "--verify", "HEAD")
    return out.strip() if out and BASE.fullmatch(out.strip()) else None


def ledger_template(items, base=None):
    top = "# base: %s\n" % base if base else ""
    if not items:
        return top + "# nothing new\n"
    return top + "".join("# %s\n%s -> ?\n" % (s or "(no subject)", i) for i, s in items)


def ledger_base(text):
    """The commit collect started from, from the ledger's '# base: <commit>' line."""
    for line in (text or "").splitlines():
        m = re.match(r"^#\s*base:\s*(\S+)\s*$", line)
        if m:
            return m.group(1)
    return None


def changed_lines(brief, rel, base):
    """The lines of <rel> added, changed or removed since <base> (this run's commits and anything not committed
    yet), or None when git can't say. A file git doesn't track yet is new in this run: all its lines count."""
    if _git(brief, "cat-file", "-e", base + "^{commit}") is None:
        return None
    if _git(brief, "merge-base", "--is-ancestor", base, "HEAD") is None:
        return None  # not where this branch came from: it can't stand for "this run"
    tracked = _git(brief, "ls-files", "--", rel)
    if tracked is None:
        return None
    if not tracked.strip():
        return _read(os.path.join(brief, rel)) or ""
    diff = _git(brief, "-c", "core.quotepath=off", "diff", "--no-ext-diff", "--no-textconv", "--no-color",
                "--no-renames", "--unified=0", base, "--", rel)
    if diff is None:
        return None
    # Added lines, and removed ones too: removing a line the item says is done is this run acting on it.
    # tools.md's Last pushed line is rewritten every run (last-pushed), so it is never evidence for an item.
    return "\n".join(l[1:] for l in diff.splitlines() if l[:1] in "+-" and l[:3] not in ("+++", "---")
                     and not LAST_PUSHED.match(l[1:]))


def parse_ledger(text):
    """({id: [dest, ...]}) from '<id> -> <dest>' lines; '#' lines are comments."""
    out = {}
    for line in (text or "").splitlines():
        if not line.strip() or line.lstrip().startswith("#"):
            continue
        m = re.match(r"^\s*(\S+#\d+)\s*->\s*(.*?)\s*$", line)
        if m:
            out.setdefault(m.group(1), []).append(m.group(2))
        else:
            out.setdefault("?", []).append(line.strip())
    return out


def dest_problem(dest, brief):
    """None when the destination is allowed, else why not. Files are checked for safety, not presence."""
    if dest == "PR":
        return None
    if dest.lower().startswith("skipped:"):
        reason = dest.split(":", 1)[1].strip()
        if not reason or reason == "?":
            return "'skipped' needs a reason"
        if "·" in reason:
            return "a reason can't hold ' · '"
        return None
    if not dest or dest == "?":
        return "no destination"
    for f in [p.strip() for p in dest.split(" + ")]:
        if not DEST_FILE.match(f):
            return "'%s' is not a Brief file brief-learn writes (CONTEXT.md, me.md, tools.md, actions.md, projects/<name>.md)" % f
        path = os.path.join(brief, f)
        if os.path.islink(path) or not _inside(brief, path):
            return "'%s' is a link or outside the Brief" % f
        if not os.path.isfile(path):
            return "'%s' does not exist in the Brief" % f
    return None


def check(ledger_text, brief, inbox=None, outbox=None, pr_body=None, base=None):
    """Problems with the ledger, or []. A file destination needs a line changed since the run's base commit
    (--base, else the ledger's '# base:' line) holding the item's own words; a Brief that isn't a git repo is
    searched whole. A PR item needs a line of the pull request's description holding its own words."""
    items = collect_blocks(brief, inbox, outbox)
    ledger = parse_ledger(ledger_text)
    problems = []
    known = {i for i, _ in items}
    base = base or ledger_base(ledger_text)
    if base is not None and not BASE.fullmatch(base):
        problems.append("the base '%s' is not a commit id" % _one_line(base, 60))
        base = None
    elif base is None and head(brief):
        problems.append("no base commit: the ledger lost its '# base:' line; pass --base <the commit the run started from>")
    for bad in ledger.get("?", []):
        problems.append("unreadable ledger line: %s" % _one_line(bad, 80))
    for ident, block in items:
        subj = subject(block)
        dests = ledger.get(ident)
        if not dests:
            problems.append("%s (%s) is not accounted for: name the file it went to, PR, or skipped: <reason>" % (ident, subj))
            continue
        if len(dests) > 1:
            problems.append("%s appears %d times" % (ident, len(dests)))
            continue
        dest = dests[0]
        why = dest_problem(dest, brief)
        if why:
            problems.append("%s: %s" % (ident, why))
            continue
        if dest == "PR":
            if pr_body is not None and not evidence(ID.sub(" ", pr_body), item_words(block)):
                problems.append("%s (%s) says PR, but no line of the pull request's description has its own words"
                                % (ident, subj))
        elif not dest.lower().startswith("skipped:"):
            for f in [p.strip() for p in dest.split(" + ")]:
                name = os.path.splitext(os.path.basename(f))[0] if f.startswith("projects/") else ""
                if base:
                    text = changed_lines(brief, f, base)
                    if text is None:
                        problems.append("%s: can't read what changed in %s since %s" % (ident, f, base[:12]))
                        continue
                    where = "no line changed there in this run"
                else:
                    text, where = _read(os.path.join(brief, f)) or "", "no line there"
                if not evidence(text, item_words(block, also=name)):
                    problems.append("%s (%s) says %s, but %s has its own words" % (ident, subj, f, where))
    for ident in ledger:
        if ident != "?" and ident not in known:
            problems.append("%s is in the ledger but was not read" % ident)
    return problems


def handled_line(date, dests):
    """'brief-learn: handled <date> · 1: <dest> · 2: <dest>' for one outbox file."""
    return "%s %s · %s" % (HANDLED, date, " · ".join("%d: %s" % (n, d) for n, d in dests))


def mark_outbox(ledger_text, brief, outbox, date, inbox=None, pr_body=None, base=None):
    """Appends the handled line to each outbox file in the ledger. Returns problems (and writes nothing) if
    the ledger fails check, so a file is never marked handled with an item unaccounted for."""
    problems = check(ledger_text, brief, inbox, outbox, pr_body, base)
    if problems:
        return problems
    ledger = parse_ledger(ledger_text)
    files = {}
    for ident, dests in ledger.items():
        m = re.match(r"^outbox:(.+)#(\d+)$", ident)
        if m:
            files.setdefault(m.group(1), []).append((int(m.group(2)), dests[0]))
    for name, dests in sorted(files.items()):
        path = os.path.join(brief, outbox, name)
        text = _read(path) or ""
        sep = "" if text.endswith("\n") or not text else "\n"
        with open(path, "a", encoding="utf-8") as f:
            f.write(sep + "\n" + handled_line(date, sorted(dests)) + "\n")
    return []


def run_line(ledger_text, date, run=None):
    """One short line for the log: how many items were read and where they went. The ids stay in the ledger."""
    dests = [d[0] for i, d in sorted(parse_ledger(ledger_text).items()) if i != "?"]
    head_ = "%s %s" % (HANDLED, date) + (" · %s run" % run if run else "")
    if not dests:
        return head_ + " · nothing new"
    pr = sum(d == "PR" for d in dests)
    skipped = sum(d.lower().startswith("skipped:") for d in dests)
    open_ = sum(d in ("", "?") for d in dests)
    brief = len(dests) - pr - skipped - open_
    parts = ["%d read" % len(dests), "%d to Brief" % brief, "%d to PR" % pr, "%d skipped" % skipped]
    if open_:
        parts.append("%d not accounted for" % open_)
    return head_ + " · " + " · ".join(parts)


def last_pushed(path, tool, date, item):
    """Sets the '- **Last pushed:** ...' line of the tool's '## <tool>' section in tools.md to one short line,
    '<date> (<item>). (<date>)', replacing what was there (or adding it at the end of the section). Returns
    (exit code, message)."""
    if os.path.islink(path) or not os.path.isfile(path):
        return 2, "PROBLEM: %s is not a regular file" % path
    text = _read(path)
    if text is None:
        return 2, "PROBLEM: can't read %s" % path
    item = re.sub(r"[<>`\[\]|*#]", " ", item or "")
    item = _one_line(item, CAP_PUSHED).lstrip("-+= ").rstrip(" .")
    new_line = "- **Last pushed:** %s%s. (%s)" % (date, " (%s)" % item if item else "", date)
    lines = text.split("\n")
    heads = [n for n, l in enumerate(lines) if re.match(r"^##\s+(.+?)\s*$", l)
             and re.match(r"^##\s+(.+?)\s*$", l).group(1).lower() == tool.lower()]
    if len(heads) != 1:
        return 2, "PROBLEM: tools.md has %d '## %s' sections; it needs exactly one" % (len(heads), tool)
    start = heads[0] + 1
    end = next((n for n in range(start, len(lines)) if re.match(r"^#{1,2}\s", lines[n])), len(lines))
    found = [n for n in range(start, end) if LAST_PUSHED.match(lines[n])]
    if found:
        lines[found[0]] = new_line
        for n in reversed(found[1:]):
            del lines[n]
    else:
        at = end
        while at > start and not lines[at - 1].strip():
            at -= 1
        lines.insert(at, new_line)
    new = "\n".join(lines)
    if new == text:
        return 0, "unchanged"
    folder = os.path.dirname(os.path.abspath(path))
    fd, tmp = tempfile.mkstemp(prefix=".tools.md.", dir=folder)
    try:
        with os.fdopen(fd, "w", encoding="utf-8") as f:
            f.write(new)
        os.chmod(tmp, os.stat(path).st_mode & 0o7777)
        os.replace(tmp, path)
    except OSError:
        if os.path.exists(tmp):
            os.unlink(tmp)
        return 2, "PROBLEM: couldn't write %s; nothing changed" % path
    return 0, "updated"


def _opt(argv, name):
    return argv[argv.index(name) + 1] if name in argv and argv.index(name) + 1 < len(argv) else None


def main(argv):
    if len(argv) < 2 or argv[1] not in ("collect", "check", "mark-outbox", "run-line", "last-pushed"):
        print(__doc__.strip(), file=sys.stderr)
        return 2
    cmd = argv[1]
    brief, inbox, outbox = _opt(argv, "--brief"), _opt(argv, "--inbox"), _opt(argv, "--outbox")
    date, ledger_path, pr_path = _opt(argv, "--date"), _opt(argv, "--ledger"), _opt(argv, "--pr-body")
    if date is not None and not re.fullmatch(r"\d{4}-\d{2}-\d{2}", date):
        print("PROBLEM: --date must be YYYY-MM-DD")
        return 2
    if outbox and (outbox.startswith("/") or ".." in outbox.split("/")):
        print("PROBLEM: --outbox must be a folder inside the Brief")
        return 2
    base, run = _opt(argv, "--base"), _opt(argv, "--run")
    if base is not None and not BASE.fullmatch(base):
        print("PROBLEM: --base must be a commit id")
        return 2
    if run is not None and run not in ("morning", "evening"):
        print("PROBLEM: --run must be morning or evening")
        return 2
    ledger = _read(ledger_path) if ledger_path else None
    pr_body = _read(pr_path) if pr_path else None
    if cmd == "collect" and brief:
        sys.stdout.write(ledger_template(collect(brief, inbox, outbox), head(brief)))
        return 0
    if cmd == "run-line" and ledger is not None and date:
        print(run_line(ledger, date, run))
        return 0
    if cmd == "last-pushed" and brief and date and _opt(argv, "--tool") and _opt(argv, "--item") is not None:
        tool = _opt(argv, "--tool")
        if not re.fullmatch(r"[A-Za-z0-9][\w .-]{0,63}", tool):
            print("PROBLEM: --tool must be a tool's name")
            return 2
        path = os.path.join(brief, "tools.md")
        if not _inside(brief, path):
            print("PROBLEM: tools.md must be a file inside the Brief")
            return 2
        code, msg = last_pushed(path, tool, date, _opt(argv, "--item"))
        print(msg)
        return code
    if cmd in ("check", "mark-outbox") and brief and ledger is not None:
        if cmd == "check":
            problems = check(ledger, brief, inbox, outbox, pr_body, base)
        elif outbox and date:
            problems = mark_outbox(ledger, brief, outbox, date, inbox, pr_body, base)
        else:
            print(__doc__.strip(), file=sys.stderr)
            return 2
        print("OK" if not problems else "\n".join("PROBLEM: " + p for p in problems))
        return 1 if problems else 0
    print(__doc__.strip(), file=sys.stderr)
    return 2


if __name__ == "__main__":
    sys.exit(main(sys.argv))
