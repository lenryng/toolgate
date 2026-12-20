"""Tests for toolgate_core.limits — paused state + daily call budget enforced by the gate."""

import contextlib
import datetime
import io
import json
import os
import sqlite3
import subprocess
import sys
import tempfile
import unittest
from unittest import mock

from toolgate_core import cli
from toolgate_core.audit import new_event
from toolgate_core.limits import count_calls_today, enforce_limits, is_paused
from toolgate_core.policy import DEFAULT_POLICY_YAML, load_policy, policy_version

ROOT = os.path.dirname(os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
HOOK = os.path.join(ROOT, "adapters", "claude_code_hook.py")


def tight_policy(cap: int) -> str:
    return DEFAULT_POLICY_YAML.replace("max_calls_per_day: 5000", "max_calls_per_day: %d" % cap)


class LimitsTest(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.state = os.path.join(self.tmp.name, "state")
        os.makedirs(self.state)
        self.doc = load_policy(tight_policy(2))
        self.version = policy_version(self.doc)
        self.missing_db = os.path.join(self.tmp.name, "missing.db")

    def tearDown(self):
        self.tmp.cleanup()

    def _append(self, agent="claude-code", decision="allow", rule="allow:read_file", ts="2026-12-18T08:00:00.000Z"):
        event = new_event("acme", agent, "read_file", "src/x.py", decision, rule, self.version)
        event["ts"] = ts
        with open(os.path.join(self.state, "events.jsonl"), "a", encoding="utf-8") as fh:
            fh.write(json.dumps(event) + "\n")

    def test_count_calls_today_filters_agent_date_and_limit_rules(self):
        now = datetime.datetime(2026, 12, 18, 12, 0, tzinfo=datetime.timezone.utc)
        self._append(ts="2026-12-18T08:00:00.000Z")
        self._append(ts="2026-12-18T09:00:00.000Z")
        self._append(ts="2026-12-17T23:59:00.000Z")  # yesterday
        self._append(agent="opencode", ts="2026-12-18T09:30:00.000Z")
        self._append(rule="limit:max_calls_per_day", decision="deny", ts="2026-12-18T10:00:00.000Z")
        self.assertEqual(count_calls_today(self.state, "claude-code", now=now), 2)
        self.assertEqual(count_calls_today(self.state, "opencode", now=now), 1)
        self.assertEqual(count_calls_today(os.path.join(self.tmp.name, "nope"), "claude-code", now=now), 0)

    def test_enforce_limits_under_and_over_budget(self):
        now = datetime.datetime(2026, 12, 18, 12, 0, tzinfo=datetime.timezone.utc)
        self.assertIsNone(enforce_limits(self.doc, "claude-code", self.state, now=now, db_path=self.missing_db))
        self._append(ts="2026-12-18T08:00:00.000Z")
        self.assertIsNone(enforce_limits(self.doc, "claude-code", self.state, now=now, db_path=self.missing_db))
        self._append(ts="2026-12-18T09:00:00.000Z")
        res = enforce_limits(self.doc, "claude-code", self.state, now=now, db_path=self.missing_db)
        self.assertEqual(res["decision"], "deny")
        self.assertEqual(res["rule"], "limit:max_calls_per_day")
        self.assertEqual(res["policy_version"], self.version)
        # opencode has its own (3000) cap, unaffected by claude-code's usage
        self.assertIsNone(enforce_limits(self.doc, "opencode", self.state, now=now, db_path=self.missing_db))

    def test_paused_agent_is_denied(self):
        db = os.path.join(self.tmp.name, "t.db")
        con = sqlite3.connect(db)
        con.execute("CREATE TABLE agents_state (name TEXT PRIMARY KEY, paused INTEGER DEFAULT 0)")
        con.execute("INSERT INTO agents_state (name, paused) VALUES ('claude-code', 1)")
        con.commit()
        con.close()
        self.assertTrue(is_paused("claude-code", db_path=db))
        res = enforce_limits(self.doc, "claude-code", self.state, db_path=db)
        self.assertEqual(res["rule"], "limit:paused")
        self.assertIsNone(enforce_limits(self.doc, "opencode", self.state, db_path=db))
        self.assertFalse(is_paused("claude-code", db_path=self.missing_db))

    def test_cli_check_stops_at_daily_budget(self):
        policy_file = os.path.join(self.tmp.name, "p.yaml")
        with open(policy_file, "w", encoding="utf-8") as fh:
            fh.write(tight_policy(2))
        argv = ["check", "--file", policy_file, "--state-dir", self.state, "--no-ship",
                "--agent", "claude-code", "--tool", "read_file", "--arg", "src/a.py"]
        codes = []
        events = []
        with mock.patch.dict(os.environ, {"TOOLGATE_DB": self.missing_db}):
            for _ in range(3):
                out = io.StringIO()
                with contextlib.redirect_stdout(out):
                    codes.append(cli.main(argv))
                events.append(json.loads(out.getvalue().strip().splitlines()[-1]))
        self.assertEqual(codes, [0, 0, 13])
        self.assertEqual(events[0]["decision"], "allow")
        self.assertEqual(events[2]["decision"], "deny")
        self.assertEqual(events[2]["rule"], "limit:max_calls_per_day")

    def test_hook_stops_at_daily_budget(self):
        policy_file = os.path.join(self.tmp.name, "p.yaml")
        with open(policy_file, "w", encoding="utf-8") as fh:
            fh.write(tight_policy(1))
        payload = json.dumps({"tool_name": "Bash", "tool_input": {"command": "npm test"}})
        env = dict(os.environ, TOOLGATE_DB=self.missing_db)
        cmd = [sys.executable, HOOK, "--file", policy_file, "--no-ship", "--state-dir", self.state]

        first = subprocess.run(cmd, input=payload, capture_output=True, text=True, env=env, timeout=30)
        self.assertEqual(first.returncode, 0)
        self.assertEqual(json.loads(first.stdout)["hookSpecificOutput"]["permissionDecision"], "allow")

        second = subprocess.run(cmd, input=payload, capture_output=True, text=True, env=env, timeout=30)
        out = json.loads(second.stdout)["hookSpecificOutput"]
        self.assertEqual(out["permissionDecision"], "deny")
        self.assertIn("limit:max_calls_per_day", out["permissionDecisionReason"])


if __name__ == "__main__":
    unittest.main()
