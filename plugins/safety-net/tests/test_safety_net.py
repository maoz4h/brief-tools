"""Offline tests for safety_net.py: python3 -m unittest discover tests
Every config here is the made-up persona Dana. No test touches the real home folder, keychain, launchd or
network: each one gets a fake home in a temporary folder and a fake restic. Any secret-shaped string is built
at run time, so no scanner ever sees one in this file."""
import datetime as dt
import io
import json
import os
import plistlib
import stat
import sys
import tempfile
import unittest
from contextlib import redirect_stdout

HERE = os.path.dirname(os.path.abspath(__file__))
PLUGINS = os.path.abspath(os.path.join(HERE, "..", ".."))
PLUGIN = os.path.join(PLUGINS, "safety-net")
sys.path.insert(0, os.path.join(PLUGIN, "skills", "safety-net"))
import safety_net as s

CONFIGS = os.path.join(HERE, "configs")
T = dt.datetime


def read(name):
    with open(os.path.join(CONFIGS, name), encoding="utf-8") as f:
        return f.read()


CFG = read("format-1.md")


def write(path, text, mode="w"):
    os.makedirs(os.path.dirname(path), exist_ok=True)
    with open(path, mode, **({} if "b" in mode else {"encoding": "utf-8"})) as f:
        f.write(text)
    return path


def fake_secret():
    return "gh" + "p_" + "Q7x" * 12


class Home(unittest.TestCase):
    """A fake home folder with Dana's folders, a fake ~/.claude and a fake restic."""

    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.root = os.path.realpath(self.tmp.name)
        self.home = os.path.join(self.root, "home")
        os.makedirs(os.path.join(self.home, "Documents"))
        os.makedirs(os.path.join(self.home, "Dev", "kestrel-app"))
        os.makedirs(os.path.join(self.home, "Kestrel notes"))
        self.dirs = s.default_dirs(self.home)
        self.calls = os.path.join(self.root, "calls.jsonl")
        self.restic = os.path.join(self.root, "restic")
        self.fake_restic(0)

    def tearDown(self):
        self.tmp.cleanup()

    def fake_restic(self, backup_code, output="", forget_code=0, snapshots="[]", snapshots_code=0):
        """A restic stand-in: records its arguments and what it saw in the environment."""
        write(self.restic, "#!%s\n" % sys.executable + (
            "import json, os, sys\n"
            "with open(%r, 'a') as f:\n"
            "    f.write(json.dumps({'args': sys.argv[1:], 'repo': os.environ.get('RESTIC_REPOSITORY'),\n"
            "        'pwcmd': os.environ.get('RESTIC_PASSWORD_COMMAND'),\n"
            "        'pw': os.environ.get('RESTIC_PASSWORD')}) + '\\n')\n"
            "if sys.argv[1] == 'backup':\n"
            "    sys.stdout.write(%r)\n"
            "    sys.exit(%d)\n"
            "if 'snapshots' in sys.argv[1:]:\n"
            "    sys.stdout.write(%r)\n"
            "    sys.exit(%d)\n"
            "sys.exit(%d)\n") % (self.calls, output, backup_code, snapshots, snapshots_code, forget_code))
        os.chmod(self.restic, os.stat(self.restic).st_mode | stat.S_IEXEC)

    def recorded(self):
        try:
            with open(self.calls, encoding="utf-8") as f:
                return [json.loads(l) for l in f]
        except OSError:
            return []

    def status(self):
        with open(os.path.join(self.dirs["state"], "status"), encoding="utf-8") as f:
            return f.read().strip()

    def cli(self, *argv):
        out = io.StringIO()
        with redirect_stdout(out):
            code = s.main(["safety_net.py", *argv], home=self.home, dirs=self.dirs, restic=self.restic)
        return code, out.getvalue()


class Config(unittest.TestCase):
    def test_saved_current_format_is_valid(self):
        self.assertIn("format-%d.md" % s.CURRENT_FORMAT, os.listdir(CONFIGS))
        self.assertEqual(s.check(CFG), [])

    def test_missing_fields_are_named(self):
        problems = s.check("Format: 1\nUpdated: 2026-12-17\n")
        for key in s.REQUIRED:
            self.assertTrue(any("'- %s:'" % key in p for p in problems), key)
        self.assertTrue(any("Folders" in p for p in problems))
        self.assertTrue(any("Excludes" in p for p in problems))

    def test_old_or_missing_format(self):
        self.assertTrue(any("Format is 0" in p for p in s.check(CFG.replace("Format: 1", ""))))
        self.assertTrue(any("Format is 2" in p for p in s.check(CFG.replace("Format: 1", "Format: 2"))))

    def test_bad_values(self):
        cases = {
            "- Remote: dana-drive": "- Remote: dana drive; rm",
            "- Remote folder: laptop-backup": "- Remote folder: ../elsewhere",
            "- Password item: safety-net-restic": "- Password item: x; echo",
            "- Time: 02:30": "- Time: 2:30am",
            "- Max age: 30": "- Max age: 0",
            "- Keep: daily 7, weekly 4, monthly 12": "- Keep: forever",
            "- Settings copy: yes": "- Settings copy: maybe",
            "- Portability page: docs/portability.md": "- Portability page: ../other/portability.md",
            "- Drill: monthly 1": "- Drill: monthly 31",
            "- Drill log: docs/safety-net/drills.md": "- Drill log: /tmp/drills.md",
        }
        for good, bad in cases.items():
            key = good[2:].split(":")[0]
            self.assertTrue(any(p.startswith(key) for p in s.check(CFG.replace(good, bad))), bad)

    def test_folders_must_be_under_home(self):
        for bad in ("- /etc", "- ~/../shared", "- Documents", "- ~other/Documents"):
            problems = s.check(CFG.replace("- ~/Documents", bad))
            self.assertTrue(any(p.startswith("Folders:") for p in problems), bad)
        self.assertTrue(any("at least one" in p for p in s.check(
            CFG.replace("- ~/Documents\n- ~/Dev\n- ~/Kestrel notes\n", ""))))

    def test_a_secret_in_the_config_is_refused(self):
        bad = CFG.replace("- Time: 02:30", "- Time: 02:30\n- Token: " + fake_secret())
        self.assertTrue(any("secret" in p for p in s.check(bad)))
        bare = CFG + "\nnote " + fake_secret() + "\n"
        self.assertTrue(any("secret" in p for p in s.check(bare)))

    def test_keychain_item_name_is_not_a_secret(self):
        self.assertFalse(any("secret" in p for p in s.check(CFG)))

    def test_drill_schedules(self):
        self.assertEqual(s.drill_schedule("off"), ("off",))
        self.assertEqual(s.drill_schedule("monthly 1"), ("monthly-day", 1))
        self.assertEqual(s.drill_schedule("Monthly first Sun"), ("monthly-first", 6))
        for bad in ("monthly 29", "weekly sunday", "monthly first s", "", "yearly"):
            self.assertIsNone(s.drill_schedule(bad), bad)


