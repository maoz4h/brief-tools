#!/usr/bin/env python3
"""Claude Code PreToolUse hook. DRAFT: not installed until the owner says yes. To install, copy
.githooks/claude-settings.draft.json to .claude/settings.json; then every session in every worktree of this repo has it.

Before a Bash command that would make something public, it runs the leak gate and blocks the command (exit 2) on a
finding:
- `git push`: every branch named (or the current one) is scanned against origin/main: changes, commit messages and
  commit emails. This holds even with --no-verify and without core.hooksPath.
- `gh pr create|edit|comment|review` and `gh issue create|edit|comment`: the command's own text (title, body) and any
  --body-file are scanned.
Anything else passes untouched. Findings name the rule and the place, never the value.
"""
import json
import os
import re
import shlex
import subprocess
import sys
import tempfile

sys.dont_write_bytecode = True  # leave no __pycache__ in the worktree
HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, HERE)
import prepush  # noqa: E402

PREFIX = {"env", "command", "sudo", "nice", "time", "exec", "nohup", "xargs", "timeout", "caffeinate"}
GIT_OPT_WITH_VALUE = {"-C", "-c", "--git-dir", "--work-tree", "--namespace", "--super-prefix", "--config-env"}
PUSH_ALL = {"--all", "--mirror", "--tags", "--follow-tags", "--branches"}
# gh commands that put text on GitHub, and the flags that point at files holding that text.
GH_PUBLISH = {("pr", "create"), ("pr", "edit"), ("pr", "comment"), ("pr", "review"), ("pr", "merge"),
              ("issue", "create"), ("issue", "edit"), ("issue", "comment"), ("release", "create"),
              ("release", "edit"), ("gist", "create"), ("gist", "edit"), ("repo", "create"), ("repo", "edit")}
GH_FILE_FLAGS = {"--body-file", "--notes-file", "--input", "-F"}


def public_repos():
    with open(os.path.join(os.path.dirname(prepush.GATE), "config.json"), encoding="utf-8") as f:
        c = json.load(f)["public_repos"]
    return set(c["owners"]), set(c["repos"])


def goes_public(words, pos, here):
    """False only for a repo the owner keeps private (its text may hold personal words); anything else is scanned."""
    target = None
    for j, w in enumerate(words):
        if w in ("-R", "--repo") and j + 1 < len(words):
            target = words[j + 1]
        elif w.startswith("--repo="):
            target = w.split("=", 1)[1]
    if pos[:1] == ["api"]:
        m = re.search(r"repos/([^/\s]+)/([^/?\s]+)", " ".join(pos))
        target = m.group(1) + "/" + m.group(2) if m else None
    elif pos[:1] == ["gist"]:
        return True
    if not target:
        url = prepush.git(here, "remote", "get-url", "origin")
        m = re.search(r"github\.com[:/]([^/]+)/([^/]+?)(\.git)?/?$", url)
        target = m.group(1) + "/" + m.group(2) if m else None
    if not target or "/" not in target:
        return True
    owner, name = target.rstrip("/").split("/")[-2:]
    owners, public = public_repos()
    return not (owner in owners and name not in public)


class Block(Exception):
    pass


def split_commands(cmd):
    try:
        lex = shlex.shlex(cmd, posix=True, punctuation_chars=";&|()")
        lex.whitespace_split = True
        toks = list(lex)
    except ValueError:
        toks = cmd.split()
    out, cur = [], []
    for t in toks:
        if t and all(c in ";&|()" for c in t):
            if cur:
                out.append(cur)
            cur = []
        else:
            cur.append(t)
    if cur:
        out.append(cur)
    return out


def strip_prefix(words):
    """Drop VAR=value, env/command/sudo/... and their flags: what is actually run."""
    i = 0
    while i < len(words):
        w = words[i]
        if re.match(r"^[A-Za-z_][A-Za-z0-9_]*=", w):
            i += 1
        elif os.path.basename(w) in PREFIX:
            i += 1
            while i < len(words) and (words[i].startswith("-") or re.match(r"^\d+[smhd]?$", words[i])):
                i += 1
        else:
            break
    return words[i:]


def git_push(words, cwd):
    """(repo, [refs to scan]) if these words are a git push, else None. Raises Block when it can't tell what goes out."""
    if not words or os.path.basename(words[0]) != "git":
        return None
    repo, i = cwd, 1
    while i < len(words) and words[i].startswith("-"):
        w = words[i]
        if w in GIT_OPT_WITH_VALUE and i + 1 < len(words):
            if w == "-C":
                repo = os.path.join(repo, os.path.expanduser(words[i + 1]))
            i += 2
        else:
            i += 1
    if i >= len(words):
        return None
    sub = words[i]
    if sub != "push":
        alias = prepush.git(repo, "config", "--get", f"alias.{sub}") if re.match(r"^[\w.-]+$", sub) else ""
        if not re.search(r"(^|[\s!])push\b", alias):
            return None
    args = words[i + 1:]
    if any(a in PUSH_ALL or a.split("=", 1)[0] in PUSH_ALL for a in args):
        raise Block("push branches by name (no --all, --mirror or --tags), so each one can be scanned")
    pos = [a for a in args if not a.startswith("-")]
    refs = []
    for spec in pos[1:]:  # pos[0] is the remote
        src = spec.lstrip("+").split(":", 1)[0]
        if not src:
            continue  # ":branch" deletes; nothing goes out
        if src.startswith("-"):
            raise Block("a push source that looks like an option")
        refs.append(src)
    return repo, refs or ["HEAD"]


