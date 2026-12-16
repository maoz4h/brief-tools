#!/usr/bin/env python3
"""leak-gate: refuse anything personal in a public repo.

Standard library only. Never prints a matched value: a finding says which rule fired and where, not what it saw.

  leakgate.py diff    --repo R --base SHA --head SHA [--messages] [--text NAME=FILE ...]
  leakgate.py staged  --repo R                (pre-commit hook: the staged changes)
  leakgate.py message FILE                    (commit-msg hook: one commit message)
  leakgate.py tree    --repo R [--rev HEAD]   (every file at one revision)
  leakgate.py history --repo R                (every commit ever: its diff and its message)
  leakgate.py build   --terms F --lines F... --out F [--public-tree DIR]   (private side: makes the hashed word list)

The personal word list comes as salted hashes, from --hashes FILE, or from the environment variables
LEAK_HASHES_1 .. LEAK_HASHES_12 (GitHub secrets, joined in order), or from ~/.config/leak-gate/hashes.json.
"""
import argparse
import base64
import hashlib
import hmac
import json
import os
import re
import secrets
import subprocess
import sys
import unicodedata
import urllib.error
import urllib.request
import zlib

HERE = os.path.dirname(os.path.abspath(__file__))
EMPTY_TREE = "4b825dc642cb6eb9a060e54bf8d69288fbee4904"
HASH_BYTES = 6          # 48-bit truncated HMAC-SHA256
MAX_N = 6               # longest personal term, in words
K = 8                   # words per shingle of a long private line
W = 4                   # winnowing window over shingles: any copied run of K+W-1 = 11 words is always caught
LONG_LINE = 40          # a private line this long (characters) is protected word for word
SECRET_SLOTS = 12
SECRET_CHUNK = 45000    # GitHub secrets hold up to 48 KB each
LOCAL_HASHES = os.path.expanduser("~/.config/leak-gate/hashes.json")
# Filler for unused LEAK_HASHES_n secrets (GitHub refuses empty ones). GitHub masks every secret value in the logs,
# so the filler must be a string that never appears in a log ("-" once turned every hyphen into ***).
UNUSED_SLOT = "leak-gate-unused-slot"


def load_config():
    with open(os.path.join(HERE, "config.json"), encoding="utf-8") as f:
        return json.load(f)


CFG = load_config()

# ---------------------------------------------------------------- normalization (shared by scan and build)

_INVISIBLE = re.compile(r"[֑-ׇ׳״­͏؜᠎​-‏‪-‮⁠-⁤⁦-⁩﻿]")
# look-alike Cyrillic and Greek letters folded to Latin (written as escapes, so this file holds no stray words)
_CONFUSABLE = str.maketrans({"\u0430": "a", "\u0435": "e", "\u043e": "o", "\u0440": "p", "\u0441": "c", "\u0443": "y", "\u0445": "x", "\u0456": "i", "\u0458": "j", "\u0455": "s", "\u0501": "d", "\u04bb": "h", "\u043a": "k", "\u043c": "m", "\u0442": "t", "\u0432": "b", "\u043d": "h", "\u0391": "A", "\u0392": "B", "\u0395": "E", "\u0396": "Z", "\u0397": "H", "\u0399": "I", "\u039a": "K", "\u039c": "M", "\u039d": "N", "\u039f": "O", "\u03a1": "P", "\u03a4": "T", "\u03a5": "Y", "\u03a7": "X"})
_TOKEN = re.compile(r"[^\W_]+(?:['’][^\W_]+)*")
_HEB_PREFIX = "ומהבלשכ"
_CAMEL = re.compile(r"(?<=[a-z])(?=[A-Z])")


def norm(s):
    s = unicodedata.normalize("NFKC", s)
    s = _INVISIBLE.sub("", s).translate(_CONFUSABLE)
    return s.lower()


def _clean(t):
    t = t.replace("’", "'")
    if t.endswith("'s"):
        t = t[:-2]
    return t.replace("'", "")


def tokens_with_pos(text):
    """[(token, start_offset)] of the text, normalized. camelCase is split too (DanaLevi -> dana levi)."""
    text = unicodedata.normalize("NFKC", _INVISIBLE.sub("", text)).translate(_CONFUSABLE)
    out = []
    for m in _TOKEN.finditer(text):
        parts = _CAMEL.split(m.group())
        off = m.start()
        for p in parts:
            t = _clean(p.lower())
            if t:
                out.append((t, off))
            off += len(p)
    return out


def tokens(text):
    return [t for t, _ in tokens_with_pos(text)]


def H(salt, key):
    return hmac.new(salt, key.encode("utf-8"), hashlib.sha256).digest()[:HASH_BYTES]


def term_keys(toks):
    keys = {" ".join(toks)}
    if len(toks) > 1:
        keys.add("".join(toks))
    return keys


def _variants(tok):
    v = [tok]
    if tok and tok[0] in _HEB_PREFIX and len(tok) > 3:
        v.append(tok[1:])
        if tok[1] in _HEB_PREFIX and len(tok) > 4:
            v.append(tok[2:])
    return v


def text_term_keys(toks, maxn):
    """Every key a personal term could match in this token list: (index, n, key)."""
    for i in range(len(toks)):
        for first in _variants(toks[i]):
            for n in range(1, maxn + 1):
                if i + n > len(toks):
                    break
                gram = [first] + toks[i + 1:i + n]
                for key in term_keys(gram):
                    yield i, n, key


def shingles(toks):
    return [" ".join(toks[i:i + K]) for i in range(len(toks) - K + 1)]


