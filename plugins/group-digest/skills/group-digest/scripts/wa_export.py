"""Turn rows read from WhatsApp Web into a normal iPhone-format export
("_chat.txt" + media files in one zip), so the rest of group-digest reads it
exactly like a zip the user exported. No browser here: plain data in, a file out.

A row: {"pre": data-pre-plain-text, e.g. "[20:15, 13/12/2026] Name: ",
        "text": message text, "media": [file names saved next to the chat]}
"""
from __future__ import annotations

import re
import zipfile
from datetime import datetime, timedelta
from pathlib import Path

_PRE = re.compile(r"^\[(\d{1,2}):(\d{2})(?:\s*([AaPp])\.?\s?[Mm]\.?)?,\s*(\d{1,2})[./](\d{1,2})[./](\d{2,4})\]\s?(.*?):\s*$")
SAFE_NAME = re.compile(r"^[\w\-]{1,80}\.(jpg|jpeg|png|webp|pdf)$", re.I)


def _clean(pre: str) -> str:
    return (pre or "").replace("\u202f", " ").replace("\u200e", "").replace("\u200f", "")


def date_order(pres: list[str]) -> bool:
    """True when the dates are month-first (12/14/2026, a US-English browser).
    Decided from dates whose day is over 12; when none is, day-first (the reader
    starts Chrome in British English). Contradicting dates: refuse to guess."""
    first_big = second_big = False
    for pre in pres:
        m = _PRE.match(_clean(pre))
        if m:
            first_big |= int(m.group(4)) > 12
            second_big |= int(m.group(5)) > 12
    if first_big and second_big:
        raise ValueError("dates in two different orders; not guessing")
    return second_big


def parse_pre(pre: str, month_first: bool = False) -> tuple[datetime, str] | None:
    m = _PRE.match(_clean(pre))
    if not m:
        return None
    hh, mm, ap, d, mo, y, sender = m.groups()
    if month_first:
        d, mo = mo, d
    hh, y = int(hh), int(y)
    if ap:
        hh = hh % 12 + (12 if ap.lower() == "p" else 0)
    if y < 100:
        y += 2000
    try:
        return datetime(y, int(mo), int(d), hh, int(mm)), sender.strip()
    except ValueError:
        return None


_LEADING = re.compile(r"^[\s‎‏‪-‮⁦-⁩﻿]+")


def _one_line_safe(text: str) -> str:
    """Every line after the first is indented, so no line inside a message can
    look like a new message header (iPhone or Android form, with or without the
    invisible direction marks the parser strips)."""
    lines = text.splitlines()
    if not lines:
        return ""
    return "\n".join([_LEADING.sub("", lines[0])] + ["    " + l for l in lines[1:]])


def rows_to_chat(rows: list[dict], month_first: bool = False) -> str:
    out = []
    for r in rows:
        p = parse_pre(r.get("pre", ""), month_first)
        if not p:
            continue
        dt, sender = p
        if dt > datetime.now() + timedelta(minutes=10):
            continue  # never in the future: it would freeze this group's "read up to" mark
        head = f"[{dt:%d/%m/%Y, %H:%M:%S}] {sender}: "
        body = _one_line_safe(str(r.get("text") or "").strip())
        media = [n for n in r.get("media", []) if SAFE_NAME.match(n)]
        if not body and not media:
            continue
        lines = [head + (body or f"<attached: {media[0]}>")]
        for n in (media if body else media[1:]):
            lines.append(f"[{dt:%d/%m/%Y, %H:%M:%S}] {sender}: <attached: {n}>")
        out += lines
    return "\n".join(out) + ("\n" if out else "")


def write_zip(rows: list[dict], media_dir: Path, dest: Path, month_first: bool = False) -> Path:
    """dest: the zip to create. Only media files with safe names that rows point to."""
    with zipfile.ZipFile(dest, "x") as z:
        z.writestr("_chat.txt", rows_to_chat(rows, month_first))
        for r in rows:
            for n in r.get("media", []):
                f = media_dir / n
                if SAFE_NAME.match(n) and f.is_file() and f.parent == media_dir:
                    z.write(f, n)
    return dest
