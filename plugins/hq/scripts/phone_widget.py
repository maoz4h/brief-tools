#!/usr/bin/env python3
"""The open-questions strip on an Android phone (hq's option "Phone widget"): makes the widget's data.json.

  phone_widget.py start --out <new folder>   for setup: the widget's files with an empty list, ready to check and publish
  phone_widget.py data [--force]   write data.json when the phone needs a new one, and print "CHANGED <its path>".
                                   Prints SAME when the phone has this list already, and nothing when the strip is off
  phone_widget.py sent             after the upload worked: remember what the phone has

With `- Phone widget updates: by itself` in config/hq.md, hq's hook (hooks/phone-list.ts) sends the list, and uses:
  phone_widget.py claim --root <the session's project folder>
                                   prints one JSON line {"id", "token", "data"} when this session should send now;
                                   otherwise OFF, ELSEWHERE (not a chat in the Brief folder, so it never sends),
                                   UNSAFE (another server has the page server's name, or that can't be checked),
                                   SAME (nothing new) or WAIT (another session is at it, or too soon)
  phone_widget.py done --token <t>                  it was sent
  phone_widget.py failed --token <t> --why <word>   it wasn't; <word> is one of WHY below
  phone_widget.py health           for hq's hourly run: one line when the phone isn't getting the list, else nothing

The questions go in the strip's own words, so both screens read the same (one over 140 characters is shortened); their
context lines never leave the computer.
Keys and passwords it recognizes come out as [hidden]. An unchanged list is sent again after 6 hours, because the
widget calls a list old after 12.
State: ~/.local/state/brief-hq/phone-widget/ (or $BRIEF_HQ_STATE). Standard library only; never the network.
"""
import datetime as dt
import json
import os
import re
import secrets
import shutil
import sys

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import chat_notes  # noqa: E402
import open_questions_sync as strip  # noqa: E402

LONGEST = 140       # characters of a question; a longer one doesn't fit a Home screen
MOST = 30           # as many as the widget shows
ROOM = 15000        # bytes; a widget's data file may hold 16 KB
AGAIN = dt.timedelta(hours=6)
LEASE = 120          # seconds one session has to send; after that another may
GAP = 60             # seconds between two uploads, so a burst of changes goes up once
RETRY = 600          # seconds to leave the page alone after a failure
RETRY_SHARED = 3600  # the same, when the page is shared: only the person can change that
QUIET = 2 * 3600     # failures shorter than this fix themselves, and aren't worth a line
SHARED = ("Your phone widget is shared with others, so I stopped updating it. Make it private, or turn the option off.")
SERVER = "claude-artifacts"  # the app's own page server, as hooks/phone-list.ts calls it
OTHER = ("I stopped updating your phone widget: I can't be sure that the page server is the Claude app's own. Either your "
         "Claude settings (~/.claude.json, or .mcp.json in or above your Brief folder) name another MCP server "
         "\"claude-artifacts\", or one of those files can't be read. Fix that and open a new chat.")
WHY = {"shared": SHARED, "no-tools": "no open session could reach your Claude pages",
       "read": "its page couldn't be read", "live-file": "the list on its page isn't in the form expected",
       "conflict": "its page kept changing", "refused": "the upload was refused", "slow": "the upload took too long"}
WIDGET_ID = re.compile(r"[0-9a-f]{8}(?:-[0-9a-f]{4}){3}-[0-9a-f]{12}")
PULL = re.compile(r"pr:(https://github\.com/[\w.-]+/[\w.-]+/pull/\d+)")


def folder():
    return os.path.join(os.path.dirname(chat_notes.state_path()), "phone-widget")


def words(value, most):
    """One line of plain text with no recognizable secret, at most `most` characters."""
    if not isinstance(value, str):
        return ""
    text = chat_notes.SECRET_FIELD.sub(r"\1[hidden]", chat_notes.SECRET.sub("[hidden]", value))
    text = " ".join(text.split())
    return text if len(text) <= most else text[:most - 1].rstrip() + "\u2026"


def rows(questions, most):
    out = []
    for x in questions:
        if not isinstance(x, dict) or not words(x.get("q"), most):
            continue
        pull = PULL.fullmatch(x["src"]) if isinstance(x.get("src"), str) else None
        answers = x.get("answers") if isinstance(x.get("answers"), list) else []
        out.append({"q": words(x["q"], most), "since": words(x.get("since"), 40),
                    "note": words(" / ".join(a for a in answers if isinstance(a, str)), 60),
                    "url": pull.group(1) if pull else ""})
    return out[:MOST]


def fitted(questions):
    """The rows, with the questions cut shorter only when the whole list would be too big for the phone."""
    for most in (LONGEST, 90, 60):
        items = rows(questions, most)
        if len(json.dumps(items, ensure_ascii=False).encode()) <= ROOM:
            break
    return items


def idle_line(file):
    """The line the computer's empty strip shows now, so the phone shows the same one."""
    kept = strip.load(re.sub(r"\.json$", "", file) + "-empty.json", {})
    return words(kept.get("line"), 90) if isinstance(kept, dict) and kept.get("on") is True else ""


