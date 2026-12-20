"""Offline tests for the card flow (morning.py cards). Every card is the made-up persona Dana."""
import contextlib
import io
import json
import os
import re
import shutil
import subprocess
import sys
import tempfile
import unittest

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, os.path.join(os.path.dirname(HERE), "skills", "morning"))
import morning as m

DANA = open(os.path.join(HERE, "cards", "dana.json"), encoding="utf-8").read()


def run(args):
    buf = io.StringIO()
    with contextlib.redirect_stdout(buf):
        code = m.main(["morning.py"] + args)
    return code, buf.getvalue()


def card(**kw):
    c = {"tag": "Inbox", "title": "A thing"}
    c.update(kw)
    return c


def load(cards, **top):
    top["cards"] = cards
    return m.load_cards(json.dumps(top))


class Order(unittest.TestCase):
    def test_priority_then_written_order(self):
        doc, problems = m.load_cards(DANA)
        self.assertEqual(problems, [])
        self.assertEqual([c["tier"] for c in doc["cards"]], ["urgent", "risk", "today", "rest"])
        self.assertEqual([c["n"] for c in doc["cards"]], [1, 2, 3, 4])
        self.assertEqual([c["item"] for c in doc["cards"]], [4, 3, 2, 1])

    def test_same_tier_keeps_the_runs_order(self):
        doc, _ = load([card(title="first"), card(title="second", tier="urgent"), card(title="third")])
        self.assertEqual([c["title"] for c in doc["cards"]], ["second", "first", "third"])

    def test_info_card_gets_got_it(self):
        doc, _ = load([card()])
        self.assertEqual(doc["cards"][0]["answers"], ["Got it"])
        doc, _ = load([card()], labels={"got_it": "Seen"})
        self.assertEqual(doc["cards"][0]["answers"], ["Seen"])

    def test_bare_list_is_accepted(self):
        doc, problems = m.load_cards(json.dumps([card()]))
        self.assertEqual(problems, [])
        self.assertEqual(doc["dir"], "ltr")


class Problems(unittest.TestCase):
    def test_bad_links_are_refused(self):
        for url in ("javascript:alert(1)", "data:text/html,x", "https://a.example/x\"onclick=1", "ftp://a.example",
                    "https://a.example/ space", "//a.example"):
            _, problems = load([card(links=[{"label": "x", "url": url}])])
            self.assertTrue(any("link" in p for p in problems), url)

    def test_ask_needs_answers_and_pick_needs_options(self):
        _, problems = load([card(kind="ask")])
        self.assertTrue(any("ask card" in p for p in problems))
        _, problems = load([card(kind="pick")])
        self.assertTrue(any("pick card" in p for p in problems))

    def test_unknown_tier_kind_label_dir(self):
        _, problems = load([card(tier="soon", kind="poll")], labels={"hello": "x"}, dir="up")
        text = " ".join(problems)
        for word in ("tier", "kind", "unknown label", "dir"):
            self.assertIn(word, text)

    def test_missing_title_and_empty_list(self):
        _, problems = load([{"tag": "Inbox"}])
        self.assertTrue(any("title" in p for p in problems))
        _, problems = load([])
        self.assertIn("no cards", problems)
        _, problems = m.load_cards("not json")
        self.assertTrue(problems)

    def test_too_many_cards(self):
        _, problems = load([card()] * (m.MAX_CARDS + 1))
        self.assertTrue(any("more than" in p for p in problems))

    def test_progress_label_needs_its_numbers(self):
        _, problems = load([card()], labels={"progress": "answered"})
        self.assertTrue(any("progress" in p for p in problems))


class Widget(unittest.TestCase):
    def test_text_cannot_break_out_of_the_script(self):
        evil = "</script><img src=x onerror=alert(1)> \u2028 &"
        doc, problems = load([card(title=evil, context=[evil], kind="ask", answers=[evil[:40], "No"])])
        self.assertEqual(problems, [])
        html = m.cards_widget(doc)
        self.assertEqual(html.count("</script>"), 1)
        self.assertNotIn("<img", html)
        self.assertNotIn(" ", html)
        data = re.search(r"var D=(\{.*?\}),L=", html, re.S).group(1)
        self.assertEqual(json.loads(data)["cards"][0]["title"], evil.strip())

    def test_shown_only_as_text(self):
        html = m.cards_widget(m.load_cards(DANA)[0])
        self.assertNotIn("innerHTML", html)
        self.assertNotIn("insertAdjacentHTML", html)
        self.assertIn("sendPrompt", html)

    def test_rtl(self):
        doc, _ = load([card()], dir="rtl", labels={"back": "חזרה"})
        self.assertIn('dir="rtl"', m.cards_widget(doc))


