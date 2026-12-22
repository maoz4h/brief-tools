"""Offline tests for scripts/open_questions_sync.py, with a fake gh. Made-up persona Dana only."""
import datetime as dt
import io
import json
import os
import sys
import tempfile
import unittest
from contextlib import redirect_stdout, redirect_stderr

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, os.path.join(os.path.dirname(HERE), "scripts"))
import open_questions_sync as oq  # noqa: E402

PR = "https://github.com/dana-example/tools/pull/3"


class OpenQuestions(unittest.TestCase):
    def setUp(self):
        t = tempfile.TemporaryDirectory()
        self.addCleanup(t.cleanup)
        self.dir = t.name
        os.environ["BRIEF_OPEN_QUESTIONS"] = os.path.join(self.dir, "open-questions.json")
        self.addCleanup(os.environ.pop, "BRIEF_OPEN_QUESTIONS", None)
        self.prs = [{"url": PR, "number": 3, "title": "Add a page", "repository": {"name": "tools"},
                     "author": {"login": "dana-example"}, "isDraft": False}]
        self.checks = [{"conclusion": "SUCCESS"}]
        self.calls = []
        saved = oq.gh
        self.addCleanup(setattr, oq, "gh", saved)
        oq.gh = self.fake_gh

    def fake_gh(self, args):
        self.calls.append(args)
        if args[:2] == ["search", "prs"]:
            return self.prs
        return {"statusCheckRollup": self.checks, "mergeable": "MERGEABLE"}

    def run_oq(self, *argv):
        out = io.StringIO()
        if argv == ("on",):  # the brief plugin turns the strip on: the list file exists
            with open(os.path.join(self.dir, "open-questions.json"), "w") as f:
                f.write("[]")
            return 0, ""
        with redirect_stdout(out), redirect_stderr(io.StringIO()):
            code = oq.main(["open_questions_sync.py", *argv])
        return code, out.getvalue()

    def items(self):
        with open(os.path.join(self.dir, "open-questions.json")) as f:
            return json.load(f)

    def test_off_by_default_writes_nothing(self):
        self.assertEqual(self.run_oq("sync", "--owners", "dana-example"), (0, ""))
        self.assertEqual(os.listdir(self.dir), [])
        self.assertEqual(self.calls, [])

    def test_a_green_pr_becomes_a_merge_question_and_leaves_when_closed(self):
        self.run_oq("on")
        self.assertIn("+1", self.run_oq("sync", "--owners", "dana-example")[1])
        self.assertEqual(self.items()[0]["q"], "Merge tools#3: Add a page?")
        first = self.items()[0]["since"]
        self.assertEqual(self.run_oq("sync", "--owners", "dana-example")[1], "")
        self.assertEqual(self.items()[0]["since"], first)
        self.prs = []
        self.assertIn("-1", self.run_oq("sync", "--owners", "dana-example")[1])
        self.assertEqual(self.items(), [])

    def test_red_checks_drafts_and_bots_are_left_out(self):
        self.run_oq("on")
        self.checks = [{"conclusion": "FAILURE"}]
        self.run_oq("sync", "--owners", "dana-example")
        self.assertEqual(self.items(), [])
        self.checks = [{"conclusion": "SUCCESS"}]
        self.prs[0]["author"]["login"] = "dependabot[bot]"
        self.run_oq("sync", "--owners", "dana-example")
        self.assertEqual(self.items(), [])

    def test_not_yet_hides_a_source_for_a_day(self):
        self.run_oq("on")
        with open(os.path.join(self.dir, "open-questions-dismissed.json"), "w") as f:
            json.dump({"pr:" + PR: dt.datetime.now(dt.timezone.utc).isoformat()}, f)
        self.run_oq("sync", "--owners", "dana-example")
        self.assertEqual(self.items(), [])

    def test_chat_questions_and_added_ones_stay(self):
        self.run_oq("on")
        q = os.path.join(self.dir, "q.json")
        with open(q, "w") as f:
            json.dump({"q": "Send the draft to Dana?", "answers": ["Send", "Not yet"], "src": "hq:draft"}, f)
        self.assertEqual(self.run_oq("add", "--file", q)[0], 0)
        self.run_oq("sync", "--owners", "dana-example")
        self.assertEqual({x.get("src") for x in self.items()}, {"hq:draft", "pr:" + PR})
        self.run_oq("remove", "--src", "hq:draft")
        self.assertEqual([x["src"] for x in self.items()], ["pr:" + PR])

    def test_a_bad_owner_or_item_is_refused(self):
        self.run_oq("on")
        self.assertEqual(self.run_oq("sync", "--owners", "dana;rm -rf")[0], 2)
        q = os.path.join(self.dir, "q.json")
        with open(q, "w") as f:
            json.dump({"q": " "}, f)
        self.assertEqual(self.run_oq("add", "--file", q)[0], 2)

    def test_morning_cards_until_answered(self):
        self.run_oq("on")
        cards = os.path.join(self.dir, "cards.json")
        with open(cards, "w") as f:
            json.dump({"date": dt.date.today().isoformat(), "cards": [{}, {}]}, f)
        self.run_oq("sync", "--cards", cards)
        self.assertIn("2 cards not answered", self.items()[0]["q"])
        self.run_oq("cards-answered")
        self.run_oq("sync", "--cards", cards)
        self.assertEqual(self.items(), [])

    def test_a_half_written_list_is_never_written_over(self):
        self.run_oq("on")
        with open(os.path.join(self.dir, "open-questions.json"), "w") as f:
            f.write('[{"q": "Send the draft?", "src": "hq:d"')
        self.assertEqual(self.run_oq("sync", "--owners", "dana-example")[0], 1)
        with open(os.path.join(self.dir, "open-questions.json")) as f:
            self.assertIn("Send the draft?", f.read())

    def test_no_checks_is_not_ready_and_only_own_prs_are_asked_for(self):
        self.run_oq("on")
        self.checks = []
        self.run_oq("sync", "--owners", "dana-example")
        self.assertEqual(self.items(), [])
        self.assertIn("@me", self.calls[0])

    def test_sessions_come_from_a_file_so_quotes_are_just_words(self):
        self.run_oq("on")
        f = os.path.join(self.dir, "s.json")
        with open(f, "w") as fh:
            json.dump([{"id": "s1", "q": "Shall I merge Dana's PR? x'; rm -rf ~; '"}], fh)
        self.run_oq("sync", "--sessions", f)
        self.assertEqual(self.items()[0]["src"], "session:s1")
        with open(f, "w") as fh:
            json.dump([], fh)
        self.run_oq("sync", "--sessions", f)
        self.assertEqual(self.items(), [])

    def test_old_dismissals_are_pruned(self):
        self.run_oq("on")
        with open(os.path.join(self.dir, "open-questions-dismissed.json"), "w") as f:
            json.dump({"pr:old": "2020-01-01T00:00:00+00:00"}, f)
        self.run_oq("sync")
        with open(os.path.join(self.dir, "open-questions-dismissed.json")) as f:
            self.assertEqual(json.load(f), {})


if __name__ == "__main__":
    unittest.main()
