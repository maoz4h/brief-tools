"""roadmap.py on made-up roadmaps. Persona Dana only."""
import io
import json
import sys
import tempfile
import unittest
from contextlib import redirect_stdout
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "scripts"))
import roadmap  # noqa: E402

MD = """# Garden app roadmap

## Now
- **Watering** reminders
- [x] Plant list

## Next (after the beta)
* Photo diary

## Later
- Share with a neighbour

## Done
- Sign-in
"""


class Roadmap(unittest.TestCase):
    def setUp(self):
        t = tempfile.TemporaryDirectory()
        self.addCleanup(t.cleanup)
        self.brief = Path(t.name) / "brief"
        (self.brief / "config").mkdir(parents=True)
        self.other = Path(t.name) / "garden"
        self.other.mkdir()
        (self.other / "ROADMAP.md").write_text(MD)
        (self.brief / "docs").mkdir()
        (self.brief / "docs" / "roadmap.json").write_text(json.dumps(
            {"cards": [{"title": "Morning cards", "column": "next", "order": 2},
                       {"title": "Brief guide", "column": "now", "order": 1},
                       {"title": "Old idea", "column": "done"}]}))
        self.write("- Roadmap file: docs/roadmaps.md\n\n## Roadmaps\n"
                   f"- Garden | {self.other}/ROADMAP.md\n- Brief | docs/roadmap.json\n- Gone | nowhere.md\n")
        self.before = (self.other / "ROADMAP.md").read_text()

    def write(self, text):
        (self.brief / "config" / "dev-loop.md").write_text("# dev-loop config\n\nFormat: 1\n\n" + text)

    def run_rm(self, *extra):
        out = io.StringIO()
        with redirect_stdout(out):
            code = roadmap.main(["--brief", str(self.brief), "--today", "2027-03-01", *extra])
        return code, out.getvalue()

    def test_one_page_from_markdown_and_json_and_nothing_changed(self):
        code, out = self.run_rm()
        self.assertEqual(code, 0, out)
        self.assertIn("2 read, 5 open items, 1 couldn't be read", out)
        page = (self.brief / "docs" / "roadmaps.md").read_text()
        self.assertIn("## Now\n- **Garden**: Watering reminders\n- **Brief**: Brief guide\n", page)
        self.assertIn("- **Garden**: Photo diary", page)
        self.assertIn("- **Garden**: Share with a neighbour", page)
        self.assertIn("- Garden: 2\n- Brief: 1", page)
        self.assertIn("- Gone (nowhere.md): missing", page)
        self.assertEqual((self.other / "ROADMAP.md").read_text(), self.before)

    def test_json_copy(self):
        out = self.brief / "out.json"
        self.run_rm("--json", str(out))
        data = json.loads(out.read_text())
        self.assertEqual([p["name"] for p in data["projects"]], ["Garden", "Brief"])

    def test_a_file_with_no_lanes_is_named_not_guessed(self):
        (self.other / "ROADMAP.md").write_text("# Notes\n- an idea\n")
        page = (self.run_rm(), (self.brief / "docs" / "roadmaps.md").read_text())[1]
        self.assertIn("Garden", page.split("## Couldn't read")[1])

    def test_the_page_stays_inside_the_brief(self):
        for bad in ("../outside.md", "/tmp/x.md", "~/x.md"):
            self.write(f"- Roadmap file: {bad}\n\n## Roadmaps\n- Brief | docs/roadmap.json\n")
            self.assertEqual(self.run_rm()[0], 2, bad)

    def test_off_or_empty(self):
        self.write("- Roadmap file: off\n")
        self.assertEqual(self.run_rm()[0], 2)
        self.write("- Roadmap file: docs/roadmaps.md\n")
        code, out = self.run_rm()
        self.assertEqual(code, 2)
        self.assertIn("no roadmaps listed", out)


    def test_subheadings_stay_in_their_lane_and_the_first_lane_word_wins(self):
        lanes, done = roadmap.from_markdown("## Now\n### Auth\n- login\n## Later, not now\n- dark mode\n"
                                       "## Notes\n- not an item\n## Shipped\n- v1\n")
        self.assertEqual(lanes["now"], ["login"])
        self.assertEqual(lanes["later"], ["dark mode"])
        self.assertEqual(done, 1)

    def test_in_progress_counts_as_now_and_mixed_order_does_not_crash(self):
        lanes, _ = roadmap.from_json({"cards": [{"title": "a", "status": "in progress", "order": 2},
                                           {"title": "b", "column": "Next", "order": "1"},
                                           {"title": "c", "status": "doing"}]})
        self.assertEqual(sorted(lanes["now"]), ["a", "c"])
        self.assertEqual(lanes["next"], ["b"])

if __name__ == "__main__":
    unittest.main()
