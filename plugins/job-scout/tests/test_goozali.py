"""Offline test for the Goozali reader in collect.py: python3 -m unittest discover tests

Goozali closed its public Airtable table (the old reader got HTTP 404 on every run) and now serves jobs only through
its Jobs API, with a key from a free Goozali account. These tests replay that API without the network."""
import io, json, os, sys, unittest, urllib.error
from contextlib import redirect_stdout
from unittest import mock
sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
import collect

KEY = "gzj_test_not_a_real_key"


def job(uid, title, company="Alpha", open_=True, apply="https://a.example/1"):
    return {"id": uid, "title": title, "open": open_, "company": {"name": company, "url": "https://goozali.com/company/x"},
            "applyUrl": apply, "url": f"https://goozali.com/jobs/{uid}", "firstSeenAt": "2026-01-05T06:10:00.000Z",
            "postedAt": "2026-01-04T00:00:00.000Z", "snippet": "…", "description": None}


class FakeResponse(io.BytesIO):
    def __enter__(self):
        return self

    def __exit__(self, *a):
        return False


def fake_api(pages_by_level, calls):
    """urlopen stand-in: answers /api/v1/jobs/today?seniority=<level>&page=<n> from pages_by_level."""
    def urlopen(req, timeout=None):
        calls.append(req)
        q = dict(p.split("=", 1) for p in req.full_url.split("?", 1)[1].split("&"))
        pages = pages_by_level.get(q["seniority"], [[]])
        n = int(q.get("page", "1"))
        body = {"jobs": pages[n - 1], "page": n, "pageSize": 20, "hasMore": n < len(pages)}
        return FakeResponse(json.dumps(body).encode())
    return urlopen


class GoozaliTest(unittest.TestCase):
    def setUp(self):
        self.sleep = mock.patch.object(collect.time, "sleep", lambda s: None)
        self.sleep.start()

    def tearDown(self):
        self.sleep.stop()

    def test_no_key_fails_loudly_with_the_fix(self):
        with mock.patch.dict(os.environ, {}, clear=True):
            with self.assertRaises(RuntimeError) as e:
                collect.goozali()
        self.assertIn("GOOZALI_API_KEY", str(e.exception))

    def test_no_key_is_a_named_failure_in_the_collect_summary(self):
        quiet = lambda: []
        sources = {n: quiet for n in ("target_list", "gotfriends_or_mac", "getro", "team8", "drushim", "startupjobs",
                                      "secrettelaviv", "alljobs", "hn")}
        out = io.StringIO()
        with mock.patch.dict(os.environ, {}, clear=True), mock.patch.multiple(collect, **sources), redirect_stdout(out):
            collect.collect_all()
        self.assertIn("Goozali: FAILED (RuntimeError: no GOOZALI_API_KEY", out.getvalue())

    def test_reads_executive_and_director_jobs_from_the_api(self):
        calls = []
        pages = {"Executive": [[job("u1", "CTO"), job("u2", "VP R&D", open_=False)], [job("u3", "VP Engineering", "Beta")]],
                 "Director": [[job("u1", "CTO"), job("u4", "Director of R&D", "Gamma", apply=None)]]}
        with mock.patch.dict(os.environ, {"GOOZALI_API_KEY": KEY}), mock.patch.object(collect.urllib.request, "urlopen", fake_api(pages, calls)):
            items = collect.goozali()
        self.assertEqual([i["id"] for i in items], ["Goozali u1", "Goozali u3", "Goozali u4"])  # closed dropped, u1 once
        self.assertEqual(items[0], {"source": "Goozali", "id": "Goozali u1", "title": "CTO", "company": "Alpha",
                                    "url": "https://a.example/1", "created": "2026-01-04T00:00:00.000Z"})  # posted before first seen
        self.assertEqual(items[2]["url"], "https://goozali.com/jobs/u4")  # no applyUrl: Goozali's own page
        self.assertTrue(all(c.full_url.startswith("https://goozali.com/api/v1/jobs/today?") for c in calls))
        self.assertTrue(all(c.get_header("Authorization") == "Bearer " + KEY for c in calls))
        self.assertEqual(len(calls), 3)  # Executive pages 1-2, Director page 1: within the free plan's 20 a day

    def test_a_later_failed_call_keeps_what_was_read(self):
        calls = []
        ok = fake_api({"Executive": [[job("u1", "CTO")]]}, calls)
        def urlopen(req, timeout=None):
            if "Director" in req.full_url:
                body = json.dumps({"error": "rate_limited", "message": "Wait."}).encode()
                raise urllib.error.HTTPError(req.full_url, 429, "Too Many Requests", {}, io.BytesIO(body))
            return ok(req, timeout)
        with mock.patch.dict(os.environ, {"GOOZALI_API_KEY": KEY}), mock.patch.object(collect.urllib.request, "urlopen", urlopen), \
                redirect_stdout(io.StringIO()) as out:
            items = collect.goozali()
        self.assertEqual([i["id"] for i in items], ["Goozali u1"])
        self.assertIn("stopped after 1 calls", out.getvalue())

    def test_monthly_limit_says_so_without_the_key(self):
        def urlopen(req, timeout=None):
            body = json.dumps({"error": "monthly_days", "message": "This month's 14 days with calls are used."}).encode()
            raise urllib.error.HTTPError(req.full_url, 429, "Too Many Requests", {}, io.BytesIO(body))
        with mock.patch.dict(os.environ, {"GOOZALI_API_KEY": KEY}), mock.patch.object(collect.urllib.request, "urlopen", urlopen):
            with self.assertRaises(RuntimeError) as e:
                collect.goozali()
        self.assertIn("429 monthly_days", str(e.exception))
        self.assertNotIn(KEY, str(e.exception))


if __name__ == "__main__":
    unittest.main()
