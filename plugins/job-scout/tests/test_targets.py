"""Offline tests for the target-list reader in collect.py: python3 -m unittest discover tests"""
import json, os, sys, tempfile, unittest
sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
import collect

TARGETS = """# Targets
- **Alpha AI** · agents · seed $5M · funded Oct 2026 · careers https://alpha.example/careers · ATS: greenhouse:alpha · CTO named: no
- **Beta** · dev tools · seed · funded Sep 2026 · careers https://beta.example/jobs · ATS: lever:beta
- **Gamma** · security · A · careers https://www.comeet.com/jobs/gamma/12.345 · ATS: comeet:gamma/12.345
- **Delta** · vertical AI · careers https://delta.example/careers · ATS: own page
- **Nolink** · no careers link · ATS: none
not a target line
"""

PAGES = {
    "https://boards-api.greenhouse.io/v1/boards/alpha/jobs": json.dumps({"jobs": [
        {"title": "VP R&D", "absolute_url": "https://alpha.example/j/1", "location": {"name": "Tel Aviv"}, "first_published": "2099-01-01T00:00:00Z", "id": 1},
        {"title": "Head of Engineering", "absolute_url": "https://alpha.example/j/2", "location": {"name": "New York"}, "id": 2},
        {"title": "Backend Engineer", "absolute_url": "https://alpha.example/j/3", "location": {"name": "Tel Aviv"}, "id": 3}]}),
    "https://api.lever.co/v0/postings/beta?mode=json": json.dumps([
        {"text": "CTO", "hostedUrl": "https://jobs.lever.co/beta/x", "categories": {"location": "Remote"}, "createdAt": 1000, "id": "x"}]),
    "https://www.comeet.com/jobs/gamma/12.345": 'var COMPANY_POSITIONS_DATA = [{"name": "Head of R&D", "uid": "A1", '
        '"url_comeet_hosted_page": "https://www.comeet.com/jobs/gamma/12.345/head/A1", "location": {"name": "Israel", "city": "Herzliya"}, '
        '"time_updated": "2026-01-01T00:00:00Z"}];\nvar X = 1;',
    "https://delta.example/careers": '<a href="/jobs/cto">CTO (Founding)</a><a href="/jobs/sdr">Sales Development Rep</a>',
}


class TargetListTest(unittest.TestCase):
    def setUp(self):
        self.real_get, self.real_pause = collect.get, collect.PAUSE
        collect.get = lambda url: PAGES[url]
        collect.PAUSE = 0
        f = tempfile.NamedTemporaryFile("w", suffix=".md", delete=False)
        f.write(TARGETS)
        f.close()
        self.path = f.name

    def tearDown(self):
        collect.get, collect.PAUSE = self.real_get, self.real_pause
        os.unlink(self.path)

    def test_reads_lines(self):
        t = collect.read_targets(self.path)
        self.assertEqual([x["name"] for x in t], ["Alpha AI", "Beta", "Gamma", "Delta", "Nolink"])
        self.assertEqual((t[0]["ats"], t[0]["board"]), ("greenhouse", "alpha"))
        self.assertEqual((t[2]["ats"], t[2]["board"]), ("comeet", "gamma/12.345"))
        self.assertEqual(t[3]["ats"], "")

    def test_senior_israel_roles_from_every_board(self):
        got = {(i["source"], i["title"]) for i in collect.target_list(self.path)}
        self.assertEqual(got, {("Target list · Greenhouse", "VP R&D"), ("Target list · Lever", "CTO"),
                               ("Target list · Comeet", "Head of R&D"), ("Target list · careers page", "CTO (Founding)")})

    def test_one_failing_board_does_not_stop_the_rest(self):
        def get(url):
            if "lever" in url:
                raise OSError("boom")
            return PAGES[url]
        collect.get = get
        self.assertEqual(len(collect.target_list(self.path)), 3)

    def test_missing_file(self):
        self.assertEqual(collect.target_list(self.path + ".nope"), [])

    def test_hours_old(self):
        self.assertLess(collect.hours_old("2099-01-01T00:00:00Z"), 0)
        self.assertGreater(collect.hours_old("2020-01-01T00:00:00+02:00"), 72)
        self.assertIsNone(collect.hours_old(None))
        self.assertIsNone(collect.hours_old("yesterday"))


if __name__ == "__main__":
    unittest.main()
