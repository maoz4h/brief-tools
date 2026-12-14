"""Tests for the pre-push scan: the git pre-push hook and the Claude Code guard (.githooks/).

A planted term from the test Brief, or a real commit email, must stop a push or a pull request text before it is
public; clean pushes and unrelated commands must pass. Real-looking values are built at run time.
"""
import io
import json
import os
import shutil
import subprocess
import sys
import tempfile
import unittest

HERE = os.path.dirname(os.path.abspath(__file__))
ROOT = os.path.dirname(os.path.dirname(os.path.dirname(HERE)))
HOOKS = os.path.join(ROOT, ".githooks")
sys.path.insert(0, HERE)
sys.path.insert(0, HOOKS)
import test_leakgate as T  # noqa: E402
import importlib.util  # noqa: E402

spec = importlib.util.spec_from_file_location("claude_guard", os.path.join(HOOKS, "claude-guard.py"))
G = importlib.util.module_from_spec(spec)
spec.loader.exec_module(G)

REAL_EMAIL = "dana.private" + "@" + "gmail" + ".com"


class HookRepo(T.Repo):
    """A repo that looks like brief-tools (has the gate's path) with a feature branch off main."""

    def __init__(self):
        super().__init__()
        os.makedirs(os.path.join(self.dir, ".github", "leak-gate"))
        open(os.path.join(self.dir, ".github", "leak-gate", "leakgate.py"), "w").close()
        self.git("add", "-A"); self.commit("gate"); self.git("switch", "-q", "-c", "feature")


class HookTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        fd, cls.hashes = tempfile.mkstemp(suffix=".json")
        with os.fdopen(fd, "w") as f:
            json.dump(T.test_payload(), f)
        os.environ["LEAK_GATE_HASHES"] = cls.hashes

    @classmethod
    def tearDownClass(cls):
        os.environ.pop("LEAK_GATE_HASHES", None)
        os.unlink(cls.hashes)

    def setUp(self):
        self.r = HookRepo()
        self.addCleanup(self.r.close)

    def guard(self, cmd, cwd=None):
        out = io.StringIO()
        return G.check(cmd, cwd or self.r.dir, out), out.getvalue()

    def plant(self):
        self.r.write("notes.md", "Thanks to Zorblat for the idea.\n"); self.r.commit("add notes")

    # git push through the Claude Code guard
    def test_clean_push_passes(self):
        self.r.write("tool.py", "print('hello Dana')\n"); self.r.commit("add tool")
        self.assertEqual(self.guard("git push -u origin feature")[0], 0)

    def test_planted_term_blocks_push_without_showing_it(self):
        self.plant()
        rc, out = self.guard("git push -u origin feature")
        self.assertEqual(rc, 2)
        self.assertIn("personal-term", out)
        self.assertNotIn("Zorblat", out)

    def test_no_verify_and_dash_c_and_cd_still_scanned(self):
        self.plant()
        self.assertEqual(self.guard("git push --no-verify origin HEAD")[0], 2)
        self.assertEqual(self.guard(f"git -C {self.r.dir} push origin feature", cwd=tempfile.gettempdir())[0], 2)
        self.assertEqual(self.guard(f"cd {self.r.dir} && git push", cwd=tempfile.gettempdir())[0], 2)

    def test_named_branch_is_scanned_not_only_head(self):
        self.plant()
        self.r.git("switch", "-q", "main")
        self.assertEqual(self.guard("git push origin feature")[0], 2)

    def test_real_commit_email_blocks_push(self):
        self.r.git("config", "user.email", REAL_EMAIL)
        self.r.write("tool.py", "x = 1\n"); self.r.commit("add tool")
        rc, out = self.guard("git push")
        self.assertEqual(rc, 2)
        self.assertIn("commit-email", out)
        self.assertNotIn(REAL_EMAIL, out)

    def test_other_commands_and_other_repos_pass(self):
        self.plant()
        self.assertEqual(self.guard("git status && git log -1")[0], 0)
        self.assertEqual(self.guard("echo push it")[0], 0)
        other = tempfile.mkdtemp()
        self.addCleanup(shutil.rmtree, other, True)
        subprocess.run(["git", "init", "-q", other], check=True)
        self.assertEqual(self.guard("git push", cwd=other)[0], 0)

    def test_disguised_pushes_are_still_scanned(self):
        # Security review 2026-12-14: each of these used to skip the scan.
        self.plant()
        sha = self.r.rev()
        self.r.git("config", "alias.p", "push")
        for cmd in ['git pu""sh', "GIT_TRACE=0 git push", "env git push", "command git push", "bash -c 'git push'",
                    f"git --git-dir {self.r.dir}/.git push", "git p origin feature",
                    f"git push origin {sha}:refs/heads/x", "git push origin feature~0:refs/heads/x"]:
            self.assertEqual(self.guard(cmd)[0], 2, cmd)

    def test_unscannable_pushes_are_refused(self):
        self.r.write("tool.py", "x = 1\n"); self.r.commit("add tool")
        for cmd in ["git push --all", "git push --mirror origin", "git push --tags", "git push origin nosuchref:x"]:
            self.assertEqual(self.guard(cmd)[0], 2, cmd)
        self.assertEqual(self.guard("git push origin :old-branch")[0], 0)

    def test_no_word_list_fails_closed(self):
        self.r.write("tool.py", "x = 1\n"); self.r.commit("add tool")
        old = os.environ.pop("LEAK_GATE_HASHES")
        home = os.environ.get("HOME")
        os.environ["HOME"] = tempfile.mkdtemp()
        try:
            env = dict(os.environ)
            r = subprocess.run([sys.executable, os.path.join(HOOKS, "claude-guard.py")], capture_output=True, text=True,
                               input=json.dumps({"tool_name": "Bash", "tool_input": {"command": "git push"}, "cwd": self.r.dir}),
                               env=env)
            self.assertEqual(r.returncode, 2)
            self.assertIn("no-word-list", r.stderr)
        finally:
            shutil.rmtree(os.environ["HOME"], True)
            os.environ["HOME"] = home
            os.environ["LEAK_GATE_HASHES"] = old

    # pull request and issue text
    def test_pr_body_with_term_is_blocked(self):
        rc, out = self.guard('cd /somewhere && gh pr create --title "Tool" --body "Asked by Zorblat"')
        self.assertEqual(rc, 2)
        self.assertNotIn("Zorblat", out)
        self.assertEqual(self.guard("gh pr edit 4 --body \"$(cat <<'EOF'\nQuenwick said so\nEOF\n)\"")[0], 2)

    def test_pr_body_file_is_scanned(self):
        body = os.path.join(self.r.dir, "body.md")
        with open(body, "w") as f:
            f.write("Ask: from Glimmerbox\n")
        self.assertEqual(self.guard("gh pr create --title T --body-file body.md")[0], 2)

    def test_more_publishing_gh_commands_and_body_files(self):
        os.makedirs(os.path.join(self.r.dir, "docs"))
        with open(os.path.join(self.r.dir, "docs", "pr.md"), "w") as f:
            f.write("Ask: from Glimmerbox\n")
        for cmd in ["cd docs && gh pr create --body-file pr.md", "gh release create v1 --notes 'thanks Zorblat'",
                    "gh api repos/o/r/issues -f body='Quenwick'", "gh pr merge 4 --body 'Zorblat'",
                    "cat x | gh pr create -F -", "gh pr create --body-file missing.md",
                    "gh repo edit --description 'Zorblat tools'"]:
            self.assertEqual(self.guard(cmd)[0], 2, cmd)
        for cmd in ["gh pr view 4", "gh pr list", "gh run view 1 --log", "gh api repos/o/r/pulls"]:
            self.assertEqual(self.guard(cmd)[0], 0, cmd)

    def test_owner_private_repos_are_not_scanned_but_public_ones_are(self):
        owner = sorted(G.public_repos()[0])[0]  # the owner, read from config.json
        self.assertEqual(self.guard(f"gh pr create -R {owner}/private-notes --body 'Zorblat'")[0], 0)
        self.assertEqual(self.guard(f"gh api repos/{owner}/private-notes/issues -f body='Zorblat'")[0], 0)
        self.assertEqual(self.guard(f"gh pr create -R {owner}/brief-tools --body 'Zorblat'")[0], 2)
        self.assertEqual(self.guard("gh pr create -R someone/else --body 'Zorblat'")[0], 2)
        self.r.git("remote", "add", "origin", f"https://github.com/{owner}/private-notes.git")
        self.assertEqual(self.guard("gh pr create --body 'Zorblat'")[0], 0)

    def test_clean_pr_text_and_path_in_cd_pass(self):
        home_like = "/" + "Users" + "/someone/Dev/x"
        self.assertEqual(self.guard(f'cd {home_like} && gh pr create --title "Tool" --body "Ask: for Dana"')[0], 0)

    def test_hook_entry_reads_claude_json(self):
        self.plant()
        payload = json.dumps({"tool_name": "Bash", "tool_input": {"command": "git push"}, "cwd": self.r.dir})
        r = subprocess.run([sys.executable, os.path.join(HOOKS, "claude-guard.py")], input=payload,
                           capture_output=True, text=True)
        self.assertEqual(r.returncode, 2)
        self.assertNotIn("Zorblat", r.stderr + r.stdout)
        r = subprocess.run([sys.executable, os.path.join(HOOKS, "claude-guard.py")],
                           input=json.dumps({"tool_name": "Read", "tool_input": {}}), capture_output=True, text=True)
        self.assertEqual(r.returncode, 0)

    # the plain git pre-push hook, through a real push
    def test_git_pre_push_hook_rejects_push(self):
        bare = tempfile.mkdtemp()
        self.addCleanup(shutil.rmtree, bare, True)
        subprocess.run(["git", "init", "-q", "--bare", bare], check=True)
        self.r.git("remote", "add", "origin", bare)
        self.r.git("push", "-q", "origin", "main")
        hooks = os.path.join(self.r.dir, ".githooks")
        shutil.copytree(HOOKS, hooks)
        os.makedirs(os.path.join(self.r.dir, ".github", "leak-gate"), exist_ok=True)
        shutil.copy(os.path.join(ROOT, ".github", "leak-gate", "leakgate.py"),
                    os.path.join(self.r.dir, ".github", "leak-gate", "leakgate.py"))
        shutil.copy(os.path.join(ROOT, ".github", "leak-gate", "config.json"),
                    os.path.join(self.r.dir, ".github", "leak-gate", "config.json"))
        for extra in ("common-names.hashes",):
            shutil.copy(os.path.join(ROOT, ".github", "leak-gate", extra), os.path.join(self.r.dir, ".github", "leak-gate", extra))
        self.r.git("config", "core.hooksPath", ".githooks")
        self.plant()
        r = subprocess.run(["git", "-C", self.r.dir, "push", "origin", "feature"], capture_output=True, text=True)
        self.assertNotEqual(r.returncode, 0)
        self.assertIn("pre-push: blocked", r.stderr)
        self.assertNotIn("Zorblat", r.stderr)
        self.assertEqual(subprocess.run(["git", "-C", bare, "rev-parse", "-q", "--verify", "refs/heads/feature"],
                                        capture_output=True).returncode, 1)


if __name__ == "__main__":
    unittest.main()
