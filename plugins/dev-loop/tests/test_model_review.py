"""model_review.py with a fake gh and a fake review: what status each case leaves. Made-up persona Dana only."""
import base64
import io
import json
import os
import sys
import tempfile
import unittest
from contextlib import redirect_stdout
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "scripts"))
import model_review as mr  # noqa: E402

REPO = "dana-example/tools"
SHA = "a" * 40


class FakeGitHub:
    def __init__(self):
        self.prs = [{"number": 7, "headRefOid": SHA, "isCrossRepository": False}]
        self.status = {}
        self.head_after = SHA
        self.body = "b"
        self.files = {}
        self.base = "b" * 40
        self.diff = "diff --git a/x.md b/x.md\n+generic text\n"

    def __call__(self, *args, input=None):
        if args[:2] == ("pr", "list"):
            return json.dumps(self.prs)
        if args[:2] == ("pr", "diff"):
            return self.diff
        if args[:2] == ("pr", "view"):
            if "headRefOid" in args:
                return json.dumps({"headRefOid": self.head_after})
            return json.dumps({"title": "t", "body": self.body, "headRefName": "x", "headRefOid": SHA,
                               "baseRefName": "main", "baseRefOid": self.base, "commits": []})
        if args[0] == "api" and "/contents/" in args[1]:
            return json.dumps({"content": base64.b64encode(self.files.get(args[1], b"")).decode()})
        if args[0] == "api" and args[1] == "-X":
            sha = args[3].rsplit("/", 1)[1]
            state = [a.split("=", 1)[1] for a in args if a.startswith("state=")][0]
            self.status.setdefault(sha, []).insert(0, {"context": "model-review", "state": state})
            return "{}"
        if args[0] == "api":
            return json.dumps(self.status.get(args[1].split("/")[4], []))
        raise AssertionError(args)


