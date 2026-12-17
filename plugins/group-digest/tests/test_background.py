"""A matched child who is only in the background is not a subject of the photo."""
import _isolate  # noqa: F401  (fake home and data folder; first, before any script)
import sys
import unittest
from pathlib import Path

try:
    import numpy as np
except ImportError:  # plain python3: these need the venv setup.sh makes
    raise unittest.SkipTest("needs numpy (the group-digest venv)")

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "skills/group-digest/scripts"))
try:
    import cv2
    import faces
except ImportError:
    faces = None


def F(x, y, w):
    return faces.Face((x, y, w, w), np.zeros(128, np.float32))


@unittest.skipIf(faces is None, "needs OpenCV")
class TestFocus(unittest.TestCase):
    def setUp(self):
        rng = np.random.default_rng(0)
        self.img = np.full((1000, 1000, 3), 128, np.uint8)
        self.img[0:300, 0:300] = rng.integers(0, 255, (300, 300, 3))  # sharp area

    def test_tiny_face_is_background(self):
        self.assertFalse(faces.in_focus(self.img, [F(0, 0, 200), F(500, 500, 10)], 1))

    def test_large_face_is_subject(self):
        self.assertTrue(faces.in_focus(self.img, [F(0, 0, 200)], 0))

    def test_rule_size_and_sharpness_both_needed(self):
        big = F(0, 0, 200)                                   # sharp area, the biggest
        self.assertTrue(faces.in_focus(self.img, [big, F(50, 50, 160)], 1))    # 64% size, sharp: upload
        self.assertFalse(faces.in_focus(self.img, [big, F(50, 50, 150)], 1))   # 56% size: no
        self.assertFalse(faces.in_focus(self.img, [big, F(500, 500, 200)], 1)) # same size, blurred: no
        self.assertFalse(faces.in_focus(self.img, [big, F(0, 0, 200), F(500, 500, 60)], 2))  # 3rd, small

    def test_only_face_in_a_flat_photo_is_in_focus(self):
        flat = np.full((500, 500, 3), 128, np.uint8)
        self.assertTrue(faces.in_focus(flat, [F(100, 100, 100)], 0))


if __name__ == "__main__":
    unittest.main()