def line_key(toks):
    return "L " + " ".join(toks)


def winnow(hashes):
    """Keep the smallest hash of every window of W: any copied run of W+K-1 words keeps at least one."""
    if len(hashes) <= W:
        return {min(hashes)} if hashes else set()
    return {min(hashes[i:i + W]) for i in range(len(hashes) - W + 1)}


# ---------------------------------------------------------------- the hashed word list

class Hashes:
    def __init__(self, payload=None):
        self.loaded = payload is not None
        if not payload:
            self.salt, self.maxn, self.terms, self.lines = b"", MAX_N, set(), set()
            return
        if payload.get("v") != 1:
            raise SystemExit("leak-gate: unknown hash list version")
        self.salt = base64.b64decode(payload["salt"])
        self.maxn = int(payload.get("maxn", MAX_N))
        self.terms = self._split(payload["terms"])
        self.lines = self._split(payload["lines"])

    @staticmethod
    def _split(b64):
        raw = zlib.decompress(base64.b64decode(b64)) if b64 else b""
        return {raw[i:i + HASH_BYTES] for i in range(0, len(raw), HASH_BYTES)}

    @classmethod
    def load(cls, path=None):
        if path:
            with open(path, encoding="utf-8") as f:
                return cls(json.load(f))
        chunks = [os.environ.get(f"LEAK_HASHES_{i}", "").strip() for i in range(1, SECRET_SLOTS + 1)]
        joined = "".join(c for c in chunks if c and c not in ("-", UNUSED_SLOT))
        if joined:
            return cls(json.loads(joined))
        if os.path.exists(LOCAL_HASHES):
            with open(LOCAL_HASHES, encoding="utf-8") as f:
                return cls(json.load(f))
        return cls(None)


def build_payload(terms, line_sources, public_trees=(), salt=None, report=None):
    """terms: [(text, must_keep)]; line_sources: [text]. Returns the payload dict."""
    salt = salt or secrets.token_bytes(16)
    term_hashes = {}   # hash -> (text, must_keep)
    maxn = 1
    for text, keep in terms:
        toks = tokens(text)
        if not toks or (len(toks) == 1 and len(toks[0]) < 3 and not keep):
            continue
        toks = toks[:MAX_N]
        maxn = max(maxn, len(toks))
        for k in term_keys(toks):
            h = H(salt, k)
            if not (h in term_hashes and term_hashes[h][1]):   # a must-keep term is never downgraded
                term_hashes[h] = (text, keep)
    line_hashes = set()
    for src in line_sources:
        for line in src.splitlines():
            if len(line.strip()) < LONG_LINE:
                continue
            toks = tokens(line)
            if not toks:
                continue
            line_hashes.add(H(salt, line_key(toks)))
            sh = [H(salt, s) for s in shingles(toks)]
            line_hashes |= winnow(sh)
    dropped, live = [], []
    if public_trees:
        seen_terms, seen_lines = set(), set()
        for path in (p for tree in public_trees for p in walk_files(tree)):
            try:
                with open(path, encoding="utf-8") as f:
                    content = f.read()
            except (UnicodeDecodeError, OSError):
                continue
            toks = tokens(content)
            for _, _, key in text_term_keys(toks, maxn):
                h = H(salt, key)
                if h in term_hashes:
                    seen_terms.add(h)
            for line in content.splitlines():
                lt = tokens(line)
                if lt:
                    seen_lines.add(H(salt, line_key(lt)))
            for s in shingles(toks):
                seen_lines.add(H(salt, s))
        for h in seen_terms:
            text, keep = term_hashes[h]
            if keep:
                live.append(text)
            else:
                dropped.append(text)
                del term_hashes[h]
        line_hashes -= seen_lines
    if report is not None:
        report.update(dropped=sorted(set(dropped)), live=sorted(set(live)))

    def pack(hs):
        return base64.b64encode(zlib.compress(b"".join(sorted(hs)), 9)).decode()

    return {"v": 1, "salt": base64.b64encode(salt).decode(), "maxn": maxn,
            "terms": pack(term_hashes), "lines": pack(line_hashes)}


def split_for_secrets(payload):
    s = json.dumps(payload, separators=(",", ":"))
    parts = [s[i:i + SECRET_CHUNK] for i in range(0, len(s), SECRET_CHUNK)]
    if len(parts) > SECRET_SLOTS:
        raise SystemExit(f"leak-gate: hash list needs {len(parts)} secrets, only {SECRET_SLOTS} slots")
    return parts + [UNUSED_SLOT] * (SECRET_SLOTS - len(parts))


# ---------------------------------------------------------------- detectors

