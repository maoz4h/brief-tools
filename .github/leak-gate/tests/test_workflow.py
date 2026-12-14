"""The leak-gate workflow runs on pull_request_target, which GitHub blocks on public repos unless an Actions policy
allows it (startup_failure, 2026-12-14). That policy is only safe while the workflow keeps these promises, so they are
pinned here: the pull request's code is fetched as data and never checked out or run, the token is read-only, and
the gate's own code comes from main.
"""
import os
import re
import unittest

ROOT = os.path.dirname(os.path.dirname(os.path.dirname(os.path.dirname(os.path.abspath(__file__)))))
WF = os.path.join(ROOT, ".github", "workflows", "leak-gate.yml")


class WorkflowPromises(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        with open(WF, encoding="utf-8") as f:
            cls.text = f.read()
        cls.code = "\n".join(l for l in cls.text.splitlines() if not l.lstrip().startswith("#"))

    def test_triggers(self):
        self.assertRegex(self.code, r"(?m)^  pull_request_target:")
        self.assertNotRegex(self.code, r"(?m)^  pull_request:", "pull_request would run the PR's own copy of the gate")

    def test_token_read_only(self):
        self.assertRegex(self.code, r"(?m)^permissions:\n  contents: read\s*$")
        self.assertNotIn("write", re.sub(r"(?s).*?^jobs:", "", self.code, flags=re.M).split("steps:")[0])

    def test_gate_code_from_main_never_from_the_pr(self):
        self.assertIn("github.event.pull_request.base.sha || github.sha", self.code)
        self.assertNotRegex(self.code, r"ref:\s*\$\{\{[^}]*pull_request\.head")
        self.assertNotIn("allow-unsafe-pr-checkout", self.code)
        for m in re.finditer(r"uses: actions/checkout@(\S+)", self.code):
            self.assertRegex(m.group(1), r"^[0-9a-f]{40}$", "pin actions to a full commit SHA")
        self.assertEqual(self.code.count("persist-credentials: false"), self.code.count("uses: actions/checkout"))

    def test_pr_code_is_data_only(self):
        # The change lives in ./change and is only read by git; nothing there is executed or sourced.
        for line in self.code.splitlines():
            s = line.strip()
            self.assertNotRegex(s, r"(^|\s)(\./)?change/\S+\.(sh|py|js)\b|(bash|sh|python3?|node|source|\.)\s+change/")
        # PR text never appears as an expression: pasted into a script it is injection, passed through env GitHub
        # prints it in the public log. It is read from the event file instead.
        self.assertNotRegex(self.code, r"github\.event\.pull_request\.(title|body|head\.ref)")
        self.assertIn('GITHUB_EVENT_PATH', self.code)

    def test_forks_refused(self):
        self.assertIn("github.event.pull_request.head.repo.full_name != github.repository", self.code)


if __name__ == "__main__":
    unittest.main()
