"""Offline tests for the Getro VC-board reader in collect.py: python3 -m unittest discover tests"""
import base64, json, os, sys, unittest, urllib.parse
sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
import collect


def page(found, total):
    data = {"props": {"pageProps": {"initialState": {"jobs": {"found": found, "total": total}}}}}
    return f'<script id="__NEXT_DATA__" type="application/json">{json.dumps(data)}</script>'


def job(title, org="Acme"):
    return {"title": title, "organization": {"name": org, "slug": org.lower()}, "slug": "1-x", "url": f"https://x/{title}",
            "createdAt": "2026-01-01T00:00:00Z"}


class GetroTest(unittest.TestCase):
    def setUp(self):
        self.asked, self._get, self._boards, self._sleep = [], collect.get, collect.GETRO, collect.time.sleep
        collect.time.sleep = lambda s: None

        def fake_get(url):
            flt = json.loads(base64.b64decode(urllib.parse.unquote(url.split("filter=")[1])))
            self.asked.append((url.split("/")[2], flt))
            if url.startswith("https://down.example"):
                raise OSError("502")
            if "job_functions" in flt:
                return page([job("Head of Engineering", "Beta")], 1)
            if url.startswith("https://big.example"):
                return page([job(f"Director {i}") for i in range(20)], 35)
            return page([job("VP R&D"), job("Head of Marketing")], 2)
        collect.get = fake_get

    def tearDown(self):
        collect.get, collect.GETRO, collect.time.sleep = self._get, self._boards, self._sleep

    def test_asks_for_top_seniority_in_the_country(self):
        collect.GETRO = ["small.example"]
        out = collect.getro()
        self.assertEqual(self.asked, [("small.example", {"searchable_locations": ["Israel"], "seniority": ["director"]})])
        self.assertEqual([o["title"] for o in out], ["VP R&D", "Head of Marketing"])  # collect_all's senior() drops marketing
        self.assertEqual(out[0]["id"], "Acme · VP R&D")

    def test_board_with_more_than_a_page_also_asks_for_engineering(self):
        collect.GETRO = ["big.example"]
        out = collect.getro()
        self.assertEqual(len(self.asked), 2)
        self.assertEqual(self.asked[1][1]["job_functions"], ["Software Engineering"])
        self.assertIn("Head of Engineering", [o["title"] for o in out])

    def test_one_board_failing_does_not_stop_the_rest(self):
        collect.GETRO = ["down.example", "small.example"]
        out = collect.getro()
        self.assertEqual(len(out), 2)


class SeniorTitlesTest(unittest.TestCase):
    def test_new_titles(self):
        for t in ["Director of Software Engineering", "Head of AI", "Director, Engineering"]:
            self.assertTrue(collect.senior(t), t)
        for t in ["Director of Product Marketing", "Head of RevOps"]:
            self.assertFalse(collect.senior(t), t)


if __name__ == "__main__":
    unittest.main()
