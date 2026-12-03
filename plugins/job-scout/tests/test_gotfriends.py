"""Offline test for GotFriends job descriptions in collect.py: python3 -m unittest discover tests"""
import os, sys, unittest
sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
import collect

JOB = "<html><h1>CTO</h1><div>תיאור המשרה: AI startup, founding team. מס' משרה 1</div></html>"
LIST = "<html>" + "".join(f"<div>תיאור המשרה: job {n}</div>" for n in range(3)) + "</html>"


class GotFriendsDescriptionTest(unittest.TestCase):
    def run_with(self, page):
        orig = collect.get
        collect.get = lambda url: page
        try:
            return collect.gotfriends_description("https://www.gotfriends.co.il/jobslobby/x/1/")
        finally:
            collect.get = orig

    def test_job_page_gives_its_description(self):
        self.assertTrue(self.run_with(JOB).startswith("תיאור המשרה: AI startup"))

    def test_closed_job_redirected_to_list_gives_nothing(self):
        self.assertEqual(self.run_with(LIST), "")


if __name__ == "__main__":
    unittest.main()
