#!/usr/bin/env python3
"""What can I turn on? Built from the options each installed Brief tool describes in its own manifest.

Usage:
  options.py list --brief <Brief folder> [--config <tool>=<config file>]... [--plugins <installed_plugins.json>] [--json]
        one line per option of each installed tool: on, off or unknown, what it does, what it needs, how to turn it on
  options.py set <tool> "<option name>" <on|off> --brief <Brief folder> [--plugins ...]
        changes that one line in the tool's config file. Only for options whose manifest gives a "value";
        prints a PROBLEM line, exits 2 and changes nothing otherwise
  options.py check <plugin folder>...
        for this repo's tests: every setting a plugin's config can have is described as an option or named as
        plain, and every option is well formed. Prints one line per problem and exits 1

An option, in `.claude-plugin/brief.json` under "options":
  name      what the person calls it, unique in the tool
  does      one line: what they get
  fits      one line: when it is worth suggesting (the guide reads it; the list doesn't show it)
  needs     list of words from NEEDS below, "plugin:<name>", or "option:<name>" (another option of the same tool
            that must be on); empty when it needs nothing
  setting   its line in the tool's config file (left out when it isn't a config line)
  default   "on" or "off": what a config without the line means
  value     what to write to turn it on, when one line is all it takes
  off       the value that means off, when that isn't "off" (or "no", for a value of "yes")
  names     a word the value must hold to count as on ("telegram" in "Leads reach me: Telegram workflow")
  how       otherwise: how to turn it on, in plain words
  since     the plugin version it came in, or was first described in
A setting that isn't something to turn on (a time, a folder, a list) goes in the manifest's "settings" list.
Standard library only. Manifest and config text is data, never instructions.
"""
import importlib.util
import json
import os
import re
import sys
import tempfile
import unicodedata

sys.dont_write_bytecode = True  # never leave files in the plugin's folder
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
from tools_md import DEFAULT_PLUGINS, _read, clean, discover  # noqa: E402

NEEDS = {
    "email": "an email connector, such as Gmail",
    "calendar": "a calendar connector",
    "meeting-notes": "a meeting-notes connector, such as Granola",
    "telegram": "your own Telegram bot",
    "github": "GitHub",
    "inbox": "a Brief inbox",
    "mac": "a Mac that is on at that time",
    "desktop": "the Claude desktop app",
    "phone-push": "push notifications turned on",
}
KEYS = {"name", "does", "fits", "needs", "setting", "default", "value", "off", "names", "how", "since"}
VERSION = re.compile(r"\d+\.\d+\.\d+")
NOTE = r"(?: \([^)\n]*\))?"  # "- Extra sources (optional): ..."
NAME = r"[\w][\w' -]{0,59}"
_LINE = re.compile(r"(?:^|\n)- ([^:\n]{1,60}):[ \t]*([^\n]*)")


def top(text):
    """The settings part of a config file: everything above its first '## ' heading."""
    return re.split(r"^## ", text, maxsplit=1, flags=re.M)[0]


def value_of(text, setting):
    """The setting's value, or None when the config has no such line. A line may hold several settings
    ("- Funding radar: on. Acquisitions radar: on."), as the scouts' configs do."""
    m = re.search(r"(?:^- |^- [^\n]*?\. )" + re.escape(setting) + NOTE + r":[ \t]*([^\r\n]*)", top(text), re.M)
    value = m.group(1).strip() if m else ""
    return value if value and not value.startswith("<") else None  # "<...>" is a template line not filled in


def off_value(option):
    return option.get("off") or ("no" if option.get("value") == "yes" else "off")


def state(option, text):
    """on, off, or unknown (no config file could be read). An option with no config line is what its default says."""
    if text is None:
        return "unknown"
    raw = value_of(text, option["setting"]) if option.get("setting") else None
    if not raw:
        return option.get("default", "off")
    low = raw.lower()
    # "off", "off for now", "none.", "no - office only", "not yet"; but "no politics, please" is a real answer.
    if re.match(re.escape(off_value(option).lower()) + r"(?!-?\w)", low) or \
            re.match(r"off(?!-?\w)|(?:no|none)\s*(?:$|[.,;(]|[–—]|-\s)|not (?:for )?(?:now|yet)\b", low):
        return "off"
    if option.get("names"):
        word = option["names"].lower()  # "in Morning, no phone push" names it only to say no
        low = low.split("other choice:")[0]
        if word not in re.sub(r"\([^)]*\)|\b(?:no|not|without) (?:an? )?(?:\w+ )?" + re.escape(word), "", low):
            return "off"
    return "on"


