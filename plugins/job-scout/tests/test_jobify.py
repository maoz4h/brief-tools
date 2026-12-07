"""Offline tests for the jobify reader in collect.py (--jobify): python3 -m unittest discover tests
All ids, names and dates are made up."""
import io, json, os, sys, tempfile, unittest, urllib.error
sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
import collect

PAGE = """<html><head>
<script type="application/ld+json">{"@context": "https://schema.org", "@type": "JobPosting", "title": "Founding CTO",
 "description": "short", "datePosted": "2026-01-10",
 "hiringOrganization": {"@type": "Organization", "name": "Example Labs"},
 "jobLocation": {"@type": "Place", "address": {"addressLocality": "Tel Aviv"}}}</script>
<script type="application/ld+json">{"@type": "FAQPage"}</script></head><body>
<div class="white-border-box" id="white-border-box" ><p>We build agents.</p><p>Write to jobs@example.com or see https://example.com/x</p>
<script>var _token = 'SECRET123';</script></div></body></html>"""

LEADS = """- **? · CTO · Example** · https://www.linkedin.com/jobs/view/4400000001/ · **check by hand**
- **7 · VP R&D · Other** · https://www.linkedin.com/jobs/view/4400000002/ · applied
"""
SEEN = """- 2026-12-01 · LinkedIn alert · 4400000003 · Head of Engineering · A · skipped (3) — page 429, title only
- 2026-10-01 · LinkedIn alert · 4400000004 · CTO · B · reported (?) — check by hand
- 2026-12-02 · LinkedIn · 4400000005 · CTO · C · reported (?) — jobify mirror blocked, snippet only
- 2026-12-02 · Web search · 4400000006 numbers that are not a LinkedIn job · title only
"""


class UncheckedIdsTest(unittest.TestCase):
    def test_picks_marked_lines_only_recent_seen(self):
        ids = collect.unchecked_linkedin_ids(LEADS, SEEN, today="2026-12-07")
        self.assertEqual(ids, ["4400000001", "4400000003", "4400000005"])


class JobifyJobTest(unittest.TestCase):
    def setUp(self):
        self.orig = collect.get
        collect.get = lambda url: PAGE

    def tearDown(self):
        collect.get = self.orig

    def test_reads_posting(self):
        j = collect.jobify_job("4400000001", today="2026-01-20")
        self.assertTrue(j["found"])
        self.assertEqual((j["title"], j["company"], j["location"], j["posted"], j["age_days"]),
                         ("Founding CTO", "Example Labs", "Tel Aviv", "2026-01-10", 10))
        self.assertFalse(j["likely_closed"])
        self.assertIn("We build agents.", j["description"])
        for leak in ("@", "http", "SECRET123", "_token"):
            self.assertNotIn(leak, j["description"])

    def test_old_posting_is_likely_closed(self):
        self.assertTrue(collect.jobify_job("4400000001", today="2026-06-01")["likely_closed"])

    def test_page_without_posting(self):
        collect.get = lambda url: "<html>Just a moment...</html>"
        self.assertEqual(collect.jobify_job("4400000001"), {"id": "4400000001", "found": False})


class JobifyOnlyTest(unittest.TestCase):
    def test_fetches_new_ids_keeps_old_and_records_404(self):
        d = tempfile.mkdtemp()
        open(os.path.join(d, "leads.md"), "w").write(LEADS)
        open(os.path.join(d, "seen.md"), "w").write(
            f"- {collect.time.strftime('%Y-%m-%d')} · LinkedIn alert · 4400000007 · CTO · X · title only\n")
        out = os.path.join(d, "local", "jobify.json")
        os.makedirs(os.path.dirname(out))
        json.dump({"items": [{"id": "4400000001", "found": True, "title": "kept"}]}, open(out, "w"))

        def fake_get(url):
            raise urllib.error.HTTPError(url, 404, "Not Found", {}, io.BytesIO())
        orig_get, orig_data, orig_sleep = collect.get, collect.DATA, collect.time.sleep
        collect.get, collect.DATA, collect.time.sleep = fake_get, d, lambda s: None
        try:
            collect.jobify_only(out)
        finally:
            collect.get, collect.DATA, collect.time.sleep = orig_get, orig_data, orig_sleep
        items = {j["id"]: j for j in json.load(open(out))["items"]}
        self.assertEqual(items["4400000001"]["title"], "kept")
        self.assertFalse(items["4400000007"]["found"])


if __name__ == "__main__":
    unittest.main()
