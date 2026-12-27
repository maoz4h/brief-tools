"""devloop.py: the leak scan, the pre-push hook and its install. Made-up persona Dana only."""
import argparse
import io
import os
import subprocess
import sys
import tempfile
import unittest
from contextlib import redirect_stdout
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "scripts"))
import devloop  # noqa: E402

DATA_LINE = "Dana walks to the Kestrel office on Herzl street every Tuesday at 08:10"


def run(*argv, stdin=None):
    out = io.StringIO()
    with redirect_stdout(out):
        if argv[0] == "pre-push":
            a = argparse.Namespace(brief=argv[-1])
            code = devloop.cmd_pre_push(a, io.StringIO(stdin or ""))
        else:
            code = devloop.main(list(argv))
    return code, out.getvalue()


class Base(unittest.TestCase):
    def setUp(self):
        t = tempfile.TemporaryDirectory()
        self.addCleanup(t.cleanup)
        self.dir = Path(t.name)
        self.brief = self.dir / "brief"
        (self.brief / "config").mkdir(parents=True)
        (self.brief / "config" / "dev-loop.md").write_text(
            "# dev-loop config\n\nFormat: 1\nUpdated: 2027-03-01\n\n"
            "- Private words: config/dev-loop-words.txt\n- Private data: me.md, projects/*.md\n")
        (self.brief / "config" / "dev-loop-words.txt").write_text(
            "# Dana's words\nkestrel\n050-?1234567\nallow: kestrel-example\n")
        (self.brief / "me.md").write_text("# Me\n" + DATA_LINE + "\nshort line\n")
        (self.brief / "projects").mkdir()
        (self.brief / "projects" / "garden.md").write_text("A plan for the garden that is longer than forty characters.\n")
        self.gl = self.dir / "gitleaks"
        self.gl.write_text("#!/bin/sh\nexit 0\n")
        self.gl.chmod(0o755)
        os.environ["DEVLOOP_GITLEAKS"] = str(self.gl)
        self.addCleanup(os.environ.pop, "DEVLOOP_GITLEAKS", None)
        self.pub = self.dir / "pub"
        self.pub.mkdir()
        (self.pub / "README.md").write_text("A tool for everyone. See kestrel-example for a demo.\n")

    def scan(self):
        return run("scan", str(self.pub), "--brief", str(self.brief))


