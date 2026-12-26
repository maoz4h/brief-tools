"""The plugin's own promises: the data folder (outside the plugin, inside the home folder), the Brief config,
the launchd plan, the calendar-update rule, the Morning hand-off round trip, and that no script keeps data in
the plugin. Standard library only: runs with plain python3. Every person here is the made-up Dana family."""
import _isolate  # noqa: F401  (fake home and data folder; first, before any script)
import json
import os
import plistlib
import re
import subprocess
import sys
import tempfile
import unittest
from pathlib import Path

PLUGIN = Path(__file__).resolve().parents[1]
SKILL = PLUGIN / "skills" / "group-digest"
SCRIPTS = SKILL / "scripts"
sys.path.insert(0, str(SCRIPTS))
import calendar_rule  # noqa: E402
import schedule  # noqa: E402
import settings  # noqa: E402

CFG = (Path(__file__).resolve().parent / "configs" / "format-1.md").read_text("utf-8")
HOME = Path(_isolate.FAKE_HOME)


def cli(script, *args, env=None):
    e = dict(os.environ, **(env or {}))
    r = subprocess.run([sys.executable, "-I", str(SCRIPTS / script), *args], capture_output=True, text=True, env=e)
    return r.returncode, r.stdout + r.stderr


class DataFolder(unittest.TestCase):
    def test_default_is_outside_the_plugin_under_home(self):
        d = settings.check_data(settings.default_data())
        self.assertTrue(d.is_relative_to(HOME))
        self.assertFalse(d.is_relative_to(PLUGIN))

    def test_refuses_inside_the_plugin(self):
        with self.assertRaisesRegex(settings.SettingsError, "inside the plugin"):
            settings.check_data(HOME / "p" / "private", plugin=HOME / "p")
        with self.assertRaises(settings.SettingsError):
            settings.check_data(SCRIPTS / "private")  # the real plugin folder (outside the fake home too)

    def test_refuses_plugin_cache_home_itself_outside_home_and_relative(self):
        for bad in (HOME / ".claude" / "plugins" / "cache" / "x", HOME, Path("/tmp/gd"), "/etc", "relative/dir"):
            with self.assertRaises(settings.SettingsError, msg=str(bad)):
                settings.check_data(bad)

    def test_refuses_a_link_that_leads_out_of_home(self):
        out = Path(tempfile.mkdtemp())
        link = HOME / "sneaky"
        link.symlink_to(out)
        with self.assertRaisesRegex(settings.SettingsError, "inside your home"):
            settings.check_data(link / "data")

    def test_env_then_saved_then_default(self):
        old = os.environ.pop("GROUP_DIGEST_DATA")
        try:
            self.assertEqual(settings.data_folder(), settings.default_data())
            settings.set_data(str(HOME / "Family" / "gd"))
            self.assertEqual(settings.data_folder(), (HOME / "Family" / "gd").resolve())
            os.environ["GROUP_DIGEST_DATA"] = str(HOME / "other")
            self.assertEqual(settings.data_folder(), (HOME / "other").resolve())
            with self.assertRaises(settings.SettingsError):
                settings.set_data("/etc")
        finally:
            os.environ["GROUP_DIGEST_DATA"] = old
            settings.pointer_file().unlink(missing_ok=True)

    def test_scripts_refuse_a_bad_data_folder(self):
        code, out = cli("digest.py", "status", env={"GROUP_DIGEST_DATA": str(SCRIPTS / "private")})
        self.assertEqual(code, 2)
        self.assertIn("ERROR: the data folder", out)

    def test_paths_all_inside_the_data_folder(self):
        p = settings.paths(HOME / "d")
        for k in ("private", "models", "venv", "profile", "app"):
            self.assertTrue(p[k].is_relative_to(HOME / "d"), k)


