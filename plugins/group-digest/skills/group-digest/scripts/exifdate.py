"""Write the time a photo was sent in the chat into its EXIF, so Google Photos
sorts it by that moment and not by the export time. A real EXIF date that the
file still has is kept."""
from __future__ import annotations

from datetime import datetime
from pathlib import Path
from zoneinfo import ZoneInfo

import piexif

import settings

TZ = None  # the person's zone (settings.time_zone()); tests set it


def stamp(path: Path, sent: str) -> bool:
    """sent: the chat message time, in the person's local time, ISO (2026-12-04T12:09:00).
    Returns True if the date was written."""
    if path.suffix.lower() not in (".jpg", ".jpeg") or not sent or "T" not in sent:
        return False
    when = datetime.fromisoformat(sent[:19]).replace(tzinfo=TZ or ZoneInfo(settings.time_zone()))
    try:
        exif = piexif.load(str(path))
    except Exception:
        exif = {"0th": {}, "Exif": {}, "GPS": {}, "1st": {}, "thumbnail": None}
    if exif.get("Exif", {}).get(piexif.ExifIFD.DateTimeOriginal):
        return False
    text = when.strftime("%Y:%m:%d %H:%M:%S").encode()
    off = when.strftime("%z")
    off = (off[:3] + ":" + off[3:]).encode()
    exif.setdefault("Exif", {})
    exif["Exif"][piexif.ExifIFD.DateTimeOriginal] = text
    exif["Exif"][piexif.ExifIFD.DateTimeDigitized] = text
    exif["Exif"][piexif.ExifIFD.OffsetTimeOriginal] = off
    exif["Exif"][piexif.ExifIFD.OffsetTimeDigitized] = off
    exif.setdefault("0th", {})[piexif.ImageIFD.DateTime] = text
    exif["thumbnail"] = None
    exif.pop("1st", None)
    piexif.insert(piexif.dump(exif), str(path))
    return True
