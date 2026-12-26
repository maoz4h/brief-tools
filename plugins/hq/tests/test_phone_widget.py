"""Offline tests for scripts/phone_widget.py and the widget's files. Made-up persona Dana only."""
import datetime as dt
import io
import json
import os
import re
import sys
import tempfile
import unittest
from contextlib import redirect_stderr, redirect_stdout

HERE = os.path.dirname(os.path.abspath(__file__))
PLUGIN = os.path.dirname(HERE)
sys.path.insert(0, os.path.join(PLUGIN, "scripts"))
import phone_widget as pw  # noqa: E402


class PhoneWidget(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.addCleanup(self.tmp.cleanup)
        self.list = os.path.join(self.tmp.name, "open-questions.json")
        self.old = {k: os.environ.get(k) for k in ("BRIEF_OPEN_QUESTIONS", "BRIEF_HQ_STATE")}
        os.environ["BRIEF_OPEN_QUESTIONS"] = self.list
        os.environ["BRIEF_HQ_STATE"] = os.path.join(self.tmp.name, "hq")
        self.addCleanup(self.restore)

    def restore(self):
        for k, v in self.old.items():
            os.environ.pop(k, None) if v is None else os.environ.__setitem__(k, v)

    def put(self, items, name=None):
        with open(name or self.list, "w", encoding="utf-8") as f:
            json.dump(items, f, ensure_ascii=False)

    def run_it(self, *argv):
        out, err = io.StringIO(), io.StringIO()
        with redirect_stdout(out), redirect_stderr(err):
            code = pw.main(list(argv))
        return code, out.getvalue().strip(), err.getvalue().strip()

    def made(self):
        with open(os.path.join(pw.folder(), "data.json"), encoding="utf-8") as f:
            return json.load(f)

    def test_strip_off_does_nothing(self):
        self.assertEqual(self.run_it("data"), (0, "", ""))
        self.assertFalse(os.path.exists(pw.folder()))

    def test_same_words_and_no_context(self):
        self.put([{"q": "Merge tools#3?", "answers": ["Merge", "Not yet"], "src": "pr:https://github.com/dana-example/tools/pull/3",
                   "since": "2026-01-02T08:00:00+00:00", "context": ["Dana's private note"]},
                  {"q": "\u05dc\u05e9\u05dc\u05d5\u05d7 \u05dc\u05d3\u05e0\u05d4?", "answers": ["\u05db\u05df", "\u05dc\u05d0"], "src": "hq:send"}])
        code, out, _ = self.run_it("data")
        self.assertEqual((code, out), (0, "CHANGED " + os.path.join(pw.folder(), "data.json")))
        d = self.made()
        self.assertEqual(d["items"][0], {"q": "Merge tools#3?", "since": "2026-01-02T08:00:00+00:00", "note": "Merge / Not yet",
                                         "url": "https://github.com/dana-example/tools/pull/3"})
        self.assertEqual(d["items"][1]["q"], "\u05dc\u05e9\u05dc\u05d5\u05d7 \u05dc\u05d3\u05e0\u05d4?")
        self.assertNotIn("private note", json.dumps(d))

    def test_only_a_pull_request_becomes_a_link(self):
        bad = ["pr:https://github.com.evil.example/a/b/pull/1", "pr:https://github.com/a/b/pull/1?x=https://evil.example",
               "pr:https://github.com/a/b/settings", "session:1", None, 5]
        self.put([{"q": f"Question {i}?", "src": s} for i, s in enumerate(bad)])
        self.run_it("data")
        self.assertEqual({x["url"] for x in self.made()["items"]}, {""})

    def test_same_only_after_sent_and_again_after_six_hours(self):
        self.put([{"q": "Book the room?"}])
        self.assertTrue(self.run_it("data")[1].startswith("CHANGED"))
        self.assertTrue(self.run_it("data")[1].startswith("CHANGED"), "a failed upload is tried again")
        self.run_it("sent")
        self.assertEqual(self.run_it("data")[1], "SAME")
        self.assertTrue(self.run_it("data", "--force")[1].startswith("CHANGED"))
        path = os.path.join(pw.folder(), "sent.json")
        for hours in (7, -7):
            d = self.made()
            d["at"] = (dt.datetime.now(dt.timezone.utc) - dt.timedelta(hours=hours)).strftime("%Y-%m-%dT%H:%M:%SZ")
            self.put(d, path)
            self.assertTrue(self.run_it("data")[1].startswith("CHANGED"))
        self.run_it("sent")
        self.put([])
        self.assertTrue(self.run_it("data")[1].startswith("CHANGED"), "an answered question leaves the phone")

    def test_secrets_are_hidden(self):
        key = "ghp_" + "a1B2" * 9
        self.put([{"q": f"Use {key} or not?", "answers": ["password: hunter22x", "No"]}])
        self.run_it("data")
        text = json.dumps(self.made())
        self.assertNotIn(key, text)
        self.assertNotIn("hunter22x", text)
        self.assertIn("[hidden]", text)

    def test_long_list_fits_the_phone(self):
        self.put([{"q": f"{i} " + "\u05e9\u05d0\u05dc\u05d4 " * 60, "answers": ["\u05db\u05df" * 12] * 4,
                   "since": "2026-01-02T08:00:00+00:00"} for i in range(40)])
        self.run_it("data")
        self.assertEqual(len(self.made()["items"]), 30)
        self.assertLessEqual(os.path.getsize(os.path.join(pw.folder(), "data.json")), 16 * 1024)

    def test_a_long_question_is_shortened_with_a_mark(self):
        self.put([{"q": "x" * 140}, {"q": "Should I " + "y" * 200 + "?"}])
        self.run_it("data")
        a, b = [x["q"] for x in self.made()["items"]]
        self.assertEqual((a, len(b), b[-1]), ("x" * 140, 140, chr(0x2026)))

    def test_empty_list_shows_the_strips_own_line(self):
        self.put([])
        self.put({"line": "All quiet.", "on": True}, self.list[:-5] + "-empty.json")
        self.run_it("data")
        self.assertEqual((self.made()["items"], self.made()["line"]), ([], "All quiet."))
        self.put({"line": "All quiet.", "on": False}, self.list[:-5] + "-empty.json")
        self.run_it("data")
        self.assertEqual(self.made()["line"], "")

    def test_a_list_it_cannot_read(self):
        for text in ("{half", '{"q": 1}'):
            with open(self.list, "w") as f:
                f.write(text)
            code, out, err = self.run_it("data")
            self.assertEqual((code, out), (1, ""))
            self.assertIn("can't be read", err)
        self.put([5, None, {"q": 7}, {"q": "  "}, {"q": "Real?", "answers": "yes"}])
        self.run_it("data")
        self.assertEqual([x["q"] for x in self.made()["items"]], ["Real?"])

    def test_sent_without_data_and_wrong_use(self):
        self.assertEqual(self.run_it("sent")[0], 2)
        self.assertEqual(self.run_it("data", "--now")[0], 2)
        self.assertEqual(self.run_it()[0], 2)

    def test_start_holds_no_question(self):
        self.put([{"q": "Private question?"}])
        out = os.path.join(self.tmp.name, "new")
        self.assertEqual(self.run_it("start", "--out", out)[0], 0)
        self.assertEqual(sorted(os.listdir(out)), ["data.json", "widget.js", "widget.json"])
        with open(os.path.join(out, "data.json"), encoding="utf-8") as f:
            self.assertEqual(json.load(f)["items"], [])
        self.assertEqual(self.run_it("start", "--out", out)[0], 2, "a folder with files in it is left alone")

    def test_widget_files(self):
        with open(os.path.join(PLUGIN, "widget", "widget.json"), encoding="utf-8") as f:
            w = json.load(f)
        self.assertEqual((w["platform"], w["hosts"], w["connector"], w["feed"]), ("android", ["github.com"], None, True))
        with open(os.path.join(PLUGIN, "widget", "widget.js"), encoding="utf-8") as f:
            js = f.read()
        self.assertIn(f".slice(0, {pw.MOST})", js)
        self.assertIsNone(re.search(r"\bfetch\(|claude\.ask|eval\(", js), "the widget reads only what HQ sends it")


if __name__ == "__main__":
    unittest.main()
