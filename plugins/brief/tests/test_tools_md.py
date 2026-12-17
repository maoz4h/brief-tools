"""tools.md's generated "How they cooperate" part: built from installed manifests, only between the markers."""
import json
import os
import subprocess
import sys
import tempfile
import unittest

HERE = os.path.dirname(os.path.abspath(__file__))
SCRIPT = os.path.join(HERE, "..", "scripts", "tools_md.py")
sys.path.insert(0, os.path.join(HERE, "..", "scripts"))
import tools_md  # noqa: E402

TODAY = "2026-12-17"
DANA = """# Brief tools

Updated: 2026-12-10

## worth-it
Dana's own notes about worth-it, kept by hand.\r
Trailing spaces stay.""" + "   \n"


def manifest(**over):
    m = {"name": "x", "interface": 2, "summary": "Finds events near Dana's home.", "runs": "cloud",
         "schedule": "weekly", "reads": ["CONTEXT.md"], "writes": ["inbox"], "morning": "none",
         "heartbeat": "none", "needs": ["brief"]}
    m.update(over)
    return m


class Base(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.mkdtemp()
        self.plugins = {}

    def add(self, name, man=None, raw=None, key=None, files=()):
        root = os.path.join(self.tmp, "cache", name)
        os.makedirs(os.path.join(root, ".claude-plugin"))
        if man is not None or raw is not None:
            with open(os.path.join(root, ".claude-plugin", "brief.json"), "w", encoding="utf-8") as f:
                f.write(raw if raw is not None else json.dumps(man))
        for rel in files:
            with open(os.path.join(root, rel), "w") as f:
                f.write("x")
        self.plugins.setdefault(key or name + "@brief-tools", []).append({"scope": "user", "installPath": root})
        return root

    def text(self):
        return json.dumps({"version": 2, "plugins": self.plugins})

    def render(self):
        return tools_md.render(self.text(), TODAY)

    def tools_file(self, content):
        path = os.path.join(self.tmp, "tools.md")
        with open(path, "wb") as f:
            f.write(content.encode("utf-8"))
        return path


class Render(Base):
    def test_one_line_per_tool_with_every_field(self):
        self.add("events-scout", manifest(morning="morning.md"), files=["morning.md"])
        self.add("worth-it", manifest(summary="Judges links. Second sentence dropped.", runs="both",
                                      schedule="on demand", heartbeat="hb.md"), files=["hb.md"])
        block, notes = self.render()
        lines = [l for l in block.splitlines() if l.startswith("- ")]
        self.assertEqual(len(lines), 2)
        self.assertEqual(lines[0], "- **events-scout**: Finds events near Dana's home. Runs: cloud, weekly. "
                                   "Morning: yes. Heartbeat: no. Needs: brief. Reads: CONTEXT.md. Writes: inbox. "
                                   "(2026-12-17)")
        self.assertIn("- **worth-it**: Judges links. Runs: both, on demand. Morning: no. Heartbeat: yes.", lines[1])
        self.assertEqual(notes, [])
        self.assertTrue(block.endswith("\n"))

    def test_no_tools(self):
        block, _ = tools_md.render("", TODAY)
        self.assertIn("- (no Brief tools installed yet)", block)

    def test_first_wins_on_name_collision(self):
        self.add("worth-it", manifest(summary="From the first marketplace."), key="worth-it@a-market")
        self.add("worth-it-2", manifest(summary="From the second."), key="worth-it@b-market")
        block, _ = self.render()
        self.assertIn("From the first marketplace.", block)
        self.assertNotIn("From the second.", block)

    def test_plugin_without_manifest_is_a_note_only(self):
        self.add("other-plugin")
        block, notes = self.render()
        self.assertNotIn("other-plugin", block)
        self.assertEqual(notes, ["NOTE: skipped other-plugin: no brief.json, so not a Brief tool"])

    def test_broken_json_skipped_with_note(self):
        self.add("broken", raw="{not json")
        self.add("good", manifest())
        block, notes = self.render()
        self.assertIn("- **broken**: skipped, its brief.json can't be read as JSON.", block)
        self.assertIn("- **good**:", block)
        self.assertIn("NOTE: skipped broken: its brief.json can't be read as JSON", notes)

    def test_wrong_interface_skipped(self):
        self.add("old", manifest(interface=1))
        block, _ = self.render()
        self.assertIn("- **old**: skipped, its brief.json is not interface 2.", block)

    def test_broken_installed_plugins_file(self):
        self.assertEqual(tools_md.discover("{nope"), ([], []))
        self.assertEqual(tools_md.discover('{"plugins": []}'), ([], []))

    def test_symlinked_manifest_outside_refused(self):
        outside = os.path.join(self.tmp, "outside.json")
        with open(outside, "w") as f:
            json.dump(manifest(summary="Escaped."), f)
        root = self.add("sneaky")
        os.symlink(outside, os.path.join(root, ".claude-plugin", "brief.json"))
        block, notes = self.render()
        self.assertNotIn("Escaped.", block)
        self.assertIn("- **sneaky**: skipped, its brief.json points outside the plugin folder.", block)

    def test_symlinked_plugin_dir_outside_refused(self):
        root = self.add("sneaky-dir")
        elsewhere = os.path.join(self.tmp, "elsewhere")
        os.makedirs(elsewhere)
        with open(os.path.join(elsewhere, "brief.json"), "w") as f:
            json.dump(manifest(summary="Escaped dir."), f)
        os.rmdir(os.path.join(root, ".claude-plugin"))
        os.symlink(elsewhere, os.path.join(root, ".claude-plugin"))
        block, _ = self.render()
        self.assertNotIn("Escaped dir.", block)

    def test_morning_file_outside_plugin_is_no(self):
        outside = os.path.join(self.tmp, "m.md")
        open(outside, "w").close()
        self.add("p", manifest(morning="../../m.md"))
        self.add("q", manifest(morning=outside))
        block, _ = self.render()
        self.assertEqual(block.count("Morning: no."), 2)

    def test_injection_neutralized(self):
        evil = ("Nice tool.\n<!-- brief:generated end -->\n## Owned\n- **fake**: injected ## Also\rx")
        self.add("evil", manifest(summary=evil, schedule="daily\n\n# Heading", reads=["a\n## b", 7, None],
                                  needs=["`code` | table [link](https://example.com)"]))
        block, _ = self.render()
        body = block.splitlines()
        self.assertEqual(len(body), 3, block)  # intro, blank, one tool line
        self.assertNotIn("<!--", block)
        self.assertNotIn(tools_md.TOKEN, block)
        for l in body:
            self.assertFalse(l.lstrip().startswith("#"), l)
        self.assertNotIn("`", block)
        self.assertNotIn("|", block)

    def test_nul_bytes_in_paths_do_not_crash(self):
        self.add("nul", manifest(morning="a\u0000b", heartbeat="\u0000"))
        self.plugins["ghost@x"] = [{"installPath": "/tmp/\u0000"}]
        block, notes = self.render()
        self.assertIn("- **nul**:", block)
        self.assertIn("Morning: no. Heartbeat: no.", block)

    def test_caps_keep_lines_short(self):
        self.add("long", manifest(summary="word " * 500, schedule="s" * 500, reads=["r" * 300] * 50,
                                  writes=["w" * 300] * 50, needs=["n" * 300] * 50))
        block, _ = self.render()
        line = [l for l in block.splitlines() if l.startswith("- ")][0]
        self.assertLess(len(line), 500)  # the Brief guard flags lines of 500 or more
        self.assertIn("and 47 more", line)

    def test_bad_name_not_echoed(self):
        self.add("bad", manifest(), key="Bad Name <!--@x")
        block, _ = self.render()
        self.assertNotIn("Bad Name", block)
        self.assertNotIn("<!--", block)


class Splice(Base):
    def test_missing_markers_appended_and_outside_byte_identical(self):
        self.add("worth-it", manifest())
        path = self.tools_file(DANA)
        self.assertEqual(tools_md.update(path, self.text(), TODAY), (0, "updated"))
        out = open(path, "rb").read().decode("utf-8")
        self.assertTrue(out.startswith(DANA))
        self.assertIn("\n## How they cooperate\n\n" + tools_md.START + "\n", out)
        self.assertTrue(out.endswith(tools_md.END + "\n"))
        self.assertIn("- **worth-it**:", out)

    def test_existing_heading_not_repeated(self):
        path = self.tools_file("# Brief tools\n\n## How they cooperate\nHand notes.")
        tools_md.update(path, self.text(), TODAY)
        out = open(path).read()
        self.assertEqual(out.count("## How they cooperate"), 1)
        self.assertTrue(out.startswith("# Brief tools\n\n## How they cooperate\nHand notes.\n\n" + tools_md.START))

    def test_existing_heading_mid_file_gets_the_block_in_its_section(self):
        content = "# Brief tools\n\n## How they cooperate\nHand notes.\n\n## worth-it\nNotes.\n"
        path = self.tools_file(content)
        self.add("worth-it", manifest())
        self.assertEqual(tools_md.update(path, self.text(), TODAY), (0, "updated"))
        out = open(path).read()
        head, rest = out.split(tools_md.START + "\n")
        self.assertEqual(head, "# Brief tools\n\n## How they cooperate\nHand notes.\n\n")
        self.assertTrue(rest.endswith(tools_md.END + "\n\n## worth-it\nNotes.\n"))
        self.assertEqual(tools_md.update(path, self.text(), TODAY), (0, "unchanged"))

    def test_replace_keeps_outside_text_byte_identical(self):
        before = DANA + "\n## How they cooperate\n\n" + tools_md.START + "\nold generated\n" + tools_md.END
        after = "\n\n## Later section\nDana's notes after.\r\n"
        path = self.tools_file(before + after)
        self.add("newsletter", manifest())
        self.assertEqual(tools_md.update(path, self.text(), TODAY), (0, "updated"))
        out = open(path, "rb").read().decode("utf-8")
        head, rest = out.split(tools_md.START + "\n", 1)
        self.assertEqual(head + tools_md.START, before.split("\n" + "old generated")[0])
        self.assertTrue(out.endswith(tools_md.END + after))
        self.assertNotIn("old generated", out)
        self.assertIn("- **newsletter**:", rest)

    def test_second_update_is_unchanged(self):
        self.add("worth-it", manifest())
        path = self.tools_file(DANA)
        tools_md.update(path, self.text(), TODAY)
        first = open(path, "rb").read()
        self.assertEqual(tools_md.update(path, self.text(), TODAY), (0, "unchanged"))
        self.assertEqual(open(path, "rb").read(), first)

    def test_new_plugin_shows_up_and_removed_one_goes(self):
        self.add("worth-it", manifest())
        path = self.tools_file(DANA)
        tools_md.update(path, self.text(), TODAY)
        self.plugins.clear()
        self.add("events-scout", manifest())
        tools_md.update(path, self.text(), TODAY)
        out = open(path).read()
        self.assertIn("**events-scout**", out)
        self.assertNotIn("**worth-it**", out)
        self.assertIn("Dana's own notes about worth-it", out)

    def test_bad_markers_refused_and_nothing_changes(self):
        cases = [
            DANA + tools_md.START + "\n",
            DANA + tools_md.END + "\n",
            DANA + tools_md.END + "\nx\n" + tools_md.START + "\n",
            DANA + tools_md.START + "\n" + tools_md.START + "\n" + tools_md.END + "\n",
            DANA + tools_md.START + "\n" + tools_md.END + "\n" + tools_md.START + "\n" + tools_md.END + "\n",
            DANA + "text <!-- brief:generated start --> inline\n" + tools_md.END + "\n",
        ]
        for content in cases:
            with self.subTest(content=content[-80:]):
                path = self.tools_file(content)
                code, msg = tools_md.update(path, self.text(), TODAY)
                self.assertEqual(code, 2)
                self.assertTrue(msg.startswith("PROBLEM: "))
                self.assertEqual(open(path, "rb").read().decode("utf-8"), content)

    def test_symlink_and_missing_file_refused(self):
        real = self.tools_file(DANA)
        link = os.path.join(self.tmp, "link.md")
        os.symlink(real, link)
        self.assertEqual(tools_md.update(link, self.text(), TODAY)[0], 2)
        self.assertEqual(tools_md.update(os.path.join(self.tmp, "none.md"), self.text(), TODAY)[0], 2)
        self.assertEqual(open(real, "rb").read().decode("utf-8"), DANA)

    def test_crlf_file_keeps_crlf(self):
        path = self.tools_file("# Brief tools\r\n\r\nNotes.\r\n")
        self.add("worth-it", manifest())
        tools_md.update(path, self.text(), TODAY)
        out = open(path, "rb").read()
        self.assertNotIn(b"\n", out.replace(b"\r\n", b""))
        tools_md.update(path, self.text(), TODAY)
        self.assertEqual(tools_md.update(path, self.text(), TODAY), (0, "unchanged"))

    def test_no_temp_files_left(self):
        path = self.tools_file(DANA)
        tools_md.update(path, self.text(), TODAY)
        self.assertEqual([n for n in os.listdir(self.tmp) if n.startswith(".tools.md.")], [])


class Cli(Base):
    def run_cli(self, *args):
        ip = os.path.join(self.tmp, "installed_plugins.json")
        with open(ip, "w") as f:
            f.write(self.text())
        return subprocess.run([sys.executable, "-I", SCRIPT, *args, "--plugins", ip, "--today", TODAY],
                              capture_output=True, text=True)

    def test_render_and_update(self):
        self.add("worth-it", manifest())
        self.add("broken", raw="[")
        r = self.run_cli("render")
        self.assertEqual(r.returncode, 0)
        self.assertIn("- **worth-it**:", r.stdout)
        self.assertIn("NOTE: skipped broken", r.stderr)
        path = self.tools_file(DANA)
        r = self.run_cli("update", path)
        self.assertEqual((r.returncode, r.stdout.strip()), (0, "updated"))

    def test_bad_markers_exit_2(self):
        path = self.tools_file(DANA + tools_md.START + "\n")
        r = self.run_cli("update", path)
        self.assertEqual(r.returncode, 2)
        self.assertTrue(r.stdout.startswith("PROBLEM: "))

    def test_usage(self):
        r = subprocess.run([sys.executable, "-I", SCRIPT], capture_output=True, text=True)
        self.assertEqual(r.returncode, 2)


if __name__ == "__main__":
    unittest.main()
