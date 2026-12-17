"""Upload step with a fake Google Photos (no network, no Keychain)."""
import _isolate  # noqa: F401  (fake home and data folder; first, before any script)
import json
import sys
import tempfile
import types
import unittest
from argparse import Namespace
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "skills/group-digest/scripts"))
import digest  # noqa: E402


class FakePhotos:
    calls = []

    def album(self, album_id, title):
        FakePhotos.calls.append(("album", album_id, title))
        return album_id or "ALBUM1", "https://photos.example/album"

    def upload(self, path):
        FakePhotos.calls.append(("upload", path.name))
        return "tok-" + path.name

    def add_batch(self, album_id, items):
        FakePhotos.calls.append(("batch", album_id, len(items)))
        return [not n.startswith("bad") for _, n in items]


class TestUpload(unittest.TestCase):
    def setUp(self):
        t = Path(tempfile.mkdtemp())
        digest.PRIVATE, digest.CONFIG = t / "private", t / "private/config.json"
        digest.CONFIG.parent.mkdir(parents=True)
        digest.CONFIG.write_text(json.dumps({"photos": "upload-then-delete"}))
        self.out = t / "pics"
        (self.out / "maybe").mkdir(parents=True)
        (self.out / "maybe" / "m.jpg").write_bytes(b"maybe")
        files = []
        for name, data in (("a.jpg", b"aaa"), ("bad.jpg", b"bbb"), ("c.jpg", b"ccc")):
            (self.out / name).write_bytes(data)
            files.append(str(self.out / name))
        self.work = t / "w"
        self.work.mkdir()
        (self.work / "meta.json").write_text(json.dumps({"slug": "gan", "group": "gan"}))
        (self.work / "photos.json").write_text(json.dumps({"out": str(self.out), "matched_files": files,
                                                           "maybe_files": [str(self.out / "maybe" / "m.jpg")]}))
        mod = types.ModuleType("gphotos")
        mod.Photos, mod.PhotosError = FakePhotos, Exception
        sys.modules["gphotos"] = mod
        FakePhotos.calls = []

    def test_one_batch_with_maybe_marks_only_confirmed(self):
        digest.cmd_upload(Namespace(work=str(self.work), album=None, with_maybe=True))
        self.assertEqual([c for c in FakePhotos.calls if c[0] == "batch"], [("batch", "ALBUM1", 4)])
        # the Mac copies stay for 12 hours (housekeeping deletes the confirmed ones later)
        for f in ("a.jpg", "c.jpg", "bad.jpg", "maybe/m.jpg"):
            self.assertTrue((self.out / f).exists(), f)
        done = json.loads((digest.PRIVATE / "uploaded.json").read_text())
        self.assertEqual(sorted(v["name"] for v in done.values()), ["a.jpg", "c.jpg", "m.jpg"])  # not bad.jpg
        self.assertEqual(json.loads(digest.CONFIG.read_text())["album_ids"], {"pics": "ALBUM1"})

    def test_second_run_skips_already_uploaded(self):
        digest.cmd_upload(Namespace(work=str(self.work), album=None, with_maybe=True))
        (self.out / "a2.jpg").write_bytes(b"aaa")  # same photo from the other group
        (self.work / "photos.json").write_text(json.dumps({"out": str(self.out), "matched_files": [str(self.out / "a2.jpg")]}))
        FakePhotos.calls = []
        digest.cmd_upload(Namespace(work=str(self.work), album=None, with_maybe=True))
        self.assertEqual(FakePhotos.calls, [])
        self.assertTrue((self.out / "a2.jpg").exists())  # left for housekeeping, never deleted here

    def test_keep_uploads_nothing(self):
        digest.CONFIG.write_text(json.dumps({"photos": "keep"}))
        digest.cmd_upload(Namespace(work=str(self.work), album=None, with_maybe=True))
        self.assertEqual(FakePhotos.calls, [])
        self.assertFalse((digest.PRIVATE / "uploaded.json").exists())

    def test_no_photos_setting_means_keep(self):
        digest.CONFIG.write_text(json.dumps({}))
        digest.cmd_upload(Namespace(work=str(self.work), album=None, with_maybe=True))
        self.assertEqual(FakePhotos.calls, [])

    def test_both_uploads(self):
        digest.CONFIG.write_text(json.dumps({"photos": "both"}))
        digest.cmd_upload(Namespace(work=str(self.work), album=None, with_maybe=False))
        self.assertEqual([c for c in FakePhotos.calls if c[0] == "batch"], [("batch", "ALBUM1", 3)])
        self.assertTrue((self.out / "a.jpg").exists())


if __name__ == "__main__":
    unittest.main()
