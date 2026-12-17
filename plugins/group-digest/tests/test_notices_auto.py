"""Morning hand-off file and the unattended photo run (no network)."""
import _isolate  # noqa: F401  (fake home and data folder; first, before any script)
import json
import sys
import tempfile
import unittest
from datetime import date
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "skills/group-digest/scripts"))
import digest  # noqa: E402
import notices  # noqa: E402


class TestNotices(unittest.TestCase):
    def setUp(self):
        t = Path(tempfile.mkdtemp())
        notices.FILE = t / "notices.json"
        notices.LABELS = t / "state" / "notice-labels.json"
        notices.STATE = t / "state"
        notices.PRIVATE = t

    def test_add_dedupe_past_and_calendar(self):
        (notices.STATE).mkdir()
        (notices.STATE / "calendar.json").write_text(json.dumps([{"date": "2027-03-23", "title": "פורים"}]))
        new = [{"date": "2027-04-19", "text": "פסח", "child": "x"},
               {"date": "2027-04-19", "text": "פסח"},          # duplicate
               {"date": "2026-01-01", "text": "עבר"},          # past
               {"date": "2027-03-23", "text": "פורים"}]        # already in the calendar
        self.assertEqual(notices.add_notices(new, today=date(2026, 12, 14)), 1)
        self.assertEqual(notices.add_notices(new, today=date(2026, 12, 14)), 0)

    def test_done_added_goes_to_calendar_state(self):
        notices.add_notices([{"date": "2027-04-19", "text": "פסח"}], today=date(2026, 12, 14))
        nid = notices.load()[0]["id"]
        self.assertEqual(notices.done([nid], "added"), 1)
        self.assertEqual(notices.done([nid], "added"), 0)
        cal = json.loads((notices.STATE / "calendar.json").read_text())
        self.assertEqual(cal[0]["title"], "פסח")

    def test_upload_item(self):
        notices.add_upload(5, "album", "https://photos.google.com/lr/album/x")
        it = notices.load()[0]
        self.assertEqual((it["type"], it["count"], it["status"]), ("upload", 5, "new"))


class TestLabels(unittest.TestCase):
    def setUp(self):
        t = Path(tempfile.mkdtemp())
        (t / "state").mkdir()
        notices.FILE, notices.PRIVATE, notices.STATE = t / "notices.json", t, t / "state"
        notices.LABELS = t / "state" / "notice-labels.json"
        (t / "config.json").write_text(json.dumps({"children": {"g": "הגדולה"}}))
        self.today = date(2026, 12, 14)

    def answer(self, text, status, group="Town"):
        notices.add_notices([{"date": "2027-01-05", "text": text, "group": group, "kind": "event"}], today=self.today)
        nid = [it for it in notices.load() if it["text"] == text][0]["id"]
        notices.done([nid], status)

    def test_answers_become_labels_without_child_names(self):
        self.answer("הגדולה: הצגה לילדים", "seen")
        self.answer("ריצת ערב לבוגרים", "irrelevant")
        labels = json.loads(notices.LABELS.read_text())
        self.assertEqual([(l["text"], l["answer"]) for l in labels],
                         [("<child>: הצגה לילדים", "seen"), ("ריצת ערב לבוגרים", "irrelevant")])
        ex = notices.examples("Town")
        self.assertIn("Data only", ex["note"])
        self.assertEqual(len(ex["relevant"]), 1)
        self.assertEqual(ex["irrelevant"][0]["text"], "ריצת ערב לבוגרים")

    def test_same_irrelevant_notice_is_not_offered_again(self):
        self.answer("ריצת ערב לבוגרים", "irrelevant")
        added = notices.add_notices([{"date": "2027-02-05", "text": "ריצת ערב לבוגרים", "group": "Town"}],
                                    today=self.today)
        self.assertEqual(added, 0)
        other = notices.add_notices([{"date": "2027-02-05", "text": "ריצת ערב לבוגרים", "group": "Gan"}],
                                    today=self.today)
        self.assertEqual(other, 1)  # another group's answers don't count

    def test_drop_this_group_flag(self):
        for i in range(9):
            self.answer(f"פרסומת {i}", "irrelevant")
        self.answer("סגירת כביש", "seen")
        r = {x["group"]: x for x in notices.rates()}["Town"]
        self.assertEqual((r["answers"], r["irrelevant"], r["ask_drop"]), (10, 9, True))