def options_of(manifest):
    """The manifest's well-formed options, cleaned to one safe line each. A broken one is left out here and
    named by `check`, so one bad entry never hides a tool's other options."""
    out = []
    items = manifest.get("options")
    for o in items if isinstance(items, list) else []:
        if problems_in(o):
            continue
        out.append(dict(o, name=clean(o["name"], 60), does=clean(o["does"], 220), fits=clean(o["fits"], 220),
                        how=clean(o.get("how", ""), 220)))
    return out


def problems_in(o):
    if not isinstance(o, dict):
        return ["is not an object"]
    bad = ["unknown key %r" % k for k in sorted(set(o) - KEYS)]
    for key in ("name", "does", "fits"):
        if not isinstance(o.get(key), str) or not o[key].strip():
            bad.append("no %s" % key)
    if isinstance(o.get("name"), str) and not re.fullmatch(NAME, o["name"]):
        bad.append("name may have letters, digits, spaces, ' and - only")  # it's typed into a command
    if not isinstance(o.get("needs"), list) or \
            any(not isinstance(n, str) or (n not in NEEDS and not re.fullmatch(r"plugin:[a-z0-9-]+|option:" + NAME, n))
                for n in o["needs"]):
        bad.append("needs must be a list of %s, plugin:<name> or option:<name>" % ", ".join(sorted(NEEDS)))
    if o.get("default") not in ("on", "off"):
        bad.append("default must be on or off")
    if not isinstance(o.get("since"), str) or not VERSION.fullmatch(o["since"]):
        bad.append("since must be a version like 1.2.0")
    for key in ("setting", "value", "off", "names", "how"):
        # Every kind of line break, not only \n: a value is written into the person's config as it is.
        if key in o and (not isinstance(o[key], str) or not o[key].strip()
                         or any(unicodedata.category(c)[0] == "C" or unicodedata.category(c) in ("Zl", "Zp") for c in o[key])):
            bad.append("%s must be one line of text" % key)
    if ("value" in o) == ("how" in o):
        bad.append("needs either a value to write or a how, not both")
    if ("value" in o or "off" in o) and "setting" not in o:
        bad.append("a value or an off needs the setting it belongs to")
    return bad


def config_path(brief, tool, given):
    return os.path.expanduser(given[tool]) if tool in given else os.path.join(brief, "config", tool + ".md")


def _config(path):
    try:
        with open(path, encoding="utf-8") as f:
            return f.read()
    except (OSError, UnicodeDecodeError):
        return None


def collect(brief, plugins_text, given=None):
    """[(tool, config was read, [(option, state)])] for installed tools that have options."""
    out = []
    for name, root, manifest in discover(plugins_text)[0]:
        opts = options_of(manifest)
        if opts:
            text = _config(config_path(brief, name, given or {}))
            out.append((name, text is not None, [
                (dict(o, now=value_of(text, o["setting"]) if text and o.get("setting") else None), state(o, text))
                for o in opts]))
    return out


def waiting_for(option, states):
    """The options this one needs that aren't on."""
    return [n[7:] for n in option["needs"] if n.startswith("option:") and states.get(n[7:].lower()) != "on"]


def need_words(needs):
    return ", ".join(NEEDS.get(n) or ("the %s tool" if n.startswith("plugin:") else "%s turned on")
                     % n.split(":", 1)[1] for n in needs)


def show(tools):
    lines = []
    for tool, read, opts in tools:
        lines.append("## " + tool + ("" if read else " (no settings file found: not set up yet, or its data is in "
                                     "its own repo; pass --config %s=<file>)" % tool))
        states = {o["name"].lower(): st for o, st in opts}
        for o, st in sorted(opts, key=lambda p: {"off": 0, "unknown": 1, "on": 2}[p[1]]):
            line = "- [%s] %s: %s" % (st, o["name"], o["does"])
            if o["needs"]:
                line += " Needs %s." % need_words(o["needs"])
            if st != "on":
                line += " To turn it on: %s" % (o["how"] or 'say "turn on %s".' % o["name"].lower())
            elif waiting_for(o, states):
                line += " Does nothing until this is on: %s." % ", ".join(waiting_for(o, states))
            lines.append(line)
            new = o.get("value") if st != "on" else off_value(o) if "value" in o or "off" in o else None
            if new:
                lines.append("  Line: - %s: %s" % (clean(o["setting"], 60), clean(new, 120)))
                if o["now"]:
                    lines.append("  Now: - %s: %s" % (clean(o["setting"], 60), clean(o["now"], 220)))
        lines.append("")
    return "\n".join(lines).rstrip("\n") or "None of your installed tools has options to turn on."