def build(force=False):
    """What the phone should show now, "OFF" (the strip is off), "SAME", or None when the list can't be read."""
    file = strip.paths()[1]
    if not os.path.exists(file):
        return "OFF"
    questions = strip.load(file, None)
    if not isinstance(questions, list):
        return None
    items = fitted(questions)
    line = "" if items else idle_line(file)
    now = dt.datetime.now(dt.timezone.utc)
    has = strip.load(os.path.join(folder(), "sent.json"), {})
    has = has if isinstance(has, dict) else {}
    try:
        age = now - dt.datetime.fromisoformat(str(has.get("at")).replace("Z", "+00:00"))
        fresh = dt.timedelta(0) <= age < AGAIN
    except (ValueError, TypeError):
        fresh = False
    if not force and fresh and (has.get("items"), has.get("line")) == (items, line):
        return "SAME"
    return {"at": stamp(), "items": items, "line": line}


def data(force=False):
    made = build(force)
    if made is None:
        print("phone widget: the list can't be read right now; the phone keeps what it has", file=sys.stderr)
        return 1
    if made == "OFF":
        return 0
    if made == "SAME":
        print("SAME")
        return 0
    os.makedirs(folder(), mode=0o700, exist_ok=True)
    path = os.path.join(folder(), "data.json")
    strip.save(path, made)
    print("CHANGED " + path)
    return 0


def text_of(path):
    try:
        with open(path, encoding="utf-8") as f:
            return f.read()
    except (OSError, ValueError):
        return ""


def brief_folder():
    """The person's Brief, found as the brief plugin finds it; None when there is none."""
    claude = os.environ.get("CLAUDE_CONFIG_DIR") or os.path.expanduser("~/.claude")
    named = text_of(os.path.join(claude, "CLAUDE.md"))
    places = [os.environ.get("BRIEF_DIR")] if os.environ.get("BRIEF_DIR") else (
        re.findall(r"read [\"'`]?([^\s\"'`]*)/CONTEXT\.md", named)
        + re.findall(r"read [\"'`]?([~/][^\n\"'`]*?)/CONTEXT\.md", named) + ["~/Dev/brief"])
    for place in map(os.path.expanduser, places):
        if os.path.isabs(place) and os.path.isfile(os.path.join(place, "CONTEXT.md")):
            return os.path.realpath(place)
    return None


def is_brief(root):
    """Is this the Brief folder itself? A folder inside it or a copy of it can bring settings of its own."""
    brief = brief_folder()
    try:
        return bool(brief and root and os.path.isabs(root)) and os.path.samefile(brief, root)
    except OSError:
        return False


def names_other_server(value):
    """Does an "mcpServers" block name a server that could be taken for the app's own page server?"""
    if value is None:
        return False
    if not isinstance(value, dict):
        raise ValueError("not a list of servers")
    # Claude Code also accepts a name in its tool spelling, where every other sign is "_".
    return any(re.sub(r"[^a-z0-9]", "_", str(n).lower()) == SERVER.replace("-", "_") for n in value)


def is_apps_own_server(root):
    """True only when no settings of the person or the project define a server with the page server's name.
    The app gives its own server to the session directly, so a definition in a file is always someone else's."""
    home = os.path.expanduser("~")
    own = {os.path.join(d, ".claude.json") for d in (home, os.environ.get("CLAUDE_CONFIG_DIR") or home)}
    shared, folder_ = [], os.path.realpath(root)
    while True:  # Claude Code reads .mcp.json from the folders above as well
        shared.append(os.path.join(folder_, ".mcp.json"))
        if os.path.dirname(folder_) == folder_:
            break
        folder_ = os.path.dirname(folder_)
    try:
        found = [p for p in own if os.path.lexists(p)]
        if not found:
            return False  # nowhere to look means it can't be checked
        for path in found + [p for p in shared if os.path.lexists(p)]:
            with open(path, encoding="utf-8") as f:
                settings = json.load(f)
            projects = settings.get("projects") or {}
            blocks = [settings.get("mcpServers")] + [p.get("mcpServers") for p in projects.values()]
            if any([names_other_server(b) for b in blocks]):
                return False
        return True
    except (OSError, ValueError, AttributeError):
        return False


def automatic():
    """The widget's id, only when the person turned on updates by itself; otherwise None."""
    brief = brief_folder()
    if not brief:
        return None
    text = re.split(r"^## ", text_of(os.path.join(brief, "config", "hq.md")), maxsplit=1, flags=re.M)[0]

    def field(key):
        m = re.search(r"^- " + key + r":[ \t]*(.*?)[ \t]*$", text, re.M)
        return m.group(1).lower() if m else ""
    widget = field("Phone widget")
    return widget if field("Phone widget updates") == "by itself" and WIDGET_ID.fullmatch(widget) else None