EMAIL = re.compile(r"(?<![\w.%+-])[A-Za-z0-9][A-Za-z0-9._%+-]*@[A-Za-z0-9-]+(?:\.[A-Za-z0-9-]+)*\.[A-Za-z]{2,}(?![\w-])")
PHONES = [
    re.compile(r"(?<![\w+])(?:\+?972[-\s.]?\(?0?\)?|0)5\d[-\s.]?\d{3}[-\s.]?\d{4}(?!\w)"),            # Israeli mobile
    re.compile(r"(?<![\w+])(?:\+?972[-\s.]?\(?0?\)?|0)(?:[2-489]|7\d)[-\s.]?\d{3}[-\s.]?\d{4}(?!\w)"),  # Israeli landline / VoIP
    re.compile(r"(?<![\w+])\+(?!972)\d{1,3}[-\s.]?\(?\d{1,4}\)?(?:[-\s.]?\d{2,4}){2,4}(?!\w)"),       # international
    re.compile(r"(?<![\w-])\(?\d{3}\)?[-\s.]\d{3}[-\s.]\d{4}(?!\w)"),                                 # North American
]
ID9 = re.compile(r"(?<![\w.:/-])\d{9}(?![\w.:-])")
CARD = re.compile(r"(?<![\w-])(?:\d{4}[-\s]){3}\d{1,4}(?![\w-])|(?<![\w-])[3-6]\d{15}(?![\w-])")
IBAN = re.compile(r"\bIL\d{2}[\s]?(?:\d{4}[\s]?){4}\d{3}\b")
CHAT_ID = re.compile(r"(?i)chat[_ ]?id[\"'\s:=]+-?\d{6,}")
HOME = re.compile(r"(?:/Users/|/home/|[A-Za-z]:\\\\?Users\\\\?)([A-Za-z0-9][A-Za-z0-9._-]*)")
REPO = re.compile(r"(?:github\.com[/:]|raw\.githubusercontent\.com/|(?<![\w./-]))([A-Za-z0-9-]+)/([A-Za-z0-9._-]+)")
PRIVATE_HOSTS = [re.compile(p, re.I) for p in CFG["private_hosts"]["patterns"]]


def _digits(s):
    return re.sub(r"\D", "", s)


def israeli_id_ok(d):
    total = 0
    for i, ch in enumerate(d):
        x = int(ch) * (1 + i % 2)
        total += x - 9 if x > 9 else x
    return total % 10 == 0


def luhn_ok(d):
    total, alt = 0, False
    for ch in reversed(d):
        x = int(ch)
        if alt:
            x = x * 2 - 9 if x * 2 > 9 else x * 2
        total += x
        alt = not alt
    return total % 10 == 0


def _boring_number(d):
    """Obviously fake: all one digit, a run like 123456789, or mostly zeros."""
    return len(set(d)) <= 2 or d in "01234567890123456789" or d in "98765432109876543210" or d.count("0") >= len(d) - 2


def email_allowed(addr):
    a = addr.lower()
    domain = a.rsplit("@", 1)[1]
    allow = CFG["email_allow"]
    persona = [e.lower() for e in CFG["persona"]["emails"]]
    return (a in persona or a in allow["addresses"] or domain in allow["domains"]
            or any(domain.endswith(s) for s in allow["domain_suffixes"])
            or domain.endswith(".users.noreply.github.com"))


_NAMES = None


def name_hash(name):
    return hashlib.sha256(("leak-gate-name:" + norm(name)).encode("utf-8")).hexdigest()[:16]


def common_names():
    """Hashes of common first names (common-names.hashes), minus the persona's names."""
    global _NAMES
    if _NAMES is None:
        with open(os.path.join(HERE, "common-names.hashes"), encoding="utf-8") as f:
            _NAMES = {l.strip() for l in f if l.strip() and not l.startswith("#")}
        _NAMES -= {name_hash(w) for n in CFG["persona"]["names"] for w in n.split()}
    return _NAMES


def in_example_area(path):
    if not path:
        return False
    parts = path.lower().split("/")
    base = parts[-1]
    return (any(p in CFG["data_files"]["safe_dirs"] for p in parts[:-1]) or base.startswith(("test_", "example", "sample"))
            or "_test." in base)


class RepoChecker:
    """Is <owner>/<repo> public? Static list first, then (in CI) GitHub itself."""

    def __init__(self, online=False):
        self.online = online
        owners = set(CFG["public_repos"]["owners"])
        env_owner = os.environ.get("GITHUB_REPOSITORY_OWNER")
        if env_owner:
            owners.add(env_owner)
        self.owners = {o.lower() for o in owners}
        self.public = {r.lower() for r in CFG["public_repos"]["repos"]}
        self.cache = {}

    def is_private(self, owner, repo):
        owner, repo = owner.lower(), repo.lower()
        repo = re.sub(r"\.git$", "", repo).rstrip(".")
        if owner not in self.owners:
            return False
        if repo in self.public or not repo:
            return False
        if not self.online:
            return True
        key = (owner, repo)
        if key not in self.cache:
            req = urllib.request.Request(f"https://api.github.com/repos/{owner}/{repo}", headers={"Accept": "application/vnd.github+json"})
            tok = os.environ.get("GITHUB_TOKEN")
            if tok:
                req.add_header("Authorization", f"Bearer {tok}")
            try:
                with urllib.request.urlopen(req, timeout=10) as r:
                    self.cache[key] = bool(json.load(r).get("private", True))
            except (urllib.error.URLError, ValueError, OSError):
                self.cache[key] = True   # unknown or not visible: treat as private
        return self.cache[key]