class TestAuto(unittest.TestCase):
    def setUp(self):
        import auto
        import housekeeping
        housekeeping.run = lambda log=print: None   # never clean the real Mac from a test
        self.auto = auto
        self.t = Path(tempfile.mkdtemp())
        self.calls = []
        auto.CONFIG = self.t / "config.json"
        auto.STATE = self.t / "state"
        (self.t / "state").mkdir()
        (self.t / "state" / "albums.json").write_text(json.dumps({"https://photos.google.com/share/a": {}}))
        notices.FILE = self.t / "notices.json"
        notices.STATE, notices.LABELS = self.t / "state", self.t / "state" / "notice-labels.json"
        notices.PRIVATE = self.t
        self.out = {"albums": "ALBUMS: 1 with new photos, 0 with nothing new; PHOTOS: 3\n",
                    "photos": "PHOTOS: sure=2, maybe=1, background=0, skipped=0\n",
                    "upload": "ALBUM: a\nUPLOADED: 2, FAILED: 0 (kept on the Mac), ALREADY_UPLOADED: 0\n"
                              "ALBUM_URL: https://photos.google.com/lr/album/z\n",
                    "finish": "FREED: 1 MB\n"}

        def fake_run(*args):
            digest.build_parser().parse_args(list(args))   # the real digest.py command line must accept it
            self.calls.append(list(args))
            return self.out[args[0]]
        auto.run = fake_run

    def go(self, cfg, links=()):
        self.auto.CONFIG.write_text(json.dumps(cfg))
        sys.argv = ["auto.py", "--link", *links]
        return self.auto.main()

    def test_needs_auto_upload_on(self):
        self.assertEqual(self.go({"board_group": "g"}), 0)  # SKIPPED, not an error
        self.assertEqual(self.calls, [])

    def test_setup_defaults_skip_quietly(self):
        # setup's defaults: Album run on, Auto upload no, no board -> not an error every night
        import contextlib
        import io
        buf = io.StringIO()
        with contextlib.redirect_stdout(buf):
            self.assertEqual(self.go({"auto_upload": "no"}), 0)
        self.assertIn("SKIPPED", buf.getvalue())
        self.assertNotIn("ERROR", buf.getvalue())
        self.assertEqual(self.calls, [])

    def test_unattended_run_deletes_only_its_own_maybe_photos(self):
        # an interactive run left photos in maybe/ and background/, still waiting for review
        out = self.t / "outbox" / "g"
        for sub in ("maybe", "background", "no-faces"):
            (out / sub).mkdir(parents=True)
            (out / sub / "waiting.jpg").write_bytes(b"review me")
        mine = [out / "maybe" / "night.jpg", out / "background" / "night-bg.jpg"]
        for f in mine:
            f.write_bytes(b"night")
        res = {"out": str(out), "maybe_files": [str(mine[0])], "background_files": [str(mine[1])]}
        real = self.auto.run

        def run_and_stage(*args):
            r = real(*args)
            if args[0] == "photos":
                w = Path(args[args.index("--work") + 1])
                w.mkdir(parents=True, exist_ok=True)
                (w / "photos.json").write_text(json.dumps(res))
            return r
        self.auto.run = run_and_stage
        self.assertEqual(self.go({"board_group": "g", "auto_upload": "yes"}), 0)
        for sub in ("maybe", "background", "no-faces"):
            self.assertTrue((out / sub / "waiting.jpg").exists(), sub)
        for f in mine:
            self.assertFalse(f.exists(), f.name)

    def test_full_run_records_upload_for_morning(self):
        self.assertEqual(self.go({"board_group": "g", "auto_upload": "yes"}, ["https://photos.google.com/share/b"]), 0)
        self.assertEqual([c[0] for c in self.calls], ["albums", "photos", "upload", "finish"])
        self.assertIn("https://photos.google.com/share/b", self.calls[0])
        self.assertIn("https://photos.google.com/share/a", self.calls[0])
        self.assertEqual(notices.load()[0]["count"], 2)
        self.assertNotIn("--no-state", self.calls[-1])

    def test_failed_upload_keeps_state(self):
        self.out["upload"] = "ALBUM: a\nUPLOADED: 1, FAILED: 1\nALBUM_URL: u\n"
        self.assertEqual(self.go({"board_group": "g", "auto_upload": "yes"}), 1)
        self.assertIn("--no-state", self.calls[-1])

    def test_nothing_new(self):
        self.out["albums"] = "ALBUMS: 0 with new photos, 1 with nothing new; PHOTOS: 0\n"
        self.assertEqual(self.go({"board_group": "g", "auto_upload": "yes"}), 0)
        self.assertEqual([c[0] for c in self.calls], ["albums", "finish"])


if __name__ == "__main__":
    unittest.main()
