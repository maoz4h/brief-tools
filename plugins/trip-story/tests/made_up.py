"""A made-up trip for the tests: Dana's weekend at places that don't exist, with a made-up home."""
import json
import os
import shutil
import struct
import subprocess
import sys
import tempfile
import unittest
import zlib
from pathlib import Path

HERE = Path(__file__).resolve().parent
SKILL = HERE.parent / "skills" / "trip-story"
sys.path.insert(0, str(SKILL))
HOME = (10.12345, 20.54321)
CAFE, LAKE, INN = (10.4, 20.8), (10.5, 20.9), (10.6, 21.0)
MAC = sys.platform == "darwin" and shutil.which("sips")


def ll(p):
    return "%.7f°, %.7f°" % p


def visit(a, b, at, pid="PLACE_made_up_1", score=0.9, kind="UNKNOWN", level=0):
    return {"startTime": a + ":00.000+02:00", "endTime": b + ":00.000+02:00", "visit": {
        "hierarchyLevel": level, "probability": 0.9,
        "topCandidate": {"placeId": pid, "semanticType": kind, "probability": score,
                         "placeLocation": {"latLng": ll(at)}}}}


def path(points):
    return {"startTime": points[0][0] + ":00.000+02:00", "endTime": points[-1][0] + ":00.000+02:00",
            "timelinePath": [{"point": ll(p), "time": t + ":00.000+02:00"} for t, p in points]}


def export(profile=True):
    """Friday from home to a cafe, a lake and an inn; Saturday back home. The week before must never show."""
    segs = [
        visit("2030-05-03T09:00", "2030-05-03T11:00", (11.7777, 22.7777), "PLACE_other_week"),
        visit("2030-05-09T20:00", "2030-05-10T09:00", HOME, "PLACE_home_home", 0.99, "HOME"),
        path([("2030-05-10T09:05", (10.12999, 20.54999)), ("2030-05-10T09:40", (10.3, 20.7))]),
        visit("2030-05-10T10:00", "2030-05-10T11:00", CAFE, "PLACE_cafe_cafe"),
        path([("2030-05-10T11:10", (10.43, 20.83)), ("2030-05-10T11:20", (10.46, 20.86))]),
        visit("2030-05-10T11:30", "2030-05-10T14:00", LAKE, "PLACE_lake_lake", 0.3),
        visit("2030-05-10T15:00", "2030-05-11T10:00", INN, "PLACE_inn_inn_"),
        path([("2030-05-10T15:10", INN), ("2030-05-10T15:40", INN), ("2030-05-10T18:00", (10.602, 21.0)),
              ("2030-05-10T18:30", (10.602, 21.0)), ("2030-05-10T19:00", (10.602, 21.0))]),
        path([("2030-05-11T10:30", (10.3, 20.71)), ("2030-05-11T11:00", (10.12777, 20.54777))]),
        visit("2030-05-11T11:10", "2030-05-11T20:00", HOME, "PLACE_home_home", 0.99, "HOME"),
    ]
    data = {"semanticSegments": segs}
    if profile:
        data["userLocationProfile"] = {"frequentPlaces": [
            {"placeId": "PLACE_home_home", "placeLocation": ll(HOME), "label": "HOME"}]}
    return data


def png(w, h, rgb=(120, 160, 90)):
    def chunk(k, d):
        return struct.pack(">I", len(d)) + k + d + struct.pack(">I", zlib.crc32(k + d))
    row = b"\0" + bytes(rgb) * w
    return (b"\x89PNG\r\n\x1a\n" + chunk(b"IHDR", struct.pack(">IIBBBBB", w, h, 8, 2, 0, 0, 0))
            + chunk(b"IDAT", zlib.compress(row * h, 1)) + chunk(b"IEND", b""))


def exif_gps(taken, at, orientation=1):
    """An EXIF block like a phone writes: orientation, the time, and where the picture was taken."""
    def rat(v):
        d = int(v)
        m = int((v - d) * 60)
        s = round(((v - d) * 60 - m) * 60 * 100)
        return struct.pack(">IIIIII", d, 1, m, 1, s, 100)
    t = taken.encode() + b"\0"
    ifd0, sub, gps = 8, 8 + 2 + 36 + 4, 8 + 2 + 36 + 4 + 2 + 12 + 4
    data = gps + 2 + 48 + 4
    out = b"MM\0*" + struct.pack(">I", ifd0) + struct.pack(">H", 3)
    out += struct.pack(">HHIHH", 0x112, 3, 1, orientation, 0)
    out += struct.pack(">HHII", 0x8769, 4, 1, sub) + struct.pack(">HHII", 0x8825, 4, 1, gps) + b"\0" * 4
    out += struct.pack(">H", 1) + struct.pack(">HHII", 0x9003, 2, len(t), data) + b"\0" * 4
    out += struct.pack(">H", 4) + struct.pack(">HHI", 1, 2, 2) + b"N\0\0\0"
    out += struct.pack(">HHII", 2, 5, 3, data + 20) + struct.pack(">HHI", 3, 2, 2) + b"E\0\0\0"
    out += struct.pack(">HHII", 4, 5, 3, data + 44) + b"\0" * 4
    return out + t + rat(at[0]) + rat(at[1])


class Case(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.addCleanup(self.tmp.cleanup)
        self.dir = Path(self.tmp.name).resolve()

    def timeline(self, data=None):
        f = self.dir / "Timeline.json"
        f.write_text(json.dumps(data or export()), encoding="utf-8")
        return str(f)

    def photo(self, name, taken="2030:05:10 10:30:00", at=CAFE, size=(1600, 1200), orientation=1, tail=b"",
              rgb=(120, 160, 90)):
        """A real JPEG with a phone's EXIF, made on the spot (needs a Mac's sips)."""
        d = self.dir / "in"
        d.mkdir(exist_ok=True)
        src = self.dir / "x.png"
        src.write_bytes(png(size[0], size[1], rgb))
        out = d / name
        subprocess.run(["sips", "-s", "format", "jpeg", str(src), "--out", str(out)], check=True,
                       stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)
        raw = out.read_bytes()
        block = b"Exif\0\0" + exif_gps(taken, at, orientation)
        out.write_bytes(raw[:2] + b"\xff\xe1" + struct.pack(">H", len(block) + 2) + block + raw[2:] + tail)
        return out

    def run_cli(self, *args, stdin=None, ok=True):
        r = subprocess.run([sys.executable, "-I", str(SKILL / "trip.py"), *map(str, args)], capture_output=True,
                           text=True, input=stdin, env={**os.environ, "PYTHONDONTWRITEBYTECODE": "1"})
        if ok:
            self.assertEqual(r.returncode, 0, r.stdout + r.stderr)
        self.assertNotIn("Traceback", r.stderr)
        return r.stdout + r.stderr
