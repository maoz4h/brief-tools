"""Review page choices: kept -> upload + reference; rejected -> deleted + negatives."""
import _isolate  # noqa: F401  (fake home and data folder; first, before any script)
import json
import urllib.error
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
    import review
except ImportError:
    faces = None


def unit(v):
    v = np.asarray(v, np.float32)
    return v / np.linalg.norm(v)


class FakeMatcher:
    def __init__(self, by_name):
        self.by_name = by_name

    def load(self, path):
        return path.name

    def faces(self, name):
        return [faces.Face((0, 0, 50, 50), f) for f in self.by_name.get(name, [])]


@unittest.skipIf(faces is None, "needs OpenCV")
class TestApply(unittest.TestCase):
    def test_kept_and_rejected(self):
        t = Path(tempfile.mkdtemp())
        (t / "refs-extra").mkdir()
        np.save(t / "refs-extra" / "older.npy", np.stack([unit([1, 0, 0])]))
        w = t / "work"
        w.mkdir()
        files = {}
        for n in ("a.jpg", "b.jpg", "c.jpg"):
            files[n] = w / n
            files[n].write_bytes(b"x")
        (w / "photos.json").write_text(json.dumps({"matched_files": [str(files["a.jpg"]), str(files["b.jpg"])],
                                                   "maybe_files": [str(files["c.jpg"])]}))
        items = review.candidates([w])
        for it in items:
            it["who"] = "older"
        m = FakeMatcher({"a.jpg": [unit([1, 0.1, 0])], "b.jpg": [unit([0.9, 0.4, 0]), unit([0, 0, 1])],
                         "c.jpg": [unit([1, 0.05, 0])]})
        # keep a (sure) and c (maybe); reject b (sure)
        keep = {i: Path(it["file"]).name != "b.jpg" for i, it in enumerate(items)}

        # (a "blur" answer is tested below)
        orig = review.REFS
        review.REFS = t / "refs"
        try:
            s = review.apply(items, keep, private=t, matcher=m)
        finally:
            review.REFS = orig
        self.assertEqual((s["kept_sure"], s["rejected_sure"], s["kept_maybe"]), (1, 1, 1))
        self.assertFalse(files["b.jpg"].exists())
        res = json.loads((w / "photos.json").read_text())
        self.assertEqual(sorted(Path(f).name for f in res["matched_files"]), ["a.jpg", "c.jpg"])
        self.assertEqual(res["maybe_files"], [])
        self.assertEqual(len(np.load(t / "refs-extra" / "older.npy")), 3)
        negs = np.load(t / "negatives" / "older.npy")
        self.assertEqual(len(negs), 1)  # only b's face that resembled the child, not the unrelated one

    def test_negative_vetoes_a_lookalike(self):
        refs = {"older": np.stack([unit([1, 0, 0])])}
        f = unit([0.9, 0.3, 0])
        self.assertGreater(faces.face_score(f, "older", refs), 0.9)
        negs = {"older": np.stack([unit([0.9, 0.31, 0])])}
        self.assertEqual(faces.face_score(f, "older", refs, negs), -1.0)


if __name__ == "__main__":
    unittest.main()


@unittest.skipIf(faces is None, "needs OpenCV")
class TestServe(unittest.TestCase):
    def test_draft_kept_and_token_required(self):
        import io
        import re
        import threading
        import urllib.request
        from contextlib import redirect_stdout
        t = Path(tempfile.mkdtemp())
        (t / "t").mkdir()
        items = [{"sure": True, "who": "older", "group": "g"}, {"sure": False, "who": "older", "group": "g"}]
        draft = t / "draft.json"
        draft.write_text('{"1": true}')
        buf, out = io.StringIO(), {}
        th = threading.Thread(target=lambda: out.update(r=review.serve(items, t, 10, False, draft)))
        with redirect_stdout(buf):
            th.start()
            for _ in range(50):
                if "URL=" in buf.getvalue():
                    break
                threading.Event().wait(0.05)
        url = re.search(r"URL=(\S+)", buf.getvalue()).group(1)
        base, token = url.rsplit("/", 1)
        page = urllib.request.urlopen(url).read().decode()
        self.assertIn('{"1": true}', page)  # earlier choices come back
        bad = urllib.request.Request(base + "/save", data=b"{}", method="POST")
        with self.assertRaises(urllib.error.HTTPError):
            urllib.request.urlopen(bad)
        req = urllib.request.Request(base + "/draft", data=b'{"0": false, "1": true}', method="POST",
                                     headers={"X-Token": token})
        urllib.request.urlopen(req)
        self.assertEqual(json.loads(draft.read_text()), {"0": False, "1": True})
        req = urllib.request.Request(base + "/save", data=b'{"0": false, "1": true}', method="POST",
                                     headers={"X-Token": token})
        urllib.request.urlopen(req)
        th.join(5)
        self.assertEqual(out["r"], {0: False, 1: True})


@unittest.skipIf(faces is None, "needs OpenCV")
class TestBlurAnswer(unittest.TestCase):
    def test_blur_not_uploaded_not_negative(self):
        t = Path(tempfile.mkdtemp())
        (t / "refs-extra").mkdir()
        np.save(t / "refs-extra" / "older.npy", np.stack([unit([1, 0, 0])]))
        w = t / "work"
        w.mkdir()
        f = w / "a.jpg"
        f.write_bytes(b"x")
        (w / "photos.json").write_text(json.dumps({"matched_files": [str(f)], "maybe_files": []}))
        items = review.candidates([w])
        items[0]["who"] = "older"
        orig = review.REFS
        review.REFS = t / "refs"
        try:
            s = review.apply(items, {0: "blur"}, private=t, matcher=FakeMatcher({"a.jpg": [unit([1, 0.1, 0])]}))
        finally:
            review.REFS = orig
        self.assertEqual(s["not_in_focus"], 1)
        self.assertFalse(f.exists())
        self.assertFalse((t / "negatives" / "older.npy").exists())
        self.assertEqual(json.loads((w / "photos.json").read_text())["matched_files"], [])
        self.assertEqual(review.choice("blur"), "blur")
        self.assertIs(review.choice(1), True)
