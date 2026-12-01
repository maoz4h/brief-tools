"""Offline test for the Goozali reader in collect.py: python3 -m unittest discover tests"""
import os, sys, unittest
from datetime import datetime, timedelta, timezone
sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
import collect


def iso(days_ago):
    return (datetime.now(timezone.utc) - timedelta(days=days_ago)).strftime("%Y-%m-%dT%H:%M:%S.000Z")


ROWS = [
    {"Job Title": "Head of Engineering", "Company": "Alpha", "Position Link": "https://a.example/1", "Discovered": iso(1), "Job ID": 7,
     "Email": "someone@a.example", "Phone": "000", "Point of Contact": "Some One"},
    {"Job Title": "CTO", "Company": "Old", "Position Link": "https://o.example/1", "Discovered": iso(30)},
    {"Job Title": "VP R&D", "Company": "NoLink", "Discovered": iso(1)},
]


class GoozaliTest(unittest.TestCase):
    def test_recent_with_link_only_and_no_contacts(self):
        orig = collect.airtable_shared_view
        collect.airtable_shared_view = lambda url: ROWS
        try:
            items = collect.goozali()
        finally:
            collect.airtable_shared_view = orig
        self.assertEqual([i["company"] for i in items], ["Alpha"])
        self.assertEqual(items[0]["id"], "Goozali 7")
        self.assertEqual(set(items[0]), {"source", "id", "title", "company", "url", "created"})


if __name__ == "__main__":
    unittest.main()
