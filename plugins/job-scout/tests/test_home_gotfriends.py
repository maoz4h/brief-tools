"""home-gotfriends.sh commits only on the branch the cloud run reads. Offline; no web, no push."""
import os
import shutil
import subprocess
import tempfile
import unittest

HERE = os.path.dirname(os.path.abspath(__file__))
SCRIPT = os.path.join(os.path.dirname(HERE), "scripts", "home-gotfriends.sh")


@unittest.skipUnless(shutil.which("zsh"), "needs zsh")
class HomeGotFriends(unittest.TestCase):
    def setUp(self):
        t = tempfile.TemporaryDirectory()
        self.addCleanup(t.cleanup)
        self.dir = t.name
        self.env = dict(os.environ, BRIEF_JOB_SCOUT_STATE=os.path.join(self.dir, "state"),
                        GIT_CONFIG_GLOBAL="/dev/null", GIT_AUTHOR_NAME="Dana", GIT_AUTHOR_EMAIL="dana@example.com",
                        GIT_COMMITTER_NAME="Dana", GIT_COMMITTER_EMAIL="dana@example.com")
        self.data = os.path.join(self.dir, "data")
        os.makedirs(self.data)
        self.git("init", "-q", "-b", "main")
        open(os.path.join(self.data, "README.md"), "w").close()
        self.git("add", "-A")
        self.git("commit", "-qm", "start")

    def git(self, *args):
        subprocess.run(["git", *args], cwd=self.data, env=self.env, check=True, capture_output=True)

    def test_another_branch_is_skipped_and_each_run_is_counted(self):
        self.git("switch", "-qc", "session-work")
        for n in ("1", "2", "3"):
            r = subprocess.run(["zsh", SCRIPT, self.data], env=self.env, capture_output=True, text=True)
            self.assertEqual(r.returncode, 3, r.stdout + r.stderr)
            self.assertIn("not main: skipped", r.stdout)
            with open(os.path.join(self.dir, "state", "gotfriends-fails")) as f:
                self.assertEqual(f.read().strip(), n, "the count must rise run after run")
    def test_the_remotes_own_default_branch_counts_when_origin_head_is_unset(self):
        remote = os.path.join(self.dir, "remote.git")
        subprocess.run(["git", "init", "-q", "--bare", "-b", "master", remote], env=self.env, check=True)
        self.git("branch", "-m", "master")
        self.git("remote", "add", "origin", remote)
        self.git("push", "-q", "origin", "master")
        r = subprocess.run(["zsh", SCRIPT, self.data], env=self.env, capture_output=True, text=True)
        self.assertNotIn("skipped", r.stdout + r.stderr)

    def test_nothing_is_committed_on_another_branch(self):
        self.git("switch", "-qc", "session-work")
        subprocess.run(["zsh", SCRIPT, self.data], env=self.env, capture_output=True, text=True)
        log = subprocess.run(["git", "log", "--oneline"], cwd=self.data, capture_output=True, text=True).stdout
        self.assertEqual(len(log.splitlines()), 1)


if __name__ == "__main__":
    unittest.main()