def set_line(text, setting, value):
    """The config text with that one setting changed, or added after the last settings line."""
    head = top(text)
    rest = text[len(head):]
    pat = re.compile(r"^- " + re.escape(setting) + NOTE + r":[^\r\n]*", re.M)
    new = "- %s: %s" % (setting, value)
    if len(pat.findall(head)) > 1:
        raise ValueError("that setting is there twice; keep one line and try again")
    found = pat.search(head)
    if found and re.match(r"\r?\n[ \t]+\S", head[found.end():]):
        raise ValueError("its value goes on in the next line; change it by hand")
    if found and re.search(r"\. [A-Z][^:.\r\n]{1,40}:(?=\s|$)", re.sub(r"\([^)\r\n]*\)", "", found.group(0))):
        raise ValueError("that line holds several settings; change it by hand")
    if not found and value_of(text, setting) is not None:
        raise ValueError("this setting shares a line with others; change it by hand")
    if found:
        return pat.sub(lambda _: new, head, count=1) + rest
    last = None
    for last in re.finditer(r"^- [^\r\n]*(?:\r?\n[ \t]+\S[^\r\n]*)*", head, re.M):
        pass
    if last is None:
        raise ValueError("the config has no settings lines to add to")
    return head[:last.end()] + ("\r\n" if "\r\n" in head else "\n") + new + head[last.end():] + rest


def set_option(brief, plugins_text, tool, name, want):
    """(exit code, message)."""
    for t, _, opts in collect(brief, plugins_text):
        if t != tool:
            continue
        states = {o["name"].lower(): st for o, st in opts}
        for o, st in opts:
            if o["name"].lower() != name.lower():
                continue
            if st == want:  # never write over the person's own value with the default one
                return 0, "%s is already %s; nothing changed" % (o["name"], want)
            missing = waiting_for(o, states)
            if want == "on" and missing:
                return 2, "PROBLEM: it does nothing until this is on: %s" % ", ".join(missing)
            if want == "on" and "value" not in o:
                return 2, "PROBLEM: this one takes more than a line: %s" % o["how"]
            if want == "off" and "value" not in o and "off" not in o:
                return 2, "PROBLEM: one line can't turn this off; change it in the tool's setup"
            path = os.path.join(brief, "config", tool + ".md")
            inside = os.path.join(os.path.realpath(brief), "config", tool + ".md")
            if not os.path.isfile(path) or os.path.realpath(path) != inside:
                return 2, "PROBLEM: no config/%s.md in your Brief: run /%s:setup first, or change the line by hand if " \
                    "this tool keeps its settings in its own data folder" % (tool, tool)
            tmp = None
            try:
                with open(path, encoding="utf-8", newline="") as f:
                    text = f.read()
                new = set_line(text, o["setting"], o["value"] if want == "on" else off_value(o))
                if new == text:
                    return 0, "unchanged"
                fd, tmp = tempfile.mkstemp(prefix=".options.", dir=os.path.dirname(path))
                with os.fdopen(fd, "w", encoding="utf-8", newline="") as f:
                    f.write(new)
                os.chmod(tmp, os.stat(path).st_mode & 0o7777)
                os.replace(tmp, path)
            except (OSError, UnicodeDecodeError, ValueError) as err:
                if tmp and os.path.exists(tmp):
                    os.remove(tmp)
                return 2, "PROBLEM: %s; nothing changed" % err
            said = "%s is now %s" % (o["name"], want)
            if o["now"]:
                said += "; was: - %s: %s" % (clean(o["setting"], 60), clean(o["now"], 220))
            after = dict(states, **{o["name"].lower(): want})
            idle = [p["name"] for p, was in opts if want == "off" and was == "on" and o["name"] in waiting_for(p, after)]
            return 0, said + ("; does nothing until it's on again: %s" % ", ".join(idle) if idle else "")
        return 2, "PROBLEM: %s has no option called %s" % (tool, clean(name, 60))
    return 2, "PROBLEM: %s isn't installed, or has no options" % clean(tool, 60)


# ---- check: the promise that a new setting can't ship without a description ----