class Scanner:
    def __init__(self, hashes, repos=None):
        self.h = hashes
        self.repos = repos or RepoChecker()
        self.findings = []
        self.warnings = []

    def warn(self, rule, path, msg):
        w = {"rule": rule, "path": path, "msg": msg}
        if w not in self.warnings:
            self.warnings.append(w)

    def add(self, rule, where, path, line, msg):
        f = {"rule": rule, "where": where, "path": path or "", "line": line, "msg": msg}
        if f not in self.findings:
            self.findings.append(f)

    # ---- text
    def scan_text(self, text, where, path=None, first_line=1):
        if not text:
            return
        starts = [0]
        for m in re.finditer("\n", text):
            starts.append(m.end())

        def line_of(off):
            lo, hi = 0, len(starts) - 1
            while lo < hi:
                mid = (lo + hi + 1) // 2
                if starts[mid] <= off:
                    lo = mid
                else:
                    hi = mid - 1
            return first_line + lo

        self._hashed(text, where, path, line_of, first_line)
        self._generic(text, where, path, line_of)
        if in_example_area(path):
            self._persona(text, where, path, line_of, any_case=where == "file name")

    def _hashed(self, text, where, path, line_of, first_line):
        if not self.h.loaded:
            return
        tp = tokens_with_pos(text)
        toks = [t for t, _ in tp]
        salt = self.h.salt
        if self.h.terms:
            for i, n, key in text_term_keys(toks, self.h.maxn):
                if H(salt, key) in self.h.terms:
                    self.add("personal-term", where, path, line_of(tp[i][1]),
                             f"a word from your private Brief ({n} word{'s' if n > 1 else ''}, starting at word {i + 1}). Take it out or write it generally.")
        if self.h.lines:
            for idx, s in enumerate(shingles(toks)):
                if H(salt, s) in self.h.lines:
                    self.add("personal-line", where, path, line_of(tp[idx][1]),
                             "text copied from your private data files. Write it fresh, without your own details.")
            for ln, line in enumerate(text.split("\n")):
                lt = tokens(line)
                if len(line.strip()) >= LONG_LINE and lt and H(salt, line_key(lt)) in self.h.lines:
                    self.add("personal-line", where, path, first_line + ln,
                             "a whole line copied from your private data files.")

    def _generic(self, text, where, path, line_of):
        for m in EMAIL.finditer(text):
            if not email_allowed(m.group()):
                self.add("email", where, path, line_of(m.start()), "an email address. Use dana@example.com in examples.")
        persona_phones = set(CFG["persona"]["phones"])
        for rx in PHONES:
            for m in rx.finditer(text):
                d = _digits(m.group())
                if not (8 <= len(d) <= 15) or d in persona_phones or _boring_number(d[-7:]):
                    continue
                if re.fullmatch(r"(19|20)\d{6,}", d):      # dates and timestamps
                    continue
                self.add("phone", where, path, line_of(m.start()), "a phone number. Use 050-0000000 in examples.")
        for m in ID9.finditer(text):
            d = m.group()
            if israeli_id_ok(d) and not _boring_number(d) and not re.fullmatch(r"(19|20)\d{7}", d):
                self.add("id-number", where, path, line_of(m.start()), "a 9-digit number shaped like an ID number.")
        for m in CARD.finditer(text):
            d = _digits(m.group())
            if 13 <= len(d) <= 19 and luhn_ok(d) and not _boring_number(d) and not d.startswith(("4242", "4000", "5555")):
                self.add("card-number", where, path, line_of(m.start()), "a payment card number.")
        for m in IBAN.finditer(text):
            self.add("bank-account", where, path, line_of(m.start()), "a bank account (IBAN).")
        for m in CHAT_ID.finditer(text):
            if not _boring_number(_digits(m.group())):
                self.add("chat-id", where, path, line_of(m.start()), "a chat id (Telegram/WhatsApp). Use a placeholder.")
        allow_home = {a.lower() for a in CFG["home_path_allow"]}
        for m in HOME.finditer(text):
            name = m.group(1).lower()
            if name not in allow_home and not name.startswith(("$", "<", "{", "%")):
                self.add("home-path", where, path, line_of(m.start()), "a home folder path with a user name. Use ~/ or $HOME.")
        for m in REPO.finditer(text):
            owner, repo = m.group(1), m.group(2)
            if self.repos.is_private(owner, repo):
                self.add("private-repo", where, path, line_of(m.start()), "a link to a repo that is not public.")
        for rx in PRIVATE_HOSTS:
            for m in rx.finditer(text):
                self.add("private-link", where, path, line_of(m.start()), "a link to someone's own service, document or chat.")

    def _persona(self, text, where, path, line_of, any_case=False):
        names = common_names()
        clean = unicodedata.normalize("NFKC", _INVISIBLE.sub("", text))
        for m in _TOKEN.finditer(clean):
            raw = m.group()
            for part in _CAMEL.split(raw):
                t = _clean(part.lower())
                is_hebrew = bool(re.match(r"[֐-׿]", t))
                if is_hebrew:
                    cands = _variants(t)
                elif any_case or (part[:1].isupper() and not part.isupper()):
                    cands = [t]
                else:
                    continue
                if any(name_hash(c) in names for c in cands):
                    self.add("not-dana", where, path, line_of(m.start()),
                             "a real-looking first name in an example or test. Examples use only the fake persona Dana.")
                    break

    # ---- paths
    def scan_path(self, path):
        self.scan_text(path.replace("/", " / "), "file name", path, 0)
        df = CFG["data_files"]
        parts = path.split("/")
        low = [p.lower() for p in parts]
        base = low[-1]
        ext = os.path.splitext(base)[1]
        safe = any(p in df["safe_dirs"] for p in low[:-1])
        if ext in df["extensions_anywhere"]:
            self.add("data-file", "file name", path, 0, f"a {ext} file is personal data by its type; it never belongs here.")
        elif not safe:
            if base in df["names"] or ext in df["extensions_outside_safe"]:
                self.add("data-file", "file name", path, 0, "a data-shaped file. Keep it in your private data repo, or put a fake one under templates/ or examples/.")
            elif any(p in df["dirs"] for p in low[:-1]):
                self.add("data-file", "file name", path, 0, "a data folder. Keep it in your private data repo.")

    # ---- binary files and images
    def scan_blob(self, path, data):
        ext = os.path.splitext(path.lower())[1]
        meta = image_metadata(data, ext)
        if meta:
            self.add("image-metadata", "hidden data", path, 0,
                     f"the file carries hidden metadata ({', '.join(sorted(set(meta)))}). Strip it: exiftool -all= {os.path.basename(path)}")
        text = hidden_text(data)
        if text:
            self.scan_text(text, "hidden text", path, 0)


