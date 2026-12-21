"""The board check's bookkeeping: when it is due, what it logs, what Morning and the heartbeat hear.
No test opens a board or the network."""
import _isolate  # noqa: F401  (fake home and data folder; first, before any script)
import json
import re
import sys
import unittest
from datetime import datetime
from pathlib import Path
from unittest import mock

PLUGIN = Path(__file__).resolve().parents[1]
SCRIPTS = PLUGIN / "skills" / "group-digest" / "scripts"
sys.path.insert(0, str(SCRIPTS))
import board  # noqa: E402
import notices  # noqa: E402
import settings  # noqa: E402

CFG = (Path(__file__).resolve().parent / "configs" / "format-1.md").read_text("utf-8")
ON = CFG.replace("- Album run:", "- Board: https://board.example/x\n- Board group: Class 2B\n- Board check: 19:30\n- Album run:")
LOCAL = {"auto_upload": "yes", "board": "https://board.example/x", "board_group": "Class 2B", "board_check": "19:30",
         "people": {settings.slug("Class 2B"): ["kid1"]}}


def t(s):
    return datetime.fromisoformat(s)


class Config(unittest.TestCase):
    def test_line_is_optional_and_checked(self):
        self.assertEqual(settings.problems(settings.parse_config(CFG)), [])
        self.assertEqual(settings.problems(settings.parse_config(ON)), [])
        self.assertIn("board check must be HH:MM or off",
                      settings.problems(settings.parse_config(ON.replace("check: 19:30", "check: evening"))))
        alone = settings.parse_config(ON.replace("- Board: https://board.example/x\n", ""))
        self.assertIn("board check needs Board and Board group", settings.problems(alone))

    def test_removing_the_line_turns_it_off(self):
        on = settings.to_local(settings.parse_config(ON), {})
        self.assertEqual(on["board_check"], "19:30")
        off = settings.to_local(settings.parse_config(ON.replace("- Board check: 19:30\n", "")), on)
        self.assertEqual(off["board_check"], "off")
        self.assertIn("off", board.off_reason(off))


class Due(unittest.TestCase):
    def done(self, last, now):
        return board.is_done({"last_ok": last}, "19:30", t(now))

    def test_once_a_day(self):
        self.assertFalse(board.is_done({}, "19:30", t("2027-03-08T19:30:00")))
        self.assertTrue(self.done("2027-03-08T19:31:00", "2027-03-08T21:00:00"))
        self.assertTrue(self.done("2027-03-08T19:31:00", "2027-03-09T08:00:00"))   # a late start next morning
        self.assertFalse(self.done("2027-03-08T19:31:00", "2027-03-09T19:30:00"))

    def test_a_midday_check_does_not_cancel_the_evening_one(self):
        self.assertFalse(self.done("2027-03-08T10:00:00", "2027-03-08T19:30:00"))

    def test_a_run_a_few_minutes_early_counts(self):
        self.assertFalse(self.done("2027-03-07T19:31:00", "2027-03-08T19:25:00"))
        self.assertTrue(self.done("2027-03-08T19:25:00", "2027-03-08T19:30:00"))


class Health(unittest.TestCase):
    def h(self, state, now="2027-03-09T08:00:00", cfg=LOCAL):
        return board.health(cfg, state, t(now)).split(":")[0]

    def test_states(self):
        self.assertEqual(self.h({}, cfg={}), "OFF")
        self.assertEqual(self.h({}), "NEVER")
        self.assertEqual(self.h({"last_ok": "2027-03-08T19:31:00"}), "OK")
        self.assertEqual(self.h({"last_ok": "2027-03-07T19:31:00"}), "LATE")
        self.assertEqual(self.h({"last_ok": "2027-03-07T19:31:00"}, "2027-03-08T21:00:00"), "OK")  # still in grace
        bad = {"last_ok": "2027-03-07T19:31:00", "last_fail": "2027-03-08T19:31:00", "why": "captcha"}
        self.assertEqual(board.health(LOCAL, bad, t("2027-03-09T08:00:00")), "FAILED: captcha")
        self.assertEqual(self.h({**bad, "last_ok": "2027-03-08T20:00:00"}), "OK")


