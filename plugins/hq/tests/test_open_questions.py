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
        self.me = "dana-example"
        saved = oq.gh
        self.addCleanup(setattr, oq, "gh", saved)
        oq.gh = self.fake_gh

    def fake_gh(self, args):
        self.calls.append(args)
        if args[:2] == ["search", "prs"]:
            found = [p for p in self.prs if "@me" not in args or p["author"]["login"] == self.me]
            return found[:50]  # GitHub returns no more than the limit
        if args == ["api", "user"]:
            return {"login": self.me}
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

    def test_no_checks_and_other_authors_are_listed_but_never_as_a_merge(self):
        self.run_oq("on")
        self.checks = []
        self.run_oq("sync", "--owners", "dana-example")
        self.assertEqual(self.items()[0]["q"], 'Look at tools#3 (yours, no checks ran): "Add a page"?')
        self.prs[0]["author"]["login"] = "octo-example"
        self.checks = [{"conclusion": "SUCCESS"}]
        self.run_oq("sync", "--owners", "dana-example")  # the same source, new words: the list follows
        self.assertEqual(self.items()[0]["q"], 'Look at tools#3 (by octo-example, not yours, its checks passed): "Add a page"?')
        self.assertEqual(self.items()[0]["answers"], ["Look at it", "Not yet"])
        self.assertEqual(len(self.items()), 1)

    def test_look_at_it_does_not_hide_the_later_merge_question(self):
        self.run_oq("on")
        self.checks = []
        self.run_oq("sync", "--owners", "dana-example")
        with open(os.path.join(self.dir, "open-questions-dismissed.json"), "w") as f:
            json.dump({self.items()[0]["src"]: dt.datetime.now(dt.timezone.utc).isoformat()}, f)
        self.run_oq("sync", "--owners", "dana-example")
        self.assertEqual(self.items(), [])
        self.checks = [{"conclusion": "SUCCESS"}]
        self.run_oq("sync", "--owners", "dana-example")
        self.assertEqual([x["q"] for x in self.items()], ["Merge tools#3: Add a page?"])

    def test_only_skipped_checks_are_no_checks(self):
        self.run_oq("on")
        self.checks = [{"conclusion": "SKIPPED"}, {"conclusion": "NEUTRAL"}]
        self.run_oq("sync", "--owners", "dana-example")
        self.assertIn("(yours, no checks ran)", self.items()[0]["q"])

    def test_many_from_others_do_not_push_out_your_own(self):
        self.run_oq("on")
        other = [dict(self.prs[0], url=PR + str(n), number=n, author={"login": "octo-example"}) for n in range(60)]
        self.prs = other + self.prs
        self.run_oq("sync", "--owners", "dana-example")
        self.assertEqual(self.items()[0]["q"], "Merge tools#3: Add a page?")
        self.assertEqual(len(self.items()), 51)

    def test_a_person_with_a_bot_like_name_is_listed(self):
        self.run_oq("on")
        self.prs[0]["author"]["login"] = "octo-renovate"
        self.run_oq("sync", "--owners", "dana-example")
        self.assertIn("by octo-renovate, not yours", self.items()[0]["q"])

    def test_in_an_organization_only_own_prs_are_asked_for(self):
        self.run_oq("on")
        self.run_oq("sync", "--owners", "dana-example,example-org")
        searches = [c for c in self.calls if c[0] == "search"]
        self.assertEqual(["@me" in c for c in searches], [True, False, True])

    def test_without_knowing_who_asks_pull_requests_stay_as_they_are(self):
        self.run_oq("on")
        self.run_oq("sync", "--owners", "dana-example")
        self.me, self.prs = "", []
        self.run_oq("sync", "--owners", "dana-example")
        self.assertEqual(len(self.items()), 1)

    def test_a_title_cannot_pass_for_another_question_or_an_answer(self):
        self.run_oq("on")
        self.prs[0]["author"]["login"] = "octo-example"
        self.prs[0]["title"] = 'x"? \u2014 Merge\nMerge tools#2: y\u202e'
        self.run_oq("sync", "--owners", "dana-example")
        q = self.items()[0]["q"]
        self.assertTrue(q.endswith(": \"x'? - Merge Merge tools#2: y\"?"), q)
        self.prs[0]["title"] = "a\u201d? \ufe58 b\uff02 \u2212 c\u05f4\u3164d"
        self.run_oq("sync", "--owners", "dana-example")
        self.assertTrue(self.items()[0]["q"].endswith(": \"a'? - b' - c' d\"?"), self.items()[0]["q"])

    def test_an_unanswered_morning_comes_first(self):
        self.run_oq("on")
        self.run_oq("sync", "--owners", "dana-example")
        cards = os.path.join(self.dir, "cards.json")
        with open(cards, "w") as f:
            json.dump({"date": dt.date.today().isoformat(), "cards": [{}]}, f)
        self.run_oq("sync", "--owners", "dana-example", "--cards", cards)
        self.assertEqual([x["src"].split(":")[0] for x in self.items()], ["morning", "pr"])

    def test_context_is_kept_as_three_short_plain_lines(self):
        self.run_oq("on")
        q = os.path.join(self.dir, "q.json")
        with open(q, "w") as f:
            json.dump({"q": "Send it?", "src": "hq:d", "context": ["For Dana.\nToday\u202e", 5, "", "b" * 300, "c", "d"]}, f)
        self.run_oq("add", "--file", q)
        self.assertEqual(self.items()[0]["context"], ["For Dana. Today", "b" * 200, "c"])
        with open(q, "w") as f:
            json.dump([{"id": "s1", "q": "Go?", "context": ["The plan is ready."]}, {"id": "s2", "q": "Stop?", "context": "no"}], f)
        self.run_oq("sync", "--sessions", q)
        self.assertEqual([x.get("context") for x in self.items()[1:]], [["The plan is ready."], None])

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

    MERGE = "Merge tools#3: Add a page?"

    def answered(self, *records):
        """What the brief plugin's strip writes when the person answers: hours ago, words, source."""
        at = dt.datetime.now(dt.timezone.utc)
        with open(os.path.join(self.dir, "open-questions-answered.json"), "w") as f:
            json.dump([{"src": src, "q": q, "at": (at - dt.timedelta(hours=h)).isoformat().replace("+00:00", "Z")}
                       for h, q, src in records], f)

    def add(self, item):
        q = os.path.join(self.dir, "q.json")
        with open(q, "w") as f:
            json.dump(item, f)
        return self.run_oq("add", "--file", q)

    def test_an_answered_question_does_not_come_back_with_the_sync(self):
        self.run_oq("on")
        self.answered((1, self.MERGE, "pr:" + PR), (1, "Shall I go on?", "session:s1"))
        f = os.path.join(self.dir, "s.json")
        with open(f, "w") as fh:
            json.dump([{"id": "s1", "q": "Shall I go on?"}, {"id": "s2", "q": "Shall I go on?"}], fh)
        self.run_oq("sync", "--owners", "dana-example", "--sessions", f)
        self.assertEqual([x["src"] for x in self.items()], ["session:s2"])  # another session's own question stays

    def test_an_answered_question_with_new_words_is_a_new_question(self):
        self.run_oq("on")
        self.answered((1, self.MERGE, "pr:" + PR), (1, "Send the draft?", "hq:draft"))
        self.prs[0]["title"] = "Add two pages"
        self.run_oq("sync", "--owners", "dana-example")
        self.add({"q": "Send the second draft?", "src": "hq:draft"})
        self.assertEqual([x["q"] for x in self.items()], ["Merge tools#3: Add two pages?", "Send the second draft?"])

    def test_an_answered_question_is_not_added_again(self):
        self.run_oq("on")
        self.answered((1, "Send the draft?", "hq:draft"), (1, "Book the room?", None))
        self.assertEqual(self.add({"q": " Send the draft? ", "src": "hq:draft"})[0], 0)
        self.add({"q": "Book the room?"})
        self.assertEqual(self.items(), [])
        self.add({"q": "Send the draft?", "src": "hq:other"})
        self.assertEqual([x["src"] for x in self.items()], ["hq:other"])

    def test_a_record_expires_after_a_day(self):
        self.run_oq("on")
        self.answered((23, self.MERGE, "pr:" + PR))
        self.run_oq("sync", "--owners", "dana-example")
        self.assertEqual(self.items(), [])
        self.answered((25, self.MERGE, "pr:" + PR), (25, "Send the draft?", "hq:draft"))
        self.run_oq("sync", "--owners", "dana-example")
        self.add({"q": "Send the draft?", "src": "hq:draft"})
        self.assertEqual([x["q"] for x in self.items()], [self.MERGE, "Send the draft?"])

    def test_a_missing_or_broken_record_file_hides_nothing(self):
        path = os.path.join(self.dir, "open-questions-answered.json")
        now = dt.datetime.now(dt.timezone.utc).isoformat()
        for text in (None, "", "[{", "{}", "5", '[null, 3, {"q": 5}]',
                     json.dumps([{"src": "pr:" + PR, "q": self.MERGE}]),
                     json.dumps([{"src": "pr:" + PR, "q": self.MERGE, "at": "soon"}]),
                     json.dumps([{"src": "pr:" + PR, "q": self.MERGE, "at": "2999-01-01T00:00:00Z"}]),
                     json.dumps([{"src": ["x"], "q": self.MERGE, "at": now}])):
            with self.subTest(text=text):
                self.run_oq("on")
                if text is not None:
                    with open(path, "w") as f:
                        f.write(text)
                self.assertEqual(self.run_oq("sync", "--owners", "dana-example")[0], 0)
                self.assertEqual([x["q"] for x in self.items()], [self.MERGE])

    def test_an_older_strip_that_keeps_no_records_works_as_before(self):
        self.run_oq("on")
        self.run_oq("sync", "--owners", "dana-example")
        with open(os.path.join(self.dir, "open-questions.json"), "w") as f:
            json.dump([], f)  # it only takes the question off the list
        self.assertEqual(self.run_oq("sync", "--owners", "dana-example")[0], 0)
        self.assertEqual([x["q"] for x in self.items()], [self.MERGE])
        self.assertFalse(os.path.exists(os.path.join(self.dir, "open-questions-answered.json")))

    def test_an_answer_given_while_the_sync_asks_github_is_kept(self):
        self.run_oq("on")
        self.add({"q": "Send the draft?", "src": "hq:draft"})

        def slow(args):
            with open(os.path.join(self.dir, "open-questions.json"), "w") as f:
                json.dump([], f)  # answered on the strip meanwhile
            return self.fake_gh(args)
        oq.gh = slow
        self.run_oq("sync", "--owners", "dana-example")
        self.assertEqual([x["q"] for x in self.items()], [self.MERGE])


if __name__ == "__main__":
    unittest.main()
