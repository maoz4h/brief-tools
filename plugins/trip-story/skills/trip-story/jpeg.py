"""Read and clean JPEG files with the standard library: size, time taken and place in; only the picture out."""
import re
import struct
from datetime import datetime

_MARK = re.compile(rb"\xff+[^\x00\xd0-\xd7\xff]")


class NotJpeg(ValueError):
    pass


def segments(raw):
    """[(marker, start, end)] up to the end of the picture. What a phone appends after it (a short video, a second
    picture with its own place) comes after the end marker and is never listed."""
    if raw[:2] != b"\xff\xd8":
        raise NotJpeg("not a JPEG")
    out, i = [], 2
    while i + 2 <= len(raw):
        while raw[i:i + 2] == b"\xff\xff":
            i += 1
        if raw[i:i + 1] != b"\xff" or i + 2 > len(raw):
            break
        m = raw[i + 1]
        if m == 0xD9:
            return out + [(m, i, i + 2)]
        if i + 4 > len(raw):
            break
        end = i + 2 + struct.unpack(">H", raw[i + 2:i + 4])[0]
        if end > len(raw) or end < i + 4:
            break
        if m == 0xDA:  # the picture's own data follows, up to the next real marker
            nxt = _MARK.search(raw, end)
            if not nxt:
                break
            end = nxt.start()
        out.append((m, i, end))
        i = end
    raise NotJpeg("a broken JPEG")


def _tiff(block):
    """{tag: value} for the few tags we use, from the main, photo and GPS parts of an EXIF block."""
    if block[:6] != b"Exif\0\0":
        return {}
    t = block[6:]
    e = {b"MM": ">", b"II": "<"}.get(t[:2])
    if not e:
        return {}
    size = {2: 1, 3: 2, 4: 4, 5: 8}

    def ifd(at):
        got = {}
        for k in range(struct.unpack(e + "H", t[at:at + 2])[0]):
            p = at + 2 + 12 * k
            tag, kind, n = struct.unpack(e + "HHI", t[p:p + 8])
            if kind not in size or n > 200:
                continue
            q = p + 8 if size[kind] * n <= 4 else struct.unpack(e + "I", t[p + 8:p + 12])[0]
            if kind == 2:
                got[tag] = t[q:q + n].split(b"\0")[0].decode("ascii", "replace")
            elif kind == 5:
                v = struct.unpack(e + "II" * n, t[q:q + 8 * n])
                got[tag] = [a / b if b else 0.0 for a, b in zip(v[::2], v[1::2])]
            else:
                got[tag] = struct.unpack(e + {3: "H", 4: "I"}[kind], t[q:q + size[kind]])[0]
        return got

    main = ifd(struct.unpack(e + "I", t[4:8])[0])
    if 0x8769 in main:
        main.update({k: v for k, v in ifd(main[0x8769]).items() if k in (0x9003, 0x9004)})
    if 0x8825 in main:
        main["gps"] = ifd(main[0x8825])
    return main


def _notes(out, x):
    if x.get(0x112) in range(1, 9):
        out["turn"] = x[0x112]
    for tag in (0x9003, 0x9004):
        try:
            out["taken"] = out["taken"] or datetime.strptime(str(x.get(tag))[:19], "%Y:%m:%d %H:%M:%S")
        except ValueError:
            pass
    g = x.get("gps") or {}
    if g.get(2) is None or g.get(4) is None or len(g[2]) != 3 or len(g[4]) != 3:
        return
    la = sum(v / d for v, d in zip(g[2], (1, 60, 3600))) * (-1 if g.get(1) == "S" else 1)
    lo = sum(v / d for v, d in zip(g[4], (1, 60, 3600))) * (-1 if g.get(3) == "W" else 1)
    if (la or lo) and abs(la) <= 90 and abs(lo) <= 180:
        out["at"] = (la, lo)


def info(raw):
    """{"w", "h" (as seen, after turning), "turn", "taken", "at"}."""
    out = {"w": 0, "h": 0, "turn": 1, "taken": None, "at": None}
    for m, a, b in segments(raw):
        if 0xC0 <= m <= 0xCF and m not in (0xC4, 0xC8, 0xCC):
            out["h"], out["w"] = struct.unpack(">HH", raw[a + 5:a + 9])
        elif m == 0xE1 and raw[a + 4:a + 10] == b"Exif\0\0":
            try:
                _notes(out, _tiff(raw[a + 4:b]))
            except (struct.error, IndexError, KeyError, TypeError, ValueError, OverflowError):
                continue  # a damaged note: the picture is still good
    if out["turn"] >= 5:
        out["w"], out["h"] = out["h"], out["w"]
    return out


def exif(turn=1, taken=None):
    """A new, tiny EXIF segment: which way is up and, when given, the time. Nothing else."""
    n = 2 if taken else 1
    data = b"MM\0*\0\0\0\x08" + struct.pack(">H", n) + struct.pack(">HHIHH", 0x112, 3, 1, turn, 0)
    if taken:
        t = taken.strftime("%Y:%m:%d %H:%M:%S").encode() + b"\0"
        sub = 8 + 2 + 12 * n + 4
        data += struct.pack(">HHII", 0x8769, 4, 1, sub) + b"\0" * 4
        data += struct.pack(">H", 1) + struct.pack(">HHII", 0x9003, 2, len(t), sub + 18) + b"\0" * 4 + t
    else:
        data += b"\0" * 4
    data = b"Exif\0\0" + data
    return b"\xff\xe1" + struct.pack(">H", len(data) + 2) + data


def clean(raw, turn=None, taken=None):
    """The same picture, untouched, with every note in the file removed: place, camera, thumbnails, captions, and
    anything appended after it. Keeps the colour profile and which way is up."""
    segs = segments(raw)
    if turn is None:
        turn = info(raw)["turn"]
    out = [b"\xff\xd8", exif(turn, taken)]
    for m, a, b in segs:
        body = raw[a + 4:b]
        if m == 0xFE or (0xE0 <= m <= 0xEF and not (
                (m == 0xE2 and body.startswith(b"ICC_PROFILE\0")) or (m == 0xEE and body.startswith(b"Adobe"))
                or (m == 0xE0 and body.startswith(b"JFIF\0")))):
            continue
        out.append(raw[a:b])
    return b"".join(out)