def image_metadata(data, ext):
    found = []
    if data[:2] == b"\xff\xd8":                      # JPEG
        i = 2
        while i + 4 <= len(data) and data[i] == 0xFF:
            marker = data[i + 1]
            if marker in (0xD9, 0xDA):
                break
            size = int.from_bytes(data[i + 2:i + 4], "big")
            seg = data[i + 4:i + 2 + size]
            if marker == 0xE1:
                found.append("EXIF" if seg.startswith(b"Exif") else "XMP")
            elif marker == 0xED:
                found.append("IPTC")
            elif marker == 0xFE:
                found.append("comment")
            i += 2 + size
    elif data[:8] == b"\x89PNG\r\n\x1a\n":         # PNG
        i = 8
        while i + 8 <= len(data):
            n = int.from_bytes(data[i:i + 4], "big")
            ctype = data[i + 4:i + 8]
            if ctype in (b"tEXt", b"iTXt", b"zTXt"):
                found.append("text chunk")
            elif ctype == b"eXIf":
                found.append("EXIF")
            i += 12 + n
    elif data[:4] == b"RIFF" and data[8:12] == b"WEBP":
        if b"EXIF" in data[12:] or b"XMP " in data[12:]:
            found.append("EXIF/XMP")
    elif data[:3] == b"GIF":
        if b"\x21\xfe" in data or b"XMP DataXMP" in data:
            found.append("comment/XMP")
    elif data[:4] in (b"II*\x00", b"MM\x00*"):
        found.append("TIFF tags")
    elif data[:5] == b"%PDF-":
        if re.search(rb"/(Author|Creator|Title|Subject|Keywords)\s*\((?!\))", data):
            found.append("document info")
    if b"<x:xmpmeta" in data or b"http://ns.adobe.com/xap/" in data:
        found.append("XMP")
    if b"GPSLatitude" in data or b"GPSInfo" in data:
        found.append("GPS location")
    return found


def hidden_text(data):
    """Readable text inside a binary file, including compressed PNG text chunks."""
    pieces = []
    if data[:8] == b"\x89PNG\r\n\x1a\n":
        i = 8
        while i + 8 <= len(data):
            n = int.from_bytes(data[i:i + 4], "big")
            ctype, body = data[i + 4:i + 8], data[i + 8:i + 8 + n]
            try:
                if ctype == b"zTXt":
                    k, _, rest = body.partition(b"\x00")
                    pieces.append(k.decode("latin-1") + " " + zlib.decompress(rest[1:]).decode("latin-1"))
                elif ctype == b"iTXt":
                    k, _, rest = body.partition(b"\x00")
                    flag = rest[0]
                    rest = rest[2:].split(b"\x00", 2)[-1]
                    pieces.append(k.decode("latin-1") + " " + (zlib.decompress(rest) if flag else rest).decode("utf-8", "ignore"))
            except (zlib.error, IndexError):
                pass
            i += 12 + n
    for m in re.finditer(rb"[\x20-\x7e\t]{4,}", data):
        pieces.append(m.group().decode("ascii"))
    for m in re.finditer(rb"(?:[\x20-\x7e]\x00){4,}", data):
        pieces.append(m.group().decode("utf-16-le", "ignore"))
    for m in re.finditer(rb"(?:[\xd7][\x90-\xaa]|[ \x20-\x7e]){4,}", data):   # Hebrew in UTF-8
        s = m.group().decode("utf-8", "ignore")
        if re.search(r"[֐-׿]", s):
            pieces.append(s)
    return "\n".join(pieces)


# ---------------------------------------------------------------- git

def git(repo, *args, text=True):
    cmd = ["git", "-C", repo, "-c", "core.quotepath=off", "-c", "core.hooksPath=/dev/null", *args]
    r = subprocess.run(cmd, capture_output=True)
    if r.returncode != 0:
        raise SystemExit(f"leak-gate: git {' '.join(args[:2])} failed: {r.stderr.decode('utf-8', 'replace').strip()[:300]}")
    return r.stdout.decode("utf-8", "replace") if text else r.stdout


def is_binary(data, path):
    ext = os.path.splitext(path.lower())[1]
    return b"\x00" in data[:8192] or ext in CFG["images"]["extensions"] and ext != ".svg"