class Runs(unittest.TestCase):
    def setUp(self):
        board.private_dirs()
        board.save_json(board.CONFIG, LOCAL)
        for f in (board.FILE, notices.FILE, settings.paths()["log"]):
            f.unlink(missing_ok=True)

    def cli(self, *args):
        import contextlib
        import io
        out = io.StringIO()
        with mock.patch.object(sys, "argv", ["board.py", *args]), contextlib.redirect_stdout(out):
            code = board.main()
        return code, out.getvalue()

    def test_start_then_done_then_nothing(self):
        out = self.cli("start")[1]
        self.assertIn("CHECK\nBOARD=https://board.example/x\nGROUP=Class 2B\nCHILD=kid1", out)
        self.cli("done", "--notices", "2")
        self.assertTrue(self.cli("start")[1].startswith("DONE"))
        self.assertTrue(self.cli("start", "--force")[1].startswith("CHECK"))
        self.assertIn("BOARD: checked, 2 new notices", settings.paths()["log"].read_text())
        self.assertNotIn("board.example", settings.paths()["log"].read_text())

    def test_off_by_default_but_works_when_asked(self):
        board.save_json(board.CONFIG, {**LOCAL, "board_check": "off"})
        self.assertTrue(self.cli("start")[1].startswith("OFF"))
        self.assertTrue(self.cli("start", "--force")[1].startswith("CHECK"))
        board.save_json(board.CONFIG, {})
        self.assertTrue(self.cli("start", "--force")[1].startswith("OFF"))

    def test_a_failure_reaches_morning_once_until_it_changes(self):
        waiting = lambda: [i["text"] for i in notices.load()]  # noqa: E731
        self.cli("failed", "--why", "captcha")
        self.cli("failed", "--why", "captcha")
        self.assertEqual(waiting(), ["The kindergarten's board was not read: it shows a security check."])
        self.cli("failed", "--why", "sign-in")
        self.assertEqual(len(waiting()), 2)
        self.cli("done")
        with mock.patch.object(board, "now_text", lambda: "2999-01-01T00:00:00"):
            self.cli("failed", "--why", "sign-in")   # broken again after a good check: say it again
        self.assertEqual(len(waiting()), 3)
        self.assertEqual(settings.paths()["log"].read_text().count("ERROR: not read"), 4)

    def test_only_album_links_reach_the_photo_run(self):
        host = "photos.app.goo.gl"   # made-up links, put together here: the leak gate stops whole album links
        good = f"https://{host}/AbC_1-2"
        f = Path(_isolate.FAKE_HOME) / "links.json"
        f.write_text(json.dumps([good, good, f"https://evil.example/{host}/x", "--work", 7,
                                 good + "\n--group", f"http://{host}/x", good + ";rm -rf x"]))
        with mock.patch.object(board.subprocess, "run") as run:
            run.return_value.returncode = 0
            code, out = self.cli("photos", "--file", str(f))
        self.assertEqual(code, 0)
        cmd = run.call_args[0][0]
        self.assertEqual(cmd[cmd.index("--link") + 1:], [good])
        self.assertIn("1 albums, 6 links left out", out)
        self.assertIn("WARN: 6 links", settings.paths()["log"].read_text())
        f.write_text('{"a": 1}')
        with self.assertRaises(SystemExit):
            self.cli("photos", "--file", str(f))


    def test_links_as_phones_share_them(self):
        short, long = "https://" + "photos.app.goo.gl", "https://" + "photos.google.com"
        for x, want in ((f"{short}/Ab1?g_st=ic", f"{short}/Ab1"), (f"{short}/Ab1/", f"{short}/Ab1"),
                        (f"{long}/u/0/share/Ab1?pli=1&key=K_2", f"{long}/share/Ab1?key=K_2"),
                        (f"{long}/share/Ab1?key=K2&pli=1", f"{long}/share/Ab1?key=K2"),
                        (f"{long}/album/Ab1", None), (f"{short}:443@evil.example/Ab1", None),
                        (f"{short}.evil.example/Ab1", None), (f"{short}/a/b", None), ("https://[x", None)):
            self.assertEqual(board.album_link(x), want, x)

    def links_file(self):
        f = Path(_isolate.FAKE_HOME) / "links.json"
        f.write_text(json.dumps(["https://" + "photos.app.goo.gl" + "/Ab1"]))
        return str(f)

    def test_a_failed_album_is_not_a_failed_board(self):
        with mock.patch.object(board.subprocess, "run") as run:
            run.return_value.returncode = 1
            self.assertEqual(self.cli("photos", "--file", self.links_file())[0], 0)
            self.cli("photos", "--file", self.links_file())
            self.assertEqual(len(notices.load()), 1)   # said once while it lasts
            run.return_value.returncode = 0
            self.cli("photos", "--file", self.links_file())
        self.cli("done")
        self.assertFalse(board.load_json(board.FILE, {})["albums_failed"])
        self.assertIn("was read, but", notices.load()[0]["text"])

    def test_auto_upload_off_says_albums_wait(self):
        board.save_json(board.CONFIG, {**LOCAL, "auto_upload": "no"})
        with mock.patch.object(board.subprocess, "run") as run:
            out = self.cli("photos", "--file", self.links_file())[1]
            self.cli("photos", "--file", self.links_file())
            run.assert_not_called()
        self.assertIn("not checked: Auto upload is no", out)
        self.assertEqual(len(notices.load()), 1)   # the same album is mentioned once

    def test_a_post_is_new_only_once(self):
        f = Path(_isolate.FAKE_HOME) / "posts.json"
        f.write_text(json.dumps(["Party on Sunday", "Bring  a hat", "", 5]))
        self.assertIn("NEW: [0, 1]", self.cli("posts", "--file", str(f))[1])
        self.cli("failed", "--why", "error")   # not finished: they are still new
        self.assertIn("NEW: [0, 1]", self.cli("posts", "--file", str(f))[1])
        self.cli("done")
        f.write_text(json.dumps(["Bring a hat", "Party on Monday", "Party on Sunday"]))
        self.assertIn("NEW: [1]", self.cli("posts", "--file", str(f))[1])   # a changed post is new
        self.assertNotIn("Party", board.FILE.read_text())

    def test_a_broken_config_is_not_called_off(self):
        with mock.patch.object(settings, "sync_if_changed", return_value="not synced: x"):
            self.assertIn("BOARD_FAILED", self.cli("start")[1])
        self.assertIn("has a problem", notices.load()[0]["text"])


