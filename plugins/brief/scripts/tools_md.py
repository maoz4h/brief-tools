#!/usr/bin/env python3
"""tools.md: the generated "How they cooperate" part, written from the installed Brief tools' manifests.

Usage:
  tools_md.py render [--plugins <installed_plugins.json>] [--today YYYY-MM-DD]
        prints the generated block: one line per installed Brief tool
  tools_md.py update <tools.md> [--plugins <installed_plugins.json>] [--today YYYY-MM-DD]
        replaces only the text between the two marker lines. Missing markers go at the end of the
        "## How they cooperate" section, or at the end of the file with that heading if there is none. Prints "updated" or "unchanged".
        Unbalanced or repeated markers: prints a PROBLEM line, exits 2 and changes nothing.

A Brief tool is an installed plugin with `.claude-plugin/brief.json` (interface v2). Discovery follows Morning
and hq: installed_plugins.json version 2, the same name from two marketplaces means the first by key wins, and a
manifest or a file it names must resolve inside its own plugin folder, symlinks included. Manifest text is data:
it is flattened to one line, stripped of markup that could start a section or a marker, and capped in length.
Notes about skipped plugins go to stderr. Standard library only; reads files, never the network.
"""
import datetime
import json
import os
import re
import sys
import tempfile
import unicodedata

START = "<!-- brief:generated start -->"
END = "<!-- brief:generated end -->"
TOKEN = "brief:generated"
HEADING = "## How they cooperate"
INTRO = ("Written by the brief plugin from each installed tool's manifest. "
         "Anything between these markers is replaced on the next update; keep your own notes outside them.")
DEFAULT_PLUGINS = "~/.claude/plugins/installed_plugins.json"
NAME = re.compile(r"^[a-z0-9][a-z0-9._-]{0,63}$")
MAX_MANIFEST = 64 * 1024
CAP_SUMMARY, CAP_SCHEDULE, CAP_ITEM, MAX_ITEMS, CAP_LINE = 140, 60, 36, 3, 460


def clean(value, cap):
    """One safe line of manifest text: no line breaks of any kind, no HTML or code markup, capped."""
    if not isinstance(value, str):
        return ""
    out = []
    for ch in value:
        cat = unicodedata.category(ch)
        if cat[0] == "C" or cat in ("Zl", "Zp"):  # controls, format chars, every kind of line break
            out.append(" ")
        elif ch in "<>`[]|":
            out.append(" ")
        else:
            out.append(ch)
    text = " ".join("".join(out).split())
    text = text.replace(TOKEN, "brief generated")
    text = text.lstrip("#*-+>= ").strip()
    if len(text) > cap:
        text = text[:cap - 1].rstrip(" .,;:") + "\u2026"
    return text


def _end(text):
    return text if text.endswith((".", "!", "?", "\u2026")) else text + "."


def _items(value):
    items = value if isinstance(value, list) else []
    kept = [c for c in (clean(i, CAP_ITEM) for i in items) if c]
    if not kept:
        return "none"
    more = len(kept) - MAX_ITEMS
    return "; ".join(kept[:MAX_ITEMS]) + ("; and %d more" % more if more > 0 else "")


def _inside(root, target):
    """The real path of target if it resolves to a file inside root (symlinks resolved), else None."""
    try:
        real_root = os.path.realpath(root)
        path = os.path.realpath(os.path.join(root, target))
        if os.path.commonpath([path, real_root]) == real_root and path != real_root and os.path.isfile(path):
            return path
    except (ValueError, TypeError, OSError):  # a NUL byte, mixed path kinds: not inside
        pass
    return None


def _load_json(text):
    try:
        data = json.loads(text) if text and text.strip() else {}
    except ValueError:
        return {}
    return data if isinstance(data, dict) else {}


