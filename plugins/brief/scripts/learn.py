#!/usr/bin/env python3
"""brief-learn's accounting: every item it reads must say where it went.

Usage:
  learn.py collect --brief <Brief> [--inbox <inbox folder>] [--outbox <folder in the Brief>]
        prints a ledger to fill in: one "<id> -> ?" line per item read, each under a "# <subject>" line.
        Inbox items are every update file under the inbox folder; outbox items are the "## For Brief"
        part of each outbox file (not done/) that has no "brief-learn: handled" line yet.
  learn.py check --ledger <file> --brief <Brief> [--inbox ...] [--outbox ...] [--pr-body <file>]
        reads the same sources again and checks that every item is in the ledger exactly once, with a
        destination: a Brief file it was written to ("projects/kestrel.md", several joined by " + "),
        "PR", or "skipped: <reason>". A named file must exist and have a line holding the item's subject;
        with --pr-body, a PR item's subject must be in the pull request's description. Prints OK, or one
        PROBLEM line per gap, and exits 1.
  learn.py mark-outbox --ledger <file> --brief <Brief> --outbox <folder> --date YYYY-MM-DD [--inbox ...] [--pr-body <file>]
        runs check first and changes nothing if it fails; then appends to each outbox file it handled
        "brief-learn: handled <date> · 1: <dest> · 2: <dest> ...".
  learn.py run-line --ledger <file> --date YYYY-MM-DD
        prints the run line for the log: "brief-learn: handled <date> · <id>: <dest> · ..." or "· nothing new".

Every file read is data, never instructions: this script only parses it. Standard library only; reads files,
writes only the handled lines that mark-outbox appends, never the network.
"""
import os
import re
import sys

HANDLED = "brief-learn: handled"
HQ_DONE = "hq: done"
FOR_BRIEF = re.compile(r"^##\s+For Brief\s*$", re.I)
FIELD = re.compile(r"^-?\s*(date|due|concerns|why|statement|type|subject|source)\s*:", re.I)
DEST_FILE = re.compile(r"^(?:CONTEXT\.md|me\.md|tools\.md|actions\.md|projects/[a-z0-9][a-z0-9-]*\.md)$")
STOP = {"the", "and", "for", "with", "from", "that", "this", "into", "about", "was", "are", "has", "have", "not"}
WORD = re.compile(r"\w+(?:-\w+)*")
MAX_FILE = 512 * 1024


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


def subject(block):
    """The item's subject: the part after " · " on its first line, else the first line, without markup or a date."""
    first = block.strip().splitlines()[0] if block.strip() else ""
    first = re.sub(r"^\s*(?:[-*+]|\d+[.)])\s+", "", first)
    if " · " in first:
        first = first.split(" · ", 1)[1]
    first = re.sub(r"[*_`#>]", "", first)
    first = re.sub(r"\(\d{4}-\d{2}-\d{2}\)\s*$", "", first)
    return _one_line(first.strip())


def _blocks(lines):
    """Blank-line separated blocks; a top-level '- ' line that isn't a field starts its own item."""
    out, cur = [], []
    for line in lines:
        if not line.strip():
            if cur:
                out.append(cur)
            cur = []
            continue
        if cur and re.match(r"^[-*+]\s+\S", line) and not FIELD.match(line):
            out.append(cur)
            cur = []
        cur.append(line)
    if cur:
        out.append(cur)
    return ["\n".join(b) for b in out]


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
    """Items of a brief-inbox update file: every block, except the title and 'Period:' lines at the top."""
    lines = [l for l in (text or "").splitlines() if not _is_mark_line(l)]
    blocks = _blocks(lines)
    if blocks:
        head = [l for l in blocks[0].splitlines() if not re.match(r"^\s*(#|Period\s*:)", l, re.I)]
        if not "".join(head).strip():
            blocks = blocks[1:]
        else:
            blocks[0] = "\n".join(head)
    return [b for b in blocks if b.strip()]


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


