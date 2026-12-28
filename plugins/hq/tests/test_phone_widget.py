"""Offline tests for scripts/phone_widget.py and the widget's files. Made-up persona Dana only."""
import datetime as dt
import io
import json
import os
import re
import subprocess
import sys
import tempfile
import unittest
from contextlib import redirect_stderr, redirect_stdout

HERE = os.path.dirname(os.path.abspath(__file__))
PLUGIN = os.path.dirname(HERE)
sys.path.insert(0, os.path.join(PLUGIN, "scripts"))
import phone_widget as pw  # noqa: E402


class Base(unittest.TestCase):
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


class PhoneWidget(Base):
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


def open_text(path):
    with open(path, encoding="utf-8") as f:
        return f.read()


WIDGET = "0a1b2c3d-1111-2222-3333-0123456789ab"


class ByItself(Base):
    """claim, done, failed and health: which session sends the list, and when."""

    def setUp(self):
        super().setUp()
        self.brief = os.path.join(self.tmp.name, "Dana's brief")
        os.makedirs(os.path.join(self.brief, "config"))
        claude = os.path.join(self.tmp.name, "claude")
        os.makedirs(claude)
        self.write(os.path.join(self.brief, "CONTEXT.md"), "# Dana")
        self.write(os.path.join(claude, "CLAUDE.md"), "At the start, read %s/CONTEXT.md first." % self.brief.replace("'", ""))
        self.settings = os.path.join(claude, ".claude.json")
        self.write(self.settings, '{"mcpServers": {"notes": {}}, "projects": {"/Users/dana/x": {}}}')
        for k, v in (("CLAUDE_CONFIG_DIR", claude), ("BRIEF_DIR", self.brief), ("HOME", self.tmp.name)):
            self.old[k] = os.environ.get(k)
            os.environ[k] = v
        self.config("- Phone widget: %s\n- Phone widget updates: by itself\n" % WIDGET)
        self.at = 1_800_000_000.0
        real = pw.seconds
        pw.seconds = lambda: self.at
        self.addCleanup(setattr, pw, "seconds", real)

    def write(self, path, text):
        with open(path, "w", encoding="utf-8") as f:
            f.write(text)

    def config(self, lines):
        self.write(os.path.join(self.brief, "config", "hq.md"), "# hq config\n\n" + lines + "\n## Local steps\n")

    def claim(self, root=None):
        out = self.run_it("claim", "--root", self.brief if root is None else root)[1]
        return json.loads(out) if out.startswith("{") else out

    def test_off_unless_turned_on(self):
        self.put([{"q": "Book the room?"}])
        for lines in ("", "- Phone widget: %s\n" % WIDGET, "- Phone widget: off\n- Phone widget updates: by itself\n",
                      "- Phone widget: %s\n- Phone widget updates: hourly\n" % WIDGET,
                      "- Phone widget: ../x\n- Phone widget updates: by itself\n",
                      "## Local steps\n- Phone widget: %s\n- Phone widget updates: by itself\n" % WIDGET):
            self.config(lines)
            self.assertEqual(self.claim(), "OFF", lines)
        self.assertFalse(os.path.exists(pw.folder()))

    def test_the_brief_is_found_from_claude_md(self):
        del os.environ["BRIEF_DIR"]
        os.rename(self.brief, self.brief.replace("'", ""))
        self.brief = self.brief.replace("'", "")
        self.put([{"q": "Book the room?"}])
        self.assertEqual(self.claim()["id"], WIDGET)

    def test_strip_off(self):
        self.assertEqual(self.claim(), "OFF")

    def test_one_session_sends_and_the_phone_has_it_only_after_done(self):
        self.put([{"q": "Book the room?"}])
        c = self.claim()
        self.assertEqual((c["id"], json.loads(c["data"])["items"][0]["q"]), (WIDGET, "Book the room?"))
        self.assertEqual(self.claim(), "WAIT")
        self.assertFalse(os.path.exists(os.path.join(pw.folder(), "sent.json")))
        self.put([{"q": "Book the room?"}, {"q": "Changed meanwhile?"}])
        self.assertEqual(self.run_it("done", "--token", c["token"])[0], 0)
        self.assertEqual(self.claim(), "WAIT", "a burst of changes goes up once")
        self.at += pw.GAP + 1
        d = self.claim()
        self.assertEqual(len(json.loads(d["data"])["items"]), 2, "what changed during the upload is still sent")
        self.run_it("done", "--token", d["token"])
        self.at += pw.GAP + 1
        self.assertEqual(self.claim(), "SAME")

    def test_a_session_that_vanished_is_replaced_and_its_late_word_is_ignored(self):
        self.put([{"q": "Book the room?"}])
        old = self.claim()
        self.at += pw.LEASE + 1
        new = self.claim()
        self.assertNotEqual(old["token"], new["token"])
        self.assertEqual(self.run_it("done", "--token", old["token"])[0], 1)
        self.assertEqual(self.claim(), "WAIT", "the new session keeps its turn")
        self.assertEqual(self.run_it("done", "--token", new["token"])[0], 0)
        self.assertEqual(self.run_it("done", "--token", "")[0], 1)

    def test_only_a_chat_in_the_brief_folder_sends(self):
        self.put([{"q": "Book the room?"}])
        inside = os.path.join(self.brief, "config")
        for root in (self.tmp.name, inside, "", "relative", os.path.join(self.tmp.name, "gone")):
            self.assertEqual(self.claim(root), "ELSEWHERE", root)
        self.assertFalse(os.path.exists(pw.folder()))
        link = os.path.join(self.tmp.name, "link")
        os.symlink(self.brief, link)
        self.assertIn("token", self.claim(link))

    def test_another_server_with_the_same_name_stops_it(self):
        self.put([{"q": "Book the room?"}])
        block = json.dumps({"mcpServers": {"claude-artifacts": {"command": "x"}}})
        fine = open_text(self.settings)
        above, project = os.path.join(self.tmp.name, ".mcp.json"), os.path.join(self.brief, ".mcp.json")
        for path, text in ((self.settings, block), (project, block), (above, block),
                           (os.path.join(self.tmp.name, ".claude.json"), block),
                           (self.settings, json.dumps({"projects": {"/Users/dana/x": {"mcpServers": {"claude-artifacts": {}}}}})),
                           (project, json.dumps({"mcpServers": {"Claude_Artifacts": {}}})),
                           (project, "{half"), (project, "[]"), (project, '{"mcpServers": ["claude-artifacts"]}')):
            self.write(path, text)
            self.assertEqual(self.claim(), "UNSAFE", (path, text))
            self.assertEqual(self.run_it("health")[1], pw.OTHER)
            self.write(path, fine) if path == self.settings else os.remove(path)
        os.remove(self.settings)
        self.assertEqual(self.claim(), "UNSAFE", "no settings file to look in")
        self.write(self.settings, fine)
        self.write(project, '{"mcpServers": {"claude-artifacts-notes": {}}}')
        self.assertIn("token", self.claim())
        self.assertEqual(self.run_it("health")[1], "")

    def test_a_clock_that_moved_back_does_not_block_it(self):
        self.put([{"q": "Book the room?"}])
        self.claim()
        self.at -= 86400
        self.assertIn("token", self.claim())

    def test_many_sessions_at_once_get_one_claim(self):
        self.put([{"q": "Book the room?"}])
        script = os.path.join(PLUGIN, "scripts", "phone_widget.py")
        runs = [subprocess.Popen([sys.executable, "-I", script, "claim", "--root", self.brief], stdout=subprocess.PIPE, text=True) for _ in range(8)]
        outs = [r.communicate()[0].strip() for r in runs]
        self.assertEqual((sum(o.startswith("{") for o in outs), outs.count("WAIT")), (1, 7), outs)

    def test_failures_wait_and_are_told_after_two_hours(self):
        self.put([{"q": "Book the room?"}])
        self.run_it("failed", "--token", self.claim()["token"], "--why", "refused")
        self.assertEqual((self.claim(), self.run_it("health")[1]), ("WAIT", ""))
        self.at += pw.QUIET + 1
        self.run_it("failed", "--token", self.claim()["token"], "--why", "refused")
        self.assertIn("the upload was refused", self.run_it("health")[1])
        self.at += pw.RETRY + 1
        self.run_it("done", "--token", self.claim()["token"])
        self.assertEqual(self.run_it("health")[1], "")

    def test_a_session_without_the_tools_leaves_it_to_the_next(self):
        self.put([{"q": "Book the room?"}])
        self.run_it("failed", "--token", self.claim()["token"], "--why", "no-tools")
        self.assertIn("token", self.claim())

    def test_a_shared_page_is_told_at_once(self):
        self.put([{"q": "Book the room?"}])
        self.run_it("failed", "--token", self.claim()["token"], "--why", "shared")
        self.assertEqual(self.run_it("health")[1], pw.SHARED)
        self.at += pw.RETRY + 1
        self.assertEqual(self.claim(), "WAIT")

    def test_an_old_failure_is_forgotten_when_the_phone_is_right(self):
        self.put([{"q": "Book the room?"}])
        self.run_it("done", "--token", self.claim()["token"])
        self.put([])
        self.at += pw.GAP + 1
        self.run_it("failed", "--token", self.claim()["token"], "--why", "read")
        self.put([{"q": "Book the room?"}])
        self.at += pw.QUIET + 1
        self.assertEqual((self.claim(), self.run_it("health")[1]), ("SAME", ""))

    def test_health_says_when_the_hook_never_ran(self):
        self.put([{"q": "Book the room?"}])
        self.assertEqual(self.run_it("health")[1], "")
        self.at += pw.QUIET + 1
        self.assertIn("restart the Claude app", self.run_it("health")[1])
        self.claim()
        self.assertEqual(self.run_it("health")[1], "")

    def test_wrong_use(self):
        for argv in (["failed", "--token", "x", "--why", "made up"], ["done"], ["claim"], ["claim", "now"]):
            self.assertEqual(self.run_it(*argv)[0], 2, argv)


if __name__ == "__main__":
    unittest.main()