class FaceGate(unittest.TestCase):
    """May a model look at a picture? Only when nothing at all looks like a face."""
    def setUp(self):
        try:
            import faces
            import numpy as np
        except ImportError:
            self.skipTest("needs opencv")
        self.np, self.m = np, faces.Matcher.__new__(faces.Matcher)
        self.m.det = mock.Mock()

    def test_a_tiny_face_counts(self):
        img = self.np.zeros((600, 600, 3), self.np.uint8)
        tiny = self.np.array([[5, 5, 9, 9] + [0] * 11], self.np.float32)
        self.m.det.detect.return_value = (1, tiny)
        self.assertEqual(self.m.faces(img), [])      # too small to match
        self.assertTrue(self.m.any_face(img))        # but it is a face
        self.m.det.detect.side_effect = [(1, None), (1, tiny)]
        self.assertTrue(self.m.any_face(img))        # found only when enlarged
        self.m.det.detect.side_effect = [(1, None), (1, None)]
        self.assertFalse(self.m.any_face(img))

    def test_images_come_only_from_the_board(self):
        import digest
        self.assertTrue(digest._board_image_host("https://u1.padletusercontent.com/x"))
        for bad in ("http://u1.padletusercontent.com/x", "https://padletusercontent.com.evil.example/x", "file:///x"):
            self.assertFalse(digest._board_image_host(bad))


class Texts(unittest.TestCase):
    def test_the_check_never_takes_a_picture_and_every_reason_exists(self):
        text = (PLUGIN / "commands" / "board.md").read_text("utf-8")
        self.assertIn("Never take a screenshot", text)
        self.assertIn("Never open an image from the board", text)
        self.assertNotIn("board-image", text)
        for why in re.findall(r"--why ([\w-]+)", text):
            self.assertIn(why, board.WHY)

    def test_the_heartbeat_only_reads(self):
        text = (PLUGIN / "heartbeat.md").read_text("utf-8")
        self.assertIn("Never open the board from here", text)
        self.assertNotIn("run the skill's", text)


if __name__ == "__main__":
    unittest.main()
