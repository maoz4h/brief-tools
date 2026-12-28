"""Draw HTML into pictures of an exact size with Chrome, and put pictures in a PDF."""
import glob
import os
import shutil
import struct
import subprocess
import tempfile
import time
from urllib.parse import quote

import jpeg
import photos
from timeline import TripError

PLACES = ("/Applications/Google Chrome.app/Contents/MacOS/Google Chrome",
          "/Applications/Chromium.app/Contents/MacOS/Chromium")
WAIT = 90


def chrome():
    for p in (os.environ.get("TRIP_STORY_CHROME"), *PLACES, os.path.expanduser("~" + PLACES[0]),
              shutil.which("google-chrome"), shutil.which("chromium")):
        if p and os.path.isfile(p):
            return p
    raise TripError("the album needs Google Chrome on this computer to draw the pages")


def png_size(path):
    try:
        with open(path, "rb") as f:
            head = f.read(24)
            f.seek(-12, 2)
            whole = f.read()[4:8] == b"IEND"
        return struct.unpack(">II", head[16:24]) if whole and head[:8] == b"\x89PNG\r\n\x1a\n" else None
    except (OSError, struct.error):
        return None


def draw(html_path, png_path, w, h):
    """One picture, exactly w by h. Chrome runs with its own empty profile, and is closed when the picture is there."""
    prog = chrome()
    if os.path.exists(png_path):
        os.remove(png_path)
    prof = tempfile.mkdtemp()  # removed by hand: Chrome may still write there for a moment
    try:
        p = subprocess.Popen([prog, "--headless=new", "--user-data-dir=" + prof, "--no-first-run", "--mute-audio",
                              "--disable-extensions", "--hide-scrollbars", "--force-device-scale-factor=1",
                              "--window-size=%d,%d" % (w, h), "--virtual-time-budget=8000",
                              "--screenshot=" + png_path, "file://" + _url(html_path)],
                             stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)
        try:
            end = time.time() + WAIT
            while time.time() < end and not png_size(png_path):
                if p.poll() is not None and not png_size(png_path):
                    break
                time.sleep(0.2)
        finally:
            if p.poll() is None:
                p.terminate()
                try:
                    p.wait(10)
                except subprocess.TimeoutExpired:
                    p.kill()
                    p.wait()
    finally:
        shutil.rmtree(prof, ignore_errors=True)
    got = png_size(png_path)
    if got != (w, h):
        raise TripError("Chrome drew %s instead of %d by %d" % ("nothing" if not got else "%d by %d" % got, w, h))


def _url(path):
    return quote(os.path.abspath(path))


def to_print(png_path, jpg_path, taken, max_mb):
    """The JPEG to upload: under the size limit, with only its made-up time in it."""
    for quality in (94, 88, 80, 70):
        if not photos.to_jpeg(png_path, jpg_path, None, quality):
            raise TripError("couldn't save " + os.path.basename(jpg_path))
        with open(jpg_path, "rb") as f:
            raw = jpeg.clean(f.read(), 1, taken)
        if len(raw) < max_mb * 1000000:
            with open(jpg_path, "wb") as f:
                f.write(raw)
            return
    raise TripError(os.path.basename(jpg_path) + " is still over %d MB" % max_mb)


def pdf(jpgs, out, page_w=800):
    """A PDF to leaf through: one picture a page."""
    objs = [b"<</Type/Catalog/Pages 2 0 R>>", None]
    kids = []
    for path in jpgs:
        with open(path, "rb") as f:
            raw = f.read()
        x = jpeg.info(raw)
        n = len(objs) + 1
        h = page_w * x["h"] / x["w"]
        draw_ = b"q %d 0 0 %.2f 0 0 cm /I Do Q" % (page_w, h)
        objs.append(b"<</Type/Page/Parent 2 0 R/MediaBox[0 0 %d %.2f]/Resources<</XObject<</I %d 0 R>>>>/Contents %d 0 R>>"
                    % (page_w, h, n + 1, n + 2))
        objs.append(b"<</Type/XObject/Subtype/Image/Width %d/Height %d/ColorSpace/DeviceRGB/BitsPerComponent 8"
                    b"/Filter/DCTDecode/Length %d>>\nstream\n" % (x["w"], x["h"], len(raw)) + raw + b"\nendstream")
        objs.append(b"<</Length %d>>\nstream\n" % len(draw_) + draw_ + b"\nendstream")
        kids.append(b"%d 0 R" % n)
    objs[1] = b"<</Type/Pages/Count %d/Kids[%s]>>" % (len(kids), b" ".join(kids))
    with open(out, "wb") as f:
        f.write(b"%PDF-1.4\n")
        at = []
        for i, o in enumerate(objs, 1):
            at.append(f.tell())
            f.write(b"%d 0 obj\n" % i + o + b"\nendobj\n")
        x = f.tell()
        f.write(b"xref\n0 %d\n0000000000 65535 f \n" % (len(objs) + 1) + b"".join(b"%010d 00000 n \n" % a for a in at))
        f.write(b"trailer\n<</Size %d/Root 1 0 R>>\nstartxref\n%d\n%%%%EOF\n" % (len(objs) + 1, x))


def clear(folder, pattern):
    for f in glob.glob(os.path.join(glob.escape(folder), pattern)):
        os.remove(f)
