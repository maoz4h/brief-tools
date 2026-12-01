#!/usr/bin/env python3
"""Guard check for inbox-zero's STATE.md, run after each run and by a GitHub Actions workflow.

   python3 plugin/guard.py STATE.md                 compare with the committed version (git show HEAD:STATE.md)
   python3 plugin/guard.py STATE.md --before OLD    compare with the file OLD
   python3 plugin/guard.py STATE.md --no-before     check this file only

Exit 0 when clean, 1 when something is flagged. It prints line numbers and reasons only, never the
line itself, so a flagged line (mail-derived) never lands in a log.

Flags:
- a link to any host other than Gmail, Google Calendar or GitHub;
- text that reads like an order to an agent (an injected mail that got copied);
- a line longer than 300 characters (copied mail text);
- a run of 8 or more digits (an account, card or ID number);
- more than half the lines gone at once, when the old file had at least 10 lines.
Python standard library only."""
import re
import subprocess
import sys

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
MAX_LINE = 300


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
    problems = check_lines(new_text.splitlines())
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
    print("guard: FLAGGED. Don't push this STATE.md; say so in the report.")
    return 1


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))