def scan_changes(sc, repo, diff_args, blob_of):
    """diff_args: what to compare (e.g. [base, head] or ['--cached']). blob_of(path) -> bytes of the new version."""
    raw = git(repo, "diff", "--no-ext-diff", "--no-textconv", "-M", "--name-status", "-z", *diff_args)
    fields = raw.split("\x00")
    changed, i = [], 0
    while i < len(fields) and fields[i]:
        st = fields[i]
        if st[0] in "RC":
            changed.append((st[0], fields[i + 2]))
            i += 3
        else:
            changed.append((st[0], fields[i + 1]))
            i += 2
    for status, path in changed:
        if status == "D":
            continue
        sc.scan_path(path)
        data = blob_of(path)
        if data is None:
            continue
        if os.path.splitext(path.lower())[1] in CFG["images"]["extensions"] or is_binary(data, path):
            sc.scan_blob(path, data)
        if is_binary(data, path):
            continue
        patch = git(repo, "diff", "--no-ext-diff", "--no-textconv", "-M", "-U0", "--no-color", *diff_args, "--", path)
        block, start, ln, in_hunk = [], None, 0, False
        for line in patch.split("\n"):
            if line.startswith("@@"):
                if block:
                    sc.scan_text("\n".join(block), "text", path, start)
                m = re.search(r"\+(\d+)", line)
                ln = int(m.group(1)) if m else 0
                block, start, in_hunk = [], ln, True
            elif not in_hunk:
                continue                          # file headers (diff --git, ---, +++) come before the first @@
            elif line.startswith("+"):            # every added line, also one whose text starts with ++
                if not block:
                    start = ln
                block.append(line[1:])
                ln += 1
            elif line.startswith("-"):
                if block:
                    sc.scan_text("\n".join(block), "text", path, start)
                    block = []
        if block:
            sc.scan_text("\n".join(block), "text", path, start)


GUARDED_CHECKS = ("leak-gate", "model-review")


def _on_block(text):
    m = re.search(r"(?ms)^on:\s*\n(.*?)(?=^\S)", text + "\nend:")
    return m.group(1).strip() if m else None


def scan_workflows(sc, repo, diff_args, blob_of):
    """A pull request must not add a second check named like a required one (a job that always passes)."""
    raw = git(repo, "diff", "--no-ext-diff", "--no-textconv", "--name-only", "--diff-filter=AMRC", *diff_args)
    main_wf = os.path.join(HERE, "..", "workflows", "leak-gate.yml")
    main_on = None
    if os.path.exists(main_wf):
        with open(main_wf, encoding="utf-8") as f:
            main_on = _on_block(f.read())
    for path in raw.split("\n"):
        if not re.match(r"\.github/workflows/[^/]+\.ya?ml$", path):
            continue
        data = blob_of(path)
        text = data.decode("utf-8", "replace") if data else ""
        names = set(re.findall(r"(?m)^  ([A-Za-z0-9_-]+):\s*$", text)) | set(re.findall(r"(?m)^\s+name:\s*['\"]?([^'\"\n#]+?)['\"]?\s*$", text))
        dynamic = re.search(r"(?m)^\s+name:.*\$\{\{", text)
        if dynamic:
            sc.add("check-name", "workflow", path, 0, "a job name built from an expression could imitate a required check. Use a fixed name.")
        if any(n.strip() in GUARDED_CHECKS for n in names) and _on_block(text) != main_on:
            sc.add("check-name", "workflow", path, 0,
                   "a job named like a required check (leak-gate, model-review) with triggers other than main's leak-gate workflow. It could pass in place of the real gate.")


MANIFEST_LISTS = ("reads", "writes", "needs", "secrets", "local_data")


def manifest_problems(plugin, text, exists):
    """What is wrong with plugins/<plugin>/.claude-plugin/brief.json (interface v2). exists(path) -> bool, plugin-relative."""
    if text is None:
        return ["no .claude-plugin/brief.json (the interface v2 manifest)"]
    try:
        m = json.loads(text)
    except ValueError:
        return ["brief.json is not valid JSON"]
    if not isinstance(m, dict):
        return ["brief.json is not a JSON object"]
    out = []
    if m.get("name") != plugin:
        out.append("name must be the plugin's folder name")
    if m.get("interface") != 2:
        out.append("interface must be 2")
    for key in ("summary", "schedule"):
        if not isinstance(m.get(key), str) or not m.get(key).strip():
            out.append(f"{key} is missing")
    if m.get("runs") not in ("cloud", "mac", "both"):
        out.append("runs must be cloud, mac or both")
    for key in MANIFEST_LISTS:
        if not isinstance(m.get(key), list):
            out.append(f"{key} must be a list")
    if plugin != "brief" and "brief" not in (m.get("needs") or []):
        out.append("needs must include brief")
    if not isinstance(m.get("config_format"), int):
        out.append("config_format must be a number")
    for key in ("morning", "heartbeat"):
        v = m.get(key)
        if v not in (None, "none") and not (isinstance(v, str) and exists(v)):
            out.append(f"{key} must name a file in the plugin, or none")
    sample = m.get("sample")
    if not (isinstance(sample, str) and exists(sample)):
        out.append("sample must name a sample-message file in the plugin (what the person receives; persona Dana only)")
    return out


def _tree_has(repo, rev, path):
    if rev == EMPTY_TREE:
        return False
    r = subprocess.run(["git", "-C", repo, "cat-file", "-e", f"{rev}:{path}"], capture_output=True)
    return r.returncode == 0


def _blob_text(repo, rev, path):
    if not _tree_has(repo, rev, path):
        return None
    return git(repo, "cat-file", "blob", f"{rev}:{path}")


def scan_manifests(sc, repo, base, head):
    """A plugin a pull request adds or changes needs its v2 manifest and a Dana-only sample message.
    Plugins that were already on main without a manifest only get a warning until they are migrated."""
    changed = git(repo, "diff", "--no-ext-diff", "--name-only", "--diff-filter=AMRC", base, head).split("\n")
    plugins = sorted({p.split("/")[1] for p in changed if p.startswith("plugins/") and p.count("/") >= 2})
    for name in plugins:
        root = f"plugins/{name}"
        if not _tree_has(repo, head, f"{root}/.claude-plugin/plugin.json"):
            continue                                  # not a plugin folder (or removed)
        text = _blob_text(repo, head, f"{root}/.claude-plugin/brief.json")
        probs = manifest_problems(name, text, lambda rel: _tree_has(repo, head, f"{root}/{rel}"))
        if not probs:
            continue
        grandfathered = (_tree_has(repo, base, f"{root}/.claude-plugin/plugin.json")
                         and not _tree_has(repo, base, f"{root}/.claude-plugin/brief.json"))
        msg = "; ".join(probs)
        if grandfathered:
            sc.warn("manifest", root, f"not migrated to interface v2 yet: {msg}")
        else:
            sc.add("manifest", "plugin", f"{root}/.claude-plugin/brief.json", 0, msg)