class BriefConfig(unittest.TestCase):
    def test_sample_is_valid(self):
        cfg = settings.parse_config(CFG)
        self.assertEqual(settings.problems(cfg), [])
        self.assertEqual(len(cfg["groups"]), 3)
        self.assertEqual(cfg["reminder_time"], "20:00")

    def test_problems(self):
        bad = CFG.replace("Reminder time: 20:00", "Reminder time: 8pm").replace("| child: kid1 ", "")
        bad = bad.replace("mode: notices", "mode: loud")
        out = " ".join(settings.problems(settings.parse_config(bad)))
        self.assertIn("reminder time", out)
        self.assertIn("Class 2B: a 'photos and notices' group needs a child", out)
        self.assertIn("mode must be 'photos and notices' or 'notices'", out)
        with self.assertRaises(settings.SettingsError):
            settings.parse_config(CFG.replace("Format: 1", "Format: 9"))

    def test_photos_and_notices_mode(self):
        # 'photos and notices' is the name; the old 'photos' (one word) still means the same, so an older
        # config keeps working. Both read photos AND notices; 'notices' reads text only.
        cfg = settings.parse_config(CFG)
        modes = {g["name"]: g["mode"] for g in cfg["groups"]}
        self.assertEqual(modes, {"Example Kindergarten": "photos", "Class 2B": "photos",
                                 "Neighbourhood Updates": "notices"})
        for written in ("photos and notices", "Photos  and Notices", "photos", "PHOTOS"):
            g = settings.parse_config(CFG.replace("mode: photos and notices", f"mode: {written}"))["groups"][0]
            self.assertEqual(g["mode"], "photos", written)
        self.assertEqual(settings.problems(settings.parse_config(CFG.replace("mode: notices", "mode: Notices"))), [])
        bad = settings.parse_config(CFG.replace("mode: photos and notices", "mode: photos, notices"))
        self.assertIn("mode must be 'photos and notices' or 'notices'", " ".join(settings.problems(bad)))

    def test_wa_mode_cli_stores_internal_value(self):
        # digest.py config --wa-mode "photos and notices" must store "photos": the night read treats any
        # other value as notices only and would never match a photo.
        data = HOME / "wa-mode-cli"
        env = {"GROUP_DIGEST_DATA": str(data)}
        for written, stored in (("photos and notices", "photos"), ("photos", "photos"), ("notices", "notices")):
            code, out = cli("digest.py", "config", "--wa-group", "Class 2B Parents=Class 2B", "--wa-mode", written,
                            env=env)
            self.assertEqual(code, 0, out)
            cfg = json.loads((data / "private" / "config.json").read_text("utf-8"))
            self.assertEqual(cfg["wa_groups"]["Class 2B Parents"]["mode"], stored, written)

    def test_sync_keeps_what_only_the_mac_knows(self):
        priv = HOME / "sync-test" / "private"
        priv.mkdir(parents=True)
        (priv / "config.json").write_text(json.dumps({"person_thresholds": {"kid1": [0.5, 0.4]},
                                                      "wa_groups": {"Old group": {"group": "x"}}}))
        f = HOME / "sync-test" / "group-digest.md"
        f.write_text(CFG)
        out = settings.sync(f, priv)
        self.assertEqual(out["person_thresholds"], {"kid1": [0.5, 0.4]})
        self.assertNotIn("Old group", out["wa_groups"])
        self.assertEqual(out["wa_groups"]["Neighbourhood Updates"], {"group": "Neighbourhood Updates", "mode": "notices"})
        # the Mac's config.json keeps the one-word value the night read has always used: no migration
        self.assertEqual(out["wa_groups"]["Example Kindergarten Parents"]["mode"], "photos")
        self.assertEqual(out["wa_groups"]["Class 2B Parents"]["mode"], "photos")
        self.assertEqual(out["children"][settings.slug("Class 2B")], "kid1")
        self.assertEqual(out["albums"][settings.slug("Example Kindergarten")], "Example album")
        self.assertEqual(out["time_zone"], "Europe/Helsinki")
        self.assertEqual(oct((priv / "config.json").stat().st_mode & 0o777), "0o600")
        self.assertEqual(settings.sync_if_changed(priv), "unchanged")
        f.write_text(CFG.replace("Reminder time: 20:00", "Reminder time: 19:30"))
        os.utime(f, (1, 1))
        self.assertEqual(settings.sync_if_changed(priv), "synced")
        self.assertEqual(json.loads((priv / "config.json").read_text())["reminder_time"], "19:30")
        self.assertEqual(settings.time_zone(priv), "Europe/Helsinki")