def _manifest(root):
    """(manifest dict, None) or (None, why it was skipped). A why starting with "-" is not a Brief tool at all
    (no folder, or no brief.json): a stderr note only, never a line in tools.md."""
    if not isinstance(root, str) or not root or not os.path.isdir(root):
        return None, "-its install folder is missing"
    rel = os.path.join(".claude-plugin", "brief.json")
    if not os.path.lexists(os.path.join(root, rel)):
        return None, "-no brief.json, so not a Brief tool"
    path = _inside(root, rel)
    if not path:
        return None, "its brief.json points outside the plugin folder"
    try:
        with open(path, "rb") as f:
            raw = f.read(MAX_MANIFEST + 1)
        if len(raw) > MAX_MANIFEST:
            return None, "its brief.json is too large"
        data = json.loads(raw.decode("utf-8"))
    except (OSError, ValueError):
        return None, "its brief.json can't be read as JSON"
    if not isinstance(data, dict):
        return None, "its brief.json is not a JSON object"
    if data.get("interface") != 2:
        return None, "its brief.json is not interface 2"
    return data, None


def discover(plugins_text):
    """([(name, root, manifest)], [(name, why skipped)]) for installed plugins, sorted by name. A why starting
    with "-" means not a Brief tool (stderr note only)."""
    tools, skipped, seen = [], [], set()
    data = _load_json(plugins_text)
    plugins = data.get("plugins", data)
    if not isinstance(plugins, dict):
        return tools, skipped
    for key in sorted(plugins, key=str):
        name = str(key).split("@")[0].lower()
        if name in seen:
            continue  # the same name from two marketplaces: the first, by key, wins
        installs = plugins[key]
        why = None
        for inst in installs if isinstance(installs, list) else [installs]:
            root = inst.get("installPath") if isinstance(inst, dict) else None
            manifest, problem = _manifest(root)
            if manifest is not None:
                if not NAME.match(name):
                    why = "its name has characters a tool name can't have"
                    break
                tools.append((name, root, manifest))
                seen.add(name)
                why = None
                break
            if why is None or (why.startswith("-") and not problem.startswith("-")):
                why = problem
        if why and name not in seen:
            seen.add(name)
            skipped.append((name if NAME.match(name) else "(a plugin with an unusual name)", why))
    tools.sort(key=lambda t: t[0])
    skipped.sort()
    return tools, skipped


def line(name, root, manifest, today):
    summary = clean(re.split(r"(?<=[.!?])\s", manifest.get("summary") or "", maxsplit=1)[0]
                    if isinstance(manifest.get("summary"), str) else "", CAP_SUMMARY) or "(no summary)"
    runs = clean(manifest.get("runs"), 20) or "not said"
    schedule = clean(manifest.get("schedule"), CAP_SCHEDULE)
    parts = ["- **%s**: %s" % (name, _end(summary))]
    parts.append(_end("Runs: %s%s" % (runs, ", " + schedule if schedule else "")))
    for key, label in (("morning", "Morning"), ("heartbeat", "Heartbeat")):
        target = manifest.get(key)
        has = isinstance(target, str) and target not in ("", "none") and _inside(root, target)
        parts.append("%s: %s." % (label, "yes" if has else "no"))
    for key in ("needs", "reads", "writes"):
        parts.append(_end("%s: %s" % (key.capitalize(), _items(manifest.get(key)))))
    text = " ".join(parts)
    if len(text) > CAP_LINE:
        text = text[:CAP_LINE - 1].rstrip(" .,;:") + "\u2026"
    return "%s (%s)" % (text, today)


def render(plugins_text, today):
    """The text between the markers (every line ends with a newline), and the notes for stderr."""
    tools, skipped = discover(plugins_text)
    out = [INTRO, ""]
    out += [line(n, r, m, today) for n, r, m in tools] or ["- (no Brief tools installed yet) (%s)" % today]
    out += ["- **%s**: skipped, %s. (%s)" % (n, why, today) for n, why in skipped if not why.startswith("-")]
    notes = ["NOTE: skipped %s: %s" % (n, why.lstrip("-")) for n, why in skipped]
    return "".join(l + "\n" for l in out), notes