def missing_manifests(repo, rev):
    """Every plugin at rev and what its manifest lacks (the migration list)."""
    out = {}
    for line in git(repo, "ls-tree", "-d", "--name-only", rev, "plugins/").split("\n"):
        if not line:
            continue
        name = line.split("/")[1]
        if not _tree_has(repo, rev, f"{line}/.claude-plugin/plugin.json"):
            continue
        probs = manifest_problems(name, _blob_text(repo, rev, f"{line}/.claude-plugin/brief.json"),
                                  lambda rel: _tree_has(repo, rev, f"{line}/{rel}"))
        if probs:
            out[name] = probs
    return out


# GitHub's merge commit starts "Merge pull request #N from <owner>/<branch>". The <owner>/ part names
# whose branch it is, not a repo, so drop it, only in a commit with two parents; the branch name and the rest
# of the message are still scanned.
_GH_MERGE = re.compile(r"\A(Merge pull request #\d+ from )[A-Za-z0-9-]+/(\S+)$", re.M)


def _merge_line_as_branch(body):
    return _GH_MERGE.sub(r"\1branch \2", body, count=1)


def scan_messages(sc, repo, rng):
    log = git(repo, "log", "--format=%H%x1f%P%x1f%ae%x1f%ce%x1f%B%x1e", rng)
    for rec in log.split("\x1e"):
        rec = rec.strip("\n")
        if not rec:
            continue
        sha, parents, ae, ce, body = rec.split("\x1f", 4)
        where = f"commit message {sha[:7]}"
        if len(parents.split()) > 1:   # only a real merge commit carries GitHub's merge line
            body = _merge_line_as_branch(body)
        sc.scan_text(body, where, None, 1)
        for e in {ae, ce}:
            if e and not email_allowed(e):
                sc.add("commit-email", f"commit {sha[:7]}", None, 0,
                       "the commit's author or committer email is a real address. Use your GitHub noreply address: "
                       "git config user.email <id>+<user>@users.noreply.github.com, and turn on 'Keep my email addresses private' on GitHub.")


# ---------------------------------------------------------------- output

def report(findings, as_json=False, warnings=()):
    if as_json:
        print(json.dumps(findings, ensure_ascii=False, indent=1))
        if warnings:
            print(json.dumps(list(warnings), ensure_ascii=False), file=sys.stderr)
        return
    gh = os.environ.get("GITHUB_ACTIONS") == "true"
    for w in warnings:
        print(f"WARN [{w['rule']}] {w['path']}: {w['msg']}")
        if gh:
            print(f"::warning title=leak-gate {w['rule']}::{w['path']}: {w['msg']}")
    for f in findings:
        loc = f["path"] + (f":{f['line']}" if f["line"] else "") if f["path"] else ""
        line = f"LEAK [{f['rule']}] {f['where']}{(' ' + loc) if loc else ''}: {f['msg']}"
        print(line)
        if gh and f["path"]:
            print(f"::error file={f['path']},line={max(f['line'], 1)},title=leak-gate {f['rule']}::{f['msg']}")
    if findings:
        print(f"\nleak-gate: FAILED, {len(findings)} finding(s). Nothing above shows the value it found; open the place named and look.")
    else:
        print("leak-gate: clean")


def walk_files(root):
    for d, dirs, files in os.walk(root):
        dirs[:] = [x for x in dirs if x != ".git"]
        for f in files:
            yield os.path.join(d, f)


