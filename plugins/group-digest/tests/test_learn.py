"""Learning from the user's deletions in Google Photos (fake API)."""
import _isolate  # noqa: F401  (fake home and data folder; first, before any script)
import json
import sys
import tempfile
import unittest
from pathlib import Path

try:
    import numpy as np
except ImportError:  # plain python3: these need the venv setup.sh makes
    raise unittest.SkipTest("needs numpy (the group-digest venv)")

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "skills/group-digest/scripts"))
import learn  # noqa: E402


class FakePhotos:
    def __init__(self, present):
        self.present = present
        self.asked = []

    def album_items(self, album_id):
        self.asked.append(album_id)
        return [{"id": i, "filename": ""} for i in self.present]


F = [0.1] * 128


class TestLearn(unittest.TestCase):
    def setUp(self):
        t = Path(tempfile.mkdtemp())
        learn.PRIVATE, learn.STATE = t, t / "state"
        learn.CONFIG = t / "config.json"
        learn.LABELS = t / "state" / "deletion-labels.json"
        learn.CONFIG.write_text(json.dumps({"album_ids": {"A": "aid"},
                                            "person_thresholds": {"older": [0.58, 0.5]}}))
        self.t = t

    def write(self, up):
        (self.t / "uploaded.json").write_text(json.dumps(up))

    def test_deleted_items_become_labels_once(self):
        self.write({"h1": {"album": "A", "media_id": "m1", "person": "older", "score": 0.7, "feature": F},
                    "h2": {"album": "A", "media_id": "m2", "person": "older", "score": 0.7, "feature": F},
                    "h3": {"album": "A"}})  # an old upload with no media id: not tracked
        r = learn.check(FakePhotos(["m2"]))
        self.assertEqual((r["tracked"], r["deleted"], r["negatives"]), (2, 1, 0))
        labels = json.loads(learn.LABELS.read_text())
        self.assertEqual([(x["media_id"], x["kept"]) for x in labels], [("m1", False)])
        self.assertNotIn("feature", labels[0])
        self.assertEqual(learn.check(FakePhotos(["m2"]))["deleted"], 0)

    def test_only_borderline_deletions_become_negatives(self):
        self.write({"a": {"album": "A", "media_id": "m1", "person": "older", "score": 0.60, "feature": F},
                    "b": {"album": "A", "media_id": "m2", "person": "older", "score": 0.75, "feature": F}})
        r = learn.check(FakePhotos([]))
        self.assertEqual((r["deleted"], r["negatives"]), (2, 1))
        neg = np.load(self.t / "negatives" / "older.npy")
        self.assertEqual(neg.shape, (1, 128))

    def test_album_without_id_is_never_counted_deleted(self):
        self.write({"a": {"album": "Unknown", "media_id": "m1", "person": "older", "score": 0.6, "feature": F}})
        ph = FakePhotos([])
        r = learn.check(ph)
        self.assertEqual((r["tracked"], r["deleted"]), (0, 0))
        self.assertEqual(ph.asked, [])


if __name__ == "__main__":
    unittest.main()