class Folders(Home):
    def test_inside_home_missing_and_dedupe(self):
        text = CFG.replace("- ~/Kestrel notes", "- ~/Kestrel notes\n- ~/Gone\n- ~/Dev/")
        paths, missing, refused = s.resolve_folders(text, self.home)
        self.assertEqual(paths, [os.path.join(self.home, p) for p in ("Documents", "Dev", "Kestrel notes")])
        self.assertEqual((missing, refused), (1, 0))

    def test_a_symlink_out_of_home_is_refused(self):
        outside = os.path.join(self.root, "outside")
        os.makedirs(outside)
        os.symlink(outside, os.path.join(self.home, "Linked"))
        paths, missing, refused = s.resolve_folders(CFG.replace("- ~/Dev", "- ~/Linked"), self.home)
        self.assertNotIn(outside, paths)
        self.assertEqual(refused, 1)

    def test_paths_written_outside_home_are_refused_at_run_time_too(self):
        text = CFG.replace("- ~/Dev", "- /etc\n- ~/../outside")
        paths, _, refused = s.resolve_folders(text, self.home)
        self.assertEqual(refused, 2)
        self.assertTrue(all(p.startswith(self.home + os.sep) for p in paths))

    def test_home_itself_is_allowed(self):
        paths, _, refused = s.resolve_folders(CFG.replace("- ~/Documents", "- ~"), self.home)
        self.assertIn(self.home, paths)
        self.assertEqual(refused, 0)


class Commands(unittest.TestCase):
    def test_backup_command(self):
        cmd = s.backup_command(CFG, ["/x/Documents", "/x/Dev"], "restic")
        self.assertEqual(cmd[:4], ["restic", "backup", "/x/Documents", "/x/Dev"])
        self.assertIn("--exclude=node_modules", cmd)
        self.assertIn("--exclude=.cache", cmd)
        self.assertEqual(cmd[-2:], ["--tag", "safety-net"])

    def test_a_dash_exclude_stays_a_value(self):
        cmd = s.backup_command(CFG.replace("- build", "- --password-file=x"), [], "restic")
        self.assertIn("--exclude=--password-file=x", cmd)
        self.assertNotIn("--password-file=x", cmd)

    def test_forget_keeps_what_config_says(self):
        cmd = s.forget_command(CFG, "restic")
        self.assertEqual(cmd, ["restic", "forget", "--tag", "safety-net", "--keep-daily", "7", "--keep-weekly",
                               "4", "--keep-monthly", "12", "--prune"])

    def test_env_uses_the_keychain_never_a_password(self):
        env = s.restic_env(CFG, {"RESTIC_PASSWORD": fake_secret(), "HOME": "/x", "PATH": "/x/tools:/usr/bin"})
        self.assertEqual(env["RESTIC_REPOSITORY"], "rclone:dana-drive:laptop-backup")
        self.assertEqual(env["RESTIC_PASSWORD_COMMAND"], "security find-generic-password -s safety-net-restic -w")
        self.assertNotIn("RESTIC_PASSWORD", env)
        self.assertEqual(env["PATH"], "/x/tools:/usr/bin:/bin:/usr/sbin:/sbin")
        self.assertEqual(s.restic_env(CFG, {})["PATH"], "/usr/bin:/bin:/usr/sbin:/sbin")


