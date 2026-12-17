"""Daily cleanup: temp, outbox, Chrome caches (never the WhatsApp login), log, state caps."""
import _isolate  # noqa: F401  (fake home and data folder; first, before any script)
import json
import os
import sys
import tempfile
import time
import unittest
from datetime import datetime, timedelta
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "skills/group-digest/scripts"))
import housekeeping as hk  # noqa: E402


class TestHousekeeping(unittest.TestCase):
    def setUp(self):
        self.t = Path(tempfile.mkdtemp())

    def test_profile_caches_go_login_stays(self):
        prof = self.t / "wa-profile"
        for rel in ("GraphiteDawnCache/x", "Crashpad/x", "Default/Cache/x", "Default/Code Cache/x",
                    "Default/GPUCache/x", "Default/Shared Dictionary/x", "Default/Service Worker/CacheStorage/x",
                    "Default/IndexedDB/https_web.whatsapp.com_0.indexeddb.leveldb/x", "Default/Local Storage/x",
                    "Default/Session Storage/x", "Default/Cookies", "Default/Preferences",
                    "Default/Service Worker/Database/x", "Default/Service Worker/ScriptCache/x"):
            f = prof / rel
            f.parent.mkdir(parents=True, exist_ok=True)
            f.write_text("x")
        self.assertTrue(hk.clean_profile(prof, check_running=False))
        left = sorted(str(p.relative_to(prof)) for p in prof.rglob("*") if p.is_file())
        for keep in hk.KEEP:
            self.assertTrue(any(l.startswith("Default/" + keep) for l in left), keep)
        for gone in ("GraphiteDawnCache", "Crashpad", "Default/Cache", "Default/Code Cache", "Default/GPUCache",
                     "Default/Shared Dictionary", "Default/Service Worker/CacheStorage"):
            self.assertFalse(any(l.startswith(gone + "/") for l in left), gone)

    def test_temp_dirs_only_ours(self):
        for n in ("gd-wa-abc", "group-digest-xyz", "someone-else", "gd-wa-running"):
            (self.t / n).mkdir()
        past = time.time() - 4 * 3600
        for n in ("gd-wa-abc", "group-digest-xyz", "someone-else"):
            os.utime(self.t / n, (past, past))
        hk.clean_temp(self.t)
        self.assertEqual(sorted(p.name for p in self.t.iterdir()), ["gd-wa-running", "someone-else"])

    def test_undated_log_is_kept(self):
        log = self.t / "g.log"
        log.write_text("no dates here\n")
        hk.trim_log(log)
        self.assertEqual(log.read_text(), "no dates here\n")

    def test_size_of_files(self):
        (self.t / "a").write_bytes(b"x" * 2_000_000)
        self.assertAlmostEqual(hk.size_mb(self.t), 2.0)

    def outbox(self):
        box = self.t / "outbox"
        (box / "גן החמניות" / "maybe").mkdir(parents=True, exist_ok=True)
        (box / "גן החמניות" / "up.jpg").write_bytes(b"uploaded")
        (box / "גן החמניות" / "never.jpg").write_bytes(b"never uploaded")
        (box / "גן החמניות" / "maybe" / "m.jpg").write_bytes(b"maybe")
        return box

    LATER = 13 * 3600

    def test_outbox_recent_stays_under_every_setting(self):
        for mode in ("upload-then-delete", "keep", "both"):
            box = self.outbox()
            r = hk.clean_outbox(box, now=time.time(), cfg={"photos": mode},
                                uploaded={hk._sha(box / "גן החמניות" / "up.jpg")}, keep_root=self.t / "Pictures")
            self.assertEqual(r, {"deleted": 0, "moved": 0}, mode)
            self.assertTrue((box / "גן החמניות" / "never.jpg").exists())

    def test_outbox_upload_then_delete_removes_only_uploaded(self):
        box = self.outbox()
        up = hk._sha(box / "גן החמניות" / "up.jpg")
        r = hk.clean_outbox(box, now=time.time() + self.LATER, cfg={"photos": "upload-then-delete"},
                            uploaded={up}, keep_root=self.t / "Pictures")
        self.assertEqual(r, {"deleted": 1, "moved": 0})
        self.assertFalse((box / "גן החמניות" / "up.jpg").exists())
        self.assertTrue((box / "גן החמניות" / "never.jpg").exists())       # never uploaded: never deleted
        self.assertTrue((box / "גן החמניות" / "maybe" / "m.jpg").exists())
        self.assertFalse((self.t / "Pictures").exists())

    def _moved(self, cfg):
        box = self.outbox()
        keep = self.t / "Pictures" / "group-digest"
        r = hk.clean_outbox(box, now=time.time() + self.LATER, cfg=cfg,
                            uploaded={hk._sha(box / "גן החמניות" / "up.jpg")}, keep_root=keep)
        self.assertEqual(r, {"deleted": 0, "moved": 3})
        self.assertEqual(list(box.iterdir()), [])
        for f in ("up.jpg", "never.jpg", "maybe/m.jpg"):
            self.assertTrue((keep / "גן החמניות" / f).is_file(), f)
        return keep

    def test_outbox_keep_moves_everything_to_the_photos_folder(self):
        self._moved({"photos": "keep"})

    def test_outbox_both_moves_everything_to_the_photos_folder(self):
        self._moved({"photos": "both"})

    def test_outbox_no_setting_means_keep(self):
        self._moved({})

    def test_outbox_move_never_overwrites(self):
        keep = self.t / "Pictures" / "group-digest"
        (keep / "גן החמניות").mkdir(parents=True)
        (keep / "גן החמניות" / "never.jpg").write_bytes(b"older photo")
        box = self.outbox()
        hk.clean_outbox(box, now=time.time() + self.LATER, cfg={"photos": "keep"}, keep_root=keep)
        self.assertEqual((keep / "גן החמניות" / "never.jpg").read_bytes(), b"older photo")
        self.assertEqual((keep / "גן החמניות" / "never~1.jpg").read_bytes(), b"never uploaded")

    def test_outbox_default_folder_is_in_pictures(self):
        import settings
        self.assertEqual(settings.photos_folder({}), settings.home() / "Pictures" / "group-digest")

    def test_log_keeps_30_days(self):
        log = self.t / "g.log"
        old = (datetime.now() - timedelta(days=40)).isoformat(timespec="seconds")
        new = (datetime.now() - timedelta(days=2)).isoformat(timespec="seconds")
        log.write_text(f"{old} OLD\n  detail\n{new} NEW\n  detail2\n")
        hk.trim_log(log)
        self.assertEqual(log.read_text(), f"{new} NEW\n  detail2\n")

    def test_labels_capped_per_group(self):
        hk.STATE = self.t
        hk.PRIVATE = self.t
        labels = [{"group": "A", "text": str(i)} for i in range(400)] + [{"group": "B", "text": "b"}]
        (self.t / "notice-labels.json").write_text(json.dumps(labels))
        hk.cap_state()
        kept = json.loads((self.t / "notice-labels.json").read_text())
        self.assertEqual(sum(l["group"] == "A" for l in kept), hk.LABELS_PER_GROUP)
        self.assertEqual(kept[-1]["group"], "B")
        self.assertEqual(kept[0]["text"], "100")


if __name__ == "__main__":
    unittest.main()
