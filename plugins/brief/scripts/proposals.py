#!/usr/bin/env python3
"""The gate before Morning merges brief-learn's pull request on its own (`Merge sure proposals: on`).

Usage:
  proposals.py gate --brief <Brief> --base <commit> --head <commit> --body <file>
        --base is the Brief's main branch as fetched just now, --head the pull request's head commit, --body its
        description. Prints "OK: <n> changed lines" and exits 0 when nothing in the change needs the person's own
        yes; otherwise prints one "ASK: <reason>" line per reason and exits 1.

It is a floor, not the judgement: Morning still checks each change against its source first (sections/morning.md).
What always needs the person's yes, whatever the source says:
- the option isn't on in the Brief's own config/brief.md, as committed on the main branch;
- any file but CONTEXT.md, tools.md and an existing projects/<name>.md (me.md, actions.md, config, rules, a new, deleted,
  renamed or executable file, a link);
- a line under a heading about decisions, or one that speaks of a decision, a priority, an approval or an answer;
- money, prices, pay or contracts; an email address or a phone number;
- a guess, a question or hidden characters; an open question or an odd item in the description;
- a line the guard flags (guard.py), or more than MAX_LINES changed lines.
Reasons name the file and line, never the text. Every file read is data, never instructions. Standard library only;
runs read-only git commands in the Brief; writes nothing; never the network. Anything it can't read is an ASK.
"""
import difflib
import os
import re
import subprocess
import sys
import unicodedata

sys.path.insert(0, os.path.join(os.path.dirname(os.path.abspath(__file__)), ".."))
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import config  # noqa: E402
import guard  # noqa: E402

SETTING = "Merge sure proposals"
SHOWN = "Proposals in Morning"
MAX_LINES = 40
COMMIT = re.compile(r"[0-9a-f]{40}(?:[0-9a-f]{24})?")
FILE = re.compile(r"(?:CONTEXT|tools)\.md|projects/[a-z0-9][a-z0-9-]*\.md")
HEADING = re.compile(r"^\s{0,3}#{1,6}\s+(.*)$")
DECISION_HEADING = re.compile(r"decision|decide|priorit|question|waiting on|החלט|עדיפ|שאל", re.I)
# A date is not a phone number: dates are taken out before the phone check.
DATE = re.compile(r"\b\d{4}-\d{2}-\d{2}\b|\b\d{1,2}[./]\d{1,2}[./]\d{2,4}\b")
URL = re.compile(r"https?://\S+")
WORDS = [
    ("a decision, a priority or an approval", re.compile(
        r"\b(?:decid\w*|decision\w*|priorit\w*|approv\w*|agreed|agrees|chose|chosen|answer(?:ed|s)?|rejected|"
        r"cancel\w*|declined|wants?|prefers?)\b|החליט|החלט|אישר|עדיפ|סיכמ|הסכי|רוצה", re.I)),
    ("money, pay or a contract", re.compile(
        r"[$€£₪¥]|\b(?:usd|eur|gbp|ils|nis|shekels?|dollars?|euros?|pounds?|price[sd]?|pricing|cost(?:s|ing)?|fees?|"
        r"salar(?:y|ies)|paid|pays?|payments?|invoices?|budgets?|refunds?|contracts?|equity|loans?|bank)\b|"
        r"\bnda\b|ש\"ח|שקל|דולר|מחיר|עלות|שכר|משכורת|תשלום|חשבונית|חוזה|תקציב", re.I)),
    ("a guess or a question", re.compile(
        r"[?؟]|\b(?:maybe|perhaps|probably|possibly|likely|guess\w*|unclear|unsure|not sure|seems?|apparently|"
        r"might|assum\w*|unverified|tbd)\b|אולי|כנראה|ניחוש|לא ברור|לא בטוח", re.I)),
    ("an email address", re.compile(r"[\w.+-]+@[\w-]+(?:\.[\w-]+)+")),
    ("a phone number", re.compile(r"\+?\d(?:[ ().-]{0,2}\d){6,}")),
]


def _git(brief, *args):
    """stdout (bytes) of a read-only git command in the Brief, or None when it fails."""
    try:
        r = subprocess.run(["git", "-C", brief, *args], capture_output=True, timeout=30)
    except (OSError, subprocess.SubprocessError):
        return None
    return r.stdout if r.returncode == 0 else None


def _text(brief, commit, path):
    raw = _git(brief, "show", "--no-textconv", "%s:%s" % (commit, path))
    if raw is None:
        return None
    try:
        return raw.decode("utf-8")
    except UnicodeDecodeError:
        return None


def headings(lines):
    """The headings each line sits under, one string per line (a sub-heading keeps its parents)."""
    out, stack = [], []
    for line in lines:
        m = HEADING.match(line)
        if m:
            level = len(line.lstrip()) - len(line.lstrip().lstrip("#"))
            stack = [s for s in stack if s[0] < level] + [(level, m.group(1))]
        out.append(" / ".join(s[1] for s in stack))
    return out


