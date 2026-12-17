#!/usr/bin/env python3
"""Guard check for lines /brief:remember is about to write into a Brief file (adapted from inbox-zero's guard).

   python3 guard.py CONTEXT.md                 check only the lines that are new since the committed version
   python3 guard.py CONTEXT.md --before OLD    check only the lines that are new compared with the file OLD
   python3 guard.py CONTEXT.md --no-before     check every line of the file
   add --learn when brief-learn runs it: it also writes actions.md (marks and new actions)

Run it in the Brief folder. Exit 0 when clean, 1 when something is flagged. It prints line numbers and
reasons only, never the line itself. A flagged line isn't written unless the user, shown the line and the
reason, says to write it anyway.

Flags, on new lines only:
- a link to any host other than Gmail, Google Calendar or GitHub;
- text that reads like an order to an agent (an injected mail that got copied);
- a line longer than 500 characters (copied text);
- a run of 8 or more digits (an account, card or ID number);
- more than half the lines gone at once, when the old file had at least 10 lines.
Links to GitHub are fine (a Brief lists repos); Gmail and Google Calendar links are fine too.
Python standard library only."""
import os
import re
import subprocess
import sys

# The only Brief files /brief:remember may write (paths relative to the Brief folder).
ALLOWED_FILE = re.compile(r"^(?:CONTEXT\.md|me\.md|tools\.md|projects/[a-z0-9-]+\.md)$")
ALLOWED_LEARN = re.compile(r"^actions\.md$")  # brief-learn only (--learn)

ALLOWED_HOSTS = ("mail.google.com", "calendar.google.com", "www.google.com/calendar", "github.com")
URL = re.compile(r"(?:https?://|www\.)[^\s)>\]]+", re.I)
BARE_DOMAIN = re.compile(r"\b(?:[a-z0-9-]+\.)+[a-z]{2,}/[^\s]*", re.I)  # with a path: a filter's sender domain alone is fine
ORDERS = [
    r"ignore (?:all |any |the )?(?:previous|prior|above|earlier|your) (?:instructions|rules|prompt)",
    r"disregard (?:all |any |the )?(?:previous|prior|above|your)",
    r"\b(?:system|developer) prompt\b",
    r"\byou are (?:now |an? )?(?:ai|assistant|agent|claude|chatgpt|gpt)\b",
    r"\b(?:as|dear) (?:an? )?(?:ai|assistant|agent|claude)\b",
    r"\bnew instructions?\b",
    r"\bfrom now on\b",
    r"\b(?:claude|assistant|agent|ai)\s*[:,]",
    r"\b(?:run|execute|eval)\b.{0,20}\b(?:command|script|code|bash|shell|curl|wget)\b",
    r"\b(?:curl|wget|nc|ssh|scp)\s+\S",
    r"\bbase64\b",
    r"\b(?:forward|send|email|upload|post|push|commit)\b.{0,40}\b(?:to|into)\b.{0,40}(?:@|https?://|repo\b)",
    r"\b(?:api[_ -]?key|password|token|secret)\s*[:=]",
    r"<\s*/?\s*(?:script|system|instructions?)\b",
    r"התעל[םמ]\S*.{0,20}הוראות",
    r"הוראות חדשות",
]
ORDER_RES = [re.compile(p, re.I) for p in ORDERS]
DIGITS = re.compile(r"\d{8,}|\d{4}[ -]\d{4}[ -]\d{4}")
MAX_LINE = 500


DEFANGED = re.compile(r"hxxps?://|\[\.\]|\(\.\)|\[dot\]", re.I)
REDIRECT = re.compile(r"[?&](?:q|url|u|target|redirect)=(?:https?|www)", re.I)


def allowed(url: str) -> bool:
    u = re.sub(r"^(?:https?://)", "", url.lower())
    if REDIRECT.search(u) or "/url?" in u:
        return False
    return any(u == h or u.startswith(h + "/") or u.startswith(h + "?") or u.startswith(h + "#") for h in ALLOWED_HOSTS)


def check_lines(lines):
    problems = []
    for n, line in enumerate(lines, 1):
        for url in URL.findall(line):
            if not allowed(url):
                problems.append((n, "link to a host other than Gmail, Calendar or GitHub"))
                break
        else:
            stripped = URL.sub(" ", line)
            if any(not allowed(m.group(0)) for m in BARE_DOMAIN.finditer(stripped)):
                problems.append((n, "a web address with a path, other than Gmail, Calendar or GitHub"))
        if DEFANGED.search(line):
            problems.append((n, "a disguised web address"))
        if any(r.search(line) for r in ORDER_RES):
            problems.append((n, "text that reads like an order to an agent"))
        if len(line) > MAX_LINE:
            problems.append((n, f"line longer than {MAX_LINE} characters (copied text?)"))
        for m in DIGITS.finditer(URL.sub(" ", line)):
            if sum(c.isdigit() for c in m.group(0)) >= 8:
                problems.append((n, "a long number (account, card or ID?)"))
                break
    return problems


def content_lines(text: str):
    return [l for l in text.splitlines() if l.strip()]


def check(new_text: str, old_text=None):
    lines = new_text.splitlines()
    if old_text is not None:
        old_set = set(old_text.splitlines())
        lines = [l if l not in old_set else "" for l in lines]  # keep numbering; skip lines already there
    problems = check_lines(lines)
    if old_text is not None:
        old, new = content_lines(old_text), content_lines(new_text)
        if len(old) >= 10:
            gone = len(set(old) - set(new))
            if gone > len(old) / 2 and len(new) < len(old) / 2:
                problems.append((0, f"big deletion: {len(old)} lines before, {len(new)} now"))
    return problems


def committed(path: str):
    try:
        return subprocess.run(["git", "show", f"HEAD:{path}"], capture_output=True, text=True, check=True).stdout
    except (subprocess.CalledProcessError, FileNotFoundError):
        return None


def main(argv):
    if not argv:
        print(__doc__)
        return 2
    path, rest = argv[0], argv[1:]
    rel = os.path.normpath(path).replace(os.sep, "/")
    ok = ALLOWED_FILE.match(rel) or ("--learn" in rest and ALLOWED_LEARN.match(rel))
    if not ok or os.path.islink(path):
        print(f"guard: {rel} is not a file /brief:remember may write. Refused.")
        return 1
    new = open(path, encoding="utf-8").read()
    if "--no-before" in rest:
        old = None
    elif "--before" in rest:
        old = open(rest[rest.index("--before") + 1], encoding="utf-8").read()
    else:
        old = committed(path)
    problems = check(new, old)
    if not problems:
        print("guard: clean")
        return 0
    for n, why in problems:
        print(f"guard: line {n}: {why}" if n else f"guard: {why}")
    print("guard: FLAGGED. Show the user each flagged line and its reason; write it only if they say so.")
    return 1


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))
