#!/usr/bin/env python3
"""What was written in the person's Brief chats since the last check, so HQ can file what the Brief doesn't say yet
(option "Chat notes", off by default).

  chat_notes.py new --brief <Brief>     print the new text; nothing new: prints nothing
  chat_notes.py done --brief <Brief>    after the notes were filed and pushed: remember what was printed

It reads this computer's own chat files for chats opened in the Brief folder, from the end of the last check (the
first time: the last 24 hours). Scheduled runs' own chats are left out, and so are tool calls, tool results,
terminal commands, notes from the app and messages from other sessions. Each message starts with who wrote it:
  person       typed by the person, or their answer to a question Claude asked with buttons
  unconfirmed  in the person's place, but this version of the app doesn't say who typed it
  claude       written by Claude: never the person's decision
Keys and passwords it recognizes come out as [hidden]. A message over ONE characters is shortened, with a note.
A run prints up to LIMIT characters; MORE on the last line means the next run, after done, continues from there.
State: ~/.local/state/brief-hq/chats-read.json (or $BRIEF_HQ_STATE): file names and positions, never text.
Standard library only; writes only that state file; never the network.
"""
import datetime as dt
import glob
import json
import os
import re
import sys

LIMIT = 60000
ONE = 8000
FIRST_HOURS = 24
BACK = 1 << 20
REMINDER = re.compile(r"<system-reminder>.*?</system-reminder>", re.S)
# Text the app or a tool puts in the person's place.
NOT_TYPED = re.compile(r"\s*(?:<(?:task-notification|scheduled-task|bash-|local-command|command-|artifact-|ci-monitor|"
                       r"side-sessions|cross-session|system-)|\[SYSTEM NOTIFICATION|\[Request interrupted|"
                       r"Base directory for this skill|This session is being continued|Another Claude session sent|"
                       r"Tool loaded\.)", re.I)
SECRET = re.compile(r"gh[pousr]_[A-Za-z0-9]{20,}|github_pat_[A-Za-z0-9_]{20,}|sk-[A-Za-z0-9_-]{20,}|"
                    r"xox[abprs]-[A-Za-z0-9-]{10,}|AKIA[0-9A-Z]{16}|AIza[A-Za-z0-9_-]{30,}|\b\d{8,10}:[A-Za-z0-9_-]{30,}|"
                    r"eyJ[A-Za-z0-9_-]{15,}\.[A-Za-z0-9_-]{10,}[A-Za-z0-9_.-]*|"
                    r"-----BEGIN [A-Z ]*PRIVATE KEY-----.*?(?:-----END [A-Z ]*PRIVATE KEY-----|\Z)|"
                    r"(?<=:)[^\s:/@]{6,}(?=@[\w.-]+)", re.S)
SECRET_FIELD = re.compile(r"((?:password|passwd|secret|token|api[_ -]?key|סיסמה|סיסמא)[\"']?\s*(?:[:=]|is\b)\s*)\S+", re.I)


def state_path():
    folder = os.environ.get("BRIEF_HQ_STATE") or os.path.join("~", ".local", "state", "brief-hq")
    return os.path.join(os.path.expanduser(folder), "chats-read.json")


def load():
    try:
        with open(state_path(), encoding="utf-8") as f:
            s = json.load(f)
    except (OSError, ValueError):
        return {"done": {}, "printed": {}}
    ok = isinstance(s, dict)
    return {k: {n: v for n, v in s[k].items() if type(v) is int and v >= 0} if ok and isinstance(s.get(k), dict) else {}
            for k in ("done", "printed")}


def save(s):
    path = state_path()
    os.makedirs(os.path.dirname(path), mode=0o700, exist_ok=True)
    with open(path + ".tmp", "w", encoding="utf-8") as f:
        json.dump(s, f)
    os.replace(path + ".tmp", path)


def chats(brief):
    """The chat files of the Brief folder, oldest change first (a scheduled run's chat is left out in read)."""
    root = os.path.expanduser(os.environ.get("CLAUDE_CONFIG_DIR") or os.path.join("~", ".claude"))
    name = re.sub(r"[^A-Za-z0-9]", "-", os.path.realpath(os.path.expanduser(brief)))
    files = [f for f in glob.glob(os.path.join(glob.escape(os.path.join(root, "projects", name)), "*.jsonl"))
             if os.path.isfile(f) and not os.path.islink(f)]
    return sorted(files, key=os.path.getmtime)


def entry(raw):
    try:
        d = json.loads(raw)
    except ValueError:
        return None
    return d if isinstance(d, dict) and d.get("type") in ("user", "assistant") else None


def parts(d):
    message = d.get("message")
    c = message.get("content") if isinstance(message, dict) else None
    if isinstance(c, str):
        return [c]
    return [b["text"] for b in c if isinstance(b, dict) and b.get("type") == "text" and isinstance(b.get("text"), str)] \
        if isinstance(c, list) else []


def scheduled(path):
    """True when the chat was started by a schedule: its first message is the task's own prompt."""
    with open(path, "rb") as f:
        for raw in f:
            d = entry(raw)
            if not d or d["type"] != "user" or d.get("isMeta"):
                continue
            origin = d.get("origin")
            if isinstance(origin, dict) and origin.get("subkind") == "scheduled-trigger":
                return True
            text = REMINDER.sub("", "\n".join(parts(d))).strip()
            if text:
                return text.startswith("<scheduled-task")
    return False