class Schedule(unittest.TestCase):
    def cfgfile(self, text=CFG):
        f = HOME / "brief" / "config" / "group-digest.md"
        f.parent.mkdir(parents=True, exist_ok=True)
        f.write_text(text)
        return str(f)

    def test_plan_prints_plists_and_writes_nothing(self):
        for args in (["plan"], ["install"]):  # install without --yes is only the plan
            code, out = cli("schedule.py", *args, "--config", self.cfgfile())
            self.assertEqual(code, 0, out)
            self.assertIn("com.brief-tools.group-digest.whatsapp", out)
            self.assertIn("<integer>23</integer>", out)
            self.assertIn("sudo pmset repeat wakeorpoweron MTWRFSU 22:58:00", out)
            self.assertIn("Nothing written", out)
            self.assertEqual(list((HOME / "Library").rglob("com.brief-tools.group-digest.*")), [])
            self.assertFalse((settings.data_folder() / "app").exists())

    BOARD = CFG.replace("- Auto upload: no", "- Auto upload: yes").replace("- Photos: keep", "- Photos: both") \
        .replace("- Learn deletions: no", "- Learn deletions: no\n- Board: https://board.example/gan\n"
                 "- Board group: Example Kindergarten")

    def test_album_run_skipped_with_setup_defaults(self):
        # setup's defaults (Album run 19:00, Auto upload no, no board): no job that fails every evening
        code, out = cli("schedule.py", "plan", "--config", self.cfgfile())
        self.assertEqual(code, 0, out)
        self.assertNotIn("com.brief-tools.group-digest.albums", out)
        self.assertIn("Album run skipped", out)
        cfg = settings.parse_config(CFG)
        files, _, _ = schedule.plan(cfg, HOME / "d")
        self.assertEqual([p.name for p in files], ["com.brief-tools.group-digest.whatsapp.plist"])
        files, _, _ = schedule.plan({**cfg, "auto_upload": "yes"}, HOME / "d")   # still no board group
        self.assertNotIn("com.brief-tools.group-digest.albums.plist", [p.name for p in files])

    def test_album_run_planned_with_board_and_auto_upload(self):
        code, out = cli("schedule.py", "plan", "--config", self.cfgfile(self.BOARD))
        self.assertEqual(code, 0, out)
        self.assertIn("com.brief-tools.group-digest.albums", out)
        self.assertIn("<integer>19</integer>", out)

    def test_install_and_uninstall_never_delete_a_foreign_app_folder(self):
        data = settings.data_folder()
        app = data / "app"
        app.mkdir(parents=True, exist_ok=True)
        (app / "my-project.txt").write_text("not group-digest's")
        try:
            code, out = cli("schedule.py", "install", "--config", self.cfgfile(), "--yes")
            self.assertEqual(code, 1, out)
            self.assertIn("not group-digest's copy", out)
            self.assertTrue((app / "my-project.txt").exists())
            code, out = cli("schedule.py", "uninstall", "--yes")
            self.assertEqual(code, 1, out)
            self.assertTrue((app / "my-project.txt").exists())
        finally:
            (app / "my-project.txt").unlink()
            app.rmdir()

    def test_install_writes_the_marker(self):
        code, out = cli("schedule.py", "install", "--config", self.cfgfile(), "--yes")
        self.assertEqual(code, 0, out)
        self.assertTrue((settings.data_folder() / "app" / schedule.APP_MARKER).is_file())
        cli("schedule.py", "uninstall", "--yes")
        self.assertFalse((settings.data_folder() / "app").exists())

    def test_copy_check_sees_an_old_copy(self):
        """An update of the plugin leaves the night jobs on the scripts copied at install."""
        app = settings.data_folder() / "app"
        app.parent.mkdir(parents=True, exist_ok=True)   # setup.sh makes it; no other test has to run first
        self.assertEqual(cli("schedule.py", "copy-check"), (0, "OFF\n"))
        cli("schedule.py", "install", "--config", self.cfgfile(), "--yes")
        try:
            self.assertEqual(cli("schedule.py", "copy-check"), (0, "OK\n"))
            (app / "scripts" / "__pycache__").mkdir()
            (app / "scripts" / "__pycache__" / "x.pyc").write_bytes(b"x")
            self.assertEqual(cli("schedule.py", "copy-check"), (0, "OK\n"))   # what running it leaves behind
            script = app / "launchd" / "run-whatsapp.sh"
            before = script.read_text("utf-8")
            script.write_text(before + "# old\n", "utf-8")
            self.assertEqual(cli("schedule.py", "copy-check"), (0, "OLD\n"))
            self.assertIn("# old", script.read_text("utf-8"))   # it only looks
            script.write_text(before, "utf-8")
            (app / "scripts" / "notices.py").unlink()
            self.assertEqual(cli("schedule.py", "copy-check"), (0, "OLD\n"))
            cli("schedule.py", "install", "--config", self.cfgfile(), "--yes")
            self.assertEqual(cli("schedule.py", "copy-check"), (0, "OK\n"))
        finally:
            cli("schedule.py", "uninstall", "--yes")

    def test_the_heartbeat_names_the_old_copy_and_installs_nothing(self):
        text = (PLUGIN / "heartbeat.md").read_text("utf-8")
        self.assertIn("schedule.py copy-check", text)
        self.assertIn("Never install from here", text)
        self.assertIn("refresh the night jobs", (PLUGIN / "commands/setup.md").read_text("utf-8"))

    def test_install_yes_copies_code_and_points_launchd_at_the_copy(self):
        code, out = cli("schedule.py", "install", "--config", self.cfgfile(), "--yes")
        self.assertEqual(code, 0, out)
        app = settings.data_folder() / "app"
        self.assertTrue((app / "scripts" / "wa_run.py").is_file())
        p = plistlib.loads((HOME / "Library/LaunchAgents/com.brief-tools.group-digest.whatsapp.plist").read_bytes())
        self.assertEqual(p["ProgramArguments"], ["/bin/zsh", str(app / "launchd" / "run-whatsapp.sh"), "7"])
        self.assertEqual(p["StartCalendarInterval"], {"Hour": 23, "Minute": 0})
        self.assertFalse(str(PLUGIN) in json.dumps(p))
        # switching the night read off removes its job on the next install
        code, out = cli("schedule.py", "install", "--config",
                        self.cfgfile(CFG.replace("Night read: 23:00", "Night read: off")), "--yes")
        self.assertFalse((HOME / "Library/LaunchAgents/com.brief-tools.group-digest.whatsapp.plist").exists())
        code, out = cli("schedule.py", "uninstall")
        self.assertIn("Nothing removed", out)
        self.assertTrue(app.exists())
        cli("schedule.py", "uninstall", "--yes")
        self.assertFalse(app.exists())
        self.assertFalse((HOME / "Library/LaunchAgents/com.brief-tools.group-digest.albums.plist").exists())

    def test_run_scripts_find_everything_from_their_own_place(self):
        for f in (SKILL / "launchd").glob("run-*.sh"):
            text = f.read_text()
            self.assertIn('APP="${0:A:h:h}"', text, f.name)
            self.assertIn('export GROUP_DIGEST_DATA="$DATA"', text, f.name)
            self.assertNotIn(".claude", text, f.name)