@unittest.skipUnless(shutil.which("node"), "node isn't installed")
class ClickThrough(unittest.TestCase):
    """Runs the widget's own script in node with a small stand-in DOM (tests/cards/widget_check.js)."""

    def clicks(self, actions):
        with tempfile.TemporaryDirectory() as d:
            p = os.path.join(d, "w.html")
            open(p, "w", encoding="utf-8").write(m.cards_widget(m.load_cards(DANA)[0]))
            out = subprocess.run(["node", os.path.join(HERE, "cards", "widget_check.js"), p, json.dumps(actions)],
                                 capture_output=True, text=True, check=True).stdout
        return json.loads(out)

    def test_one_by_one_then_send(self):
        r = self.clicks(["Approve", "<skip>", "Robot", "Add selected", "<back>", "Add selected", "Got it", "Send"])
        steps = r["log"]
        self.assertEqual(steps[0]["progress"], "0 of 4 answered")
        self.assertEqual(steps[0]["title"], "1. Approve the Q1 roadmap draft")
        self.assertEqual(steps[2]["links"], ["https://events.example/book-fair", "https://events.example/robots"])
        self.assertEqual(steps[5]["title"], "3. Which events go to the calendar?")  # Back keeps the ticks
        self.assertEqual(steps[-1]["title"], "Your answers")
        self.assertEqual(r["sent"].splitlines(), [
            "Morning answers 2026-12-16:",
            "1. [Inbox] Approve the Q1 roadmap draft \u2014 Approve",
            "2. [Quality] Search speed got worse since Tuesday \u2014 skipped",
            "3. [Events Scout] Which events go to the calendar? \u2014 Robot workshop, Saturday 09:00",
            "4. [Shipped] The pricing page shows the annual plan per month \u2014 Got it",
        ])

    def test_nothing_sent_before_send_and_none_is_an_answer(self):
        self.assertIsNone(self.clicks(["Approve", "Undo it", "None", "Got it"])["sent"])
        sent = self.clicks(["Approve", "Undo it", "None", "Got it", "Send"])["sent"]
        self.assertIn("3. [Events Scout] Which events go to the calendar? \u2014 None", sent)


class CommandLine(unittest.TestCase):
    def test_default_file_sits_next_to_the_state_file(self):
        with tempfile.TemporaryDirectory() as d:
            state = os.path.join(d, "brief-morning-date")
            open(os.path.join(d, m.CARDS_FILE), "w").write(DANA)
            code, out = run(["cards", "--state", state])
            self.assertEqual(code, 0)
            self.assertEqual(json.loads(out)["cards"][0]["tag"], "Inbox")
            code, out = run(["cards", "--state", state, "--widget"])
            self.assertEqual(code, 0)
            self.assertTrue(out.startswith('<h2 class="sr-only">'))

    def test_problem_exits_1(self):
        with tempfile.TemporaryDirectory() as d:
            p = os.path.join(d, "c.json")
            open(p, "w").write(json.dumps([card(kind="ask")]))
            code, out = run(["cards", p])
            self.assertEqual(code, 1)
            self.assertTrue(out.startswith("PROBLEM:"))

    def test_config_cards_line(self):
        base = open(os.path.join(HERE, "configs", "format-1.md"), encoding="utf-8").read()
        good = base.replace("## Local sections", "- Cards: off\n\n## Local sections", 1)
        bad = base.replace("## Local sections", "- Cards: maybe\n\n## Local sections", 1)
        self.assertEqual(m.check(good), [])
        self.assertIn("Cards must be auto or off", m.check(bad))


if __name__ == "__main__":
    unittest.main()