def writer(d):
    """Who wrote the message, or None when it isn't part of the conversation."""
    if d.get("isMeta") or d.get("isSidechain") or d.get("isCompactSummary") or d.get("isVisibleInTranscriptOnly"):
        return None
    if d["type"] == "assistant":
        return "claude"
    origin = d.get("origin")
    if not origin:
        return "unconfirmed"
    return "person" if isinstance(origin, dict) and origin.get("kind") == "human" else None


def asked(d, ids):
    """Remember the ids of the questions Claude asks with buttons."""
    message = d.get("message")
    for b in (message.get("content") if isinstance(message, dict) else None) or []:
        if isinstance(b, dict) and b.get("type") == "tool_use" and b.get("name") == "AskUserQuestion":
            ids.add(b.get("id"))


def answers(d, ids):
    """(writer, [text]) when the entry holds the person's answers to such a question, else None. The question must
    have been seen in this chat: another tool's result that only looks like an answer is never the person's."""
    result, message = d.get("toolUseResult"), d.get("message")
    if d["type"] != "user" or d.get("isMeta") or d.get("isSidechain") or not isinstance(result, dict) or \
            not isinstance(result.get("answers"), dict) or not isinstance(message, dict):
        return None
    content = message.get("content")
    known = any(isinstance(b, dict) and b.get("type") == "tool_result" and b.get("tool_use_id") in ids
                for b in (content if isinstance(content, list) else []))
    return ("person" if known else "unconfirmed",
            ["Asked: %s\nAnswered: %s" % (q, a) for q, a in result["answers"].items() if isinstance(a, str) and a.strip()])


def clean(text):
    text = SECRET_FIELD.sub(r"\1[hidden]", SECRET.sub("[hidden]", REMINDER.sub("", text))).strip()
    return text if len(text) <= ONE else text[:ONE] + "\n[cut: %d more characters]" % (len(text) - ONE)


def read(path, start, since):
    """(position after it, [(time, writer, text)]) for each whole line from <start>. A line still being written waits."""
    ids = set()
    with open(path, "rb") as f:
        f.seek(max(0, start - BACK))  # a question asked just before the last check, answered after it
        if start:
            for raw in f.read(min(start, BACK)).splitlines():
                d = entry(raw) if b"AskUserQuestion" in raw else None
                if d and d["type"] == "assistant":
                    asked(d, ids)
        for raw in f:
            if not raw.endswith(b"\n"):
                return
            start += len(raw)
            d, out = entry(raw), []
            who = writer(d) if d else None
            at = str(d.get("timestamp") or "") if d else ""
            if d and d["type"] == "assistant":
                asked(d, ids)
            answered = answers(d, ids) if d else None
            if answered:
                if at >= since:
                    out += [(at, answered[0], clean(p)) for p in answered[1]]
            elif who and at >= since:
                for p in parts(d):
                    if who == "claude" or not NOT_TYPED.match(REMINDER.sub("", p)):
                        p = clean(p)
                        if p:
                            out.append((at, who, p))
            yield start, out


def new(brief, now=None):
    """(text to print, positions reached, whether more is left)."""
    now = now or dt.datetime.now(dt.timezone.utc)
    first = (now - dt.timedelta(hours=FIRST_HOURS)).strftime("%Y-%m-%dT%H:%M:%S")
    done, out, reached, size = load()["done"], [], {}, 0
    for path in chats(brief):
        name = os.path.basename(path)
        length, start = os.path.getsize(path), done.get(name)
        if start is not None and start > length:
            start = None  # rewritten since: its old position means nothing
        if start == length or (start is None and os.path.getmtime(path) < now.timestamp() - FIRST_HOURS * 3600):
            continue
        if scheduled(path):
            reached[name] = length
            continue
        since = "" if start is not None else first
        titled = False
        for position, messages in read(path, start or 0, since):
            add = sum(len(m[2]) for m in messages)
            if size and add and size + add > LIMIT:
                return "\n".join(out), reached, True
            if messages and not titled:
                out.append("=== chat %s" % name[:8])
                titled = True
            out += ["[%s %s] %s\n" % (at[:16], who, text) for at, who, text in messages]
            size += add
            reached[name] = position
    return "\n".join(out), reached, False


def main(argv):
    if len(argv) != 4 or argv[1] not in ("new", "done") or argv[2] != "--brief":
        print(__doc__.strip(), file=sys.stderr)
        return 2
    s = load()
    if argv[1] == "done":
        here = {os.path.basename(p) for p in chats(argv[3])}
        if here:  # forget chats that were deleted; an unreadable folder forgets nothing
            save({"done": {k: v for k, v in {**s["done"], **s["printed"]}.items() if k in here}, "printed": {}})
        return 0
    text, reached, more = new(argv[3])
    if text:
        print(text)
        save({"done": s["done"], "printed": reached})
    elif reached:
        save({"done": {**s["done"], **reached}, "printed": {}})  # nothing in it to file
    if more:
        print("MORE: the rest comes in the next run, after done")
    return 0


if __name__ == "__main__":
    sys.exit(main(sys.argv))
