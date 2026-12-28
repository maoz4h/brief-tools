"""Offline tests for the quick check (collect.py --quick): python3 -m unittest discover tests
All companies and ids here are made up."""
import json, os, sys, tempfile, unittest
sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
import collect

SEEN = """# Seen

One line per job: `- <date> · <source> · <id> · <title> · <reported|skipped (score)|applied>`

- 2026-01-02 · GotFriends · 100001 · VP R&D, example AI company · applied
- 2026-01-02 · Getro (Example VC) · Foo-Bar Head of Engineering · Head of Engineering · applied
- 2026-01-03 · Drushim · Drushim 200002 · CTO, Acme Robotics · skipped (6)
- 2026-01-04 · Target list · Nova Labs CTO · CTO · reported (8) · alerted 2026-01-04 12:40
"""


def job(id, title="CTO", company="", fresh=True, source="Test"):
    return {"source": source, "id": id, "title": title, "company": company, "url": "https://example.com/" + id, "fresh72": fresh}


class QuickPickTest(unittest.TestCase):
    def pick(self, *jobs):
        return [j["id"] for j in collect.quick_pick(list(jobs), SEEN)]

    def test_new_fresh_job_is_kept(self):
        self.assertEqual(self.pick(job("Drushim 1", company="Zed AI")), ["Drushim 1"])

    def test_old_job_is_dropped(self):
        self.assertEqual(self.pick(job("Drushim 1", company="Zed AI", fresh=False)), [])

    def test_seen_id_with_source_prefix_is_dropped(self):
        # seen.md keeps "GotFriends · 100001"; collect.py's id is "GotFriends 100001".
        self.assertEqual(self.pick(job("GotFriends 100001", source="GotFriends")), [])

    def test_seen_id_written_whole_is_dropped(self):
        self.assertEqual(self.pick(job("Drushim 200002")), [])

    def test_getro_id_with_separator_is_dropped(self):
        # collect.py's Getro id is "<company> · <title>"; seen.md wrote it without the dot.
        self.assertEqual(self.pick(job("Foo-Bar · Head of Engineering", "Head of Engineering", "Foo-Bar")), [])

    def test_same_role_from_another_source_is_not_alerted_twice(self):
        # Alerted at 12:40 from the target list; the same role shows up on a VC board later.
        self.assertEqual(self.pick(job("Nova Labs · CTO", "CTO", "Nova Labs", source="Getro")), [])

    def test_same_company_other_role_is_kept(self):
        self.assertEqual(self.pick(job("Nova Labs · VP R&D", "VP R&D", "Nova Labs")), ["Nova Labs · VP R&D"])

    def test_company_alone_is_not_a_match(self):
        self.assertEqual(self.pick(job("Lever acme/9", "VP Engineering", "Acme")), ["Lever acme/9"])

    def test_title_inside_another_word_is_not_a_match(self):
        # "Nova" with title "CT" must not match "CTO" by substring.
        self.assertEqual(self.pick(job("Lever nova/1", "CT", "Nova Labs")), ["Lever nova/1"])

    def test_anonymous_company_does_not_match_by_title(self):
        self.assertEqual(self.pick(job("GotFriends 999", "CTO", "(anonymised)")), ["GotFriends 999"])

    def test_two_listings_of_one_new_role_alert_once(self):
        got = self.pick(job("Zed AI · CTO", "CTO", "Zed AI"), job("Comeet zed/1", "CTO", "Zed AI"))
        self.assertEqual(got, ["Zed AI · CTO"])


class QuickCliTest(unittest.TestCase):
    def test_quick_writes_only_new_fresh_jobs(self):
        d = tempfile.mkdtemp()
        open(os.path.join(d, "seen.md"), "w", encoding="utf-8").write(SEEN)
        jobs = [job("GotFriends 100001", source="GotFriends"), job("Drushim 5", "CTO", "Zed AI"), job("Drushim 6", fresh=False)]
        orig = collect.collect_all
        collect.collect_all = lambda failed=None: jobs
        try:
            out = os.path.join(d, "quick.json")
            collect.main(out, quick_seen=os.path.join(d, "seen.md"))
            self.assertEqual([j["id"] for j in json.load(open(out, encoding="utf-8"))], ["Drushim 5"])
        finally:
            collect.collect_all = orig

    def test_quick_without_seen_file_fails_loudly(self):
        # A missing seen.md would alert on everything again: stop instead.
        d = tempfile.mkdtemp()
        orig = collect.collect_all
        collect.collect_all = lambda failed=None: [job("Drushim 5")]
        try:
            with self.assertRaises(SystemExit):
                collect.main(os.path.join(d, "quick.json"), quick_seen=os.path.join(d, "seen.md"))
        finally:
            collect.collect_all = orig

    def test_quick_with_empty_seen_file_fails_loudly(self):
        # An empty or cut seen.md (bad checkout) would also alert on everything: stop.
        d = tempfile.mkdtemp()
        open(os.path.join(d, "seen.md"), "w", encoding="utf-8").write("# Seen\n")
        orig = collect.collect_all
        collect.collect_all = lambda failed=None: [job("Drushim 5")]
        try:
            with self.assertRaises(SystemExit):
                collect.main(os.path.join(d, "quick.json"), quick_seen=os.path.join(d, "seen.md"))
        finally:
            collect.collect_all = orig


if __name__ == "__main__":
    unittest.main()
