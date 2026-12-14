#!/usr/bin/env python3
"""worth-it's data and config helper. Deterministic, so every PR can test the upgrade path.

  worth_it_data.py find-old                       list older worth-it data folders on this computer
  worth_it_data.py move <from> <to>               copy worth-it data into a new folder (never deletes, never overwrites)
  worth_it_data.py upgrade-config <file> --data <folder> [--today YYYY-MM-DD]
                                                  print the config upgraded to the current format
  worth_it_data.py check-config <file>            OK, or the problems and exit 1

Config formats:
  0  profile.md in the old plugin's data folder (worth-it-skill, up to 2026-12): no Format line.
  1  config/worth-it.md in the person's Brief (interface v2).
"""
import datetime, filecmp, os, re, shutil, sys

CURRENT_FORMAT = 1
DATA_FILES = ["profile.md", "lessons.md", "log.md", "todo.md", "asked.md", "seen-version", "last-review"]
DATA_DIRS = ["brief-outbox"]
# Keyed lines the old onboarding wrote into profile.md; everything else there is the person's own words.
OLD_KEYS = {"auto-updates": "Auto-updates", "phone": "Phone"}


def old_folders(home=None):
    """Older worth-it data folders that hold data: the old plugin's data folder, then the git-clone install."""
    home = home or os.path.expanduser("~")
    found = []
    for d in [os.path.join(home, ".claude", "plugins", "data", "worth-it-worth-it-skill"),
              os.path.join(home, ".claude", "skills", "worth-it")]:
        if os.path.isdir(d) and not os.path.islink(d) and any(os.path.isfile(os.path.join(d, f)) for f in DATA_FILES):
            found.append(d)
    return found


def move(src, dst, today=None):
    """Copy data files from src into dst. Returns report lines. src is never changed.
    Missing in dst: copied. Same content: skipped. dst empty: replaced. Both differ: dst kept, src copied
    next to it as <name>.old-<date>, so nothing is lost and nothing is merged by guess."""
    today = today or datetime.date.today().isoformat()
    if os.path.realpath(src) == os.path.realpath(dst):
        return ["SAME: source and destination are the same folder"]
    os.makedirs(dst, exist_ok=True)
    report = []
    for name in DATA_FILES:
        s, d = os.path.join(src, name), os.path.join(dst, name)
        if not os.path.isfile(s) or os.path.islink(s):
            continue
        if os.path.islink(d):
            report.append("SKIPPED: " + name + " is a link in the new folder; not writing through it")
            continue
        if not os.path.exists(d) or os.path.getsize(d) == 0:
            shutil.copy2(s, d)
            report.append(("COPIED" if filecmp.cmp(s, d, shallow=False) else "FAILED") + ": " + name)
        elif filecmp.cmp(s, d, shallow=False):
            report.append("SAME: " + name)
        else:
            keep = d + ".old-" + today
            shutil.copy2(s, keep)
            report.append("CONFLICT: " + name + " differs; kept yours, saved the old one as " + os.path.basename(keep))
    for name in DATA_DIRS:
        s, d = os.path.join(src, name), os.path.join(dst, name)
        if os.path.isdir(s) and not os.path.islink(s):
            if os.path.islink(d):
                report.append("SKIPPED: " + name + "/ is a link in the new folder; not writing through it")
                continue
            os.makedirs(d, exist_ok=True)
            for f in sorted(os.listdir(s)):
                sf, df = os.path.join(s, f), os.path.join(d, f)
                if os.path.isfile(sf) and not os.path.islink(sf) and not os.path.lexists(df):
                    shutil.copy2(sf, df)
                    report.append("COPIED: " + name + "/" + f)
    return report


def config_format(text):
    m = re.search(r"^Format:\s*(\d+)\s*$", text, re.M)
    return int(m.group(1)) if m else 0


def upgrade(text, data, today=None):
    """Return the config in the current format. Format 0 (an old profile.md) keeps every line the person
    wrote, under "About me, beyond my Brief"; only the keyed lines move into the settings list."""
    today = today or datetime.date.today().isoformat()
    fmt = config_format(text)
    if fmt == CURRENT_FORMAT:
        return text
    if fmt > CURRENT_FORMAT:
        raise ValueError("config format %d is newer than this plugin (%d): update worth-it" % (fmt, CURRENT_FORMAT))
    found, about = {}, []
    for line in text.splitlines():
        m = re.match(r"^\s*[-*]?\s*\**([A-Za-z -]+?)\**\s*:\s*(.+?)\s*$", line)
        key = m.group(1).strip().lower() if m else None
        if key in OLD_KEYS:
            found[key] = m.group(2)
        elif not re.match(r"^\s*#", line):
            about.append(line.rstrip())
    while about and not about[0].strip():
        about.pop(0)
    while about and not about[-1].strip():
        about.pop()
    out = [
        "# worth-it config", "",
        "Format: %d" % CURRENT_FORMAT, "Updated: " + today, "",
        "Upgraded from the old profile.md (format 0). Change it any time with /worth-it:setup.", "",
        "- Data: " + data,
        "- Data repo: none",
        "- Phone: " + found.get("phone", "none"),
        "- Auto-updates: " + found.get("auto-updates", "ask"),
        "- Brief pushes: on",
        "", "## About me, beyond my Brief", "",
        "Only what my Brief doesn't say. Where my Brief and this differ, my Brief wins.", "",
    ]
    out += about or ["(nothing yet)"]
    return "\n".join(out) + "\n"


REQUIRED = ["Data", "Data repo", "Phone", "Auto-updates", "Brief pushes"]


def check(text):
    problems = []
    fmt = config_format(text)
    if fmt != CURRENT_FORMAT:
        problems.append("Format is %d, current is %d" % (fmt, CURRENT_FORMAT))
    if not re.search(r"^Updated: \d{4}-\d{2}-\d{2}\s*$", text, re.M):
        problems.append("no 'Updated: YYYY-MM-DD' line")
    for key in REQUIRED:
        if not re.search(r"^- " + re.escape(key) + r": \S", text, re.M):
            problems.append("no '- %s:' line" % key)
    if not re.search(r"^## About me, beyond my Brief\s*$", text, re.M):
        problems.append("no '## About me, beyond my Brief' section")
    if re.search(r"(api[_-]?key|token|password|secret)\s*[:=]\s*\S{8,}", text, re.I):
        problems.append("looks like it holds a secret; a config may name a secret, never hold it")
    return problems


def main(argv):
    if len(argv) < 2:
        print(__doc__)
        return 2
    cmd = argv[1]
    if cmd == "find-old":
        for d in old_folders():
            print(d)
        return 0
    if cmd == "move" and len(argv) == 4:
        for line in move(argv[2], argv[3]):
            print(line)
        return 0
    if cmd == "upgrade-config" and len(argv) >= 5 and argv[3] == "--data":
        today = argv[argv.index("--today") + 1] if "--today" in argv else None
        sys.stdout.write(upgrade(open(argv[2], encoding="utf-8").read(), argv[4], today))
        return 0
    if cmd == "check-config" and len(argv) == 3:
        problems = check(open(argv[2], encoding="utf-8").read())
        print("OK" if not problems else "\n".join("PROBLEM: " + p for p in problems))
        return 1 if problems else 0
    print(__doc__)
    return 2


if __name__ == "__main__":
    sys.exit(main(sys.argv))
