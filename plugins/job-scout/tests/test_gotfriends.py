"""Offline test for GotFriends job descriptions in collect.py: python3 -m unittest discover tests"""
import os, shutil, subprocess, sys, tempfile, unittest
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


@unittest.skipUnless(shutil.which("zsh"), "the home fetch is a zsh script for the Mac")
class HomeFetchCounter(unittest.TestCase):
    """scripts/home-gotfriends.sh counts the runs in a row that failed; the hq health check reads it."""

    def test_counts_failures_and_resets(self):
        script = os.path.join(os.path.dirname(os.path.dirname(os.path.abspath(__file__))), "scripts", "home-gotfriends.sh")
        with tempfile.TemporaryDirectory() as t:
            fake = os.path.join(t, "bin")
            os.mkdir(fake)
            for name in ("git", "python3"):
                with open(os.path.join(fake, name), "w") as f:
                    f.write('#!/bin/sh\n[ "$0 $FAIL" = "%s/python3 yes" ] && exit 1\n'
                            '[ "$1 $2" = "rev-parse --abbrev-ref" ] && echo main\nexit 0\n' % fake)
                os.chmod(os.path.join(fake, name), 0o755)

            def run(fail):
                env = dict(os.environ, PATH=fake + ":/usr/bin:/bin", FAIL=fail, BRIEF_JOB_SCOUT_STATE=os.path.join(t, "s"))
                code = subprocess.run(["zsh", "-f", script, t], env=env, capture_output=True).returncode
                with open(os.path.join(t, "s", "gotfriends-fails")) as f:
                    return code, f.read().strip()
            self.assertEqual(run("yes"), (1, "1"))
            self.assertEqual(run("yes"), (1, "2"))
            self.assertEqual(run("no"), (0, "0"))


if __name__ == "__main__":
    unittest.main()