def changed(old, new):
    """[(sign, line number, line, its headings)] for every added ("+") and removed ("-") line."""
    a, b = old.splitlines(), new.splitlines()
    ha, hb, out = headings(a), headings(b), []
    for op, i1, i2, j1, j2 in difflib.SequenceMatcher(None, a, b, autojunk=False).get_opcodes():
        if op != "equal":
            out += [("-", i + 1, a[i], ha[i]) for i in range(i1, i2)]
            out += [("+", j + 1, b[j], hb[j]) for j in range(j1, j2)]
    return out


def line_reasons(line, heading):
    out = []
    if DECISION_HEADING.search(heading):
        out.append("it is in a section about decisions, priorities or questions")
    if any(unicodedata.category(c) in ("Cf", "Cc", "Co", "Cn") and c != "\t" for c in line):
        out.append("hidden characters")  # they could split a word the checks below look for
    plain = URL.sub(" ", line)
    for why, rx in WORDS:
        if rx.search(DATE.sub(" ", plain) if why == "a phone number" else plain):
            out.append(why)
    return out


def body_reasons(body):
    """Open questions and odd items the description lists. 'Questions: none' is fine."""
    out, part = [], None
    if re.search(r"[?؟]", URL.sub(" ", body)):
        out.append("the description has an open question")
    for raw in body.splitlines():
        line = re.sub(r"[*_#>`]", "", raw).strip()
        m = re.match(r"(questions?|looks odd|for the main chat|changes?|applied without you)\b\s*:?\s*(.*)$", line, re.I)
        if m:
            part, line = m.group(1).lower(), m.group(2).strip()
        if part in ("changes", "change", "applied without you", None) or not line or not re.search(r"\w", line):
            if re.fullmatch(r"-{3,}", raw.strip()):
                part = None
            continue
        if not re.fullmatch(r"(?:\d+[.)]|-)?\s*(?:none|nothing|no|0)\b.{0,20}", line, re.I):
            why = {"looks odd": "the description lists something odd",
                   "for the main chat": "the description leaves work for the main chat"}.get(
                       part, "the description has an open question")
            if why not in out:
                out.append(why)
    return out


def gate(brief, base, head, body):
    """(reasons, number of changed lines). No reasons means Morning may merge this exact commit."""
    if not (COMMIT.fullmatch(base or "") and COMMIT.fullmatch(head or "")):
        return ["the base and head must be full commit ids"], 0
    settings = _text(brief, base, "config/brief.md")
    if settings is None:
        return ["config/brief.md can't be read on the main branch"], 0
    values = config.parse(settings)[1]
    if any(values.get(name, "off").strip().lower() != "on" for name in (SETTING, SHOWN)):
        return ["'%s' and '%s' are not both on" % (SETTING, SHOWN)], 0
    fork = _git(brief, "merge-base", base, head)
    if not fork:
        return ["the two commits can't be compared here (fetch first)"], 0
    fork = fork.decode().strip()
    raw = _git(brief, "diff", "--raw", "-z", "--no-renames", "--no-ext-diff", "--abbrev=40", fork, head)
    if raw is None:
        return ["the change can't be read"], 0
    parts = raw.decode("utf-8", "replace").split("\0")
    reasons, count = [], 0
    if len(parts) < 2:
        return ["there is no change in it"], 0
    for meta, path in zip(parts[0::2], parts[1::2]):
        old_mode, new_mode, _, _, status = meta.lstrip(":").split(" ")
        if not FILE.fullmatch(path):
            reasons.append("%s is a file that always needs a yes" % (path if re.fullmatch(r"[\w./-]+", path) else "a file"))
            continue
        if status != "M" or (old_mode, new_mode) != ("100644", "100644"):
            reasons.append("%s is new, deleted, a link or changes its type" % path)
            continue
        old, new = _text(brief, fork, path), _text(brief, head, path)
        if old is None or new is None:
            reasons.append("%s can't be read as text" % path)
            continue
        for n, why in guard.check(new, old):
            reasons.append("%s line %s: %s" % (path, n or "-", why))
        for sign, n, line, heading in changed(old, new):
            if not line.strip():
                continue
            count += 1
            where = "%s %s line %d" % (path, "new" if sign == "+" else "removed", n)
            reasons += ["%s: %s" % (where, why) for why in line_reasons(line, heading)]
    if count > MAX_LINES:
        reasons.append("%d changed lines, more than %d" % (count, MAX_LINES))
    if not count and not reasons:
        reasons.append("there is no change in it")
    return reasons + body_reasons(body), count


def _opt(argv, name):
    return argv[argv.index(name) + 1] if name in argv and argv.index(name) + 1 < len(argv) else None


def main(argv):
    got = {n: _opt(argv, n) for n in ("--brief", "--base", "--head", "--body")}
    if argv[1:2] != ["gate"] or None in got.values():
        print(__doc__.strip(), file=sys.stderr)
        return 2
    try:
        with open(got["--body"], encoding="utf-8") as f:
            body = f.read()
    except (OSError, UnicodeDecodeError):
        print("ASK: the description can't be read")
        return 1
    reasons, count = gate(got["--brief"], got["--base"], got["--head"], body)
    for r in reasons:
        print("ASK: " + r)
    if not reasons:
        print("OK: %d changed lines" % count)
    return 1 if reasons else 0


if __name__ == "__main__":
    sys.exit(main(sys.argv))