class EveningRead(unittest.TestCase):
    ON = CFG.replace("- Night window: 7", "- Night window: 7\n- Evening read: 19:30").replace(
        "| whatsapp: Class 2B Parents |", "| whatsapp: Class 2B Parents | evening: yes |")

    def cfgfile(self, text):
        f = HOME / "brief-evening" / "config" / "group-digest.md"
        f.parent.mkdir(parents=True, exist_ok=True)
        f.write_text(text)
        return str(f)

    def test_off_by_default(self):
        cfg = settings.parse_config(CFG)
        self.assertNotIn("evening_read", cfg)
        files, _, _ = schedule.plan(cfg, HOME / "d")
        self.assertNotIn("com.brief-tools.group-digest.evening.plist", [p.name for p in files])
        priv = HOME / "evening-off" / "private"
        f = HOME / "evening-off" / "group-digest.md"
        f.parent.mkdir(parents=True, exist_ok=True)
        f.write_text(CFG)
        out = settings.sync(f, priv)
        self.assertEqual(out["evening_read"], "off")
        self.assertNotIn("evening", out["wa_groups"]["Class 2B Parents"])

    def test_on_marks_only_its_groups_and_plans_a_fixed_time_job(self):
        cfg = settings.parse_config(self.ON)
        self.assertEqual(settings.problems(cfg), [])
        priv = HOME / "evening-on" / "private"
        f = HOME / "evening-on" / "group-digest.md"
        f.parent.mkdir(parents=True, exist_ok=True)
        f.write_text(self.ON)
        out = settings.sync(f, priv)
        self.assertEqual(out["evening_read"], "19:30")
        self.assertIs(out["wa_groups"]["Class 2B Parents"]["evening"], True)
        self.assertNotIn("evening", out["wa_groups"]["Example Kindergarten Parents"])
        files, _, _ = schedule.plan(cfg, HOME / "d")
        plist = files[schedule.agents_dir() / "com.brief-tools.group-digest.evening.plist"].decode()
        self.assertIn("run-evening.sh", plist)
        self.assertIn("<integer>19</integer>", plist)
        self.assertIn("<integer>30</integer>", plist)
        self.assertNotIn("<string>7</string>", plist)   # no night window: it runs at the set time
        self.assertTrue((SCRIPTS.parent / "launchd" / "run-evening.sh").is_file())

    def test_turning_it_off_again_drops_the_flag_and_the_job(self):
        priv = HOME / "evening-again" / "private"
        f = HOME / "evening-again" / "group-digest.md"
        f.parent.mkdir(parents=True, exist_ok=True)
        f.write_text(self.ON)
        settings.sync(f, priv)
        f.write_text(CFG)
        out = settings.sync(f, priv)
        self.assertEqual(out["evening_read"], "off")
        self.assertNotIn("evening", out["wa_groups"]["Class 2B Parents"])

    def test_problems(self):
        no_group = CFG.replace("- Night window: 7", "- Night window: 7\n- Evening read: 19:30")
        self.assertIn("evening read needs at least one group", " ".join(
            settings.problems(settings.parse_config(no_group))))
        bad_time = self.ON.replace("Evening read: 19:30", "Evening read: 7pm")
        self.assertIn("evening read must be HH:MM", " ".join(settings.problems(settings.parse_config(bad_time))))
        bad_flag = self.ON.replace("evening: yes", "evening: maybe")
        self.assertIn("evening must be yes or no", " ".join(settings.problems(settings.parse_config(bad_flag))))
        code, out = cli("settings.py", "check-config", self.cfgfile(self.ON))
        self.assertEqual(code, 0, out)

    def test_marked_group_without_evening_read_plans_nothing(self):
        cfg = settings.parse_config(CFG.replace("| whatsapp: Class 2B Parents |",
                                                "| whatsapp: Class 2B Parents | evening: yes |"))
        self.assertEqual(settings.problems(cfg), [])
        files, _, _ = schedule.plan(cfg, HOME / "d")
        self.assertNotIn("com.brief-tools.group-digest.evening.plist", [p.name for p in files])