class SettingsCopy(Home):
    def setUp(self):
        super().setUp()
        c = self.dirs["claude"]
        self.secret = fake_secret()
        write(os.path.join(c, "CLAUDE.md"), "Dana's rules\n")
        write(os.path.join(c, "settings.json"), json.dumps({
            "model": "opus", "env": {"KESTREL_API_KEY": self.secret, "TZ": "UTC"},
            "permissions": {"allow": ["Bash(ls)"]}, "hooks": {"Stop": [{"token": self.secret}]}}))
        write(os.path.join(c, "plugins", "installed_plugins.json"), json.dumps({"plugins": {"brief@brief-tools": [
            {"installPath": "/x", "version": "1.0.0"}]}}))
        write(os.path.join(c, "plugins", "cache", "big.bin"), "not copied")
        write(os.path.join(c, ".credentials.json"), json.dumps({"x": self.secret}))
        write(os.path.join(c, "scheduled-tasks", "morning", "SKILL.md"), "run morning\n")
        write(os.path.join(c, "scheduled-tasks", "morning", "github-token.txt"), self.secret)
        write(os.path.join(c, "projects", "-dana-Brief", "memory", "MEMORY.md"), "- short replies\n")
        write(os.path.join(c, "projects", "-dana-Brief", "chat.jsonl"), "{}\n")
        write(os.path.join(c, "skills", "notes", "SKILL.md"), "notes skill\n")
        write(os.path.join(c, "skills", "notes", ".env"), "KEY=" + self.secret)
        outside = write(os.path.join(self.root, "outside", "SKILL.md"), "outside\n")
        os.symlink(os.path.dirname(outside), os.path.join(c, "skills", "linked"))
        self.dest = os.path.join(self.dirs["share"], "settings-copy")

    def files(self):
        out = []
        for dp, _, fns in os.walk(self.dest):
            out += [os.path.relpath(os.path.join(dp, f), self.dest) for f in fns]
        return sorted(out)

    def test_copies_settings_and_leaves_secrets_out(self):
        copied, skipped, _ = s.settings_copy(self.dirs["claude"], self.dest)
        self.assertEqual(self.files(), sorted([
            s.MARKER, "CLAUDE.md", "settings.json", "plugins/installed_plugins.json",
            "scheduled-tasks/morning/SKILL.md", "projects/-dana-Brief/memory/MEMORY.md", "skills/notes/SKILL.md"]))
        self.assertEqual(copied, 6)
        self.assertGreaterEqual(skipped, 2)
        for dp, _, fns in os.walk(self.dest):
            for f in fns:
                with open(os.path.join(dp, f), encoding="utf-8") as fh:
                    self.assertNotIn(self.secret, fh.read(), f)
        with open(os.path.join(self.dest, "settings.json"), encoding="utf-8") as f:
            settings = json.load(f)
        self.assertNotIn("env", settings)
        self.assertEqual(settings["permissions"], {"allow": ["Bash(ls)"]})

    def note(self, name, text, project="-dana-Brief"):
        write(os.path.join(self.dirs["claude"], "projects", project, "memory", name), text)

    def copied_note(self, name):
        path = os.path.join(self.dest, "projects", "-dana-Brief", "memory", name)
        if not os.path.exists(path):
            return None
        with open(path, encoding="utf-8") as f:
            return f.read()

    def test_a_note_with_a_secret_looking_line_loses_only_that_line(self):
        """Bug found 2026-12-25: such a note was left out of the backup whole."""
        self.note("api.md", "# The board\nMove cards first.\nBOARD_KEY=%s\nThen read the comments.\n" % self.secret)
        _, _, left = s.settings_copy(self.dirs["claude"], self.dest)
        self.assertEqual(self.copied_note("api.md"),
                         "# The board\nMove cards first.\n%s\nThen read the comments.\n" % s.HIDDEN_LINE)
        self.assertIn("1 line of projects/-dana-Brief/memory/api.md", left)

    def test_a_note_about_tokens_or_cookies_is_kept(self):
        self.note("token_rotation.md", "Rotating breaks old links.\ntoken: %s\n" % self.secret)
        self.note("stuck-cookie.md", "Admins only.\n")
        s.settings_copy(self.dirs["claude"], self.dest)
        self.assertIn("Rotating breaks old links.", self.copied_note("token_rotation.md"))
        self.assertNotIn(self.secret, self.copied_note("token_rotation.md"))
        self.assertEqual(self.copied_note("stuck-cookie.md"), "Admins only.\n")

    def test_names_that_stay_left_out(self):
        for name in ("passwords.md", "client-secret.md", "credentials.md", "token.txt", "github-token.json"):
            self.note(name, "plain words\n")
        self.note("a.md", "plain words\n", project="-dana-token-vault")
        write(os.path.join(self.dirs["claude"], "skills", "x", "tokens.md"), "plain words\n")
        s.settings_copy(self.dirs["claude"], self.dest)
        for f in self.files():
            self.assertFalse(any(w in f for w in ("password", "secret", "credential", "token")), f)

    def test_secrets_never_survive_in_a_note(self):
        v = self.secret
        block = "-----BEGIN " + "PRIVATE " + "KEY-----"
        cases = ["token:\n  %s\n" % v, "password = %s" % v, "x\r\napi_key: %s\r\ny\r\n" % v,
                 "see https://dana:%s@example.com/x\n" % v, "https://example.com/?key=%s\n" % v,
                 "KESTREL_AUTH=%s KESTREL_KEY=%s\n" % (v, v), "%s\n%s\n" % (block, v)]
        for n, text in enumerate(cases):
            self.note("n%d.md" % n, "before\n" + text)
        s.settings_copy(self.dirs["claude"], self.dest)
        for n in range(len(cases)):
            got = self.copied_note("n%d.md" % n)
            if n == len(cases) - 1:
                self.assertIsNone(got)
            else:
                self.assertIn("before\n", got)
                self.assertNotIn(v, got, cases[n].replace(v, "<v>"))

    def test_names_that_look_secret(self):
        for name in (".credentials.json", "github-token.txt", "Client_Secret.json", ".env", ".env.local", "x.pem",
                     "id_ed25519", "auth.json", "oauth-client.json"):
            self.assertTrue(s.secret_name(name), name)
        for name in ("CLAUDE.md", "settings.json", "installed_plugins.json", "SKILL.md", "author.md"):
            self.assertFalse(s.secret_name(name), name)

    def test_json_keys_that_look_secret_go_at_any_depth(self):
        data = {"a": [{"apiKey": 1, "keep": 2}], "Authorization": "x", "name": "Dana", "b": {"password": 3}}
        self.assertEqual(s.strip_secrets(data), {"a": [{"keep": 2}], "name": "Dana", "b": {}})

    def test_review_cases_never_reach_the_copy(self):
        """Security review 2026-12-17: these were kept by the first version."""
        v = fake_secret()
        url_pw = "postgres://" + "kestrel:" + v + "@db.example.com/app"
        settings = {
            "env": {"STRIPE_KEY": v, "OPENAI_KEY": v, "GITHUB_PAT": v, "NPM_AUTH": v,
                    "SLACK_WEBHOOK_URL": "https://hooks.example.com/" + v, "DATABASE_URL": url_pw},
            "mcpServers": {"kestrel": {"url": "https://mcp.example.com/sse", "headers": {"X-Auth": v}},
                           "docs": {"url": "https://api.example.com/v1?key=" + v}},
            "theme": "dark"}
        write(os.path.join(self.dirs["claude"], "settings.json"), json.dumps(settings))
        s.settings_copy(self.dirs["claude"], self.dest)
        with open(os.path.join(self.dest, "settings.json"), encoding="utf-8") as f:
            raw = f.read()
        self.assertNotIn(v, raw)
        got = json.loads(raw)
        self.assertNotIn("env", got)
        self.assertNotIn("headers", got["mcpServers"]["kestrel"])
        self.assertEqual(got["mcpServers"]["kestrel"]["url"], "https://mcp.example.com/sse")
        self.assertEqual(got["theme"], "dark")

    def test_each_review_key_name_is_dropped(self):
        v = fake_secret()
        for key in ("STRIPE_KEY", "OPENAI_KEY", "GITHUB_PAT", "NPM_AUTH", "SLACK_WEBHOOK_URL", "DATABASE_URL",
                    "X-Auth", "sentry_dsn", "oauthClient", "sessionCookie"):
            self.assertEqual(s.strip_secrets({key: v, "keep": 1}), {"keep": 1}, key)

    def test_urls_with_credentials_are_replaced(self):
        v = fake_secret()
        for url in ("https://" + "dana:" + v + "@example.com/x", "https://example.com/x?key=" + v,
                    "https://example.com/x?a=1&token=" + v, "https://example.com/x?sig=" + v):
            out = s.strip_secrets({"link": url})
            self.assertNotIn(v, json.dumps(out), url)
            self.assertIn("link", out)
        self.assertEqual(s.strip_secrets({"link": "https://example.com/docs?page=2"}),
                         {"link": "https://example.com/docs?page=2"})

    def test_a_text_file_holding_a_secret_is_skipped_by_name(self):
        v = fake_secret()
        write(os.path.join(self.dirs["claude"], "skills", "notes", "setup.txt"), "use " + v + " to sign in\n")
        write(os.path.join(self.dirs["claude"], "projects", "-dana-Brief", "memory", "db.md"),
              "db at postgres://" + "app:" + v + "@db.example.com/x\n")
        copied, skipped, names = s.settings_copy(self.dirs["claude"], self.dest)
        self.assertIn(os.path.join("skills", "notes", "setup.txt"), names)
        self.assertIn("1 line of " + os.path.join("projects", "-dana-Brief", "memory", "db.md"), names)
        self.assertNotIn("skills/notes/setup.txt", self.files())
        self.assertNotIn(v, self.copied_note("db.md"))
        self.assertIn("skills/notes/SKILL.md", self.files())
        for n in names:
            self.assertNotIn(v, n)

    def test_private_modes(self):
        s.settings_copy(self.dirs["claude"], self.dest)
        self.assertEqual(stat.S_IMODE(os.stat(self.dest).st_mode), 0o700)
        for dp, dns, fns in os.walk(self.dest):
            for d in dns:
                self.assertEqual(stat.S_IMODE(os.stat(os.path.join(dp, d)).st_mode), 0o700, d)
            for f in fns:
                self.assertEqual(stat.S_IMODE(os.stat(os.path.join(dp, f)).st_mode), 0o600, f)

    def test_rebuilt_each_time(self):
        s.settings_copy(self.dirs["claude"], self.dest)
        os.remove(os.path.join(self.dirs["claude"], "CLAUDE.md"))
        s.settings_copy(self.dirs["claude"], self.dest)
        self.assertNotIn("CLAUDE.md", self.files())

    def test_never_clears_a_folder_it_did_not_make(self):
        mine = write(os.path.join(self.home, "Documents", "keep.md"), "Dana's file\n")
        with self.assertRaises(ValueError):
            s.settings_copy(self.dirs["claude"], os.path.join(self.home, "Documents"))
        self.assertTrue(os.path.isfile(mine))

    def test_cli_refuses_a_dest_outside_home(self):
        code, out = self.cli("settings-copy", "--dest", os.path.join(self.root, "elsewhere"))
        self.assertEqual(code, 2)
        self.assertIn("inside your home", out)


