"""Offline test for the Drushim reader in collect.py: python3 -m unittest discover tests"""
import os, sys, unittest
sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
import collect

FIXTURE = os.path.join(os.path.dirname(os.path.abspath(__file__)), "fixtures", "drushim-maintenance.html")


class DrushimTest(unittest.TestCase):
    def setUp(self):
        self._get, self._sleep = collect.get, collect.time.sleep
        collect.time.sleep = lambda s: None

    def tearDown(self):
        collect.get, collect.time.sleep = self._get, self._sleep

    def test_page_without_job_data_says_why(self):
        # 2026-12-09: every Drushim URL answered 200 with this maintenance page and the run died on AttributeError.
        page = open(FIXTURE, encoding="utf-8").read()
        collect.get = lambda url: page
        with self.assertRaises(RuntimeError) as e:
            collect.drushim()
        self.assertIn("no job data", str(e.exception))
        self.assertIn("תחזוקה", str(e.exception))


if __name__ == "__main__":
    unittest.main()