class CalendarRule(unittest.TestCase):
    EV = [{"id": "ev1", "summary": "kid1 מחר (שני): כובע, בקבוק מים",
           "description": "שני 21.12: להביא כובע, בקבוק מים", "start": {"dateTime": "2026-12-20T20:00:00+02:00"}},
          {"id": "ev2", "summary": "kid2 מחר (שני): נעלי בית", "start": {"dateTime": "2026-12-20T20:00:00+02:00"}}]

    def notice(self, **kw):
        n = {"day": "2026-12-21", "child": "kid1", "title": "kid1 מחר (שני): כובע, בקבוק מים, חולצה לבנה",
             "items": ["כובע", "בקבוק מים", "חולצה לבנה"], "line": "שני 21.12: גם חולצה לבנה",
             "source": "Class 2B", "today": "2026-12-17"}
        n.update(kw)
        return n

    def test_no_event_that_day_is_an_add(self):
        self.assertEqual(calendar_rule.decide(self.notice(day="2026-12-22"), self.EV), {"action": "add"})

    def test_newer_notice_is_an_update_offer_never_a_second_event(self):
        d = calendar_rule.decide(self.notice(), self.EV)
        self.assertEqual(d["action"], "offer_update")
        self.assertEqual(d["event_id"], "ev1")  # the same child's event, not the other child's
        u = d["update"]
        self.assertEqual(u["notificationLevel"], "NONE")
        self.assertEqual(u["eventId"], "ev1")
        self.assertEqual(u["summary"], "kid1 מחר (שני): כובע, בקבוק מים, חולצה לבנה")
        self.assertTrue(u["description"].endswith("(עודכן 17.12 לפי Class 2B)"))
        self.assertIn("לעדכן", d["question"])

    def test_newer_wins_where_it_drops_an_item(self):
        d = calendar_rule.decide(self.notice(items=["כובע גרב"], drop=["כובע"]), self.EV)
        self.assertEqual(d["update"]["summary"], "kid1 מחר (שני): בקבוק מים, כובע גרב")

    def test_child_label_must_match_whole(self):
        ev = [{"id": "x", "summary": "olderkid מחר (שני): כובע", "start": {"date": "2026-12-20"}}]
        self.assertEqual(calendar_rule.decide(self.notice(), ev), {"action": "add"})

    def test_notice_for_no_child_never_updates_a_childs_reminder(self):
        n = self.notice(child="", title="אין לימודים", items=["אין לימודים"])
        self.assertEqual(calendar_rule.decide(n, self.EV), {"action": "add"})
        same = [{"id": "y", "summary": "אין לימודים", "start": {"date": "2026-12-21"}}]
        self.assertEqual(calendar_rule.decide(n, same)["action"], "skip")

    def test_same_items_is_a_skip(self):
        d = calendar_rule.decide(self.notice(items=["כובע"], title="x"), self.EV)
        self.assertEqual(d["action"], "skip")

    def test_tomorrows_reminder_on_the_evening_of_the_day_is_not_this_days(self):
        # 21.12 (Monday) at 20:00 is the reminder for Tuesday 22.12, not Monday's
        ev = [{"id": "tue", "summary": "kid1 מחר (שלישי): כפכפים", "start": {"dateTime": "2026-12-21T20:00:00+02:00"}}]
        self.assertEqual(calendar_rule.decide(self.notice(), ev), {"action": "add"})

    def test_an_unrelated_event_with_the_childs_name_is_never_renamed(self):
        ev = [{"id": "dent", "summary": "kid1 רופא שיניים", "start": {"dateTime": "2026-12-21T10:00:00+02:00"}},
              {"id": "dent2", "summary": "kid1 חוג: ציוד", "start": {"dateTime": "2026-12-21T16:00:00+02:00"}},
              {"id": "early", "summary": "kid1: בגדים להחלפה", "start": {"dateTime": "2026-12-20T09:00:00+02:00"}}]
        self.assertEqual(calendar_rule.decide(self.notice(), ev), {"action": "add"})

    def test_reminder_found_by_its_weekday_tag_or_its_time(self):
        tagged = [{"id": "t", "summary": "kid1 מחר (שני): כובע", "start": {"date": "2026-12-21"}}]
        self.assertEqual(calendar_rule.decide(self.notice(), tagged)["event_id"], "t")
        late = [{"id": "l", "summary": "kid1 tomorrow: כובע", "start": {"dateTime": "2026-12-20T21:30:00+02:00"}}]
        self.assertEqual(calendar_rule.decide(self.notice(), late)["event_id"], "l")
        early = [{"id": "e", "summary": "kid1 tomorrow: כובע", "start": {"dateTime": "2026-12-20T19:00:00+02:00"}}]
        self.assertEqual(calendar_rule.decide(self.notice(), early), {"action": "add"})
        self.assertEqual(calendar_rule.decide(self.notice(reminder_time="18:30"), early)["event_id"], "e")

    def test_question_shows_the_old_title(self):
        d = calendar_rule.decide(self.notice(), self.EV)
        self.assertIn("kid1 מחר (שני): כובע, בקבוק מים", d["question"])
        self.assertIn("kid1 מחר (שני): כובע, בקבוק מים, חולצה לבנה", d["question"])
        self.assertEqual(d["old_title"], "kid1 מחר (שני): כובע, בקבוק מים")

    def test_cli(self):
        t = HOME / "cal"
        t.mkdir(exist_ok=True)
        (t / "n.json").write_text(json.dumps(self.notice(), ensure_ascii=False))
        (t / "e.json").write_text(json.dumps({"events": self.EV}, ensure_ascii=False))
        code, out = cli("calendar_rule.py", "decide", "--notice", str(t / "n.json"), "--events", str(t / "e.json"))
        self.assertEqual(json.loads(out)["action"], "offer_update")