class Backup(Home):
    def setUp(self):
        super().setUp()
        self.config = write(os.path.join(self.home, "Brief", "config", "safety-net.md"), CFG)
        write(os.path.join(self.dirs["claude"], "CLAUDE.md"), "Dana's rules\n")

    def test_ok_run(self):
        code, out = self.cli("backup", "--config", self.config)
        self.assertEqual(code, 0)
        self.assertRegex(self.status(), r"^\d{4}-\d\d-\d\dT\d\d:\d\d OK exit=0 last-ok=\d{4}")
        self.assertEqual(out.strip(), self.status())
        calls = self.recorded()
        self.assertEqual([c["args"][0] for c in calls], ["backup", "forget"])
        backed = calls[0]["args"]
        self.assertIn(os.path.join(self.home, "Documents"), backed)
        self.assertIn(os.path.join(self.dirs["share"], "settings-copy"), backed)
        self.assertTrue(all(c["repo"] == "rclone:dana-drive:laptop-backup" for c in calls))

    def test_a_password_in_the_environment_never_reaches_restic(self):
        os.environ["RESTIC_PASSWORD"] = fake_secret()
        try:
            self.cli("backup", "--config", self.config)
        finally:
            del os.environ["RESTIC_PASSWORD"]
        self.assertTrue(all(c["pw"] is None and c["pwcmd"].startswith("security ") for c in self.recorded()))

    def test_unreadable_files_are_partial_and_name_full_disk_access(self):
        self.fake_restic(3, "error: open /x/Documents/a: operation not permitted\n")
        code, _ = self.cli("backup", "--config", self.config)
        self.assertEqual(code, 1)
        self.assertIn(" PARTIAL exit=3 ", self.status())
        self.assertIn("denied=1", self.status())
        problems = s.health(CFG, self.status(), dt.datetime.now())
        self.assertTrue(any("Full Disk Access" in p for p in problems))
        self.assertFalse(any("hours ago" in p for p in problems))

    def test_failure_keeps_the_last_good_time(self):
        self.cli("backup", "--config", self.config)
        first_ok = s.parse_status(self.status())["last-ok"]
        self.fake_restic(1, "Fatal: unable to open repository\n")
        code, _ = self.cli("backup", "--config", self.config)
        self.assertEqual(code, 1)
        st = s.parse_status(self.status())
        self.assertEqual((st["state"], st["exit"], st["last-ok"]), ("FAILED", 1, first_ok))
        self.assertEqual([c["args"][0] for c in self.recorded()][-1], "backup")  # no forget after a failure

    def test_restic_missing_is_a_failure_not_a_crash(self):
        os.remove(self.restic)
        code, _ = self.cli("backup", "--config", self.config)
        self.assertEqual(code, 1)
        self.assertIn(" FAILED exit=127 ", self.status())

    def test_a_bad_config_backs_up_nothing(self):
        write(self.config, CFG.replace("- ~/Documents", "- /etc"))
        self.cli("backup", "--config", self.config)
        self.assertIn(" FAILED exit=2 ", self.status())
        self.assertIn("reason=config", self.status())
        self.assertEqual(self.recorded(), [])

    def test_refused_and_missing_folders_show(self):
        outside = os.path.join(self.root, "outside")
        os.makedirs(outside)
        os.symlink(outside, os.path.join(self.home, "Linked"))
        write(self.config, CFG.replace("- ~/Dev", "- ~/Linked\n- ~/Gone"))
        self.cli("backup", "--config", self.config)
        self.assertIn(" PARTIAL ", self.status())
        self.assertIn("refused=1", self.status())
        self.assertIn("missing=1", self.status())
        self.assertNotIn(outside, self.recorded()[0]["args"])

    def test_prune_failure_is_noted(self):
        self.fake_restic(0, forget_code=1)
        self.cli("backup", "--config", self.config)
        self.assertIn("prune=failed", self.status())
        self.assertIn(" OK ", self.status())

    def snapshots(self, nightly_last):
        snap = lambda tag, when: {"time": when, "tags": [tag], "hostname": "dana-mac"}
        return json.dumps([snap("safety-net", "2026-12-10T02:30:00+02:00"), snap("nightly", "2026-11-30T02:30:00Z"),
                           snap("nightly", nightly_last), snap("safety-net", "2026-12-17T02:30:00+02:00")])

    def forget_call(self):
        calls = [c["args"] for c in self.recorded() if "forget" in c["args"]]
        self.assertEqual(len(calls), 1)
        return calls[0]

    def with_old_tag(self):
        write(self.config, CFG.replace("- Drill: monthly 1", "- Drill: monthly 1\n- Also forget tags: nightly"))

    def test_old_backup_still_running_keeps_its_snapshots(self):
        self.with_old_tag()
        self.fake_restic(0, snapshots=self.snapshots("2026-12-17T00:30:00Z"))
        self.cli("backup", "--config", self.config)
        cmd = self.forget_call()
        self.assertNotIn("--group-by", cmd)
        self.assertNotIn("nightly", cmd)
        self.assertEqual(cmd[cmd.index("--tag") + 1], "safety-net")
        self.assertIn("old-backup=running", self.status())
        self.assertIn(" OK ", self.status())
        self.assertIn("old-since=2026-12-10", self.status())

    def test_old_backup_stopped_merges_the_groups(self):
        self.with_old_tag()
        self.fake_restic(0, snapshots=self.snapshots("2026-12-01T02:30:00Z"))
        self.cli("backup", "--config", self.config)
        cmd = self.forget_call()
        self.assertIn("--group-by", cmd)
        self.assertEqual(cmd[cmd.index("nightly") - 1], "--tag")
        self.assertNotIn("old-backup", self.status())

    def test_first_run_never_merges_though_the_old_job_ran_before_it(self):
        # Seen live: the only safety-net snapshot was the one just made (12:50), the old job ran at 02:37 the
        # same night and every night before, so every old snapshot was older than ours and it looked stopped.
        self.with_old_tag()
        snap = lambda tag, when: {"time": when, "tags": [tag], "hostname": "dana-mac"}
        nightly = [snap("nightly", "2026-12-%02dT02:37:00+02:00" % d) for d in range(1, 18)]
        self.fake_restic(0, snapshots=json.dumps(nightly + [snap("safety-net", "2026-12-17T12:50:00+02:00")]))
        self.cli("backup", "--config", self.config)
        cmd = self.forget_call()
        self.assertNotIn("--group-by", cmd)
        self.assertNotIn("nightly", cmd)
        self.assertIn("old-backup=running", self.status())
        self.assertIn("old-since=2026-12-17", self.status())

    def test_snapshots_failing_takes_the_safe_path(self):
        self.with_old_tag()
        self.fake_restic(0, snapshots="", snapshots_code=1)
        self.cli("backup", "--config", self.config)
        cmd = self.forget_call()
        self.assertNotIn("--group-by", cmd)
        self.assertNotIn("nightly", cmd)
        self.assertIn("old-backup=unchecked", self.status())

    def test_no_old_tag_lists_no_snapshots(self):
        self.cli("backup", "--config", self.config)
        self.assertFalse(any("snapshots" in c["args"] for c in self.recorded()))

    def test_log_gets_restic_output_and_status_is_one_line(self):
        self.fake_restic(0, "snapshot 1a2b saved\n")
        self.cli("backup", "--config", self.config)
        with open(self.dirs["log"], encoding="utf-8") as f:
            log = f.read()
        self.assertIn("snapshot 1a2b saved", log)
        self.assertIn("settings copy: ", log)
        self.assertEqual(len(self.status().splitlines()), 1)

    def test_dry_run_runs_nothing_and_shows_home_relative_paths(self):
        code, out = self.cli("backup", "--config", self.config, "--dry-run")
        self.assertEqual(code, 0)
        self.assertEqual(self.recorded(), [])
        self.assertIn("Repository: rclone:dana-drive:laptop-backup", out)
        self.assertIn("- ~/Documents", out)
        self.assertNotIn(self.home, out)
        self.assertFalse(os.path.exists(os.path.join(self.dirs["state"], "status")))