def main(argv=None):
    ap = argparse.ArgumentParser(description="leak-gate scanner")
    ap.add_argument("--hashes", help="hash list file (default: env secrets, then ~/.config/leak-gate/hashes.json)")
    ap.add_argument("--require-hashes", action="store_true", help="fail if no personal word list is loaded")
    ap.add_argument("--check-repos-online", action="store_true", help="ask GitHub whether linked repos are public")
    ap.add_argument("--json", action="store_true")
    sub = ap.add_subparsers(dest="cmd", required=True)
    p = sub.add_parser("diff"); p.add_argument("--repo", default="."); p.add_argument("--base", required=True); p.add_argument("--head", required=True)
    p.add_argument("--messages", action="store_true", help="also scan the commit messages in base..head")
    p.add_argument("--text", action="append", default=[], help="NAME=FILE: extra text to scan (PR title, body, branch)")
    p = sub.add_parser("staged"); p.add_argument("--repo", default=".")
    p = sub.add_parser("message"); p.add_argument("file")
    p = sub.add_parser("tree"); p.add_argument("--repo", default="."); p.add_argument("--rev", default="HEAD")
    p = sub.add_parser("history"); p.add_argument("--repo", default=".")
    p = sub.add_parser("manifests", help="list plugins not yet migrated to the interface v2 manifest (report only)")
    p.add_argument("--repo", default="."); p.add_argument("--rev", default="HEAD")
    p = sub.add_parser("build")
    p.add_argument("--terms", required=True, help="one term per line; a leading ! means keep even if the public repo has it")
    p.add_argument("--lines", nargs="*", default=[], help="private data files whose long lines are protected")
    p.add_argument("--public-tree", action="append", default=[], help="folder of text meant to be public (the public repo, its source): terms and lines already there are dropped (and listed). Repeatable.")
    p.add_argument("--out", required=True)
    p.add_argument("--secrets-dir", help="also write the secret chunks LEAK_HASHES_1.. as files here")
    p.add_argument("--show-dropped", action="store_true", help="print dropped and live terms (private terminal only)")
    a = ap.parse_args(argv)

    if a.cmd == "build":
        terms = []
        with open(a.terms, encoding="utf-8") as f:
            for line in f:
                line = line.strip()
                if not line or line.startswith("#"):
                    continue
                keep = line.startswith("!")
                terms.append((line.lstrip("!").strip(), keep))
        sources = []
        for p in a.lines:
            try:
                with open(p, encoding="utf-8", errors="ignore") as f:
                    sources.append(f.read())
            except OSError:
                pass
        rep = {}
        payload = build_payload(terms, sources, a.public_tree, report=rep)
        os.makedirs(os.path.dirname(os.path.abspath(a.out)), exist_ok=True)
        with open(a.out, "w", encoding="utf-8") as f:
            json.dump(payload, f)
        os.chmod(a.out, 0o600)
        if a.secrets_dir:
            os.makedirs(a.secrets_dir, exist_ok=True)
            for i, chunk in enumerate(split_for_secrets(payload), 1):
                with open(os.path.join(a.secrets_dir, f"LEAK_HASHES_{i}"), "w") as f:
                    f.write(chunk)
        h = Hashes(payload)
        print(f"leak-gate build: {len(h.terms)} term hashes, {len(h.lines)} line hashes, "
              f"{len(split_for_secrets(payload)) - split_for_secrets(payload).count(UNUSED_SLOT)} secret(s); "
              f"{len(rep.get('dropped', []))} terms dropped as already public, {len(rep.get('live', []))} kept terms ARE in the public repo")
        if a.show_dropped:
            for t in rep.get("dropped", []):
                print("  dropped:", t)
            for t in rep.get("live", []):
                print("  LIVE IN PUBLIC REPO:", t)
        return 1 if rep.get("live") else 0

    if a.cmd == "manifests":
        miss = missing_manifests(a.repo, a.rev)
        for name, probs in miss.items():
            print(f"plugins/{name}: {'; '.join(probs)}")
        print(f"manifests: {len(miss)} plugin(s) not migrated" if miss else "manifests: every plugin has a valid v2 manifest")
        return 0

    hashes = Hashes.load(a.hashes)
    sc = Scanner(hashes, RepoChecker(online=a.check_repos_online))
    if a.require_hashes and not hashes.loaded:
        sc.add("no-word-list", "setup", None, 0, "the personal word list (LEAK_HASHES_* secrets) is not loaded, so the gate cannot check. Failing closed.")
    elif not hashes.loaded:
        print("leak-gate: note: no personal word list loaded; only the generic checks ran.", file=sys.stderr)

    if a.cmd == "diff":
        base = a.base if a.base.strip("0") else EMPTY_TREE
        blob = lambda p: git(a.repo, "cat-file", "blob", f"{a.head}:{p}", text=False)
        scan_changes(sc, a.repo, [base, a.head], blob)
        scan_workflows(sc, a.repo, [base, a.head], blob)
        scan_manifests(sc, a.repo, base, a.head)
        if a.messages:
            rng = a.head if base == EMPTY_TREE else f"{base}..{a.head}"
            scan_messages(sc, a.repo, rng)
        for spec in a.text:
            name, _, path = spec.partition("=")
            with open(path, encoding="utf-8", errors="replace") as f:
                sc.scan_text(f.read(), name, None, 1)
    elif a.cmd == "staged":
        has_head = subprocess.run(["git", "-C", a.repo, "rev-parse", "--verify", "-q", "HEAD"], capture_output=True).returncode == 0
        args = ["--cached"] + ([] if has_head else [EMPTY_TREE])
        scan_changes(sc, a.repo, args, lambda p: git(a.repo, "show", f":{p}", text=False))
    elif a.cmd == "message":
        with open(a.file, encoding="utf-8", errors="replace") as f:
            msg = "\n".join(l for l in f.read().split("\n") if not l.startswith("#"))
        sc.scan_text(msg, "commit message", None, 1)
    elif a.cmd == "tree":
        rev = git(a.repo, "rev-parse", a.rev).strip()
        scan_changes(sc, a.repo, [EMPTY_TREE, rev], lambda p: git(a.repo, "cat-file", "blob", f"{rev}:{p}", text=False))
    elif a.cmd == "history":
        for sha in git(a.repo, "rev-list", "--reverse", "HEAD").split():
            parents = git(a.repo, "rev-list", "--parents", "-n", "1", sha).split()[1:]
            base = parents[0] if parents else EMPTY_TREE
            before = len(sc.findings)
            scan_changes(sc, a.repo, [base, sha], lambda p, s=sha: git(a.repo, "cat-file", "blob", f"{s}:{p}", text=False))
            scan_messages(sc, a.repo, f"{sha}^!" if parents else sha)
            for f in sc.findings[before:]:
                if "commit" not in f["where"]:
                    f["where"] = f"{f['where']} (commit {sha[:7]})"
    report(sc.findings, a.json, sc.warnings)
    return 1 if sc.findings else 0


if __name__ == "__main__":
    sys.exit(main())