class Scan(Base):
    def test_clean(self):
        code, out = self.scan()
        self.assertEqual(code, 0, out)
        self.assertIn("leak scan: clean (1 files)", out)

    def test_a_private_word_any_case(self):
        (self.pub / "a.py").write_text("x = 1\n# made at KESTREL\n")
        code, out = self.scan()
        self.assertEqual(code, 1)
        self.assertIn("a.py:2: private word", out)

    def test_a_regex_word(self):
        (self.pub / "b.md").write_text("call 0501234567\n")
        self.assertIn("b.md:1: private word", self.scan()[1])

    def test_an_allowed_span_is_not_a_hit_but_the_rest_of_the_line_is(self):
        (self.pub / "c.md").write_text("kestrel-example only\nkestrel-example and kestrel\n")
        code, out = self.scan()
        self.assertNotIn("c.md:1:", out)
        self.assertIn("c.md:2:", out)

    def test_a_line_copied_from_private_data(self):
        (self.pub / "d.md").write_text("intro\n\n  " + DATA_LINE + "  \n")
        code, out = self.scan()
        self.assertEqual(code, 1)
        self.assertIn("d.md:3: a line from your private me.md", out)

    def test_short_lines_are_not_compared(self):
        (self.pub / "e.md").write_text("short line\n")
        self.assertEqual(self.scan()[0], 0)

    def test_a_private_file_name_outside_templates(self):
        (self.pub / "me.md").write_text("generic\n")
        (self.pub / "templates").mkdir()
        (self.pub / "templates" / "garden.md").write_text("generic\n")
        out = self.scan()[1]
        self.assertIn("me.md: a file named like your private me.md", out)
        self.assertNotIn("templates", out)

    def test_a_real_image_passes_and_git_is_not_read(self):
        (self.pub / "img.png").write_bytes(b"\x89PNG\0\0\x01plain pixels")
        (self.pub / ".git").mkdir()
        (self.pub / ".git" / "config").write_text("kestrel\n")
        self.assertEqual(self.scan()[0], 0)

    def test_a_word_inside_an_image_or_a_fake_image_is_caught(self):
        (self.pub / "img.png").write_bytes(b"\x89PNG\0\0exif: kestrel")
        self.assertIn("img.png:1: private word", self.scan()[1])
        (self.pub / "img.png").write_bytes(b"\0\0not an image at all")
        self.assertIn("img.png: a binary file", self.scan()[1])

    def test_a_byte_order_mark_does_not_hide_text(self):
        for raw in (b"\xff\xfekestrel here\n", "kestrel\n".encode("utf-32"), "kestrel\n".encode("utf-16-be")):
            (self.pub / "t.txt").write_bytes(raw)
            self.assertIn("private word", self.scan()[1], raw)

    def test_a_secret_and_no_gitleaks(self):
        self.gl.write_text("#!/bin/sh\necho 'File:        " + str(self.pub) + "/key.txt'\nexit 1\n")
        out = self.scan()[1]
        self.assertIn("secrets found by gitleaks in:", out)
        os.environ["DEVLOOP_GITLEAKS"] = ""
        path = os.environ.get("PATH")
        os.environ["PATH"] = str(self.dir / "nothing")
        try:
            code, out = self.scan()
        finally:
            os.environ["PATH"] = path
        self.assertEqual(code, 1)
        self.assertIn("gitleaks is not installed", out)

    def test_a_binary_file_that_is_not_an_image_is_a_hit_unless_allowed(self):
        (self.pub / "notes.md").write_bytes(b"plain\0data")
        code, out = self.scan()
        self.assertEqual(code, 1)
        self.assertIn("notes.md: a binary file", out)
        with open(self.brief / "config" / "dev-loop-words.txt", "a") as f:
            f.write("binary: *.md\n")
        self.assertEqual(self.scan()[0], 0)

    def test_utf16_text_is_read(self):
        (self.pub / "export.txt").write_bytes("hello kestrel\n".encode("utf-16"))
        self.assertIn("export.txt:1: private word", self.scan()[1])

    def test_no_config_or_nothing_to_look_for_cannot_run(self):
        (self.brief / "config" / "dev-loop-words.txt").write_text("# none yet\n")
        (self.brief / "config" / "dev-loop.md").write_text("- Private words: config/dev-loop-words.txt\n- Private data: none\n")
        code, out = self.scan()
        self.assertEqual(code, 2)
        self.assertIn("nothing to look for", out)
        (self.brief / "config" / "dev-loop.md").unlink()
        self.assertEqual(self.scan()[0], 2)

    def test_a_bad_regex_is_read_as_plain_words(self):
        (self.brief / "config" / "dev-loop-words.txt").write_text("dana (home\n")
        (self.pub / "f.md").write_text("dana (home office\n")
        self.assertIn("f.md:1:", self.scan()[1])


class CheckConfig(Base):
    def check(self, lines):
        (self.brief / "config" / "dev-loop.md").write_text("- Private data: me.md\n" + lines)
        return run("check-config", "--brief", str(self.brief))

    def test_review_check_is_on_or_off_and_needs_model_review(self):
        self.assertEqual(self.check(""), (0, "config: ok\n"))
        self.assertEqual(self.check("- Review check: off\n")[0], 0)
        self.assertEqual(self.check("- Model review: dana-example/tools\n- Review check: on\n")[0], 0)
        self.assertIn("on or off", self.check("- Model review: dana-example/tools\n- Review check: hourly\n")[1])
        self.assertIn("needs repos", self.check("- Model review: off\n- Review check: on\n")[1])


