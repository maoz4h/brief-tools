"""The model review fails closed: no key, an API error, a refusal, a cut-off or unreadable answer all fail.
A stub stands in for the Claude client, so these tests need no key and no network."""
import contextlib
import io
import json
import os
import sys
import types
import unittest
from unittest import mock

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, os.path.dirname(HERE))
import model_review as M  # noqa: E402


class FakeAPIError(Exception):
    pass


def fake_anthropic(reply=None, stop="end_turn", error=None):
    def create(**kw):
        if error:
            raise error
        block = types.SimpleNamespace(type="text", text=reply)
        return types.SimpleNamespace(stop_reason=stop, content=[block])

    client = types.SimpleNamespace(beta=types.SimpleNamespace(messages=types.SimpleNamespace(create=create)))
    return types.SimpleNamespace(Anthropic=lambda: client, APIError=FakeAPIError)


class ModelReviewTest(unittest.TestCase):
    def run_review(self, mod, key="test-key"):
        env = {"ANTHROPIC_API_KEY": key} if key else {}
        out = io.StringIO()
        with mock.patch.dict(os.environ, env, clear=False), mock.patch.dict(sys.modules, {"anthropic": mod}), \
                mock.patch.object(M, "collect", lambda *a: [("files", "M\tREADME.md")]), contextlib.redirect_stdout(out):
            if not key:
                os.environ.pop("ANTHROPIC_API_KEY", None)
            code = M.main(["--base", "a" * 40, "--head", "b" * 40])
        return code, out.getvalue()

    def test_pass(self):
        code, out = self.run_review(fake_anthropic(json.dumps({"verdict": "pass", "findings": []})))
        self.assertEqual(code, 0, out)

    def test_finding_fails(self):
        reply = {"verdict": "fail", "findings": [{"file": "plugins/x/RUN.md", "line": 3, "kind": "child's school", "why": "names one child's school"}]}
        code, out = self.run_review(fake_anthropic(json.dumps(reply)))
        self.assertEqual(code, 1)
        self.assertIn("::error file=plugins/x/RUN.md,line=3", out)

    def test_no_key_fails_closed(self):
        code, out = self.run_review(fake_anthropic("{}"), key=None)
        self.assertEqual(code, 1)
        self.assertIn("Failing closed", out)

    def test_api_error_fails_closed(self):
        code, _ = self.run_review(fake_anthropic(error=FakeAPIError("down")))
        self.assertEqual(code, 1)

    def test_refusal_fails_closed(self):
        code, _ = self.run_review(fake_anthropic(json.dumps({"verdict": "pass", "findings": []}), stop="refusal"))
        self.assertEqual(code, 1)

    def test_cut_off_fails_closed(self):
        code, _ = self.run_review(fake_anthropic('{"verdict": "pa', stop="max_tokens"))
        self.assertEqual(code, 1)

    def test_unreadable_answer_fails_closed(self):
        code, _ = self.run_review(fake_anthropic("looks fine to me"))
        self.assertEqual(code, 1)

    def test_long_change_is_split_not_cut(self):
        parts = M.split_long([("big.md", "x" * (M.MAX_CHARS * 2 + 5))])
        self.assertEqual(sum(len(t) for _, t in parts), M.MAX_CHARS * 2 + 5)
        self.assertTrue(all(len(t) <= M.MAX_CHARS for _, t in parts))
        self.assertEqual(len(list(M.batches(parts))), 3)


if __name__ == "__main__":
    unittest.main()