class NoticesRoundTrip(unittest.TestCase):
    """add -> list -> done through the real command line, as Morning uses it (needs no packages)."""

    def test_add_list_done(self):
        data = HOME / "rt-data"
        env = {"GROUP_DIGEST_DATA": str(data)}
        f = HOME / "new.json"
        f.write_text(json.dumps([{"date": "2099-01-05", "text": "יום ספורט: תלבושת ספורט", "child": "kid1",
                                  "group": "Class 2B", "source": "chat", "kind": "event"},
                                 {"date": "2099-01-06", "text": "תשלום לטיול 40 ש\"ח", "group": "Class 2B",
                                  "kind": "payment"}], ensure_ascii=False))
        code, out = cli("notices.py", "add", "--file", str(f), env=env)
        self.assertIn("NOTICES_ADDED: 2", out)
        self.assertIn("NOTICES_ADDED: 0", cli("notices.py", "add", "--file", str(f), env=env)[1])  # no repeats
        items = [json.loads(x) for x in cli("notices.py", "list", env=env)[1].splitlines()]
        self.assertEqual(len(items), 2)
        ids = {it["kind"]: it["id"] for it in items}
        self.assertIn("NOTICES_DONE: 1", cli("notices.py", "done", "--id", ids["event"], "--status", "added", env=env)[1])
        self.assertIn("NOTICES_DONE: 1",
                      cli("notices.py", "done", "--id", ids["payment"], "--status", "irrelevant", env=env)[1])
        self.assertEqual(cli("notices.py", "list", env=env)[1].strip(), "")
        cal = json.loads((data / "private/state/calendar.json").read_text())
        self.assertEqual([c["date"] for c in cal], ["2099-01-05"])
        labels = json.loads((data / "private/state/notice-labels.json").read_text())
        self.assertEqual([l["answer"] for l in labels], ["added", "irrelevant"])
        self.assertIn("0 new", cli("notices.py", "count", env=env)[1])
        self.assertTrue((data / "private/notices.json").is_file())
        self.assertFalse(any(PLUGIN.rglob("notices.json")))