class Hook(Base):
    def git(self, *args, cwd=None):
        return subprocess.run(["git", *args], cwd=cwd or self.repo, capture_output=True, text=True,
                              env=self.env, check=True).stdout

    def setUp(self):
        super().setUp()
        self.env = dict(os.environ, HOME=str(self.dir), GIT_CONFIG_GLOBAL=str(self.dir / "gitconfig"),
                        GIT_CONFIG_NOSYSTEM="1")
        (self.dir / "gitconfig").write_text("[user]\n name = Dana\n email = dana@example.com\n"
                                            "[init]\n defaultBranch = main\n")
        subprocess.run(["git", "init", "-q", "--bare", str(self.dir / "origin.git")], env=self.env, check=True)
        subprocess.run(["git", "clone", "-q", str(self.dir / "origin.git"), str(self.dir / "repo")], env=self.env,
                       check=True, capture_output=True)
        self.repo = self.dir / "repo"
        (self.repo / "README.md").write_text("hello\n")
        self.git("add", "-A")
        self.git("commit", "-qm", "start")
        self.git("push", "-q", "origin", "main")
        self.home = os.environ.get("HOME")
        os.environ["HOME"] = str(self.dir)
        self.addCleanup(os.environ.__setitem__, "HOME", self.home)

    def commit(self, name, text, msg="change"):
        (self.repo / name).write_text(text)
        self.git("add", "-A")
        self.git("commit", "-qm", msg)

    def push(self):
        return subprocess.run(["git", "push", "-q", "origin", "main"], cwd=self.repo, capture_output=True, text=True,
                              env=self.env)

    def install(self):
        code, out = run("hook-install", str(self.repo), "--brief", str(self.brief))
        self.assertEqual(code, 0, out)

    def test_the_hook_blocks_a_push_with_a_private_word_and_lets_a_clean_one_go(self):
        self.install()
        self.assertTrue((self.dir / ".local/share/dev-loop/devloop.py").is_file())
        self.commit("a.md", "fine\n")
        self.assertEqual(self.push().returncode, 0)
        self.commit("b.md", "from kestrel\n")
        r = self.push()
        self.assertNotEqual(r.returncode, 0)
        self.assertIn("b.md (commit", r.stdout + r.stderr)
        self.assertIn("Nothing was pushed", r.stdout + r.stderr)

    def test_a_word_removed_by_a_later_commit_is_still_caught(self):
        self.install()
        self.commit("c.md", "kestrel\n")
        self.commit("c.md", "clean now\n")
        self.assertNotEqual(self.push().returncode, 0)

    def test_a_commit_message_is_scanned(self):
        self.install()
        self.commit("d.md", "fine\n", msg="notes from kestrel")
        r = self.push()
        self.assertNotEqual(r.returncode, 0)
        self.assertIn("message", r.stdout + r.stderr)

    def test_pre_push_reads_only_the_new_commits(self):
        self.commit("e.md", "kestrel\n")
        subprocess.run(["git", "push", "-q", "--no-verify", "origin", "main"], cwd=self.repo, env=self.env, check=True)
        tip = self.git("rev-parse", "HEAD").strip()
        self.commit("f.md", "fine\n")
        new = self.git("rev-parse", "HEAD").strip()
        os.chdir(self.repo)
        self.addCleanup(os.chdir, str(ROOT))
        code, out = run("pre-push", "--brief", str(self.brief),
                        stdin=f"refs/heads/main {new} refs/heads/main {tip}\n")
        self.assertEqual(code, 0, out)
        code, out = run("pre-push", "--brief", str(self.brief), stdin=f"refs/heads/x {'0' * 40} refs/heads/x {tip}\n")
        self.assertEqual(code, 0, "a deleted branch publishes nothing")

    def test_a_commit_already_on_another_remote_still_counts(self):
        subprocess.run(["git", "init", "-q", "--bare", str(self.dir / "mirror.git")], env=self.env, check=True)
        self.git("remote", "add", "mirror", str(self.dir / "mirror.git"))
        self.install()
        self.commit("g.md", "kestrel\n")
        subprocess.run(["git", "push", "-q", "--no-verify", "mirror", "main"], cwd=self.repo, env=self.env, check=True)
        self.git("fetch", "-q", "mirror")
        r = self.push()
        self.assertNotEqual(r.returncode, 0, r.stdout + r.stderr)
        self.assertIn("g.md (commit", r.stdout + r.stderr)

    def test_a_push_by_url_scans_only_what_the_remote_lacks(self):
        self.commit("old.md", "kestrel\n")
        subprocess.run(["git", "push", "-q", "--no-verify", "origin", "main"], cwd=self.repo, env=self.env, check=True)
        url = self.git("remote", "get-url", "origin").strip()
        self.git("update-ref", "-d", "refs/remotes/origin/main")
        self.install()
        self.commit("new.md", "fine\n")
        r = subprocess.run(["git", "push", "-q", url, "main"], cwd=self.repo, capture_output=True, text=True,
                           env=self.env)
        self.assertEqual(r.returncode, 0, r.stdout + r.stderr)

    def test_two_paths_that_differ_only_in_case_are_both_scanned(self):
        self.install()
        blob_bad = subprocess.run(["git", "hash-object", "-w", "--stdin"], input="kestrel\n", cwd=self.repo,
                                  capture_output=True, text=True, env=self.env, check=True).stdout.strip()
        blob_ok = subprocess.run(["git", "hash-object", "-w", "--stdin"], input="fine\n", cwd=self.repo,
                                 capture_output=True, text=True, env=self.env, check=True).stdout.strip()
        self.git("update-index", "--add", "--cacheinfo", f"100644,{blob_bad},Notes.txt")
        self.git("update-index", "--add", "--cacheinfo", f"100644,{blob_ok},notes.txt")
        self.git("commit", "-qm", "two")
        r = self.push()
        self.assertNotEqual(r.returncode, 0)
        self.assertIn("Notes.txt", r.stdout + r.stderr)

    def test_a_tag_inside_a_tag_is_read(self):
        self.install()
        self.git("tag", "-a", "inner", "-m", "kestrel note")
        self.git("tag", "-a", "outer", "-m", "clean", "inner")
        r = subprocess.run(["git", "push", "-q", "origin", "outer"], cwd=self.repo, capture_output=True, text=True,
                           env=self.env)
        self.assertNotEqual(r.returncode, 0)

    def test_a_stale_tracking_ref_is_not_trusted(self):
        self.commit("p.md", "kestrel\n")
        subprocess.run(["git", "push", "-q", "--no-verify", "origin", "main"], cwd=self.repo, env=self.env, check=True)
        subprocess.run(["git", "init", "-q", "--bare", str(self.dir / "new.git")], env=self.env, check=True)
        self.git("remote", "set-url", "origin", str(self.dir / "new.git"))
        self.install()
        r = self.push()
        self.assertNotEqual(r.returncode, 0, r.stdout + r.stderr)
        self.assertIn("p.md", r.stdout + r.stderr)

    def test_a_file_added_in_a_merge_is_caught(self):
        self.install()
        self.git("checkout", "-qb", "side")
        self.commit("side.md", "fine\n")
        self.git("checkout", "-q", "main")
        self.commit("main.md", "fine\n")
        self.git("merge", "-q", "--no-commit", "side")
        (self.repo / "evil.txt").write_text("kestrel\n")
        self.git("add", "-A")
        self.git("commit", "-qm", "merge")
        r = self.push()
        self.assertNotEqual(r.returncode, 0)
        self.assertIn("evil.txt", r.stdout + r.stderr)

    def test_a_path_or_an_author_with_a_private_word_is_caught(self):
        self.install()
        (self.repo / "kestrel").mkdir()
        self.commit("kestrel/x.md", "fine\n")
        r = self.push()
        self.assertIn("file names", r.stdout + r.stderr)
        self.git("reset", "-q", "--hard", "origin/main")
        (self.repo / "y.md").write_text("fine\n")
        self.git("add", "-A")
        self.git("-c", "user.email=dana@kestrel.example", "commit", "-qm", "y")
        r = self.push()
        self.assertNotEqual(r.returncode, 0)
        self.assertIn("author", r.stdout + r.stderr)

    def test_a_tag_message_is_caught(self):
        self.install()
        self.git("tag", "-a", "v1", "-m", "release for kestrel")
        r = subprocess.run(["git", "push", "-q", "origin", "v1"], cwd=self.repo, capture_output=True, text=True,
                           env=self.env)
        self.assertNotEqual(r.returncode, 0)
        self.assertIn("tag", r.stdout + r.stderr)

    def test_someone_elses_hook_or_hooks_path_is_left_alone(self):
        hook = self.repo / ".git" / "hooks" / "pre-push"
        hook.write_text("#!/bin/sh\nexit 0\n")
        code, out = run("hook-install", str(self.repo), "--brief", str(self.brief))
        self.assertEqual(code, 2)
        self.assertEqual(hook.read_text(), "#!/bin/sh\nexit 0\n")
        hook.unlink()
        self.git("config", "core.hooksPath", ".githooks")
        code, out = run("hook-install", str(self.repo), "--brief", str(self.brief))
        self.assertEqual(code, 2)
        self.assertIn("core.hooksPath", out)

    def test_copy_check(self):
        """An update of the plugin leaves the hooks on the script copied at install."""
        check = ("copy-check", "--brief", str(self.brief))
        self.assertEqual(run(*check), (0, "OFF\n"))   # no repo is scanned
        cfg = self.brief / "config" / "dev-loop.md"
        cfg.write_text(cfg.read_text() + f"- Scan repos: {self.repo}\n")
        copy = Path(os.path.expanduser(devloop.HOME_COPY))
        copy.unlink(missing_ok=True)
        self.assertEqual(run(*check), (0, "MISSING\n"))
        self.install()
        self.assertEqual(run(*check), (0, "OK\n"))
        copy.write_text(copy.read_text() + "# old\n")
        self.assertEqual(run(*check), (0, "OLD\n"))
        self.assertIn("# old", copy.read_text())   # it only looks
        self.install()
        self.assertEqual(run(*check), (0, "OK\n"))

    def test_copy_refresh_works_where_the_repo_has_its_own_hooks(self):
        """hook-install refuses such a repo, so it can't be the way to refresh the copy its own hook runs."""
        self.git("config", "core.hooksPath", ".githooks")
        cfg = self.brief / "config" / "dev-loop.md"
        cfg.write_text(cfg.read_text() + f"- Scan repos: {self.repo}\n")
        copy = Path(os.path.expanduser(devloop.HOME_COPY))
        copy.parent.mkdir(parents=True, exist_ok=True)
        copy.write_text("# old\n")
        self.assertEqual(run("hook-install", str(self.repo), "--brief", str(self.brief))[0], 2)
        self.assertEqual(run("copy-check", "--brief", str(self.brief)), (0, "OLD\n"))
        self.assertEqual(run("copy-refresh"), (0, "copy refreshed\n"))
        self.assertEqual(run("copy-check", "--brief", str(self.brief)), (0, "OK\n"))
        self.assertEqual([p.name for p in copy.parent.iterdir()], ["devloop.py"])
        self.assertFalse((self.repo / ".git" / "hooks" / "pre-push").exists())

    def test_the_heartbeat_explains_the_copy(self):
        text = (ROOT / "heartbeat.md").read_text("utf-8")
        for word in ("copy-check", "`OLD`", "`MISSING`", "`OFF`"):
            self.assertIn(word, text)

    def test_hook_check(self):
        self.assertEqual(run("hook-check", str(self.repo))[0], 1)
        self.install()
        self.assertEqual(run("hook-check", str(self.repo)), (0, "hook: on\n"))

    def test_a_brief_path_with_a_quote_is_refused(self):
        odd = self.dir / 'br"ief'
        os.rename(self.brief, odd)
        self.assertEqual(run("hook-install", str(self.repo), "--brief", str(odd))[0], 2)

    def test_a_relative_brief_path_is_checked_as_a_whole(self):
        odd = self.dir / "a$b"
        odd.mkdir()
        os.rename(self.brief, odd / "brief")
        os.chdir(odd)
        self.addCleanup(os.chdir, str(ROOT))
        self.assertEqual(run("hook-install", str(self.repo), "--brief", "brief")[0], 2)


if __name__ == "__main__":
    unittest.main()
