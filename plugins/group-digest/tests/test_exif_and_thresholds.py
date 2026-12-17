"""Chat time into EXIF; per-child thresholds."""
import _isolate  # noqa: F401  (fake home and data folder; first, before any script)
import sys
import tempfile
import unittest
from pathlib import Path

try:
    import numpy as np
except ImportError:  # plain python3: these need the venv setup.sh makes
    raise unittest.SkipTest("needs numpy (the group-digest venv)")

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "skills/group-digest/scripts"))
try:
    import cv2
    import piexif
    import exifdate
    from zoneinfo import ZoneInfo
    exifdate.TZ = ZoneInfo("Europe/Helsinki")  # a fixed zone with +02:00 in winter and +03:00 in summer
except ImportError:
    cv2 = None


@unittest.skipIf(cv2 is None, "needs the skill venv (OpenCV, piexif)")
class TestExif(unittest.TestCase):
    def jpg(self):
        p = Path(tempfile.mkdtemp()) / "IMG-20261204-WA0001.jpg"
        cv2.imwrite(str(p), np.zeros((20, 20, 3), np.uint8))
        return p

    def test_writes_sent_time_with_zone_offset(self):
        p = self.jpg()
        self.assertTrue(exifdate.stamp(p, "2026-12-04T12:09:00"))
        e = piexif.load(str(p))["Exif"]
        self.assertEqual(e[piexif.ExifIFD.DateTimeOriginal], b"2026:12:04 12:09:00")
        self.assertEqual(e[piexif.ExifIFD.OffsetTimeOriginal], b"+02:00")
        q = self.jpg()
        exifdate.stamp(q, "2026-07-01T09:00:00")
        self.assertEqual(piexif.load(str(q))["Exif"][piexif.ExifIFD.OffsetTimeOriginal], b"+03:00")
        self.assertIsNotNone(cv2.imread(str(p)))

    def test_keeps_real_date(self):
        p = self.jpg()
        exifdate.stamp(p, "2025-01-01T10:00:00")
        self.assertFalse(exifdate.stamp(p, "2026-12-04T12:09:00"))
        self.assertEqual(piexif.load(str(p))["Exif"][piexif.ExifIFD.DateTimeOriginal], b"2025:01:01 10:00:00")

    def test_skips_date_only_and_non_jpeg(self):
        p = self.jpg()
        self.assertFalse(exifdate.stamp(p, ""))
        self.assertFalse(exifdate.stamp(p.with_suffix(".png"), "2026-12-04T12:09:00"))


@unittest.skipIf(cv2 is None, "needs OpenCV")
class TestPersonScore(unittest.TestCase):
    def test_few_references_use_nearest(self):
        import faces
        f = np.array([1, 0, 0], np.float32)
        few = np.array([[1, 0, 0], [0, 1, 0]], np.float32)
        self.assertAlmostEqual(faces.person_score(f, few), 1.0)
        many = np.array([[1, 0, 0]] + [[0, 1, 0]] * 11, np.float32)
        self.assertAlmostEqual(faces.person_score(f, many), 1 / 3, places=5)


if __name__ == "__main__":
    unittest.main()
