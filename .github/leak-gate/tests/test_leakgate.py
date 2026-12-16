"""Planted-leak tests for the leak gate: python3 -m unittest discover -s .github/leak-gate/tests

A test Brief (fixtures/test-brief, invented words only) plays the private side. Each test plants one of its
terms in one hiding place and the gate must fail; clean changes must pass. Every miss found later becomes a new case.
Strings that look like real data (emails, phones, paths, names) are built at run time, so this file itself stays
clean under the gate.
"""
import contextlib
import io
import json
import os
import shutil
import struct
import subprocess
import sys
import tempfile
import unittest
import zlib

HERE = os.path.dirname(os.path.abspath(__file__))
GATE = os.path.dirname(HERE)
sys.path.insert(0, GATE)
import leakgate as L  # noqa: E402

FIX = os.path.join(HERE, "fixtures", "test-brief")
OWNER = L.CFG["public_repos"]["owners"][0]


def test_payload():
    with open(os.path.join(FIX, "terms.txt"), encoding="utf-8") as f:
        terms = [(l.strip(), True) for l in f if l.strip() and not l.startswith("#")]
    with open(os.path.join(FIX, "data", "profile.md"), encoding="utf-8") as f:
        lines = [f.read()]
    return L.build_payload(terms, lines)


def png(text_chunks=()):
    def chunk(t, body):
        return struct.pack(">I", len(body)) + t + body + struct.pack(">I", zlib.crc32(t + body) & 0xFFFFFFFF)
    raw = b"\x00\xff\xff\xff"
    out = b"\x89PNG\r\n\x1a\n" + chunk(b"IHDR", struct.pack(">IIBBBBB", 1, 1, 8, 2, 0, 0, 0))
    for t, body in text_chunks:
        out += chunk(t, body)
    return out + chunk(b"IDAT", zlib.compress(raw)) + chunk(b"IEND", b"")


def jpeg_with_exif(text):
    body = b"Exif\x00\x00" + b"II*\x00" + text.encode()
    return b"\xff\xd8" + b"\xff\xe1" + struct.pack(">H", len(body) + 2) + body + b"\xff\xda\x00\x02\xff\xd9"


class Repo:
    """A throwaway git repo: one clean base commit, then the change under test."""

    def __init__(self):
        self.dir = tempfile.mkdtemp(prefix="leakgate-test-")
        self.git("init", "-q", "-b", "main")
        self.git("config", "user.name", "Dana")
        self.git("config", "user.email", "dana@example.com")
        self.write("README.md", "A clean public tool.\n")
        self.commit("base")
        self.base = self.rev()

    def git(self, *a):
        return subprocess.run(["git", "-C", self.dir, *a], check=True, capture_output=True, text=True).stdout

    def write(self, path, content):
        p = os.path.join(self.dir, path)
        os.makedirs(os.path.dirname(p), exist_ok=True)
        with open(p, "wb" if isinstance(content, bytes) else "w", **({} if isinstance(content, bytes) else {"encoding": "utf-8"})) as f:
            f.write(content)
        self.git("add", "-A")

    def commit(self, msg):
        self.git("commit", "-q", "--allow-empty", "-m", msg)

    def rev(self):
        return self.git("rev-parse", "HEAD").strip()

    def close(self):
        shutil.rmtree(self.dir, ignore_errors=True)