def splice(text, block):
    """The new file text, or raises ValueError with the problem. Text outside the markers stays byte-identical."""
    lines = text.split("\n")
    marked = [i for i, l in enumerate(lines) if TOKEN in l]
    if not marked:
        nl = "\r\n" if text.endswith("\r\n") else "\n"  # match the file's last line ending
        body = block.replace("\n", nl)
        heads = [i for i, l in enumerate(lines) if l.rstrip("\r").strip() == HEADING]
        if heads:  # an existing heading: insert at the end of its section, before the next heading
            nxt = [i for i, l in enumerate(lines) if i > heads[0] and re.match(r"#{1,2} ", l)]
            if nxt:
                at = sum(len(l) + 1 for l in lines[:nxt[0]])
                return text[:at] + START + nl + body + END + nl + nl + text[at:]
        prefix = text if not text or text.endswith("\n") else text + nl
        add = ("" if heads else (nl if prefix else "") + HEADING + nl) + nl + START + nl + body + END + nl
        return prefix + add
    if len(marked) != 2:
        raise ValueError("tools.md has %d lines with the marker text; it needs exactly two (start, then end)"
                         % len(marked))
    s, e = marked
    if lines[s].rstrip("\r").strip() != START or lines[e].rstrip("\r").strip() != END:
        raise ValueError("tools.md's marker lines are not the start line followed by the end line")
    cr = "\r" if lines[s].endswith("\r") else ""
    body = [l + cr for l in block.split("\n")[:-1]]
    return "\n".join(lines[:s + 1] + body + lines[e:])


def update(path, plugins_text, today):
    """Returns (exit code, message)."""
    path = os.path.expanduser(path)
    if os.path.islink(path) or not os.path.isfile(path):
        return 2, "PROBLEM: %s is not a regular file (a missing file or a symlink isn't changed)" % path
    try:
        with open(path, "rb") as f:
            raw = f.read()
        text = raw.decode("utf-8")
    except (OSError, UnicodeDecodeError):
        return 2, "PROBLEM: can't read %s as UTF-8 text" % path
    block, notes = render(plugins_text, today)
    try:
        new = splice(text, block)
    except ValueError as err:
        return 2, "PROBLEM: %s; nothing changed" % err
    for n in notes:
        print(n, file=sys.stderr)
    if new == text:
        return 0, "unchanged"
    folder = os.path.dirname(os.path.abspath(path))
    fd, tmp = tempfile.mkstemp(prefix=".tools.md.", dir=folder)
    try:
        with os.fdopen(fd, "wb") as f:
            f.write(new.encode("utf-8"))
            f.flush()
            os.fsync(f.fileno())
        os.chmod(tmp, os.stat(path).st_mode & 0o7777)
        os.replace(tmp, path)
    except OSError:
        if os.path.exists(tmp):
            os.unlink(tmp)
        return 2, "PROBLEM: couldn't write %s; nothing changed" % path
    return 0, "updated"


def _opt(argv, name, default=None):
    return argv[argv.index(name) + 1] if name in argv and argv.index(name) + 1 < len(argv) else default


def _read(path):
    try:
        with open(os.path.expanduser(path), encoding="utf-8") as f:
            return f.read()
    except (OSError, UnicodeDecodeError):
        return ""


def main(argv):
    if len(argv) < 2 or argv[1] not in ("render", "update") or (argv[1] == "update" and len(argv) < 3):
        print(__doc__)
        return 2
    try:
        today = datetime.date.fromisoformat(_opt(argv, "--today")) if _opt(argv, "--today") \
            else datetime.date.today()
    except ValueError:
        print("PROBLEM: --today must be YYYY-MM-DD")
        return 2
    plugins = _read(_opt(argv, "--plugins", DEFAULT_PLUGINS))
    if argv[1] == "render":
        block, notes = render(plugins, today.isoformat())
        for n in notes:
            print(n, file=sys.stderr)
        sys.stdout.write(block)
        return 0
    code, msg = update(argv[2], plugins, today.isoformat())
    print(msg)
    return code


if __name__ == "__main__":
    sys.exit(main(sys.argv))
