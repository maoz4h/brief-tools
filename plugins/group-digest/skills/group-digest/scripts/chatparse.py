"""Parse a WhatsApp chat export (.txt) into messages.

Handles the Android export ("14/12/2026, 18:30 - Name: text") and the iPhone
export ("[14/12/2026, 18:30:05] Name: text"), with '/', '.' or '-' between the
date parts, 2- or 4-digit years, 12- or 24-hour times, the invisible direction
marks WhatsApp adds around Hebrew text, multi-line messages, and media lines
("IMG-...jpg (file attached)", "<attached: ...jpg>", and their Hebrew forms).

Standard library only, so it can be tested without the face-matching packages.
"""
from __future__ import annotations

import re
from dataclasses import dataclass, field
from datetime import datetime

# Direction marks, BOM and narrow no-break spaces WhatsApp puts in exports.
_INVISIBLE = dict.fromkeys(map(ord, "‎‏‪‫‬‭‮﻿⁦⁧⁨⁩"), None)
_SPACES = {0x202F: " ", 0x00A0: " "}

_DATE = r"(\d{1,2})[./-](\d{1,2})[./-](\d{2,4})"
_TIME = r"(\d{1,2}):(\d{2})(?::(\d{2}))?\s*([AaPp]\.?\s?[Mm]\.?)?"
IPHONE_RE = re.compile(r"^\[" + _DATE + r",?\s+" + _TIME + r"\]\s?(.*)$")
ANDROID_RE = re.compile(r"^" + _DATE + r",?\s+" + _TIME + r"\s[-–]\s(.*)$")
SENDER_RE = re.compile(r"^([^:\n]{1,80}?):\s(.*)$", re.S)

MEDIA_EXT = ("jpg", "jpeg", "png", "webp", "heic", "gif", "mp4", "mov", "3gp", "webm",
             "opus", "ogg", "m4a", "mp3", "aac", "wav", "pdf", "doc", "docx", "xls",
             "xlsx", "ppt", "pptx", "vcf", "txt", "zip")
_FILE_RE = re.compile(r"([\w\-.]+\.(?:" + "|".join(MEDIA_EXT) + r"))\b", re.I)

IMAGE_EXT = {".jpg", ".jpeg", ".png", ".webp", ".heic"}
VIDEO_EXT = {".mp4", ".mov", ".3gp", ".webm", ".gif"}
AUDIO_EXT = {".opus", ".ogg", ".m4a", ".mp3", ".aac", ".wav"}


# Media the export left out: "image omitted" (iPhone, Mac app), "<Media omitted>"
# (Android) and Hebrew forms. The Mac app leaves out media it has not downloaded.
OMITTED_RE = re.compile(
    r"\b(image|video|audio|sticker|GIF|document|photo) omitted\b|<Media omitted>|<המדיה לא נכללה>"
    r"|(תמונה|סרטון|וידאו|שמע|מדבקה|מסמך) הושמט(ה)?", re.I)


@dataclass
class Message:
    dt: datetime
    sender: str | None  # None for system lines ("X added Y")
    text: str
    attachments: list[str] = field(default_factory=list)
    omitted: int = 0  # media items the export left out


def clean(line: str) -> str:
    return line.translate(_INVISIBLE).translate(_SPACES).rstrip("\r")


def _header(line: str):
    """Return (style, groups) if the line starts a new message, else None."""
    m = IPHONE_RE.match(line)
    if m:
        return "iphone", m.groups()
    m = ANDROID_RE.match(line)
    if m:
        return "android", m.groups()
    return None


def detect_day_first(lines: list[str]) -> bool:
    """True for day/month/year. Decided from the data: a first part above 12
    means day-first, a second part above 12 means month-first. Most of the
    world uses day-first, so that is the default when every date is ambiguous."""
    for line in lines:
        h = _header(line)
        if not h:
            continue
        a, b = int(h[1][0]), int(h[1][1])
        if a > 12:
            return True
        if b > 12:
            return False
    return True


