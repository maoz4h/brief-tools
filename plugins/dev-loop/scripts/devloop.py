#!/usr/bin/env python3
"""dev-loop: keep what is yours out of the repos you make public.

Reads the person's own settings from config/dev-loop.md in their Brief. Their private words and data files stay in
their Brief; this script carries none.

  devloop.py scan <folder> --brief <Brief>          scan a folder (a checkout, a release) and print what it finds
  devloop.py pre-push <remote> <url> --brief <B>    the git pre-push hook: scans what this push would publish
  devloop.py hook-install <checkout> --brief <B>    install that hook in a checkout (keeps a copy of this script in
                                                    ~/.local/share/dev-loop, so plugin updates don't break the hook)
  devloop.py hook-check <checkout>                  is the hook there?
  devloop.py check-config --brief <B>               is config/dev-loop.md readable?

What counts as a hit:
  - a line of the private words file (a word or a regular expression, any case), unless an "allow:" line covers it;
  - a line of 40 or more characters copied word for word from one of the private data files;
  - a file with the same name as one of the private data files (outside templates, examples and test fixtures);
  - a secret, found by gitleaks (not installed: that is a hit too, so nothing goes out unchecked).
Exit 0 and "leak scan: clean" when nothing is found, exit 1 and the hits otherwise, exit 2 when it can't run.
"""
import argparse
import fnmatch
import glob
import os
import re
import shutil
import subprocess
import sys
import tempfile

CONFIG = os.path.join("config", "dev-loop.md")
DEFAULT_WORDS = os.path.join("config", "dev-loop-words.txt")
SAFE_DIRS = {"templates", "examples", "fixtures"}
MIN_LINE = 40
HOOK_MARK = "# dev-loop leak scan"
HOME_COPY = os.path.join("~", ".local", "share", "dev-loop", "devloop.py")
ZERO = "0" * 40
_LINE = re.compile(r"^- ([^:\n]{1,60}):[ \t]*(.*)$", re.M)


class Problem(Exception):
    pass


def read(path):
    with open(path, encoding="utf-8", errors="replace") as f:
        return f.read()


# ---------- config

def read_config(brief):
    path = os.path.join(brief, CONFIG)
    if not os.path.isfile(path):
        raise Problem(f"no {CONFIG} in the Brief; run /dev-loop:setup")
    text = read(path)
    top = re.split(r"^## ", text, maxsplit=1, flags=re.M)[0]
    cfg = {k.strip().lower(): v.strip() for k, v in _LINE.findall(top)}
    cfg["roadmaps"] = []
    m = re.search(r"^## Roadmaps\s*\n(.*?)(?=^## |\Z)", text, re.M | re.S)
    if m:
        for line in m.group(1).splitlines():
            parts = [p.strip() for p in line[2:].split("|")] if line.startswith("- ") else []
            if len(parts) == 2 and all(parts):
                cfg["roadmaps"].append(tuple(parts))
    return cfg


def listed(value):
    """'a, b' -> ['a', 'b']; 'none', 'off' or nothing -> []."""
    if not value or value.strip().lower() in ("none", "off", "-"):
        return []
    return [v.strip() for v in value.split(",") if v.strip()]


def in_brief(brief, rel):
    p = os.path.expanduser(rel)
    return p if os.path.isabs(p) else os.path.join(brief, p)


def load_rules(brief, cfg):
    """(word patterns, allow patterns, data lines {line: source}, data file names)."""
    words_file = in_brief(brief, cfg.get("private words") or DEFAULT_WORDS)
    if not os.path.isfile(words_file):
        raise Problem(f"the private words file is missing ({cfg.get('private words') or DEFAULT_WORDS} in the Brief)")
    words, allow, binary_ok = [], [], []
    for raw in read(words_file).splitlines():
        line = raw.strip()
        if not line or line.startswith("#"):
            continue
        if line.lower().startswith("binary:"):
            binary_ok.append(line[7:].strip())
            continue
        target = words
        if line.lower().startswith("allow:"):
            target, line = allow, line[6:].strip()
        try:
            target.append(re.compile(line, re.I))
        except re.error:
            target.append(re.compile(re.escape(line), re.I))
    data, names = {}, set()
    for pattern in listed(cfg.get("private data")):
        for f in sorted(glob.glob(in_brief(brief, pattern))):
            if not os.path.isfile(f):
                continue
            names.add(os.path.basename(f).lower())
            for raw in read(f).splitlines():
                s = raw.strip()
                if len(s) >= MIN_LINE:
                    data.setdefault(s, os.path.basename(f))
    if not words and not data:
        raise Problem("nothing to look for: the private words file is empty and no private data file was found")
    return words, allow, data, names, binary_ok


# ---------- scan

IMAGES = (".png", ".jpg", ".jpeg", ".gif", ".webp", ".ico", ".bmp", ".tif", ".tiff", ".heic")

def text_of(path):
    """The file's text, or None when it is binary. UTF-16 text (with its byte-order mark) is read as text."""
    with open(path, "rb") as f:
        raw = f.read()
    if raw[:2] in (b"\xff\xfe", b"\xfe\xff"):
        return raw.decode("utf-16", errors="replace")
    if b"\0" in raw[:8192]:
        return None
    return raw.decode("utf-8", errors="replace")