class Shared:
    """What the open sessions share, auto.json, read and written by one of them at a time."""

    def __enter__(self):
        import fcntl  # not on Windows, where hq doesn't run
        os.makedirs(folder(), mode=0o700, exist_ok=True)
        self.path = os.path.join(folder(), "auto.json")
        self.guard = open(os.path.join(folder(), "auto.lock"), "w")
        fcntl.flock(self.guard, fcntl.LOCK_EX)
        kept = strip.load(self.path, {})
        self.state = kept if isinstance(kept, dict) else {}
        return self

    def __exit__(self, *_):
        self.guard.close()  # and the lock with it

    def time(self, key):
        value = self.state.get(key)
        return value if isinstance(value, (int, float)) and not isinstance(value, bool) else 0

    def put(self, **changes):
        self.state.update(changes)
        strip.save(self.path, self.state)


def seconds():
    return dt.datetime.now(dt.timezone.utc).timestamp()


def claim(root):
    widget = automatic()
    if not widget:
        print("OFF")
        return 0
    if not is_brief(root):
        print("ELSEWHERE")
        return 0
    is_safe = is_apps_own_server(root)
    with Shared() as s:
        now = seconds()
        if not 0 <= now - s.time("seen") < 1800:
            s.put(seen=now)  # the hook runs; health looks at this
        if not is_safe:
            if s.state.get("why") != "other-server":
                s.put(why="other-server")
            print("UNSAFE")
            return 0
        if s.state.get("why") == "other-server":
            s.put(why="")
        # A time further ahead than it can be was written before the computer's clock moved back.
        if now < s.time("lease") <= now + LEASE or now < s.time("next") <= now + RETRY_SHARED:
            print("WAIT")
            return 0
        made = build()
        if made == "SAME" and s.state.get("why") != "shared" and s.time("since"):
            s.put(since=0, why="")  # the phone has the right list after all
        if not isinstance(made, dict):
            print(made or "WAIT")
            return 0
        token = secrets.token_hex(8)
        s.put(lease=now + LEASE, token=token, sending=made, since=s.time("since") or now)
    print(json.dumps({"id": widget, "token": token, "data": json.dumps(made, ensure_ascii=False, indent=1)}))
    return 0


def finish(token, why=None):
    with Shared() as s:
        if not token or s.state.get("token") != token:
            return 1  # another session took over: what it sends is what counts
        now = seconds()
        if why is None:
            strip.save(os.path.join(folder(), "sent.json"), s.state.get("sending"))
            s.put(lease=0, token="", sending=None, next=now + GAP, since=0, why="")
        else:
            # A session without the page tools says nothing about the next one, which may try at once.
            wait = {"shared": RETRY_SHARED, "no-tools": 0}.get(why, RETRY)
            s.put(lease=0, token="", sending=None, next=now + wait, why=why)
    return 0


def health():
    if not automatic():
        return 0
    with Shared() as s:
        now, why = seconds(), s.state.get("why")
        if why in ("shared", "other-server"):
            print(SHARED if why == "shared" else OTHER)
        elif why in WHY and now - s.time("since") > QUIET:
            print("Your phone widget has an old list: " + WHY[why] + ". It keeps trying.")
        elif not s.time("seen"):
            if not s.time("asked"):
                s.put(asked=now)
            elif now - s.time("asked") > QUIET:
                print("Your phone widget isn't updating by itself yet: restart the Claude app, so HQ's new part loads.")
    return 0


def stamp():
    return dt.datetime.now(dt.timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ")


def start(out):
    """No real question goes into the widget's first version: the list follows with the first `data`."""
    out = os.path.abspath(os.path.expanduser(out))
    if os.path.exists(out) and (not os.path.isdir(out) or os.listdir(out)):
        print("PROBLEM: --out must be a new or empty folder")
        return 2
    os.makedirs(out, mode=0o700, exist_ok=True)
    source = os.path.join(os.path.dirname(os.path.dirname(os.path.abspath(__file__))), "widget")
    for name in ("widget.js", "widget.json"):
        shutil.copyfile(os.path.join(source, name), os.path.join(out, name))
    strip.save(os.path.join(out, "data.json"), {"at": stamp(), "items": [], "line": ""})
    print(out)
    return 0


def sent():
    made = strip.load(os.path.join(folder(), "data.json"), None)
    if not isinstance(made, dict):
        print("PROBLEM: no data.json to remember; run data first")
        return 2
    strip.save(os.path.join(folder(), "sent.json"), made)
    return 0


def main(argv):
    if argv[:1] == ["data"] and argv[1:] in ([], ["--force"]):
        return data(force=len(argv) > 1)
    if argv[:2] == ["start", "--out"] and len(argv) == 3 and argv[2]:
        return start(argv[2])
    if argv == ["sent"]:
        return sent()
    if argv[:2] == ["claim", "--root"] and len(argv) == 3:
        return claim(argv[2])
    if argv == ["health"]:
        return health()
    if argv[:2] == ["done", "--token"] and len(argv) == 3:
        return finish(argv[2])
    if argv[:2] == ["failed", "--token"] and len(argv) == 5 and argv[3] == "--why" and argv[4] in WHY:
        return finish(argv[2], argv[4])
    print(__doc__)
    return 2


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))
