#!/usr/bin/env python3
"""dev-loop: keep what is yours out of the repos you make public.

Reads the person's own settings from config/dev-loop.md in their Brief. Their private words and data files stay in
their Brief; this script carries none.

  devloop.py scan <folder> --brief <Brief>          scan a folder (a checkout, a release) and print what it finds
  devloop.py pre-push <remote> <url> --brief <B>    the git pre-push hook: scans what this push would publish
  devloop.py hook-install <checkout> --brief <B>    install that hook in a checkout (keeps a copy of this script in
                                                    ~/.local/share/dev-loop, so plugin updates don't break the hook)
  devloop.py hook-check <checkout>                  is the hook there?
  devloop.py copy-check --brief <B>                 is that copy the installed plugin's script? OK, OLD, MISSING, or
                                                    OFF when `Scan repos` is empty. Changes nothing
  devloop.py copy-refresh                           put this script in place of that copy; touches no hook and no repo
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
MAGIC = {".png": (b"\x89PNG",), ".jpg": (b"\xff\xd8\xff",), ".jpeg": (b"\xff\xd8\xff",), ".gif": (b"GIF8",),
         ".ico": (b"\0\0\1\0",), ".bmp": (b"BM",), ".tif": (b"II*\0", b"MM\0*"), ".tiff": (b"II*\0", b"MM\0*")}


def is_image(name, raw):
    """An image by its name AND its first bytes, so a renamed file can't pass as one."""
    ext = os.path.splitext(name.lower())[1]
    if ext not in IMAGES:
        return False
    if ext == ".webp":
        return raw[:4] == b"RIFF" and raw[8:12] == b"WEBP"
    if ext == ".heic":
        return raw[4:8] == b"ftyp"
    return raw.startswith(MAGIC[ext])


def bom_text(raw):
    """The text of a file that starts with a UTF-32 or UTF-16 byte-order mark and decodes strictly to text with
    no NUL in it, else None."""
    enc = "utf-32" if raw[:4] in (b"\xff\xfe\0\0", b"\0\0\xfe\xff") else \
        "utf-16" if raw[:2] in (b"\xff\xfe", b"\xfe\xff") else None
    if not enc:
        return None
    try:
        text = raw.decode(enc)
    except (UnicodeDecodeError, ValueError):
        return None
    return None if "\0" in text else text


def readings(raw):
    """Every way the bytes could read as text: UTF-8, the strict UTF-16/32 text of a file with a byte-order mark,
    and the bytes with NULs dropped (ASCII words inside UTF-16/32, or inside an image's metadata)."""
    out = [raw.decode("utf-8", errors="replace")]
    if bom_text(raw) is not None:
        out.append(bom_text(raw))
    if b"\0" in raw:
        out.append(raw.replace(b"\0", b"").decode("utf-8", errors="replace"))
    return out


def binary_allowed(rel, rules):
    name = rel.replace(os.sep, "/")
    return any(fnmatch.fnmatch(name, g) for g in rules[4])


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


def scan_blob(label, rel, raw, rules, hits):
    """One file's name and bytes. Every reading is scanned; a binary file that isn't a real image (or allowed by a
    `binary:` line) is a hit of its own, since nobody can read it."""
    parts = rel.replace(os.sep, "/").split("/")
    if parts[-1].lower() in rules[3] and not SAFE_DIRS & set(parts[:-1]):
        hits.append(f"{label}: a file named like your private {parts[-1]} (keep it out of public repos)")
    found = []
    for text in readings(raw):
        scan_text(label, text, rules, found)
    for h in found:
        if h not in hits:
            hits.append(h)
    binary = b"\0" in raw[:8192] and bom_text(raw) is None
    if binary and not (is_image(parts[-1], raw) or binary_allowed(rel, rules)):
        hits.append(f"{label}: a binary file, so it can't be checked; publish only images as binary, "
                    "or add a `binary: <pattern>` line to your words file for files you checked")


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


def scan_folder(root, rules):
    hits, count = [], 0
    for p in files_under(root):
        rel = os.path.relpath(p, root)
        with open(p, "rb") as f:
            scan_blob(rel, rel, f.read(), rules, hits)
        count += 1
    gitleaks(root, lambda f: os.path.relpath(f, root) if os.path.isabs(f) else f, hits)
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


def on_remote(repo, where):
    """The commits the remote really has, as it says itself (ls-remote) and only those we have here. Tracking refs
    are never trusted: they can be stale, or belong to the URL the remote had before."""
    if not where:
        return []
    r = subprocess.run(["git", "-C", repo, "ls-remote", "--", where], capture_output=True, text=True, timeout=120)
    shas = {l.split()[0] for l in r.stdout.splitlines() if l.strip()} if r.returncode == 0 else set()
    return sorted(x for x in shas if subprocess.run(["git", "-C", repo, "cat-file", "-e", x + "^{commit}"],
                                                    capture_output=True).returncode == 0)