class Health(unittest.TestCase):
    NOW = T(2026, 12, 17, 9, 0)

    def line(self, state="OK", code=0, ok=T(2026, 12, 17, 2, 30), **extra):
        return s.status_line(T(2026, 12, 17, 2, 30), state, code, ok, **extra)

    def old_running(self, today):
        line = s.status_line(T(2026, 12, today, 2, 30), "OK", 0, T(2026, 12, today, 2, 30),
                             **{"old-backup": "running", "old-since": "2026-12-11"})
        now = T(2026, 12, today, 9, 0)
        return s.health(CFG, line, now), s.notes(line, now)

    def test_old_backup_running_is_a_note_in_the_first_14_days(self):
        problems, notes = self.old_running(13)  # day 3 of the overlap
        self.assertEqual(problems, [])
        self.assertEqual(len(notes), 1)
        self.assertIn("old backup still running", notes[0])
        self.assertIn("its snapshots are kept until it stops", notes[0])

    def test_old_backup_running_is_a_problem_from_day_15(self):
        problems, notes = self.old_running(25)  # day 15
        self.assertIn("old backup still running after 14 days; unload it so old snapshots get managed", problems)
        self.assertEqual(notes, [])
        problems, _ = self.old_running(24)  # day 14: still a note
        self.assertEqual(problems, [])

    def test_old_backup_running_without_a_start_date_is_a_problem(self):
        line = self.line(**{"old-backup": "running"})
        self.assertTrue(any(p.startswith("old backup still running after 14 days") for p in
                            s.health(CFG, line, self.NOW)))

    def test_unchecked_old_backup_stays_a_problem(self):
        line = self.line(**{"old-backup": "unchecked"})
        self.assertTrue(any("old backup" in p for p in s.health(CFG, line, self.NOW)))
        self.assertEqual(s.notes(line, self.NOW), [])

    def test_round_trip(self):
        st = s.parse_status(self.line(denied=2, missing=0))
        self.assertEqual((st["state"], st["exit"], st["last-ok"], st["denied"]), ("OK", 0, T(2026, 12, 17, 2, 30), "2"))
        self.assertNotIn("missing", st)

    def test_fresh_ok_is_healthy(self):
        self.assertEqual(s.health(CFG, self.line(), self.NOW), [])

    def test_too_old(self):
        p = s.health(CFG, self.line(ok=T(2026, 12, 15, 2, 30)), self.NOW)
        self.assertEqual(p, ["last good backup 54 hours ago (limit 30)"])

    def test_max_age_from_config(self):
        self.assertEqual(s.health(CFG.replace("- Max age: 30", "- Max age: 60"),
                                  self.line(ok=T(2026, 12, 15, 2, 30)), self.NOW), [])

    def test_failed(self):
        p = s.health(CFG, self.line("FAILED", 1, reason="restic"), self.NOW)
        self.assertTrue(any("failed (exit 1, restic)" in x for x in p))

    def test_never_ok(self):
        self.assertIn("no good backup yet", s.health(CFG, self.line("FAILED", 1, ok=None), self.NOW))

    def test_extras(self):
        p = s.health(CFG, self.line("PARTIAL", 0, refused=1, missing=2, prune="failed", settings="failed"), self.NOW)
        self.assertEqual(len(p), 4)
        self.assertFalse(any("some files" in x for x in p))

    def test_no_status_unreadable_and_not_scheduled(self):
        self.assertEqual(s.health(CFG, "", self.NOW), ["no backup has run yet"])
        self.assertTrue(any("can't be read" in x for x in s.health(CFG, "yesterday fine", self.NOW)))
        self.assertTrue(any("isn't scheduled" in x for x in s.health(CFG, self.line(), self.NOW, plist_exists=False)))

    def test_older_script_copy(self):
        self.assertTrue(any("older copy" in x for x in s.health(CFG, self.line(), self.NOW, True, "a", "b")))
        self.assertEqual(s.health(CFG, self.line(), self.NOW, True, "a", "a"), [])
        self.assertEqual(s.health(CFG, self.line(), self.NOW, True, None, "b"), [])

    def test_a_bad_max_age_does_not_crash(self):
        self.assertEqual(s.health(CFG.replace("- Max age: 30", "- Max age: soon"), self.line(), self.NOW), [])


class Drill(Home):
    def setUp(self):
        super().setUp()
        self.brief = os.path.join(self.home, "Brief")
        self.config = write(os.path.join(self.brief, "config", "safety-net.md"), CFG)

    def due(self, today):
        return self.cli("drill-due", "--config", self.config, "--brief", self.brief, "--today", today)

    def test_due_record_and_next_month(self):
        self.assertEqual(self.due("2026-12-17"), (0, "due 2026-12-01 late 16\n"))
        code, _ = self.cli("drill-record", "--config", self.config, "--brief", self.brief, "--today", "2026-12-17",
                           "--result", "3 rows checked,\n 1 replacement out of date")
        self.assertEqual(code, 0)
        self.assertEqual(self.due("2026-12-31"), (0, ""))
        self.assertEqual(self.due("2027-01-01"), (0, "due 2027-01-01 late 0\n"))
        with open(os.path.join(self.brief, "docs", "safety-net", "drills.md"), encoding="utf-8") as f:
            self.assertIn("- 2026-12-17: 3 rows checked, 1 replacement out of date\n", f.read())

    def test_first_sunday_and_off(self):
        text = CFG.replace("- Drill: monthly 1", "- Drill: monthly first sunday")
        self.assertEqual(s.drill_due(text, "", dt.date(2026, 12, 5)), (dt.date(2026, 11, 1), 34))
        self.assertEqual(s.drill_due(text, "", dt.date(2026, 12, 6)), (dt.date(2026, 12, 6), 0))
        self.assertIsNone(s.drill_due(CFG.replace("- Drill: monthly 1", "- Drill: off"), "", dt.date(2026, 12, 6)))

    def test_a_future_date_counts_as_never(self):
        self.assertIsNotNone(s.drill_due(CFG, "- 2027-03-01: typo\n", dt.date(2026, 12, 17)))

    def test_drill_log_cannot_leave_the_brief(self):
        outside = os.path.join(self.root, "outside")
        os.makedirs(outside)
        os.makedirs(os.path.join(self.brief, "docs"), exist_ok=True)
        os.symlink(outside, os.path.join(self.brief, "docs", "safety-net"))
        code, out = self.cli("drill-record", "--config", self.config, "--brief", self.brief, "--result", "x")
        self.assertEqual(code, 2)
        self.assertEqual(os.listdir(outside), [])

    def test_empty_result_is_refused(self):
        code, _ = self.cli("drill-record", "--config", self.config, "--brief", self.brief, "--result", "  ")
        self.assertEqual(code, 2)


