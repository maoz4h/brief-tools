"""Only the delta since the last successful run: state moves only on finish."""
import _isolate  # noqa: F401  (fake home and data folder; first, before any script)
import json
import os
import subprocess
import sys
import tempfile
import unittest
import zipfile
from argparse import Namespace
from pathlib import Path

SCRIPTS = Path(__file__).resolve().parents[1] / "skills/group-digest/scripts"
sys.path.insert(0, str(SCRIPTS))
import digest  # noqa: E402
import albums  # noqa: E402

CHAT = "14/12/2026, 08:01 - גננת: שלום\n14/12/2026, 08:02 - גננת: מחר חופש\n"


def cli(home, *args):
    env = dict(os.environ, GROUP_DIGEST_DATA=str(home), HOME=str(Path(home).parent))
    r = subprocess.run([sys.executable, "-I", str(SCRIPTS / "digest.py"), *args], capture_output=True, text=True, env=env)
    return r.stdout + r.stderr


class TestWhatsAppDelta(unittest.TestCase):
    def test_failed_run_retries_same_delta(self):
        t = Path(tempfile.mkdtemp())
        z = t / "WhatsApp Chat - גן.zip"
        with zipfile.ZipFile(z, "w") as f:
            f.writestr("_chat.txt", CHAT)
        self.assertIn("2 new of 2", cli(t / "h", "prepare", str(z), "--work", str(t / "w1")))
        # run "fails": no finish. The next run sees the same messages again.
        self.assertIn("2 new of 2", cli(t / "h", "prepare", str(z), "--work", str(t / "w2")))
        cli(t / "h", "finish", "--work", str(t / "w2"))
        self.assertIn("0 new of 2", cli(t / "h", "prepare", str(z), "--work", str(t / "w3")))


class TestAlbumDelta(unittest.TestCase):
    def setUp(self):
        self.t = Path(tempfile.mkdtemp())
        digest.STATE = self.t / "state"
        digest.PRIVATE = self.t
        self.items = ["A1", "A2"]
        self.calls = []

        def fake_fetch(link, dest, skip_ids=frozenset()):
            self.calls.append(set(skip_ids))
            new = [i for i in self.items if i not in skip_ids]
            dest.mkdir(parents=True, exist_ok=True)
            for i in new:
                (dest / f"{i}.jpg").write_bytes(b"x")
            return {"title": "חנוכה", "album_id": "AL", "found": len(self.items), "new": len(new),
                    "downloaded": len(new), "partial": False,
                    "files": [("2026-12-06", f"{i}.jpg") for i in new], "ids": new}
        albums.fetch_album = fake_fetch
        self.link = "https://photos.google.com/share/abc"

    def run_albums(self, name):
        w = self.t / name
        digest.cmd_albums(Namespace(work=str(w), link=[self.link], group="גן", again=False))
        return json.loads((w / "meta.json").read_text())

    def finish(self, name):
        digest.cmd_finish(Namespace(work=str(self.t / name), no_state=False, trash_zip=False))

    def test_new_photos_in_known_album_and_retry_after_failure(self):
        m = self.run_albums("w1")
        self.assertEqual(len(m["attachments"]), 2)
        # failed run (no finish): same delta again
        m = self.run_albums("w2")
        self.assertEqual(len(m["attachments"]), 2)
        self.finish("w2")
        # teacher adds a photo to the same album: only that one is fetched
        self.items.append("A3")
        m = self.run_albums("w3")
        self.assertEqual([f for _, f in m["attachments"]], ["A3.jpg"])
        self.assertEqual(self.calls[-1], {"A1", "A2"})
        self.finish("w3")
        m = self.run_albums("w4")
        self.assertEqual(m["attachments"], [])


if __name__ == "__main__":
    unittest.main()
