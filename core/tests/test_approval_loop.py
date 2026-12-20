"""End-to-end closed approval loop: ask -> pending approval -> approve -> retry allowed."""

import contextlib
import io
import json
import os
import re
import subprocess
import sys
import tempfile
import threading
import unittest
import urllib.request

ROOT = os.path.dirname(os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
HOOK = os.path.join(ROOT, "adapters", "claude_code_hook.py")
SERVER_DIR = os.path.join(ROOT, "server")
for _p in (os.path.join(ROOT, "core"), SERVER_DIR):
    if _p not in sys.path:
        sys.path.insert(0, _p)

from app import make_server  # noqa: E402
from toolgate_core import cli  # noqa: E402

SEED_POLICY = os.path.join(SERVER_DIR, "seed_policy.yaml")
APR_RE = re.compile(r"apr_[0-9a-f]{12}")


class ApprovalLoopTest(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.state = os.path.join(self.tmp.name, "state")
        os.makedirs(self.state)
        self.srv = make_server("127.0.0.1", 0, os.path.join(self.tmp.name, "t.db"), SEED_POLICY)
        self.thread = threading.Thread(target=self.srv.serve_forever, daemon=True)
        self.thread.start()
        self.base = "http://127.0.0.1:%d" % self.srv.server_address[1]
        self.env = dict(os.environ, TOOLGATE_DB=os.path.join(self.tmp.name, "none.db"))
        self.env.pop("TOOLGATE_TOKEN", None)

    def tearDown(self):
        self.srv.shutdown()
        self.srv.server_close()
        self.tmp.cleanup()

    # -- helpers ---------------------------------------------------------

    def _hook(self, command: str):
        payload = {"tool_name": "Bash", "tool_input": {"command": command}, "session_id": "s1"}
        proc = subprocess.run(
            [sys.executable, HOOK, "--file", SEED_POLICY, "--server", self.base, "--state-dir", self.state],
            input=json.dumps(payload), capture_output=True, text=True, env=self.env, timeout=30,
        )
        out = json.loads(proc.stdout)["hookSpecificOutput"]
        return out["permissionDecision"], out["permissionDecisionReason"]

    def _decide(self, approval_id: str, action: str, by: str = "alice@acme.test"):
        body = json.dumps({"action": action, "by": by}).encode("utf-8")
        req = urllib.request.Request(
            self.base + "/api/approvals/%s/decide" % approval_id, data=body,
            headers={"Content-Type": "application/json"}, method="POST",
        )
        with urllib.request.urlopen(req, timeout=5) as resp:
            return json.loads(resp.read().decode("utf-8"))

    def _last_event(self):
        with open(os.path.join(self.state, "events.jsonl"), encoding="utf-8") as fh:
            return json.loads(fh.read().strip().splitlines()[-1])

    # -- tests -----------------------------------------------------------

    def test_ask_denies_with_pending_id_then_approve_once_allows_then_consumed(self):
        dec, reason = self._hook("git push origin main")
        self.assertEqual(dec, "deny")
        self.assertIn("approval required", reason)
        match = APR_RE.search(reason)
        self.assertIsNotNone(match, reason)
        apr1 = match.group(0)
        self.assertEqual(self._last_event()["decision"], "ask")
        self.assertEqual(self._last_event()["approval_status"], "pending")

        # retrying before approval stays blocked (ask again -> new pending approval)
        dec2, reason2 = self._hook("git push origin main")
        self.assertEqual(dec2, "deny")
        apr2 = APR_RE.search(reason2).group(0)
        self.assertNotEqual(apr2, apr1)

        # approve the first one -> the exact call passes with rule approval:apr1
        res = self._decide(apr1, "approve_once")
        self.assertEqual(res["approval"]["status"], "approved")
        self.assertEqual(res["approval"]["action"], "approve_once")

        dec3, reason3 = self._hook("git push origin main")
        self.assertEqual(dec3, "allow")
        self.assertIn("approval:%s" % apr1, reason3)
        last = self._last_event()
        self.assertEqual(last["rule"], "approval:%s" % apr1)
        self.assertEqual(last["meta"]["approval_id"], apr1)
        self.assertEqual(last["meta"]["original_rule"], "ask:bash(git push *)")

        # approve_once is single use: the next identical call is ask again
        dec4, reason4 = self._hook("git push origin main")
        self.assertEqual(dec4, "deny")
        self.assertIn("approval required", reason4)

    def test_approve_1h_is_reusable_and_only_matches_the_exact_call(self):
        _, reason = self._hook("git push origin main")
        apr = APR_RE.search(reason).group(0)
        self._decide(apr, "approve_1h")

        for _ in range(3):
            dec, why = self._hook("git push origin main")
            self.assertEqual(dec, "allow")
            self.assertIn("approval:%s" % apr, why)

        # a different command with the same rule is NOT covered by the grant
        dec, why = self._hook("git push origin dev")
        self.assertEqual(dec, "deny")
        self.assertIn("approval required", why)

    def test_wrap_ask_then_cli_approve_then_runs(self):
        base_argv = ["wrap", "--file", SEED_POLICY, "--agent", "claude-code",
                     "--server", self.base, "--state-dir", self.state, "--", "git", "push", "origin", "main"]
        err = io.StringIO()
        with contextlib.redirect_stderr(err), mock_env(self.env):
            code = cli.main(base_argv)
        self.assertEqual(code, 10)
        match = APR_RE.search(err.getvalue())
        self.assertIsNotNone(match, err.getvalue())
        apr = match.group(0)

        out = io.StringIO()
        with contextlib.redirect_stdout(out), mock_env(self.env):
            code = cli.main(["approve", apr, "--action", "once", "--server", self.base,
                             "--state-dir", self.state, "--by", "alice@acme.test"])
        self.assertEqual(code, 0)
        self.assertIn("approved", out.getvalue())

        err = io.StringIO()
        with contextlib.redirect_stderr(err), mock_env(self.env):
            code = cli.main(base_argv)
        # the gate allowed it and ran `git push origin main` (no remote here -> git exits non-zero, not 10/13)
        self.assertNotIn(code, (10, 13))


def mock_env(env):
    from unittest import mock
    return mock.patch.dict(os.environ, env)


if __name__ == "__main__":
    unittest.main()