class Install(Home):
    def setUp(self):
        super().setUp()
        self.config = write(os.path.join(self.home, "Brief", "config", "safety-net.md"), CFG)
        self.plist = os.path.join(self.dirs["agents"], s.LABEL + ".plist")
        self.copy = os.path.join(self.dirs["share"], "safety_net.py")
        self.tools = os.path.join(self.root, "tools")
        rclone = write(os.path.join(self.tools, "rclone"), "#!/bin/sh\nexit 0\n")
        os.chmod(rclone, 0o755)
        self.old_path = os.environ.get("PATH", "")
        os.environ["PATH"] = self.tools + os.pathsep + self.old_path

    def tearDown(self):
        os.environ["PATH"] = self.old_path
        super().tearDown()

    def test_plan_and_install_without_yes_write_nothing(self):
        for cmd in (("plan",), ("install",)):
            code, out = self.cli(*cmd, "--config", self.config)
            self.assertEqual(code, 0)
            self.assertIn("<key>Label</key>", out)
            self.assertIn("launchctl bootstrap", out)
            self.assertIn("Nothing written", out)
            self.assertFalse(os.path.exists(self.plist) or os.path.exists(self.copy))

    def test_install_yes_writes_the_plan(self):
        _, shown = self.cli("plan", "--config", self.config)
        code, out = self.cli("install", "--config", self.config, "--yes")
        self.assertEqual(code, 0)
        with open(self.plist, "rb") as f:
            raw = f.read()
        data = plistlib.loads(raw)
        self.assertEqual(data["Label"], s.LABEL)
        self.assertEqual(data["StartCalendarInterval"], {"Hour": 2, "Minute": 30})
        self.assertEqual(data["EnvironmentVariables"]["PATH"].split(os.pathsep)[:2], [self.root, self.tools])
        self.assertEqual(data["ProgramArguments"],
                         ["/usr/bin/python3", "-I", self.copy, "backup", "--config", os.path.realpath(self.config)])
        for line in raw.decode("utf-8").splitlines():
            self.assertIn(line, shown)  # what was shown is exactly what was written
        self.assertEqual(s._file_hash(self.copy), s._file_hash(s.__file__))

    def test_plan_refuses_when_rclone_is_missing(self):
        os.environ["PATH"] = "/nonexistent"
        code, out = self.cli("plan", "--config", self.config)
        self.assertEqual(code, 1)
        self.assertIn("isn't installed", out)
        self.assertFalse(os.path.exists(self.plist))

    def test_install_refuses_a_bad_config(self):
        write(self.config, CFG.replace("- Time: 02:30", "- Time: late"))
        code, out = self.cli("install", "--config", self.config, "--yes")
        self.assertEqual(code, 1)
        self.assertFalse(os.path.exists(self.plist))

    def test_check_after_install_and_a_run(self):
        self.cli("install", "--config", self.config, "--yes")
        code, out = self.cli("check", "--config", self.config)
        self.assertEqual((code, out), (1, "PROBLEM: no backup has run yet\n"))
        self.cli("backup", "--config", self.config)
        self.assertEqual(self.cli("check", "--config", self.config), (0, "OK\n"))
        status = os.path.join(self.dirs["state"], "status")
        with open(status, encoding="utf-8") as f:
            line = f.read().strip()
        write(status, line + " old-backup=running old-since=%s\n" % line[:10])
        code, out = self.cli("check", "--config", self.config)
        self.assertEqual(code, 0)
        self.assertTrue(out.startswith("OK\nNOTE: old backup still running"), out)
        write(self.copy, "# an older copy\n")
        code, out = self.cli("check", "--config", self.config)
        self.assertIn("older copy", out)

    def test_check_without_a_config_says_one_line(self):
        code, out = self.cli("check", "--config", os.path.join(self.home, "Brief", "config", "nothing.md"))
        self.assertEqual((code, out), (1, "PROBLEM: no safety-net settings at that path: run /safety-net:setup\n"))

    def test_check_names_a_missing_script_copy(self):
        self.cli("install", "--config", self.config, "--yes")
        self.cli("backup", "--config", self.config)
        os.remove(self.copy)
        code, out = self.cli("check", "--config", self.config)
        self.assertEqual(code, 1)
        self.assertIn("nightly script is missing", out)

    def test_uninstall_keeps_data(self):
        self.cli("install", "--config", self.config, "--yes")
        self.cli("backup", "--config", self.config)
        code, out = self.cli("uninstall")
        self.assertIn("Keeps:", out)
        self.assertTrue(os.path.exists(self.plist))
        self.cli("uninstall", "--yes")
        self.assertFalse(os.path.exists(self.plist) or os.path.exists(self.copy))
        self.assertTrue(os.path.exists(os.path.join(self.dirs["state"], "status")))
        self.assertTrue(os.path.exists(os.path.join(self.dirs["share"], "settings-copy")))

    def test_check_config_cli(self):
        self.assertEqual(self.cli("check-config", self.config), (0, "OK\n"))


class RemoteOptions(unittest.TestCase):
    """Gap 6: optional pack size and rclone request limits for remotes like Google Drive."""
    TEXT = CFG.replace("- Drill: monthly 1", "- Drill: monthly 1\n- Remote options: pack size 64, requests per second 4, "
                                              "drive pacer 250")

    def test_none_by_default(self):
        self.assertEqual(s.remote_options(CFG), {})
        env = s.restic_env(CFG, {})
        self.assertNotIn("RESTIC_PACK_SIZE", env)
        self.assertNotIn("-o", s.backup_command(CFG, [], "restic"))

    def test_read_and_valid(self):
        self.assertEqual(s.check(self.TEXT), [])
        self.assertEqual(s.remote_options(self.TEXT), {"pack size": 64, "requests per second": 4, "drive pacer": 250})

    def test_pack_size_goes_to_the_environment(self):
        self.assertEqual(s.restic_env(self.TEXT, {})["RESTIC_PACK_SIZE"], "64")

    def test_rclone_limits_go_to_every_restic_command(self):
        args = ("rclone.args=serve restic --stdio --b2-hard-delete --tpslimit 4 --tpslimit-burst 4 "
                "--drive-pacer-min-sleep 250ms")
        for cmd in (s.backup_command(self.TEXT, ["/x"], "restic"), s.forget_command(self.TEXT, "restic"),
                    s.restic_args(self.TEXT, "restic", ["init"])):
            self.assertEqual(cmd[1:3], ["-o", args], cmd)

    def test_only_a_pack_size(self):
        text = CFG + "\n- Remote options: pack size 32\n"
        self.assertEqual(s.check(text), [])
        self.assertNotIn("-o", s.backup_command(text, [], "restic"))
        self.assertEqual(s.restic_env(text, {})["RESTIC_PACK_SIZE"], "32")

    def test_bad_options_are_named(self):
        for bad in ("pack size 500", "pack size 0", "requests per second 0", "turbo", "pack size 64; rm -rf ~",
                    "drive pacer 99999", "pack size 64, pack size 32"):
            problems = s.check(CFG + "\n- Remote options: %s\n" % bad)
            self.assertTrue(any(p.startswith("Remote options") for p in problems), bad)

    def test_cli_restic_args_for_the_drill_and_a_restore(self):
        with tempfile.TemporaryDirectory() as t:
            config = write(os.path.join(t, "safety-net.md"), self.TEXT)
            plain = write(os.path.join(t, "plain.md"), CFG)
            for path, want in ((config, ["-o", "rclone.args=serve restic --stdio --b2-hard-delete --tpslimit 4 "
                                         "--tpslimit-burst 4 --drive-pacer-min-sleep 250ms", "RESTIC_PACK_SIZE=64"]),
                               (plain, [])):
                out = io.StringIO()
                with redirect_stdout(out):
                    code = s.main(["safety_net.py", "restic-args", "--config", path], home=t)
                self.assertEqual((code, out.getvalue().splitlines()), (0, want))

    def test_dry_run_shows_them(self):
        with tempfile.TemporaryDirectory() as t:
            home = os.path.realpath(t)
            os.makedirs(os.path.join(home, "Documents"))
            config = write(os.path.join(home, "safety-net.md"), self.TEXT)
            out = io.StringIO()
            with redirect_stdout(out):
                s.main(["safety_net.py", "backup", "--config", config, "--dry-run"], home=home)
            self.assertIn("Remote options: pack size 64, requests per second 4, drive pacer 250", out.getvalue())
            self.assertIn("--tpslimit 4", out.getvalue())