def pushed(repo, where, lines):
    """Each ref being pushed: (local ref, remote ref, sha, the commits it publishes)."""
    out = []
    has = lambda sha: subprocess.run(["git", "-C", repo, "cat-file", "-e", sha + "^{commit}"],
                                     capture_output=True).returncode == 0
    known = None
    for line in lines:
        f = line.split()
        if len(f) != 4 or f[1] == ZERO:
            continue  # a deleted ref publishes nothing
        local_ref, sha, remote_ref, remote_sha = f
        if known is None:
            known = on_remote(repo, where)
        args = ["rev-list", sha, "--not"] + [x for x in [remote_sha] + known if x != ZERO and has(x)]
        out.append((local_ref, remote_ref, sha, git(repo, *args).split()))
    return out


def cmd_pre_push(a, stdin=None):
    repo = os.getcwd()
    lines = (stdin if stdin is not None else sys.stdin).read().splitlines()
    rules = load_rules(a.brief, read_config(a.brief))
    hits, count = [], 0
    where = getattr(a, "url", None) or getattr(a, "remote", None)
    with tempfile.TemporaryDirectory() as tmp:
        names = {}
        for local_ref, remote_ref, sha, new in pushed(repo, where, lines):
            scan_text("ref name", f"{local_ref}\n{remote_ref}", rules, hits)
            obj = sha
            while git(repo, "cat-file", "-t", obj).strip() == "tag":   # a tag of a tag: every level is published
                raw = git(repo, "cat-file", "tag", obj)
                scan_text(f"tag {remote_ref}", raw, rules, hits)
                obj = raw.split("\n", 1)[0].split()[1]
            # Every new commit is published, not only the tip: the whole commit object (author, committer, message,
            # any extra header), the paths it touches, and each changed file as it was in it (a merge: every parent).
            for c in new:
                scan_text(f"commit {c[:7]} message and author", git(repo, "cat-file", "commit", c), rules, hits)
                changed = git(repo, "diff-tree", "--no-commit-id", "--name-only", "-r", "-m", "--root", "-z", c)
                paths = sorted(set(filter(None, changed.split("\0"))))
                scan_text(f"commit {c[:7]} file names", "\n".join(paths), rules, hits)
                for p in paths:
                    blob = subprocess.run(["git", "-C", repo, "cat-file", "blob", f"{c}:{p}"], capture_output=True)
                    if blob.returncode != 0:
                        continue  # the commit deletes it, or it is a submodule link (no content here)
                    label = f"{p} (commit {c[:7]})"
                    scan_blob(label, p, blob.stdout, rules, hits)
                    count += 1
                    # gitleaks reads files: numbered names, so two paths differing only in case both get there
                    dest = os.path.join(tmp, str(len(names)))
                    names[dest] = label
                    with open(dest, "wb") as f:
                        f.write(blob.stdout)
        if names:
            gitleaks(tmp, lambda f: names.get(f if os.path.isabs(f) else os.path.join(tmp, f), f), hits)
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


def put_copy():
    """The hooks run this copy. Written beside it first, so a push in the same moment never reads half a file."""
    copy = os.path.expanduser(HOME_COPY)
    os.makedirs(os.path.dirname(copy), exist_ok=True)
    shutil.copyfile(os.path.abspath(__file__), copy + ".new")
    os.replace(copy + ".new", copy)


def cmd_hook_install(a):
    brief = os.path.abspath(a.brief)
    if any(ch in brief for ch in '"$`\\\n'):
        raise Problem("the Brief path has a quote, $, backquote, backslash or line break in it; move the Brief or "
                      "install the hook by hand")
    read_config(a.brief)
    hook = hook_path(a.checkout)
    if os.path.exists(hook) and HOOK_MARK not in read(hook):
        raise Problem(f"{hook} is someone else's pre-push hook; nothing changed. Add the dev-loop line to it by hand")
    put_copy()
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


def cmd_copy_check(a):
    """An update of the plugin doesn't reach the copy the hooks run, and a missing copy stops every push."""
    if not listed(read_config(a.brief).get("scan repos")):
        print("OFF")
        return 0
    copy = os.path.expanduser(HOME_COPY)
    try:
        with open(copy, "rb") as f, open(os.path.abspath(__file__), "rb") as own:
            print("OK" if f.read() == own.read() else "OLD")
    except FileNotFoundError:
        print("MISSING")
    return 0


def cmd_copy_refresh(a):
    put_copy()
    print("copy refreshed")
    return 0


def cmd_check_config(a):
    cfg = read_config(a.brief)
    load_rules(a.brief, cfg)
    check = cfg.get("review check", "off").lower()
    if check not in ("on", "off"):
        raise Problem("Review check must be on or off")
    if check == "on" and not listed(cfg.get("model review")):
        raise Problem("Review check needs repos on the Model review line")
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
    s = sub.add_parser("copy-check"); s.add_argument("--brief", required=True)
    sub.add_parser("copy-refresh")
    s = sub.add_parser("check-config"); s.add_argument("--brief", required=True)
    a = ap.parse_args(argv)
    try:
        return {"scan": cmd_scan, "pre-push": cmd_pre_push, "hook-install": cmd_hook_install,
                "hook-check": cmd_hook_check, "copy-check": cmd_copy_check, "copy-refresh": cmd_copy_refresh,
                "check-config": cmd_check_config}[a.cmd](a)
    except Problem as e:
        print(f"PROBLEM: {e}")
        return 2


if __name__ == "__main__":
    sys.exit(main())
