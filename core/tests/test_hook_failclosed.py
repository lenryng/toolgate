"""Fail-closed + team-mode tests for adapters/claude_code_hook.py."""

import json
import os
import subprocess
import sys
import tempfile
import threading
import unittest

ROOT = os.path.dirname(os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
HOOK = os.path.join(ROOT, "adapters", "claude_code_hook.py")
SERVER_DIR = os.path.join(ROOT, "server")
for _p in (os.path.join(ROOT, "core"), SERVER_DIR):
    if _p not in sys.path:
        sys.path.insert(0, _p)

from app import make_server  # noqa: E402

SEED_POLICY = os.path.join(SERVER_DIR, "seed_policy.yaml")


def run_hook(args, payload, env=None):
    proc = subprocess.run(
        [sys.executable, HOOK] + args,
        input=json.dumps(payload), capture_output=True, text=True,
        env=env, timeout=30,
    )
    out = json.loads(proc.stdout)["hookSpecificOutput"]
    return out["permissionDecision"], out["permissionDecisionReason"]


class FailClosedTest(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.state = os.path.join(self.tmp.name, "state")
        os.makedirs(self.state)
        self.env = dict(os.environ, TOOLGATE_DB=os.path.join(self.tmp.name, "none.db"))
        self.env.pop("TOOLGATE_TOKEN", None)
        self.payload = {"tool_name": "Bash", "tool_input": {"command": "npm test"}}

    def tearDown(self):
        self.tmp.cleanup()

    def test_missing_policy_denies(self):
        dec, reason = run_hook(["--file", os.path.join(self.tmp.name, "missing.yaml"),
                                "--no-ship", "--state-dir", self.state], self.payload, env=self.env)
        self.assertEqual(dec, "deny")
        self.assertIn("policy not found", reason)
        self.assertIn("failing closed", reason)

    def test_invalid_yaml_policy_denies(self):
        bad = os.path.join(self.tmp.name, "bad.yaml")
        with open(bad, "w", encoding="utf-8") as fh:
            fh.write("schema_version: 1\nagents: [not a mapping\n")
        dec, reason = run_hook(["--file", bad, "--no-ship", "--state-dir", self.state], self.payload, env=self.env)
        self.assertEqual(dec, "deny")
        self.assertIn("failing closed", reason)

    def test_fail_open_policy_still_allows_normal_calls(self):
        dec, reason = run_hook(["--file", SEED_POLICY, "--no-ship", "--state-dir", self.state],
                               self.payload, env=self.env)
        self.assertEqual(dec, "allow")
        self.assertIn("allow:bash(npm *)", reason)

    def test_unmapped_tool_still_defers_to_claude_code(self):
        dec, reason = run_hook(["--file", SEED_POLICY, "--no-ship", "--state-dir", self.state],
                               {"tool_name": "WebFetch", "tool_input": {"url": "https://x"}}, env=self.env)
        self.assertEqual(dec, "ask")
        self.assertIn("no mapping", reason)


class TeamModeTest(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.state = os.path.join(self.tmp.name, "state")
        os.makedirs(self.state)
        self.db = os.path.join(self.tmp.name, "t.db")
        self.token = "s3cret-token"
        self.srv = make_server("127.0.0.1", 0, self.db, SEED_POLICY, token=self.token)
        self.thread = threading.Thread(target=self.srv.serve_forever, daemon=True)
        self.thread.start()
        self.base = "http://127.0.0.1:%d" % self.srv.server_address[1]
        self.env = dict(os.environ, TOOLGATE_DB=os.path.join(self.tmp.name, "none.db"))
        self.env.pop("TOOLGATE_TOKEN", None)
        self.payload = {"tool_name": "Bash", "tool_input": {"command": "npm test"}}

    def tearDown(self):
        self.srv.shutdown()
        self.srv.server_close()
        self.tmp.cleanup()

    def test_from_server_pulls_policy_and_caches_it(self):
        tok_file = os.path.join(self.state, "token")
        with open(tok_file, "w", encoding="utf-8") as fh:
            fh.write(self.token + "\n")
        args = ["--from-server", "--server", self.base, "--state-dir", self.state]
        dec, reason = run_hook(args, self.payload, env=self.env)
        self.assertEqual(dec, "allow")
        self.assertTrue(os.path.isfile(os.path.join(self.state, "policy.cache.yaml")))

        # server goes away -> cached policy is still used (events just don't ship)
        self.srv.shutdown()
        self.srv.server_close()
        dec, reason = run_hook(args, self.payload, env=self.env)
        self.assertEqual(dec, "allow")
        with open(os.path.join(self.state, "events.jsonl"), encoding="utf-8") as fh:
            last = json.loads(fh.read().strip().splitlines()[-1])
        self.assertEqual(last["meta"]["policy_source"], "cache")

    def test_from_server_without_cache_or_token_denies(self):
        dec, reason = run_hook(["--from-server", "--server", self.base, "--state-dir", self.state],
                               self.payload, env=self.env)
        self.assertEqual(dec, "deny")
        self.assertIn("failing closed", reason)

    def test_wrong_token_on_server_denies(self):
        os.makedirs(self.state, exist_ok=True)
        with open(os.path.join(self.state, "token"), "w", encoding="utf-8") as fh:
            fh.write("wrong-token\n")
        dec, reason = run_hook(["--from-server", "--server", self.base, "--state-dir", self.state],
                               self.payload, env=self.env)
        self.assertEqual(dec, "deny")
        self.assertIn("failing closed", reason)


if __name__ == "__main__":
    unittest.main()