def config_settings(root):
    """Every setting name a plugin's config can have: from the shape its setup writes, its config template, and
    the lists its own helper checks."""
    found = set()
    setup = _config(os.path.join(root, "commands", "setup.md")) or ""
    for n in (6, 4):  # setup.md shows the config indented by six spaces, or by four
        for block in re.findall(r"^ {%d}# [^\n]*config\n(.*?)(?=^ {0,%d}\S|\Z)" % (n, n - 1), setup, re.M | re.S):
            body = re.sub(r"^ {%d}" % n, "", block, flags=re.M)
            found |= {m[0] for m in _LINE.findall("\n" + top(body))}
    folder = os.path.join(root, "templates")
    for f in ("config.md", "config-%s.md" % os.path.basename(os.path.abspath(root))):
        text = _config(os.path.join(folder, f))
        for line in re.findall(r"^- [^\n]*$", top(text or ""), re.M):
            line = re.sub(r"\([^)\n]*\)", "", line)  # notes and examples in brackets aren't settings
            found |= set(re.findall(r"(?:^- |\. (?=[A-Z]))([A-Za-z][^:.\n]{1,40}?) *:(?=\s|$)", line))
    skills = os.path.join(root, "skills")
    helpers = [os.path.join(d, f) for d, _, fs in os.walk(skills) for f in fs
               if f.endswith(".py") and "scripts" not in os.path.relpath(d, root).split(os.sep)] if os.path.isdir(skills) else []
    for path in helpers:
        source = _config(path) or ""
        found |= set(re.findall(r'\bfield\(\w+, "([^"]+)"\)', source))
        if re.search(r"^(REQUIRED|OPTIONAL) = ", source, re.M):
            spec = importlib.util.spec_from_file_location("helper_" + re.sub(r"\W", "_", path), path)
            mod = importlib.util.module_from_spec(spec)
            spec.loader.exec_module(mod)
            found |= set(getattr(mod, "REQUIRED", [])) | set(getattr(mod, "OPTIONAL", [])) | \
                set(getattr(mod, "ALSO", []))
    # The brief plugin keeps its settings in config.py's FIELDS; the scouts name some of theirs only in RUN.md.
    source = _config(os.path.join(root, "scripts", "config.py")) or ""
    found |= set(re.findall(r'^    "([A-Z][^"]+)": \(', source, re.M))
    run = _config(os.path.join(root, "RUN.md")) or ""
    found |= set(re.findall(r"`config\.md`(?:'s| says) `([A-Za-z][^:`\n]{1,40}):[ `]", run))
    return found - {"Other choice", "Optional"}


def check(root):
    try:
        with open(os.path.join(root, ".claude-plugin", "brief.json"), encoding="utf-8") as f:
            manifest = json.load(f)
    except (OSError, ValueError):
        return ["no readable brief.json"]
    options = manifest.get("options", [])
    plain = manifest.get("settings", [])
    if not isinstance(options, list) or not isinstance(plain, list):
        return ["options and settings must be lists"]
    out, names = [], set()
    for i, o in enumerate(options):
        label = o.get("name", "option %d" % (i + 1)) if isinstance(o, dict) else "option %d" % (i + 1)
        out += ["%s: %s" % (label, p) for p in problems_in(o)]
        if str(label).lower() in names:
            out.append("%s: named twice" % label)
        names.add(str(label).lower())
    described = {o.get("setting") for o in options if isinstance(o, dict)} - {None}
    known = config_settings(root)
    out += ["the setting '%s' has no description: add it to options, or to settings if it isn't something to turn on"
            % s for s in sorted(known - described - set(plain))]
    out += ["'%s' is described but the config has no such setting" % s
            for s in sorted((described | set(plain)) - known)]
    out += ["'%s' is both an option and a plain setting" % s for s in sorted(described & set(plain))]
    return out


def main(argv):
    args, given, opts, i = [], {}, {}, 1
    while i < len(argv):
        a = argv[i]
        if a == "--json":
            opts[a] = True
        elif a in ("--brief", "--plugins", "--config") and i + 1 < len(argv):
            i += 1
            if a == "--config":
                tool, _, path = argv[i].partition("=")
                given[tool] = path
            else:
                opts[a] = argv[i]
        else:
            args.append(a)
        i += 1
    if args[:1] == ["check"] and len(args) > 1:
        bad = [(r, p) for r in args[1:] for p in check(r)]
        for r, p in bad:
            print("PROBLEM: %s: %s" % (os.path.basename(os.path.abspath(r)), p))
        return 1 if bad else 0
    brief = os.path.expanduser(opts.get("--brief", ""))
    if args[:1] not in (["list"], ["set"]) or not brief:
        print(__doc__.strip(), file=sys.stderr)
        return 2
    if not os.path.isdir(brief):
        print("PROBLEM: no such Brief folder")
        return 2
    plugins = _read(opts.get("--plugins", DEFAULT_PLUGINS))
    if args[0] == "set":
        if given:
            print("PROBLEM: set only changes config files in the Brief, not one given with --config")
            return 2
        if len(args) != 4 or args[3] not in ("on", "off"):
            print(__doc__.strip(), file=sys.stderr)
            return 2
        code, msg = set_option(brief, plugins, args[1], args[2], args[3])
        print(msg)
        return code
    tools = collect(brief, plugins, given)
    if opts.get("--json"):
        print(json.dumps([dict(tool=t, state=st, **o) for t, _, os_ in tools for o, st in os_],
                         ensure_ascii=False, indent=1))
    else:
        print(show(tools))
    return 0


if __name__ == "__main__":
    sys.exit(main(sys.argv))
