"""House rules in rules.md that the SessionStart hook injects (Part A)."""
import re
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent


def part_a():
    text = (ROOT / "rules.md").read_text()
    return text.split("## Part A", 1)[1].split("## Part B", 1)[0]


class KeepMovingRule(unittest.TestCase):
    def test_rule_is_in_part_a(self):
        a = part_a()
        self.assertIn("**Keep moving while you wait.**", a)
        # It must keep the approval gates and say how to turn it off.
        rule = a.split("**Keep moving while you wait.**", 1)[1].split("\n- **", 1)[0]
        self.assertIn("nothing that needs their yes starts before it", rule)
        self.assertIn("just wait for me", rule)

    def test_feature_line_matches_plugin_version(self):
        import json
        version = json.loads((ROOT / ".claude-plugin" / "plugin.json").read_text())["version"]
        lines = [l for l in (ROOT / "features.md").read_text().splitlines() if l.startswith("- keep-moving ·")]
        self.assertEqual(len(lines), 1)
        shipped = lines[0].split(" · ")[1]
        self.assertEqual(shipped, "0.8.4", "a feature line keeps the version it shipped in")
        self.assertLessEqual(tuple(map(int, shipped.split("."))), tuple(map(int, version.split("."))))


class PaidAndFolderRules(unittest.TestCase):
    def test_paid_runs_wait_for_a_yes_with_the_cost(self):
        rule = part_a().split("**Paid runs only on a yes that shows the cost.**", 1)[1].split("\n- **", 1)[0]
        self.assertIn("estimated cost", rule)
        self.assertIn("Free tests", rule)

    def test_one_folder_per_project_is_a_tidy_rule(self):
        text = (ROOT / "rules.md").read_text()
        part_c = text.split("## Part C", 1)[1]
        rule = part_c.split("**One folder per project's material.**", 1)[1].split("\n- **", 1)[0]
        for words in ("in full", "README.md", "docs/<project>/files/", "personal details", "on the user's yes",
                      "Never keep secrets", "code go only there"):
            self.assertIn(words, rule)


if __name__ == "__main__":
    unittest.main()