def binary_allowed(rel, rules):
    name = rel.replace(os.sep, "/")
    return name.lower().endswith(IMAGES) or any(fnmatch.fnmatch(name, g) for g in rules[4])


def files_under(root):
    for d, dirs, files in os.walk(root):
        dirs[:] = [x for x in dirs if x != ".git"]
        for f in files:
            p = os.path.join(d, f)
            if os.path.isfile(p) and not os.path.islink(p):
                yield p


def scan_text(label, text, rules, hits):
    words, allow, data = rules[0], rules[1], rules[2]
    for n, line in enumerate(text.splitlines(), 1):
        clean = line
        for a in allow:
            clean = a.sub(" ", clean)
        for w in words:
            if w.search(clean):
                hits.append(f"{label}:{n}: private word ({w.pattern}): {line.strip()[:100]}")
                break
    for dl, source in data.items():
        i = text.find(dl)
        if i >= 0:
            hits.append(f"{label}:{text.count(chr(10), 0, i) + 1}: a line from your private {source}")


def gitleaks(root, label_of, hits):
    exe = os.environ.get("DEVLOOP_GITLEAKS") or shutil.which("gitleaks")
    if not exe:
        hits.append("secrets: gitleaks is not installed, so secrets can't be checked (brew install gitleaks)")
        return
    r = subprocess.run([exe, "dir", root, "--no-banner", "--redact", "-v", "-l", "warn"],
                       capture_output=True, text=True)
    if r.returncode != 0:
        found = [l.split(":", 1)[1].strip() for l in r.stdout.splitlines() + r.stderr.splitlines()
                 if l.strip().startswith("File:")]
        hits.append("secrets found by gitleaks in: " + (", ".join(label_of(f) for f in found) or "(see gitleaks)"))


def scan_folder(root, rules, label_of=None):
    """Hits for every text file under root (and its file names). label_of maps a path to what to print."""
    label_of = label_of or (lambda p: os.path.relpath(p, root))
    hits = []
    count = 0
    for p in files_under(root):
        rel = os.path.relpath(p, root)
        parts = rel.split(os.sep)
        if os.path.basename(p).lower() in rules[3] and not SAFE_DIRS & set(parts[:-1]):
            hits.append(f"{label_of(p)}: a file named like your private {os.path.basename(p)} (keep it out of public repos)")
        text = text_of(p)
        if text is None:
            if not (binary_allowed(rel, rules) or binary_allowed(rel.split(os.sep, 1)[-1], rules)):
                hits.append(f"{label_of(p)}: a binary file, so it can't be checked; publish only images as binary, "
                            "or add a `binary: <pattern>` line to your words file for files you checked")
            continue
        count += 1
        scan_text(label_of(p), text, rules, hits)
    gitleaks(root, lambda f: label_of(f) if os.path.isabs(f) else f, hits)
    return hits, count


def report(hits, count):
    if hits:
        print("LEAK SCAN FAILED:")
        for h in hits:
            print("  " + h)
        return 1
    print(f"leak scan: clean ({count} files)")
    return 0


def cmd_scan(a):
    if not os.path.isdir(a.folder):
        raise Problem(f"no such folder: {a.folder}")
    rules = load_rules(a.brief, read_config(a.brief))
    return report(*scan_folder(a.folder, rules))


# ---------- pre-push

def git(repo, *args, check=True):
    r = subprocess.run(["git", "-C", repo, *args], capture_output=True, text=True)
    if check and r.returncode != 0:
        raise Problem(f"git {args[0]} failed: {r.stderr.strip()[:200]}")
    return r.stdout


def pushed(repo, remote, lines):
    """Each ref being pushed: (its local ref name, its remote ref name, its sha, the commits it publishes).
    A commit counts as published already only when the remote being pushed to has it: the sha it reports for the
    ref, or a tracking ref of that remote. Another remote (a private mirror) doesn't count."""
    out = []
    has = lambda sha: subprocess.run(["git", "-C", repo, "cat-file", "-e", sha + "^{commit}"],
                                     capture_output=True).returncode == 0
    for line in lines:
        f = line.split()
        if len(f) != 4 or f[1] == ZERO:
            continue  # a deleted ref publishes nothing
        local_ref, sha, remote_ref, remote_sha = f
        args = ["rev-list", sha]
        if remote_sha != ZERO and has(remote_sha):
            args.append("^" + remote_sha)
        if remote and re.fullmatch(r"[A-Za-z0-9._-]+", remote):
            args += ["--not", f"--glob=refs/remotes/{remote}/*"]
        out.append((local_ref, remote_ref, sha, git(repo, *args).split()))
    return out