class NoDataInThePlugin(unittest.TestCase):
    def test_no_script_points_at_a_folder_in_or_near_the_plugin(self):
        for f in sorted(SCRIPTS.glob("*.py")) + sorted((SKILL / "launchd").glob("*")) + [SKILL / "setup.sh"]:
            text = f.read_text("utf-8")
            for bad in (".claude/skills", "skills/group-digest", "CLAUDE_PLUGIN_ROOT", "Application Support/group-digest",
                        'Logs/group-digest.log'):
                self.assertNotIn(bad, text, f"{f.name}: {bad}")
            # __file__ only finds sibling code (sys.path, the scripts to run, the plugin to refuse), never data
            for line in text.splitlines():
                if "__file__" in line and f.suffix == ".py":
                    self.assertRegex(line, r"sys\.path|HERE =|SOURCE =|start or Path|here = Path",
                                     f"{f.name}: {line.strip()}")

    def test_data_paths_come_from_settings(self):
        for name in ("digest.py", "wa_browser.py", "exifdate.py", "schedule.py"):
            self.assertIn("import settings", (SCRIPTS / name).read_text(), name)
        hk = (SCRIPTS / "housekeeping.py").read_text()
        self.assertIn('PROFILE = _P["profile"]', hk)
        self.assertIn('LOG = _P["log"]', hk)
        self.assertNotRegex((SCRIPTS / "digest.py").read_text(), r'HOME = Path\(os\.environ')

    def test_nothing_personal_or_writing_in_the_whatsapp_layer(self):
        text = (SCRIPTS / "wa_browser.py").read_text()
        for call in (".fill(", ".type(", ".press(", "keyboard."):
            self.assertNotIn(call, text)


if __name__ == "__main__":
    unittest.main()