class ModelReview(unittest.TestCase):
    def setUp(self):
        t = tempfile.TemporaryDirectory()
        self.addCleanup(t.cleanup)
        self.dir = Path(t.name)
        self.gh = FakeGitHub()
        self.saved = (mr.gh, mr.review, mr.LOG)
        self.addCleanup(self.restore)
        mr.gh = self.gh
        mr.LOG = str(self.dir / "log" / "model-review.log")
        self.verdict = ("pass", [])
        mr.review = lambda text: self.verdict
        (self.dir / "config").mkdir()

    def restore(self):
        mr.gh, mr.review, mr.LOG = self.saved

    def run_mr(self, *argv):
        out = io.StringIO()
        with redirect_stdout(out):
            code = mr.run(list(argv))
        return code, out.getvalue()

    def state(self):
        return self.gh.status[SHA][0]["state"]

    def test_a_clean_review_sets_success_and_logs_it(self):
        code, out = self.run_mr("--repo", REPO, "--pr", "7")
        self.assertEqual(code, 0, out)
        self.assertEqual(self.state(), "success")
        entry = json.loads(Path(mr.LOG).read_text().splitlines()[-1])
        self.assertEqual((entry["repo"], entry["sha"], entry["verdict"]), (REPO, SHA, "pass"))

    def test_findings_fail_and_the_status_never_says_what_they_are(self):
        self.verdict = ("fail", [{"file": "x.md", "line": 3, "kind": "family", "why": "names Dana's school"}])
        code, out = self.run_mr("--repo", REPO, "--pr", "7")
        self.assertEqual(code, 1)
        self.assertEqual(self.state(), "failure")
        self.assertIn("names Dana's school", out)

    def test_a_review_that_cannot_run_fails_closed(self):
        def broken(text):
            raise RuntimeError("claude -p exit 1")
        mr.review = broken
        self.assertEqual(self.run_mr("--repo", REPO, "--pr", "7")[0], 1)
        self.assertEqual(self.state(), "failure")

    def test_a_branch_that_moved_during_the_review_fails(self):
        self.gh.head_after = "b" * 40
        self.assertEqual(self.run_mr("--repo", REPO, "--pr", "7")[0], 1)
        self.assertEqual(self.state(), "failure")

    def test_a_fork_is_not_reviewed(self):
        self.gh.prs[0]["isCrossRepository"] = True
        self.assertEqual(self.run_mr("--repo", REPO)[0], 1)
        self.assertEqual(self.state(), "failure")

    def test_a_binary_file_that_is_not_an_image_cannot_be_read(self):
        mr.review = self.saved[1]
        self.gh.diff = "Binary files /dev/null and b/data.bin differ\n"
        self.assertEqual(self.run_mr("--repo", REPO, "--pr", "7")[0], 1)
        self.assertEqual(self.state(), "failure")

    def test_dry_run_sets_nothing(self):
        self.assertEqual(self.run_mr("--repo", REPO, "--pr", "7", "--dry-run")[0], 0)
        self.assertNotIn(SHA, self.gh.status)

    def test_a_change_reviewed_here_is_skipped_unless_asked(self):
        calls = []
        mr.review = lambda text: calls.append(1) or ("pass", [])
        self.run_mr("--repo", REPO)
        self.run_mr("--repo", REPO)
        self.assertEqual(calls, [1])
        self.run_mr("--repo", REPO, "--pr", "7")
        self.assertEqual(calls, [1, 1])

    def test_an_edited_body_is_reviewed_again(self):
        calls = []
        mr.review = lambda text: calls.append(text) or ("pass", [])
        self.run_mr("--repo", REPO)
        self.gh.body = "now with more words"
        self.run_mr("--repo", REPO)
        self.assertEqual(len(calls), 2)
        self.assertIn("now with more words", calls[1])

    def test_a_new_base_is_reviewed_again(self):
        calls = []
        mr.review = lambda text: calls.append(text) or ("pass", [])
        self.run_mr("--repo", REPO)
        self.gh.base = "c" * 40
        self.run_mr("--repo", REPO)
        self.assertEqual(len(calls), 2)

    def test_a_run_that_could_not_finish_is_tried_again(self):
        def boom(text):
            raise RuntimeError("no answer")
        mr.review = boom
        self.assertEqual(self.run_mr("--repo", REPO)[0], 1)
        mr.review = lambda text: ("pass", [])
        self.assertEqual(self.run_mr("--repo", REPO)[0], 0)
        self.assertEqual(self.state(), "success")

    def test_an_image_must_really_be_one(self):
        self.gh.diff = "diff --git a/p.png b/p.png\nBinary files /dev/null and b/p.png differ\n"
        self.assertEqual(self.run_mr("--repo", REPO, "--pr", "7")[0], 1)
        self.gh.files["repos/" + REPO + "/contents/p.png?ref=" + SHA] = b"\x89PNG\r\n"
        self.assertEqual(self.run_mr("--repo", REPO, "--pr", "7")[0], 0)

    def test_a_binary_name_with_a_space_or_quotes_is_still_caught(self):
        for line in ('Binary files /dev/null and b/my notes.docx differ',
                     'Binary files /dev/null and "b/\\303\\251.bin" differ'):
            self.gh.diff = "diff --git a/x b/x\n" + line + "\n"
            self.assertEqual(self.run_mr("--repo", REPO, "--pr", "7")[0], 1, line)
            self.assertEqual(self.state(), "failure")

    def test_repos_come_from_the_config(self):
        cfg = self.dir / "config" / "dev-loop.md"
        cfg.write_text("- Model review: " + REPO + "\n")
        self.assertEqual(self.run_mr("--brief", str(self.dir))[0], 0)
        self.assertEqual(self.state(), "success")
        cfg.write_text("- Model review: off\n")
        self.assertEqual(self.run_mr("--brief", str(self.dir))[0], 2)
        cfg.write_text("- Model review: not a repo; rm -rf\n")
        self.assertEqual(self.run_mr("--brief", str(self.dir))[0], 2)

    def test_check_log_finds_a_status_no_run_here_set(self):
        self.run_mr("--repo", REPO, "--pr", "7")
        self.assertEqual(self.run_mr("--repo", REPO, "--check-log")[0], 0)
        self.gh.status[SHA].insert(0, {"context": "model-review", "state": "failure"})
        code, out = self.run_mr("--repo", REPO, "--check-log")
        self.assertEqual(code, 1)
        self.assertIn("forged or foreign", out)

    def test_the_reviewer_gets_no_tools_and_an_empty_folder(self):
        calls = []

        class R:
            returncode = 0
            stdout = json.dumps({"structured_output": {"verdict": "pass", "findings": []}})

        def fake_run(cmd, **kw):
            calls.append((cmd, kw))
            return R()
        saved = mr.subprocess.run
        mr.subprocess.run = fake_run
        try:
            self.assertEqual(self.saved[1]("some change"), ("pass", []))
        finally:
            mr.subprocess.run = saved
        cmd, kw = calls[0]
        self.assertEqual(cmd[cmd.index("--tools") + 1], "")
        self.assertIn("--strict-mcp-config", cmd)
        self.assertIn("--no-session-persistence", cmd)
        self.assertEqual(cmd[cmd.index("--setting-sources") + 1], "project")
        self.assertNotEqual(os.path.realpath(kw["cwd"]), os.path.realpath(os.getcwd()))


if __name__ == "__main__":
    unittest.main()