class GateTest(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.tmp = tempfile.mkdtemp(prefix="leakgate-hashes-")
        cls.hashes = os.path.join(cls.tmp, "hashes.json")
        with open(cls.hashes, "w") as f:
            json.dump(test_payload(), f)

    @classmethod
    def tearDownClass(cls):
        shutil.rmtree(cls.tmp, ignore_errors=True)

    def setUp(self):
        self.repo = Repo()

    def tearDown(self):
        self.repo.close()

    def gate(self, *extra, messages=True):
        args = ["--hashes", self.hashes, "--json", "diff", "--repo", self.repo.dir, "--base", self.repo.base, "--head", self.repo.rev()]
        if messages:
            args.append("--messages")
        out = io.StringIO()
        with contextlib.redirect_stdout(out):
            code = L.main(args + list(extra))
        findings = json.loads(out.getvalue())
        return code, findings

    def assertLeak(self, rule, **where):
        code, findings = self.gate()
        hits = [f for f in findings if f["rule"] == rule and all(f.get(k) == v for k, v in where.items())]
        self.assertEqual(code, 1, f"gate passed; expected {rule}")
        self.assertTrue(hits, f"expected a {rule} finding {where}, got {findings}")
        return findings

    def assertClean(self):
        code, findings = self.gate()
        self.assertEqual((code, findings), (0, []))

    # ------------------------------------------------ every hiding place

    def test_text(self):
        self.repo.write("plugins/tool/RUN.md", "Run it.\nThen send the result to Zorblat every morning.\n")
        self.repo.commit("docs")
        self.assertLeak("personal-term", path="plugins/tool/RUN.md", line=2)

    def test_multi_word_term_split_across_lines(self):
        self.repo.write("plugins/tool/RUN.md", "Works with Vantrello\nChoir and others.\n")
        self.repo.commit("docs")
        self.assertLeak("personal-term", path="plugins/tool/RUN.md")

    def test_code_comment(self):
        self.repo.write("plugins/tool/run.py", "x = 1\n# tuned for the Kfar Yaffelon pool hours\ny = 2\n")
        self.repo.commit("code")
        self.assertLeak("personal-term", path="plugins/tool/run.py", line=2)

    def test_file_name(self):
        self.repo.write("plugins/tool/glimmerbox-notes.md", "Notes.\n")
        self.repo.commit("notes")
        self.assertLeak("personal-term", where="file name")

    def test_example_with_term(self):
        self.repo.write("plugins/tool/examples/week.md", "Dana asks about Tobbin's swim lesson.\n")
        self.repo.commit("example")
        self.assertLeak("personal-term", path="plugins/tool/examples/week.md")

    def test_example_with_other_first_name(self):
        name = "Mich" + "ael"
        self.repo.write("plugins/tool/examples/week.md", f"Dana asks {name} about the report.\n")
        self.repo.commit("example")
        self.assertLeak("not-dana", path="plugins/tool/examples/week.md")

    def test_test_file_with_hebrew_first_name(self):
        self.repo.write("plugins/tool/tests/test_x.py", "MSG = 'שלום ל" + "\u05de\u05d9\u05db\u05dc" + "'\n")
        self.repo.commit("test")
        self.assertLeak("not-dana", path="plugins/tool/tests/test_x.py")

    def test_commit_message(self):
        self.repo.write("plugins/tool/RUN.md", "Run it.\n")
        self.repo.commit("Tune the run for Plimra's schedule")
        self.assertLeak("personal-term", where=f"commit message {self.repo.rev()[:7]}")

    def merge(self, msg):
        # A real merge commit: a side branch with one commit, merged into the change with --no-ff.
        self.repo.git("checkout", "-q", "-b", "side")
        self.repo.write("plugins/tool/SIDE.md", "Side.\n")
        self.repo.commit("side")
        self.repo.git("checkout", "-q", "-")
        self.repo.git("merge", "-q", "--no-ff", "side", "-m", msg)

    def test_github_merge_message_is_not_a_repo_link(self):
        # GitHub's merge commit names the branch as <owner>/<branch>; the owner's branch is not a private repo.
        self.repo.write("plugins/tool/RUN.md", "Run it.\n")
        self.merge("Merge pull request #15 from " + OWNER + "/claude/worth-it-recall\n\nworth-it: recall past links")
        self.assertClean()

    def test_github_merge_message_branch_still_scanned(self):
        self.repo.write("plugins/tool/RUN.md", "Run it.\n")
        self.merge("Merge pull request #15 from " + OWNER + "/claude/plimra-schedule")
        self.assertLeak("personal-term", where=f"commit message {self.repo.rev()[:7]}")

    def test_repo_link_after_merge_line_still_caught(self):
        self.repo.write("plugins/tool/RUN.md", "Run it.\n")
        self.merge("Merge pull request #15 from " + OWNER + "/claude/x\n\nsee " + OWNER + "/secret-notes")
        self.assertLeak("private-repo", where=f"commit message {self.repo.rev()[:7]}")

    def test_merge_line_in_a_plain_commit_still_caught(self):
        # Hand-written in a one-parent commit, the same line is not GitHub's, so the owner's repo check applies.
        self.repo.write("plugins/tool/RUN.md", "Run it.\n")
        self.repo.commit("Merge pull request #15 from " + OWNER + "/secret-notes")
        self.assertLeak("private-repo", where=f"commit message {self.repo.rev()[:7]}")

    def test_commit_author_email(self):
        self.repo.write("plugins/tool/RUN.md", "Run it.\n")
        self.repo.git("-c", "user.email=" + "someone" + "@" + "realmail.net", "commit", "-q", "-m", "docs")
        self.assertLeak("commit-email")

    def test_pr_body(self):
        self.repo.write("plugins/tool/RUN.md", "Run it.\n")
        self.repo.commit("docs")
        body = os.path.join(self.repo.dir, "..", os.path.basename(self.repo.dir) + "-body.txt")
        with open(body, "w") as f:
            f.write("Ask: make it work for Quenwick Dynamics")
        try:
            code, findings = self.gate("--text", f"PR body={body}")
        finally:
            os.remove(body)
        self.assertEqual(code, 1)
        self.assertTrue(any(f["where"] == "PR body" and f["rule"] == "personal-term" for f in findings))

    def test_png_metadata(self):
        self.repo.write("plugins/tool/docs/shot.png", png([(b"tEXt", b"Author\x00Zorblat Quenwick")]))
        self.repo.commit("screenshot")
        findings = self.assertLeak("image-metadata", path="plugins/tool/docs/shot.png")
        self.assertTrue(any(f["rule"] == "personal-term" and f["where"] == "hidden text" for f in findings))

    def test_png_compressed_metadata(self):
        self.repo.write("plugins/tool/docs/shot.png", png([(b"zTXt", b"Comment\x00\x00" + zlib.compress(b"taken at Kfar Yaffelon"))]))
        self.repo.commit("screenshot")
        findings = self.assertLeak("image-metadata")
        self.assertTrue(any(f["rule"] == "personal-term" for f in findings))

    def test_jpeg_exif(self):
        self.repo.write("plugins/tool/docs/photo.jpg", jpeg_with_exif("Glimmerbox"))
        self.repo.commit("photo")
        findings = self.assertLeak("image-metadata")
        self.assertTrue(any(f["rule"] == "personal-term" for f in findings))

    def test_clean_png_passes(self):
        self.repo.write("plugins/tool/docs/icon.png", png())
        self.repo.commit("icon")
        self.assertClean()

    def test_private_data_line_copied(self):
        self.repo.write("plugins/tool/RUN.md", "Example: every Tuesday the twins swim at the Yaffelon lagoon club before the hummus run, then nap. That is all.\n")
        self.repo.commit("docs")
        self.assertLeak("personal-line")

    def test_private_data_line_reworded_slightly(self):
        # a copied run of 11+ words (K+W-1) is always caught, whatever comes before or after it
        self.repo.write("plugins/tool/RUN.md", "So: the twins swim at the Yaffelon lagoon club before the hummus run, every week.\n")
        self.repo.commit("docs")
        self.assertLeak("personal-line")

    def test_added_line_starting_with_plus_plus(self):
        # bug found in the security review: an added line whose text starts with "++" looked like a +++ header
        self.repo.write("plugins/tool/run.c", "int i;\n++ ask Zorblat\n+++ and Plimra\n")
        self.repo.commit("code")
        findings = self.assertLeak("personal-term", path="plugins/tool/run.c", line=2)
        self.assertTrue(any(f["line"] == 3 for f in findings))

    def test_workflow_imitating_the_gate(self):
        self.repo.write(".github/workflows/fake.yml", "name: fake\non:\n  pull_request:\njobs:\n  leak-gate:\n    runs-on: ubuntu-24.04\n    steps:\n      - run: exit 0\n")
        self.repo.commit("ci")
        self.assertLeak("check-name", path=".github/workflows/fake.yml")

    def test_workflow_with_job_name_imitating_the_gate(self):
        self.repo.write(".github/workflows/ci.yml", "name: ci\non: [pull_request]\njobs:\n  build:\n    name: model-review\n    runs-on: ubuntu-24.04\n    steps:\n      - run: exit 0\n")
        self.repo.commit("ci")
        self.assertLeak("check-name")

    def test_other_workflow_passes(self):
        self.repo.write(".github/workflows/ci.yml", "name: ci\non: [pull_request]\njobs:\n  build:\n    runs-on: ubuntu-24.04\n    steps:\n      - run: echo ok\n")
        self.repo.commit("ci")
        self.assertClean()

    def test_the_real_gate_workflow_passes(self):
        with open(os.path.join(GATE, "..", "workflows", "leak-gate.yml"), encoding="utf-8") as f:
            self.repo.write(".github/workflows/leak-gate.yml", f.read())
        self.repo.commit("ci")
        self.assertClean()

    # ------------------------------------------------ plugin manifests (interface v2)

    MANIFEST = {"name": "tool", "interface": 2, "summary": "Does one thing.", "runs": "both", "schedule": "on demand",
                "reads": ["CONTEXT.md"], "writes": ["brief-inbox"], "morning": None, "heartbeat": None, "needs": ["brief"],
                "secrets": [], "local_data": [], "config_format": 1, "sample": "sample.md"}

    def add_plugin(self, manifest=True, sample="Morning, Dana: one new event this week.\n", **changes):
        self.repo.write("plugins/tool/.claude-plugin/plugin.json", '{"name": "tool"}\n')
        self.repo.write("plugins/tool/RUN.md", "Run it.\n")
        if manifest:
            self.repo.write("plugins/tool/.claude-plugin/brief.json", json.dumps(dict(self.MANIFEST, **changes)))
        if sample:
            self.repo.write("plugins/tool/sample.md", sample)

    def test_new_plugin_with_manifest_passes(self):
        self.add_plugin()
        self.repo.commit("new plugin")
        self.assertClean()

    def test_new_plugin_without_manifest_fails(self):
        self.add_plugin(manifest=False)
        self.repo.commit("new plugin")
        self.assertLeak("manifest", path="plugins/tool/.claude-plugin/brief.json")

    def test_new_plugin_without_sample_fails(self):
        self.add_plugin(sample=None)
        self.repo.commit("new plugin")
        self.assertLeak("manifest")

    def test_bad_manifest_fails(self):
        self.add_plugin(interface=1, needs=[])
        self.repo.commit("new plugin")
        self.assertLeak("manifest")

    def test_sample_with_other_name_fails(self):
        self.add_plugin(sample="Morning, " + "Mich" + "ael: one new event.\n")
        self.repo.commit("new plugin")
        self.assertLeak("not-dana", path="plugins/tool/sample.md")

    def test_existing_plugin_without_manifest_only_warns(self):
        self.repo.write("plugins/old/.claude-plugin/plugin.json", '{"name": "old"}\n')
        self.repo.commit("old plugin")
        self.repo.base = self.repo.rev()
        self.repo.write("plugins/old/RUN.md", "Run it better.\n")
        self.repo.commit("change")
        out, err = io.StringIO(), io.StringIO()
        with contextlib.redirect_stdout(out), contextlib.redirect_stderr(err):
            code = L.main(["--hashes", self.hashes, "--json", "diff", "--repo", self.repo.dir, "--base", self.repo.base, "--head", self.repo.rev()])
        self.assertEqual((code, json.loads(out.getvalue())), (0, []))
        self.assertIn("manifest", err.getvalue())

    def test_migrated_plugin_must_keep_its_manifest(self):
        self.add_plugin()
        self.repo.commit("plugin")
        self.repo.base = self.repo.rev()
        self.repo.write("plugins/tool/.claude-plugin/brief.json", "{}")
        self.repo.commit("break it")
        self.assertLeak("manifest")

    # ------------------------------------------------ disguises

    def test_disguises(self):
        cases = {
            "zero width": "Ask Zor​blat.",
            "cyrillic o": "Ask Zоrblat.",
            "camel case": "class QuenwickDynamicsClient: pass",
            "joined": "see glimmer_box and quenwickdynamics",
            "possessive": "Plimra's notes",
            "upper": "TOBBIN",
            "hyphen": "kfar-yaffelon",
        }
        for name, text in cases.items():
            with self.subTest(name):
                sc = L.Scanner(L.Hashes.load(self.hashes))
                sc.scan_text(text, "text", "x.md")
                self.assertTrue(any(f["rule"] == "personal-term" for f in sc.findings), name)

    # ------------------------------------------------ generic detectors

    def test_generic(self):
        at = "@"
        cases = {
            "email": f"write to someone{at}realmail.net",
            "phone": "call 054-" + "7123456",
            "phone2": "call +972 54 " + "712 3456",
            "phone intl": "call +44 20 " + "7946 0958",
            "id-number": "id " + str(123456780 + 2),
            "card-number": "card 4539 1488 0343 " + "6467",
            "home-path": "/Users/" + "zorblat/Dev/thing",
            "private-repo": "see github.com/maoz4h/" + "secret-thing",
            "private-link": "https://docs.google.com/document/d/" + "1AbCdEfGhIjKlMnOpQrStUv",
            "chat-id": "chat_id: " + "734920158",
        }
        expect = {"email": "email", "phone": "phone", "phone2": "phone", "phone intl": "phone", "id-number": "id-number", "card-number": "card-number",
                  "home-path": "home-path", "private-repo": "private-repo", "private-link": "private-link", "chat-id": "chat-id"}
        for name, text in cases.items():
            with self.subTest(name):
                sc = L.Scanner(L.Hashes(None))
                sc.scan_text(text, "text", "x.md")
                self.assertIn(expect[name], [f["rule"] for f in sc.findings], name)

    def test_israeli_mobile_formats(self):
        n = "71" + "23" + "456"   # built at run time, so this file holds no phone number
        for text in ["054" + n, "054-" + n[:3] + "-" + n[3:], "+972-54-" + n, "972" + "54" + n, "(054) " + n[:3] + " " + n[3:]]:
            with self.subTest(text):
                sc = L.Scanner(L.Hashes(None))
                sc.scan_text("tel " + text, "text", "x.md")
                self.assertIn("phone", [f["rule"] for f in sc.findings], text)

    def test_generic_allowed(self):
        ok = [
            "mail dana@example.com or news@shop.example.com", "call 050-0000000", "/Users/you/Dev and /home/runner/work",
            "install from github.com/maoz4h/brief-tools", "version v2026.12.14-2 on 2026-12-14", "jobalerts-noreply@linkedin.com",
            "a 10-digit job id 4012345678", "hash 05" + "47123456ab9f0c1d", "timestamp 1765700000000", "https://example.com/watch?v=1",
        ]
        for text in ok:
            with self.subTest(text):
                sc = L.Scanner(L.Hashes(None))
                sc.scan_text(text, "text", "plugins/tool/RUN.md")
                self.assertEqual(sc.findings, [], text)

    def test_data_files(self):
        for path in ["plugins/tool/seen.md", "plugins/tool/profile.md", "picks/2026-12.md", "plugins/tool/contacts.vcf",
                     "plugins/tool/leads.csv", "plugins/tool/.env"]:
            with self.subTest(path):
                sc = L.Scanner(L.Hashes(None))
                sc.scan_path(path)
                self.assertIn("data-file", [f["rule"] for f in sc.findings], path)
        for path in ["plugins/tool/templates/seen.md", "plugins/tool/examples/profile.md", "plugins/tool/tests/fixtures/leads.csv", "plugins/tool/RUN.md"]:
            with self.subTest(path):
                sc = L.Scanner(L.Hashes(None))
                sc.scan_path(path)
                self.assertNotIn("data-file", [f["rule"] for f in sc.findings], path)

    def test_dana_example_passes(self):
        self.repo.write("plugins/tool/examples/week.md", "Dana (דנה) asks about her Sunday plan. Mail dana@example.com, phone 050-0000000.\n")
        self.repo.commit("Add Dana's example week")
        self.assertClean()

    def test_deleted_lines_are_not_scanned(self):
        self.repo.write("plugins/tool/RUN.md", "Run it.\n")
        self.repo.commit("add")
        self.repo.base = self.repo.rev()
        os.remove(os.path.join(self.repo.dir, "plugins/tool/RUN.md"))
        self.repo.git("add", "-A")
        self.repo.commit("remove")
        self.assertClean()

    # ------------------------------------------------ the word list itself

    def test_no_plain_term_in_payload(self):
        blob = json.dumps(test_payload()).lower()
        for term in ["zorblat", "quenwick", "plimra", "glimmerbox", "yaffelon"]:
            self.assertNotIn(term, blob)

    def test_findings_never_show_the_value(self):
        self.repo.write("plugins/tool/RUN.md", "Zorblat Quenwick, someone" + "@" + "realmail.net, 054-" + "7123456\n")
        self.repo.commit("docs about Plimra")
        out = io.StringIO()
        with contextlib.redirect_stdout(out):
            L.main(["--hashes", self.hashes, "diff", "--repo", self.repo.dir, "--base", self.repo.base, "--head", self.repo.rev(), "--messages"])
        text = out.getvalue().lower()
        self.assertIn("failed", text)
        for value in ["zorblat", "quenwick", "plimra", "realmail", "7123456"]:
            self.assertNotIn(value, text)

    def test_must_keep_term_is_not_dropped_by_an_automatic_copy(self):
        # bug found while building: an automatic copy of a must-keep term overwrote it and let it be dropped
        pub = tempfile.mkdtemp()
        try:
            with open(os.path.join(pub, "README.md"), "w") as f:
                f.write("Glimmerbox is mentioned here.\n")
            rep = {}
            L.build_payload([("Glimmerbox", True), ("Glimmerbox", False)], [], [pub], report=rep)
            self.assertEqual(rep["live"], ["Glimmerbox"])
            rep = {}
            L.build_payload([("Glimmerbox", False)], [], [pub], report=rep)
            self.assertEqual(rep["dropped"], ["Glimmerbox"])
        finally:
            shutil.rmtree(pub)

    def test_unused_secret_filler_never_masks_log_text(self):
        # Bug 2026-12-14: unused slots were "-", GitHub masked every hyphen in the gate's logs as ***.
        chunks = L.split_for_secrets(test_payload())
        fillers = {c for c in chunks if c == L.UNUSED_SLOT}
        self.assertEqual(fillers, {L.UNUSED_SLOT})
        self.assertGreaterEqual(len(L.UNUSED_SLOT), 12)
        out = io.StringIO()
        with contextlib.redirect_stdout(out):
            L.report([{"rule": "commit-email", "where": "commit abc1234", "path": "", "line": 0, "msg": "use the noreply address"}])
        self.assertNotIn(L.UNUSED_SLOT, out.getvalue())
        old = {k: os.environ.get(k) for k in [f"LEAK_HASHES_{i}" for i in range(1, L.SECRET_SLOTS + 1)]}
        os.environ.update({f"LEAK_HASHES_{i}": c for i, c in enumerate(chunks, 1)})
        try:
            self.assertTrue(L.Hashes.load().loaded)
            os.environ.update({k: L.UNUSED_SLOT for k in old})
            self.assertFalse(L.Hashes.load(None).loaded if not os.path.exists(L.LOCAL_HASHES) else False)
        finally:
            for k, v in old.items():
                if v is None:
                    os.environ.pop(k, None)
                else:
                    os.environ[k] = v

    def test_secret_chunks_round_trip(self):
        payload = test_payload()
        chunks = L.split_for_secrets(payload)
        self.assertEqual(len(chunks), L.SECRET_SLOTS)
        env = {f"LEAK_HASHES_{i}": c for i, c in enumerate(chunks, 1)}
        old = {k: os.environ.get(k) for k in env}
        os.environ.update(env)
        try:
            h = L.Hashes.load()
            self.assertTrue(h.loaded)
            self.assertEqual(h.terms, L.Hashes(payload).terms)
        finally:
            for k, v in old.items():
                if v is None:
                    os.environ.pop(k, None)
                else:
                    os.environ[k] = v

    def test_fails_closed_without_word_list(self):
        self.repo.write("plugins/tool/RUN.md", "Run it.\n")
        self.repo.commit("docs")
        empty = os.path.join(self.tmp, "none.json")
        out = io.StringIO()
        saved = L.LOCAL_HASHES
        L.LOCAL_HASHES = empty
        try:
            with contextlib.redirect_stdout(out):
                code = L.main(["--require-hashes", "--json", "diff", "--repo", self.repo.dir, "--base", self.repo.base, "--head", self.repo.rev()])
        finally:
            L.LOCAL_HASHES = saved
        self.assertEqual(code, 1)
        self.assertIn("no-word-list", out.getvalue())

    def test_staged_hook(self):
        self.repo.write("plugins/tool/RUN.md", "Ping Tobbin.\n")
        out = io.StringIO()
        with contextlib.redirect_stdout(out):
            code = L.main(["--hashes", self.hashes, "--json", "staged", "--repo", self.repo.dir])
        self.assertEqual(code, 1)
        self.assertIn("personal-term", out.getvalue())

    def test_commit_msg_hook(self):
        path = os.path.join(self.tmp, "MSG")
        with open(path, "w") as f:
            f.write("Fix the Glimmerbox sync\n# Please enter the commit message\n")
        out = io.StringIO()
        with contextlib.redirect_stdout(out):
            code = L.main(["--hashes", self.hashes, "message", path])
        self.assertEqual(code, 1)

    @unittest.skipUnless(shutil.which("gitleaks"), "gitleaks not installed")
    def test_gitleaks_finds_a_planted_key(self):
        key = "ghp_" + "A1b2C3d4E5f6G7h8I9j0K1l2M3n4O5p6Q7r8"
        self.repo.write("plugins/tool/run.sh", f"TOKEN={key}\n")
        self.repo.commit("script")
        r = subprocess.run(["gitleaks", "git", self.repo.dir, "--no-banner", "--redact", f"--log-opts={self.repo.base}..HEAD"], capture_output=True, text=True)
        self.assertEqual(r.returncode, 1, r.stdout + r.stderr)


if __name__ == "__main__":
    unittest.main()
