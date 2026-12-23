"""model_review.py with a fake gh and a fake review: what status each case leaves. Made-up persona Dana only."""
import base64
import datetime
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
        self.head_date = ""
        self.broken = None      # a repo gh can't read
        self.wrote = False

    def __call__(self, *args, input=None):
        if args[:2] == ("pr", "list"):
            if self.broken in args:
                raise RuntimeError("gh pr list failed: Dana's words")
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
            self.wrote = True
            sha = args[3].rsplit("/", 1)[1]
            state = [a.split("=", 1)[1] for a in args if a.startswith("state=")][0]
            self.status.setdefault(sha, []).insert(0, {"context": "model-review", "state": state})
            return "{}"
        if args[0] == "api" and not args[1].endswith("/statuses"):
            return json.dumps({"commit": {"committer": {"date": self.head_date}}})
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

    # ---------- --health, what the heartbeat reads

    NOW = datetime.datetime(2027, 3, 9, 8, 0, tzinfo=datetime.timezone.utc)

    def ago(self, minutes):
        return (self.NOW - datetime.timedelta(minutes=minutes)).strftime("%Y-%m-%dT%H:%M:%SZ")

    def health(self, status=None, status_age=90, head_age=90, pr_age=90, run=None, repos=(REPO,)):
        self.gh.prs[0]["createdAt"] = self.ago(pr_age)
        self.gh.head_date = self.ago(head_age)
        self.gh.status = {SHA: [{"context": "model-review", "state": status, "created_at": self.ago(status_age)}]
                          } if status else {}
        if run:
            mr.log({"repo": REPO, "pr": 7, "sha": SHA, "dry": False, **run})
        out = io.StringIO()
        self.gh.wrote = False
        mr.review = lambda text: self.fail("the health check started a review")
        with redirect_stdout(out):
            mr.health(list(repos), self.NOW)
        self.assertFalse(self.gh.wrote, "the health check set a status")
        return out.getvalue().strip()

    def test_health_a_pull_request_nobody_reviewed(self):
        self.assertEqual(self.health(), f"NOT_REVIEWED: {REPO}#7")
        self.assertEqual(self.health(head_age=30), "OK")       # just pushed
        self.assertEqual(self.health(pr_age=30), "OK")         # an old commit, just opened

    def test_health_a_review_that_never_finished(self):
        self.assertEqual(self.health("pending"), f"NOT_FINISHED: {REPO}#7")
        self.assertEqual(self.health("pending", status_age=20), "OK")   # still running

    def test_health_a_finished_review(self):
        self.assertEqual(self.health("success", run={"verdict": "pass"}), "OK")

    def test_health_never_says_what_was_found(self):
        out = self.health("failure", run={"verdict": "fail", "findings": [
            {"file": "dana-school.md", "line": 3, "kind": "family", "why": "names Dana's school"}]})
        self.assertEqual(out, f"FOUND_SOMETHING: {REPO}#7")

    def test_health_a_review_that_could_not_run(self):
        self.assertEqual(self.health("failure", run={"verdict": "error", "error": "dana-notes.bin is binary"}),
                         f"COULD_NOT_RUN: {REPO}#7")
        self.assertEqual(self.health("failure", run={"verdict": "error", "error": "claude -p: Failed to authenticate"}),
                         f"SIGN_IN: {REPO}#7")

    def test_health_a_status_this_computer_did_not_set(self):
        self.assertEqual(self.health("success"), f"NOT_OURS: {REPO}#7")
        self.assertEqual(self.health("success", run={"verdict": "pass", "dry": True}), f"NOT_OURS: {REPO}#7")
        self.assertEqual(self.health("success", run={"verdict": "fail"}), f"NOT_OURS: {REPO}#7")

    def test_health_a_repo_name_in_another_case_is_the_same_repo(self):
        self.assertEqual(self.health("success", run={"verdict": "pass"}, repos=("Dana-Example/Tools",)), "OK")

    def test_health_a_gh_error_is_not_claude_signed_out(self):
        self.assertEqual(self.health("failure", run={"verdict": "error", "error": "gh pr view failed: authenticate"}),
                         f"COULD_NOT_RUN: {REPO}#7")

    def test_health_leaves_forks_out(self):
        self.gh.prs[0]["isCrossRepository"] = True
        self.assertEqual(self.health(), "OK")

    def test_health_one_repo_that_cannot_be_read_does_not_hide_the_next(self):
        self.gh.broken = "dana-example/other"
        self.assertEqual(self.health(repos=("dana-example/other", REPO)),
                         f"CANT_READ: dana-example/other\nNOT_REVIEWED: {REPO}#7")

    def test_health_is_off_until_the_config_says_on(self):
        cfg = self.dir / "config" / "dev-loop.md"
        self.gh.prs = []
        self.assertEqual(self.run_mr("--brief", str(self.dir), "--health"), (0, "OFF\n"))   # never set up
        for line, want in (("", "OFF"), ("- Review check: off\n", "OFF"), ("- Review check: on\n", "OK")):
            cfg.write_text("- Model review: " + REPO + "\n" + line)
            self.assertEqual(self.run_mr("--brief", str(self.dir), "--health"), (0, want + "\n"))
        cfg.write_text("- Model review: " + REPO + "\n- Review check: yes\n")
        code, out = self.run_mr("--brief", str(self.dir), "--health")
        self.assertEqual((code, out), (2, "PROBLEM: Review check must be on or off\n"))

    def test_the_heartbeat_explains_every_rule_and_starts_nothing(self):
        text = (ROOT / "heartbeat.md").read_text("utf-8")
        for rule in ("NOT_REVIEWED", "NOT_FINISHED", "FOUND_SOMETHING", "COULD_NOT_RUN", "SIGN_IN", "NOT_OURS",
                     "CANT_READ", "PROBLEM"):
            self.assertIn(f"`{rule}`", text)
        self.assertIn("--health", text)
        self.assertIn("Never start a review from here", text)
        manifest = json.loads((ROOT / ".claude-plugin" / "brief.json").read_text("utf-8"))
        self.assertEqual(manifest["heartbeat"], "heartbeat.md")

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