def _to_datetime(g, day_first: bool) -> datetime:
    a, b, y, hh, mm, ss, ampm = g[:7]
    day, month = (int(a), int(b)) if day_first else (int(b), int(a))
    year = int(y)
    if year < 100:
        year += 2000
    hour = int(hh)
    if ampm:
        pm = ampm.lower().startswith("p")
        if pm and hour < 12:
            hour += 12
        if not pm and hour == 12:
            hour = 0
    return datetime(year, month, day, hour, int(mm), int(ss or 0))


def _attachments(text: str, known_files: set[str] | None) -> tuple[list[str], str]:
    """Find attached file names in a message and strip the attachment markup."""
    found = []
    if known_files is None:
        for name in _FILE_RE.findall(text):
            if name not in found:
                found.append(name)
    else:
        # Exact names from the export, longest first, so names with spaces
        # ("לוח זמנים.pdf") work and "a.jpg" does not match inside "aa.jpg".
        probe = text
        for name in sorted(known_files, key=len, reverse=True):
            if name in probe:
                found.append(name)
                probe = probe.replace(name, "\0")
        found.sort(key=text.find)
    for name in found:
        esc = re.escape(name)
        # iPhone: "<attached: NAME>" / "<מצורף: NAME>"
        text = re.sub(r"<[^<>\n]{0,40}:\s*" + esc + r"\s*>", "", text)
        # Android: "NAME (file attached)" / "NAME (קובץ מצורף)"
        text = re.sub(esc + r"\s*\([^()\n]{0,40}\)", "", text)
        text = text.replace(name, "")
    return found, text.strip()


def parse(raw: str, known_files: set[str] | None = None) -> list[Message]:
    """Parse the whole export text. known_files: names of files in the export,
    so only real attachments are picked up (None: take any file-like name)."""
    lines = [clean(l) for l in raw.splitlines()]
    day_first = detect_day_first(lines)
    msgs: list[Message] = []
    cur = None  # (dt, body)
    bodies: list[tuple[datetime, str]] = []
    for line in lines:
        h = _header(line)
        dt = None
        if h:
            try:
                dt = _to_datetime(h[1], day_first)
            except ValueError:
                dt = None  # looks like a header but isn't a real date (31.02, 13/45): part of the message
        if dt is not None:
            if cur:
                bodies.append(cur)
            cur = (dt, h[1][7])
        elif cur is not None:
            cur = (cur[0], cur[1] + "\n" + line)
        # lines before the first header are ignored
    if cur:
        bodies.append(cur)
    for dt, body in bodies:
        m = SENDER_RE.match(body)
        sender, text = (m.group(1).strip(), m.group(2)) if m else (None, body)
        files, text = _attachments(text, known_files)
        omitted = len(OMITTED_RE.findall(text))
        if omitted:
            text = OMITTED_RE.sub("", text).strip()
        msgs.append(Message(dt, sender, text.rstrip(), files, omitted))
    return msgs


def kind(name: str) -> str:
    ext = "." + name.rsplit(".", 1)[-1].lower() if "." in name else ""
    if name.upper().startswith("STK-") or ext == ".gif":
        return "sticker"
    if ext in IMAGE_EXT:
        return "image"
    if ext in VIDEO_EXT:
        return "video"
    if ext in AUDIO_EXT:
        return "audio"
    return "document"


def render(m: Message) -> str:
    """One message as plain text for the model. Attachments appear only as
    counts and document names, never as image content."""
    head = f"[{m.dt:%Y-%m-%d %H:%M}] {m.sender or '(system)'}: "
    tags = []
    kinds = [kind(a) for a in m.attachments]
    for k, label in (("image", "photo"), ("video", "video"), ("audio", "voice/audio"), ("sticker", "sticker")):
        n = kinds.count(k)
        if n:
            tags.append(f"[{n} {label}{'s' if n > 1 else ''}]")
    if m.omitted:
        tags.append(f"[{m.omitted} media not in export]")
    for a in m.attachments:
        if kind(a) == "document":
            tags.append(f"[file: {a}]")
    text = m.text.replace("\n", "\n    ")
    return head + " ".join(x for x in [text, *tags] if x)