def cmd_pre_push(a, stdin=None):
    repo = os.getcwd()
    lines = (stdin if stdin is not None else sys.stdin).read().splitlines()
    rules = load_rules(a.brief, read_config(a.brief))
    hits, count = [], 0
    with tempfile.TemporaryDirectory() as tmp:
        for local_ref, remote_ref, sha, new in pushed(repo, getattr(a, "remote", None), lines):
            scan_text("ref name", f"{local_ref}\n{remote_ref}", rules, hits)
            if git(repo, "cat-file", "-t", sha).strip() == "tag":
                scan_text(f"tag {remote_ref}", git(repo, "cat-file", "tag", sha), rules, hits)
            # Every new commit is published, not only the tip: its message, its author and committer, the paths it
            # touches, and each changed file as it was in that commit (for a merge, against every parent).
            for c in new:
                scan_text(f"commit {c[:7]} message", git(repo, "log", "-1", "--format=%B", c), rules, hits)
                scan_text(f"commit {c[:7]} author", git(repo, "log", "-1", "--format=%an%n%ae%n%cn%n%ce", c),
                          rules, hits)
                changed = git(repo, "diff-tree", "--no-commit-id", "--name-only", "-r", "-m", "--root", "-z", c)
                paths = sorted(set(filter(None, changed.split("\0"))))
                scan_text(f"commit {c[:7]} file names", "\n".join(paths), rules, hits)
                for p in paths:
                    blob = subprocess.run(["git", "-C", repo, "show", f"{c}:{p}"], capture_output=True)
                    if blob.returncode != 0:
                        continue  # the commit deletes it
                    dest = os.path.join(tmp, c[:12], p)
                    os.makedirs(os.path.dirname(dest), exist_ok=True)
                    with open(dest, "wb") as f:
                        f.write(blob.stdout)
        if os.listdir(tmp):
            def label(p):
                c, rel = os.path.relpath(p, tmp).split(os.sep, 1)
                return f"{rel} (commit {c[:7]})"
            more, count = scan_folder(tmp, rules, label)
            hits += more
    code = report(hits, count)
    if code:
        print("Nothing was pushed. Fix the lines above, then push again.")
    return code


# ---------- hook

def hook_path(checkout):
    if git(checkout, "config", "--get", "core.hooksPath", check=False).strip():
        raise Problem("this repo sets core.hooksPath, so a hook in .git/hooks would never run; call "
                      "`devloop.py pre-push \"$@\" --brief <Brief>` from its own pre-push hook instead")
    p = git(checkout, "rev-parse", "--git-path", "hooks/pre-push").strip()
    return p if os.path.isabs(p) else os.path.join(checkout, p)


def cmd_hook_install(a):
    brief = os.path.abspath(a.brief)
    if any(ch in brief for ch in '"$`\\\n'):
        raise Problem("the Brief path has a quote, $, backquote, backslash or line break in it; move the Brief or "
                      "install the hook by hand")
    read_config(a.brief)
    hook = hook_path(a.checkout)
    if os.path.exists(hook) and HOOK_MARK not in read(hook):
        raise Problem(f"{hook} is someone else's pre-push hook; nothing changed. Add the dev-loop line to it by hand")
    copy = os.path.expanduser(HOME_COPY)
    os.makedirs(os.path.dirname(copy), exist_ok=True)
    shutil.copyfile(os.path.abspath(__file__), copy)
    os.makedirs(os.path.dirname(hook), exist_ok=True)
    with open(hook, "w", encoding="utf-8") as f:
        f.write(f'#!/bin/sh\n{HOOK_MARK} (installed by /dev-loop:setup; remove this file to turn it off)\n'
                f'exec python3 "$HOME/.local/share/dev-loop/devloop.py" pre-push "$@" --brief "{brief}"\n')
    os.chmod(hook, 0o755)
    print(f"hook installed: {hook}")
    return 0


def cmd_hook_check(a):
    hook = hook_path(a.checkout)
    ok = os.path.exists(hook) and HOOK_MARK in read(hook)
    print("hook: on" if ok else "hook: missing")
    return 0 if ok else 1


def cmd_check_config(a):
    cfg = read_config(a.brief)
    load_rules(a.brief, cfg)
    print("config: ok")
    return 0


def main(argv=None):
    ap = argparse.ArgumentParser(prog="devloop.py")
    sub = ap.add_subparsers(dest="cmd", required=True)
    s = sub.add_parser("scan"); s.add_argument("folder"); s.add_argument("--brief", required=True)
    s = sub.add_parser("pre-push"); s.add_argument("remote", nargs="?"); s.add_argument("url", nargs="?")
    s.add_argument("--brief", required=True)
    s = sub.add_parser("hook-install"); s.add_argument("checkout"); s.add_argument("--brief", required=True)
    s = sub.add_parser("hook-check"); s.add_argument("checkout")
    s = sub.add_parser("check-config"); s.add_argument("--brief", required=True)
    a = ap.parse_args(argv)
    try:
        return {"scan": cmd_scan, "pre-push": cmd_pre_push, "hook-install": cmd_hook_install,
                "hook-check": cmd_hook_check, "check-config": cmd_check_config}[a.cmd](a)
    except Problem as e:
        print(f"PROBLEM: {e}")
        return 2


if __name__ == "__main__":
    sys.exit(main())