def gh_publish(words, here):
    """(text files to scan) if these words are a gh command that publishes text, else None."""
    if not words or os.path.basename(words[0]) != "gh":
        return None
    pos = [w for w in words[1:] if not w.startswith("-")]
    is_api = pos[:1] == ["api"] and any(w in ("-f", "-F", "--field", "--raw-field", "--input") or
                                         w.startswith(("--field=", "--raw-field=", "--input=")) for w in words)
    if not is_api and tuple(pos[:2]) not in GH_PUBLISH:
        return None
    if not goes_public(words, pos, here):
        return None
    files = []
    for j, w in enumerate(words):
        val = None
        if w in GH_FILE_FLAGS or w == "-f":
            val = words[j + 1] if j + 1 < len(words) else None
        elif "=" in w and w.split("=", 1)[0] in GH_FILE_FLAGS:
            val = w.split("=", 1)[1]
        if val is None:
            continue
        if w in ("-F", "-f") and is_api:  # gh api -F key=@file reads a file; key=value is in the text already
            val = val.split("=", 1)[1] if "=" in val and val.split("=", 1)[1].startswith("@") else None
            val = val[1:] if val else None
        elif w == "-f":
            continue
        if not val:
            continue
        if val == "-":
            raise Block("text from stdin can't be scanned; use --body-file or put the text in the command")
        path = os.path.join(here, os.path.expanduser(val))
        if not os.path.isfile(path):
            raise Block(f"the text file {os.path.basename(val)} was not found, so it can't be scanned")
        files.append(path)
    if pos[:2] == ["gist", "create"]:
        files += [os.path.join(here, p) for p in pos[2:] if os.path.isfile(os.path.join(here, p))]
    return files


def gate_cmd():
    cmd = [sys.executable, prepush.GATE, "--require-hashes"]
    if os.environ.get("LEAK_GATE_HASHES"):
        cmd += ["--hashes", os.environ["LEAK_GATE_HASHES"]]
    return cmd


def scan_text(paths_or_text, out):
    rc = 0
    for kind, val in paths_or_text:
        path = val
        tmp = None
        if kind == "text":
            tmp = tempfile.NamedTemporaryFile("w", suffix=".txt", delete=False, encoding="utf-8")
            tmp.write(val); tmp.close(); path = tmp.name
        try:
            r = subprocess.run(gate_cmd() + ["message", path], capture_output=True, text=True)
        finally:
            if tmp:
                os.unlink(tmp.name)
        if r.returncode != 0:
            out.write(f"[{'the command text (title, body)' if kind == 'text' else 'text file ' + os.path.basename(val)}]\n")
            out.write(r.stdout + r.stderr)
            rc = 1
    return rc


def is_this_repo(top):
    return top and os.path.exists(os.path.join(top, ".github", "leak-gate", "leakgate.py"))


def _check(cmd, cwd, out, depth=0):
    rc = 0
    here = cwd
    for words in split_commands(cmd):
        words = strip_prefix(words)
        if not words:
            continue
        if words[0] == "cd":
            here = os.path.join(here, os.path.expanduser(words[1])) if len(words) > 1 else os.path.expanduser("~")
            continue
        if os.path.basename(words[0]) in ("bash", "sh", "zsh") and "-c" in words and depth < 3:
            k = words.index("-c")
            if k + 1 < len(words):
                rc |= _check(words[k + 1], here, out, depth + 1)
            continue
        t = git_push(words, here)
        if t:
            repo, refs = t
            top = prepush.git(repo, "rev-parse", "--show-toplevel")
            if not is_this_repo(top):
                continue
            for ref in refs:
                sha = prepush.git(top, "rev-parse", "--verify", "-q", "--end-of-options", ref + "^{commit}")
                if not sha:
                    raise Block(f"can't tell which commits the push source {ref} is, so it can't be scanned")
                rc |= prepush.scan(top, sha, prepush.base_for(top, sha), out)
            continue
        files = gh_publish(words, here)
        if files is not None:
            m = re.search(r"(?<![\w-])gh\s", cmd)
            rc |= scan_text([("text", cmd[m.start():] if m else " ".join(words))] + [("file", f) for f in files], out)
    return rc


def check(cmd, cwd, out=sys.stderr):
    """0: let it run; 2: block."""
    try:
        rc = _check(cmd, cwd, out)
    except Block as e:
        out.write(f"leak-gate (Claude Code hook): blocked: {e}.\n")
        return 2
    if rc:
        out.write("\nleak-gate (Claude Code hook): blocked. Nothing personal goes public. Fix the places named above;"
                  " never add a personal word to this repo to allow it. See .github/leak-gate/README.md.\n")
        return 2
    return 0


def main():
    try:
        data = json.load(sys.stdin)
    except ValueError:
        return 0
    if data.get("tool_name") != "Bash":
        return 0
    cmd = (data.get("tool_input") or {}).get("command") or ""
    return check(cmd, data.get("cwd") or os.getcwd())


if __name__ == "__main__":
    try:
        sys.exit(main())
    except SystemExit:
        raise
    except Exception as e:  # any crash blocks (exit 1 would let the command run)
        sys.stderr.write(f"leak-gate (Claude Code hook): blocked, the check itself failed ({type(e).__name__}).\n")
        sys.exit(2)
