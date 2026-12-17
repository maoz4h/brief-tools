"""Top-3 scoring and references adopted from labeled group faces."""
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
    import faces
except ImportError:  # needs OpenCV
    faces = None


def unit(v):
    v = np.asarray(v, dtype=np.float32)
    return v / np.linalg.norm(v)


@unittest.skipIf(faces is None, "OpenCV not installed")
class TestScoring(unittest.TestCase):
    def test_one_lookalike_reference_is_not_enough(self):
        f = unit([1, 0, 0])
        mat = np.stack([unit([1, 0.1, 0])] + [unit([0, 1, 0]), unit([0, 0, 1])] * 5)
        self.assertLess(faces.person_score(f, mat), 0.5)  # max would be ~0.99
        mat3 = np.stack([unit([1, 0.1, 0]), unit([1, 0.2, 0]), unit([1, 0, 0.1])] + [unit([0, 1, 0])] * 8)
        self.assertGreater(faces.person_score(f, mat3), 0.9)

    def test_extra_references_merged(self):
        t = Path(tempfile.mkdtemp())
        (t / "refs-extra").mkdir()
        np.save(t / "refs-extra" / "A.npy", np.stack([unit([1, 0, 0]), unit([0, 1, 0])]))
        refs, _ = faces.load_refs(None, t / "refs", t / "refs-cache.npz")
        self.assertEqual(refs["A"].shape, (2, 3))


if __name__ == "__main__":
    unittest.main()