class Alert(Home):
    """Gap 7: after N failed nights in a row, one line through hq's notify script when hq is installed."""

    def setUp(self):
        super().setUp()
        self.config = write(os.path.join(self.home, "Brief", "config", "safety-net.md"),
                            CFG.replace("- Drill: monthly 1", "- Drill: monthly 1\n- Alert after: 2"))
        self.sent = os.path.join(self.root, "sent.txt")
        self.hq = os.path.join(self.root, "plugins", "hq")
        write(os.path.join(self.hq, "scripts", "notify.sh"),
              '#!/bin/sh\nprintf "%%s\\n" "$*" >> %s\necho sent\n' % self.sent)
        write(os.path.join(self.dirs["claude"], "plugins", "installed_plugins.json"),
              json.dumps({"plugins": {"hq@brief-tools": [{"installPath": self.hq}]}}))
        self.fake_restic(1, "Fatal: unable to open repository\n")

    def alerts(self):
        try:
            with open(self.sent, encoding="utf-8") as f:
                return f.read().splitlines()
        except OSError:
            return []

    def night(self):
        self.cli("backup", "--config", self.config)
        return s.parse_status(self.status())

    def test_counts_failed_nights_and_alerts_once_at_the_limit(self):
        self.assertEqual(self.night()["fails"], "1")
        self.assertEqual(self.alerts(), [])
        st = self.night()
        self.assertEqual((st["fails"], st.get("alert")), ("2", "sent"))
        self.assertEqual(len(self.alerts()), 1)
        self.assertIn("2 nights in a row", self.alerts()[0])
        self.assertNotIn(self.home, self.alerts()[0])
        self.night()
        self.assertEqual(len(self.alerts()), 1)  # not every night after

    def test_a_good_night_resets_the_count(self):
        self.night()
        self.fake_restic(0)
        self.assertNotIn("fails", self.night())
        self.fake_restic(1)
        self.assertEqual(self.night()["fails"], "1")
        self.assertEqual(self.alerts(), [])

    def test_a_week_later_it_reminds_once(self):
        for _ in range(9):
            self.night()
        self.assertEqual(len(self.alerts()), 2)  # nights 2 and 9

    def test_no_alert_line_means_no_alert(self):
        write(self.config, CFG)
        for _ in range(3):
            self.night()
        self.assertEqual(self.alerts(), [])

    def test_without_hq_it_says_so_in_the_status_only(self):
        os.remove(os.path.join(self.dirs["claude"], "plugins", "installed_plugins.json"))
        self.night()
        self.assertEqual(self.night().get("alert"), "no-hq")
        self.assertEqual(self.alerts(), [])

    def test_a_notify_script_outside_hq_is_not_run(self):
        outside = os.path.join(self.root, "outside.sh")
        write(outside, '#!/bin/sh\necho ran >> %s\n' % self.sent)
        os.remove(os.path.join(self.hq, "scripts", "notify.sh"))
        os.symlink(outside, os.path.join(self.hq, "scripts", "notify.sh"))
        self.night()
        self.assertEqual(self.night().get("alert"), "no-hq")
        self.assertEqual(self.alerts(), [])

    def test_bad_values_are_named(self):
        for bad in ("0", "two", "31"):
            self.assertTrue(any(p.startswith("Alert after") for p in s.check(CFG + "\n- Alert after: %s\n" % bad)), bad)
        self.assertEqual(s.check(CFG + "\n- Alert after: off\n"), [])

    def test_health_names_the_failed_nights(self):
        line = s.status_line(T(2026, 12, 17, 2, 30), "FAILED", 1, T(2026, 12, 15, 2, 30), reason="restic", fails=3)
        self.assertTrue(any("3 nights in a row" in p for p in s.health(CFG, line, T(2026, 12, 17, 9, 0))))


class DrillMonths(unittest.TestCase):
    """Gap 8: the drill can come due in chosen months only."""
    D = dt.date

    def test_schedule(self):
        self.assertEqual(s.drill_schedule("monthly 1 in june, december"), ("monthly-day", 1, (6, 12)))
        self.assertEqual(s.drill_schedule("monthly first sunday in Jun, Dec"), ("monthly-first", 6, (6, 12)))
        self.assertEqual(s.drill_schedule("monthly 1"), ("monthly-day", 1))
        for bad in ("monthly 1 in", "monthly 1 in smarch", "monthly 1 in june december", "off in june"):
            self.assertIsNone(s.drill_schedule(bad), bad)

    def test_slot_is_the_latest_chosen_month(self):
        sched = s.drill_schedule("monthly 1 in june, december")
        self.assertEqual(s.drill_slot(sched, self.D(2026, 12, 17)), self.D(2026, 12, 1))
        self.assertEqual(s.drill_slot(sched, self.D(2027, 3, 5)), self.D(2026, 12, 1))
        self.assertEqual(s.drill_slot(sched, self.D(2027, 6, 1)), self.D(2027, 6, 1))
        first = s.drill_schedule("monthly first sunday in june, december")
        self.assertEqual(s.drill_slot(first, self.D(2027, 6, 5)), self.D(2026, 12, 6))
        self.assertEqual(s.drill_slot(first, self.D(2027, 6, 6)), self.D(2027, 6, 6))

    def test_due(self):
        text = CFG.replace("- Drill: monthly 1", "- Drill: monthly 1 in june, december")
        self.assertEqual(s.check(text), [])
        self.assertEqual(s.drill_due(text, "- 2026-12-02: ok\n", self.D(2027, 5, 30)), None)
        self.assertEqual(s.drill_due(text, "- 2026-12-02: ok\n", self.D(2027, 6, 3)), (self.D(2027, 6, 1), 2))

    def test_a_bad_month_list_is_named(self):
        problems = s.check(CFG.replace("- Drill: monthly 1", "- Drill: monthly 1 in someday"))
        self.assertTrue(any(p.startswith("Drill must") for p in problems))


