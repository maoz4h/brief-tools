"""Offline tests for the LinkedIn alert-email reader in collect.py: python3 -m unittest discover tests"""
import json, os, sys, tempfile, unittest
sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
import collect

DIGEST = """Hi Alex,
Acme is hiring for a VP of Software Engineering role. This is based on your alert for “vp ai”.
VP of Software Engineering
Acme
Herzliya
Top applicant
See it at https://x.example/?otpToken=SECRET123 now
Apply with resume & profile
View job: https://www.linkedin.com/comm/jobs/view/4400000001/?trackingId=abc&otpToken=SECRET123

---------------------------------------------------------

Development Manager
Beta Ltd
Tel Aviv District, Israel

This company is actively hiring
Apply with resume & profile
View job: https://www.linkedin.com/comm/jobs/view/4400000002/?trackingId=def&otpToken=SECRET123

---------------------------------------------------------

Head of R&D
Gamma AI
Tel Aviv-Yafo

2 school alumni
Apply with resume & profile
View job: https://www.linkedin.com/comm/jobs/view/4400000003/?otpToken=SECRET123

---------------------------------------------------------

See all jobs on LinkedIn: https://www.linkedin.com/comm/jobs/search-results/?keywords=vp+ai&otpToken=SECRET123
Manage your job alerts: https://www.linkedin.com/comm/jobs/alerts?otpToken=SECRET123
"""


class AlertJobsTest(unittest.TestCase):
    def test_every_job_in_a_digest(self):
        jobs = collect.alert_jobs(DIGEST)
        self.assertEqual([j["id"] for j in jobs], ["LinkedIn 4400000001", "LinkedIn 4400000002", "LinkedIn 4400000003"])
        self.assertEqual((jobs[0]["title"], jobs[0]["company"], jobs[0]["location"]), ("VP of Software Engineering", "Acme", "Herzliya"))
        self.assertEqual((jobs[2]["title"], jobs[2]["company"]), ("Head of R&D", "Gamma AI"))
        self.assertIn("Top applicant", jobs[0]["badges"])
        self.assertEqual(jobs[1]["alert"], "vp ai")

    def test_no_tracking_tokens_kept(self):
        self.assertNotIn("SECRET123", json.dumps(collect.alert_jobs(DIGEST)))
        self.assertEqual(collect.alert_jobs(DIGEST)[0]["url"], "https://www.linkedin.com/jobs/view/4400000001/")

    def test_two_emails_with_the_same_job_give_it_once(self):
        self.assertEqual(len(collect.alert_jobs(DIGEST + "\n" + DIGEST)), 3)

    def test_alerts_main_drops_seen_ids(self):
        with tempfile.TemporaryDirectory() as d:
            src, out, seen = (os.path.join(d, n) for n in ("alerts.txt", "alerts.json", "seen.md"))
            open(src, "w").write(DIGEST)
            open(seen, "w").write("- 2026-11-30 · LinkedIn alert · 4400000001 · VP of Software Engineering · skipped (2)\n")
            collect.alerts_main(src, out, seen)
            new = json.load(open(out))
            self.assertEqual([j["id"] for j in new], ["LinkedIn 4400000002", "LinkedIn 4400000003"])
            self.assertEqual([j["senior"] for j in new], [False, True])


if __name__ == "__main__":
    unittest.main()