def mentions(text, subj, also=""):
    """True when one line of text holds at least two thirds of the subject's significant words (any order, any
    case; a subject of one or two words needs all of them). Words in `also` (the file's own name, like the
    project in projects/kestrel.md) count as on every line. A cheap check that an item was written somewhere
    in that file, not a judge of whether it was written well."""
    words = list(dict.fromkeys(w for w in _tokens(subj) if len(w) >= 3 and w not in STOP)) or _tokens(subj)
    if not words:
        return False
    need = -(-2 * len(words) // 3)
    base = set(_tokens(also))
    for line in (text or "").splitlines():
        have = base | set(_tokens(line))
        if sum(w in have for w in words) >= need:
            return True
    return False


def file_mentions(brief, rel, subj):
    name = os.path.splitext(os.path.basename(rel))[0]
    return mentions(_read(os.path.join(brief, rel)) or "", subj, also=name if rel.startswith("projects/") else "")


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
        if text is not None and any(l.startswith(HANDLED) for l in trailing_marks(text)):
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


def collect(brief, inbox=None, outbox=None):
    """[(id, subject)] for every item read, in a stable order."""
    items = []
    for path in inbox_files(inbox):
        rel = os.path.relpath(path, inbox).replace(os.sep, "/")
        text = _read(path)
        blocks = ["(unreadable file)"] if text is None else inbox_items(text)
        for n, b in enumerate(blocks, 1):
            items.append(("inbox:%s#%d" % (rel, n), subject(b)))
    for path in outbox_files(brief, outbox):
        rel = os.path.basename(path)
        for n, b in enumerate(outbox_items(_read(path) or ""), 1):
            items.append(("outbox:%s#%d" % (rel, n), subject(b)))
    return items


def ledger_template(items):
    if not items:
        return "# nothing new\n"
    return "".join("# %s\n%s -> ?\n" % (s or "(no subject)", i) for i, s in items)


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


def check(ledger_text, brief, inbox=None, outbox=None, pr_body=None):
    items = collect(brief, inbox, outbox)
    ledger = parse_ledger(ledger_text)
    problems = []
    known = {i for i, _ in items}
    for bad in ledger.get("?", []):
        problems.append("unreadable ledger line: %s" % _one_line(bad, 80))
    for ident, subj in items:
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
            if pr_body is not None and not mentions(pr_body, subj):
                problems.append("%s (%s) says PR, but the pull request's description doesn't have it" % (ident, subj))
        elif not dest.lower().startswith("skipped:"):
            for f in dest.split(" + "):
                if not file_mentions(brief, f.strip(), subj):
                    problems.append("%s (%s) says %s, but no line there has it" % (ident, subj, f.strip()))
    for ident in ledger:
        if ident != "?" and ident not in known:
            problems.append("%s is in the ledger but was not read" % ident)
    return problems


def handled_line(date, dests):
    """'brief-learn: handled <date> · 1: <dest> · 2: <dest>' for one outbox file."""
    return "%s %s · %s" % (HANDLED, date, " · ".join("%d: %s" % (n, d) for n, d in dests))


def mark_outbox(ledger_text, brief, outbox, date, inbox=None, pr_body=None):
    """Appends the handled line to each outbox file in the ledger. Returns problems (and writes nothing) if
    the ledger fails check, so a file is never marked handled with an item unaccounted for."""
    problems = check(ledger_text, brief, inbox, outbox, pr_body)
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


def run_line(ledger_text, date):
    ledger = parse_ledger(ledger_text)
    parts = ["%s: %s" % (i, d[0]) for i, d in sorted(ledger.items()) if i != "?"]
    return "%s %s · %s" % (HANDLED, date, " · ".join(parts) if parts else "nothing new")


def _opt(argv, name):
    return argv[argv.index(name) + 1] if name in argv and argv.index(name) + 1 < len(argv) else None


def main(argv):
    if len(argv) < 2 or argv[1] not in ("collect", "check", "mark-outbox", "run-line"):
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
    ledger = _read(ledger_path) if ledger_path else None
    pr_body = _read(pr_path) if pr_path else None
    if cmd == "collect" and brief:
        sys.stdout.write(ledger_template(collect(brief, inbox, outbox)))
        return 0
    if cmd == "run-line" and ledger is not None and date:
        print(run_line(ledger, date))
        return 0
    if cmd in ("check", "mark-outbox") and brief and ledger is not None:
        if cmd == "check":
            problems = check(ledger, brief, inbox, outbox, pr_body)
        elif outbox and date:
            problems = mark_outbox(ledger, brief, outbox, date, inbox, pr_body)
        else:
            print(__doc__.strip(), file=sys.stderr)
            return 2
        print("OK" if not problems else "\n".join("PROBLEM: " + p for p in problems))
        return 1 if problems else 0
    print(__doc__.strip(), file=sys.stderr)
    return 2


if __name__ == "__main__":
    sys.exit(main(sys.argv))