class ForgetTags(unittest.TestCase):
    """Gap 9: an existing repository's old snapshots can follow the same keep policy."""
    TEXT = CFG.replace("- Drill: monthly 1", "- Drill: monthly 1\n- Also forget tags: nightly")

    def test_by_default_only_our_tag(self):
        self.assertEqual(s.forget_tags(CFG), [])
        self.assertNotIn("--group-by", s.forget_command(CFG, "restic"))

    def test_also_their_tags_in_one_group_only_when_merged(self):
        self.assertEqual(s.check(self.TEXT), [])
        cmd = s.forget_command(self.TEXT, "restic", merge=True)
        self.assertEqual(cmd, ["restic", "forget", "--tag", "safety-net", "--tag", "nightly", "--group-by", "host",
                               "--keep-daily", "7", "--keep-weekly", "4", "--keep-monthly", "12", "--prune"])
        self.assertEqual(s.forget_command(self.TEXT, "restic"),
                         ["restic", "forget", "--tag", "safety-net",
                          "--keep-daily", "7", "--keep-weekly", "4", "--keep-monthly", "12", "--prune"])

    def test_snapshots_command_goes_through_restic_args(self):
        cmd = s.snapshots_command(read("format-1-all-options.md"), "restic")
        self.assertEqual(cmd[:3], ["restic", "-o", s.rclone_args(read("format-1-all-options.md"))])
        self.assertEqual(cmd[3:], ["snapshots", "--json", "--tag", "safety-net", "--tag", "nightly"])

    def snap(self, tag, when):
        return {"time": when, "tags": [tag], "hostname": "dana-mac"}

    NOW = dt.datetime(2026, 12, 17, 12, 55, tzinfo=dt.timezone(dt.timedelta(hours=2)))

    def test_old_job_stopped_only_when_no_newer_old_snapshot(self):
        ours = [self.snap("safety-net", "2026-12-10T02:30:01.123456789+02:00"),
                self.snap("safety-net", "2026-12-17T02:30:00+02:00")]
        stopped = json.dumps(ours + [self.snap("nightly", "2026-12-01T02:30:05.5Z")])
        running = json.dumps(ours + [self.snap("nightly", "2026-12-17T00:31:00Z")])
        self.assertTrue(s.old_job_stopped(stopped, ["nightly"], self.NOW))
        self.assertFalse(s.old_job_stopped(running, ["nightly"], self.NOW))
        for bad in ("", "not json", "{}", json.dumps([self.snap("nightly", "2026-12-01T00:00:00Z")]),
                    json.dumps(ours + [self.snap("nightly", "someday")])):
            self.assertFalse(s.old_job_stopped(bad, ["nightly"], self.NOW), bad)

    def nightly(self, tag, first, last, hour="02:37"):
        return [self.snap(tag, "2026-12-%02dT%s:00+02:00" % (d, hour)) for d in range(first, last + 1)]

    def test_first_run_is_never_a_stop(self):
        # The live case: one safety-net snapshot (just made), the old job ran every night including today.
        listing = self.nightly("nightly", 1, 17) + [self.snap("safety-net", "2026-12-17T12:50:00+02:00")]
        self.assertFalse(s.old_job_stopped(json.dumps(listing), ["nightly"], self.NOW))

    def test_one_snapshot_of_ours_never_merges_even_if_the_old_job_stopped_long_ago(self):
        listing = self.nightly("nightly", 1, 3) + [self.snap("safety-net", "2026-12-17T12:50:00+02:00")]
        self.assertFalse(s.old_job_stopped(json.dumps(listing), ["nightly"], self.NOW))

    def test_old_job_ran_last_night_is_running(self):
        listing = self.nightly("nightly", 1, 17) + self.nightly("safety-net", 12, 17, "03:30")
        self.assertFalse(s.old_job_stopped(json.dumps(listing), ["nightly"], self.NOW))

    def test_two_silent_nights_are_not_enough(self):
        listing = self.nightly("nightly", 1, 15) + self.nightly("safety-net", 12, 17, "03:30")
        self.assertFalse(s.old_job_stopped(json.dumps(listing), ["nightly"], self.NOW))

    def test_old_job_silent_four_nights_while_safety_net_ran_is_stopped(self):
        listing = self.nightly("nightly", 1, 13) + self.nightly("safety-net", 10, 17, "03:30")
        self.assertTrue(s.old_job_stopped(json.dumps(listing), ["nightly"], self.NOW))

    def test_silent_but_safety_net_did_not_run_since_is_not_a_stop(self):
        # Neither job ran for days (the Mac was off): nothing shows the old job stopped.
        listing = self.nightly("nightly", 1, 10) + self.nightly("safety-net", 8, 10, "03:30")
        self.assertFalse(s.old_job_stopped(json.dumps(listing), ["nightly"], self.NOW))

    def test_an_old_snapshot_in_the_future_is_running(self):
        listing = self.nightly("nightly", 1, 5) + self.nightly("safety-net", 8, 17, "03:30") + \
            [self.snap("nightly", "2026-12-20T02:37:00+02:00")]
        self.assertFalse(s.old_job_stopped(json.dumps(listing), ["nightly"], self.NOW))

    def test_a_naive_now_is_read_as_local_time(self):
        listing = self.nightly("nightly", 1, 13) + self.nightly("safety-net", 10, 17, "03:30")
        self.assertTrue(s.old_job_stopped(json.dumps(listing), ["nightly"], dt.datetime(2026, 12, 18, 12, 0)))

    def test_bad_tags_are_named(self):
        for bad in ("--prune", "night ly", "a;b"):
            problems = s.check(CFG + "\n- Also forget tags: %s\n" % bad)
            self.assertTrue(any(p.startswith("Also forget tags") for p in problems), bad)


class AllOptions(unittest.TestCase):
    def test_the_saved_config_with_every_option_is_valid(self):
        self.assertEqual(s.check(read("format-1-all-options.md")), [])

    def test_setup_names_every_optional_line(self):
        with open(os.path.join(PLUGIN, "commands", "setup.md"), encoding="utf-8") as f:
            setup = f.read()
        for key in s.OPTIONAL:
            self.assertIn("- %s:" % key, setup)

    def test_setup_says_to_unload_the_old_job_first(self):
        with open(os.path.join(PLUGIN, "commands", "setup.md"), encoding="utf-8") as f:
            line = next(l for l in f if "**Also forget tags:**" in l)
        self.assertIn("unload", line)


class Templates(unittest.TestCase):
    def test_templates_hold_only_placeholders(self):
        for name in ("lost-laptop.md", "portability.md"):
            with open(os.path.join(PLUGIN, "templates", name), encoding="utf-8") as f:
                text = f.read()
            self.assertIn("Updated: <date>", text)
            self.assertNotRegex(text, r"\d{4}-\d{2}-\d{2}")


class ThisRepo(unittest.TestCase):
    def installed(self):
        return json.dumps({"plugins": {"%s@brief-tools" % n: [{"installPath": os.path.join(PLUGINS, n)}]
                                       for n in os.listdir(PLUGINS) if os.path.isdir(os.path.join(PLUGINS, n))}})

    def _import(self, name, *parts):
        sys.path.insert(0, os.path.join(PLUGINS, *parts))
        try:
            return __import__(name)
        finally:
            sys.path.pop(0)

    def test_hq_finds_the_heartbeat(self):
        hq = self._import("hq", "hq", "skills", "hq")
        self.assertEqual(hq.installed_files(self.installed(), "heartbeat")["safety-net"],
                         os.path.realpath(os.path.join(PLUGIN, "heartbeat.md")))

    def test_morning_finds_the_section(self):
        morning = self._import("morning", "morning", "skills", "morning")
        self.assertEqual(morning.installed_sections(self.installed())["safety-net"],
                         os.path.realpath(os.path.join(PLUGIN, "sections", "morning.md")))

    def test_manifest_points_at_real_files(self):
        with open(os.path.join(PLUGIN, ".claude-plugin", "brief.json"), encoding="utf-8") as f:
            m = json.load(f)
        for key in ("morning", "sample", "heartbeat"):
            self.assertTrue(os.path.isfile(os.path.join(PLUGIN, m[key])), key)
        self.assertEqual(m["config_format"], s.CURRENT_FORMAT)
        self.assertEqual(m["runs"], "mac")

    def test_setup_names_every_setting(self):
        with open(os.path.join(PLUGIN, "commands", "setup.md"), encoding="utf-8") as f:
            setup = f.read()
        for key in s.REQUIRED:
            self.assertIn("- %s:" % key, setup)
        self.assertIn("## Folders", setup)
        self.assertIn("## Excludes", setup)

    def test_runs_on_the_system_python(self):
        """launchd runs the copy with /usr/bin/python3, which is 3.9 on macOS: no newer syntax."""
        import ast
        with open(s.__file__, encoding="utf-8") as f:
            ast.parse(f.read(), feature_version=(3, 9))


if __name__ == "__main__":
    unittest.main()
