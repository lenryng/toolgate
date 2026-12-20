"""Token usage + max_spend_usd enforcement tests."""

import contextlib
import datetime
import io
import json
import os
import tempfile
import unittest
from unittest import mock

from toolgate_core import cli
from toolgate_core.limits import enforce_limits, spend_today
from toolgate_core.policy import DEFAULT_POLICY_YAML, load_policy, policy_version
from toolgate_core.usage import estimate_cost, make_usage, usage_from_transcript

ROOT = os.path.dirname(os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
HOOK = os.path.join(ROOT, "adapters", "claude_code_hook.py")


class UsageTest(unittest.TestCase):
    def test_make_usage_cost_uses_rates(self):
        usage = make_usage(1_000_000, 100_000)
        self.assertEqual(usage["input_tokens"], 1_000_000)
        self.assertEqual(usage["output_tokens"], 100_000)
        expected = round(1.0 * 3.0 + 0.1 * 15.0, 6)
        self.assertAlmostEqual(usage["cost_usd"], expected)
        self.assertEqual(estimate_cost(0, 0), 0.0)

    def test_usage_from_transcript_reads_last_assistant_usage(self):
        with tempfile.TemporaryDirectory() as tmp:
            path = os.path.join(tmp, "transcript.jsonl")
            lines = [
                {"type": "user", "message": {"role": "user", "content": "hi"}},
                {"type": "assistant", "message": {"role": "assistant",
                                                 "usage": {"input_tokens": 100, "output_tokens": 10}}},
                {"type": "assistant", "message": {"role": "assistant",
                                                 "usage": {"input_tokens": 1000, "cache_read_input_tokens": 500,
                                                           "cache_creation_input_tokens": 200,
                                                           "output_tokens": 40}}},
                {"type": "assistant", "message": {"role": "assistant", "content": "no usage here"}},
            ]
            with open(path, "w", encoding="utf-8") as fh:
                for entry in lines:
                    fh.write(json.dumps(entry) + "\n")
            usage = usage_from_transcript(path)
            self.assertIsNotNone(usage)
            self.assertEqual(usage["input_tokens"], 1700)
            self.assertEqual(usage["output_tokens"], 40)
            self.assertEqual(usage["source"], "transcript")
            self.assertIsNone(usage_from_transcript(os.path.join(tmp, "missing.jsonl")))


class SpendTest(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.state = os.path.join(self.tmp.name, "state")
        os.makedirs(self.state)
        self.missing_db = os.path.join(self.tmp.name, "none.db")
        self.now = datetime.datetime(2026, 12, 18, 12, 0, tzinfo=datetime.timezone.utc)
        self.doc = load_policy(DEFAULT_POLICY_YAML.replace("max_spend_usd: 50", "max_spend_usd: 1.0"))
        self.version = policy_version(self.doc)

    def tearDown(self):
        self.tmp.cleanup()

    def _append(self, cost_usd, agent="claude-code", ts="2026-12-18T08:00:00.000Z", rule="allow:read_file"):
        from toolgate_core.audit import new_event
        event = new_event("acme", agent, "read_file", "src/x.py", "allow", rule, self.version,
                          meta={"usage": make_usage(0, 0)})
        event["meta"]["usage"]["cost_usd"] = cost_usd
        event["ts"] = ts
        with open(os.path.join(self.state, "events.jsonl"), "a", encoding="utf-8") as fh:
            fh.write(json.dumps(event) + "\n")

    def test_spend_today_sums_only_agent_today_non_limit(self):
        self._append(0.4)
        self._append(0.2, rule="limit:max_calls_per_day")
        self._append(0.5, ts="2026-12-17T08:00:00.000Z")
        self._append(0.3, agent="opencode")
        self.assertAlmostEqual(spend_today(self.state, "claude-code", now=self.now), 0.4)
        self.assertAlmostEqual(spend_today(self.state, "opencode", now=self.now), 0.3)
        self.assertEqual(spend_today(os.path.join(self.tmp.name, "nope"), "claude-code", now=self.now), 0.0)

    def test_enforce_limits_denies_over_spend_cap_with_upcoming_cost(self):
        self._append(0.4)
        self.assertIsNone(enforce_limits(self.doc, "claude-code", self.state, now=self.now,
                                         db_path=self.missing_db))
        # today's spend 0.4 + upcoming 0.7 >= 1.0 -> deny
        res = enforce_limits(self.doc, "claude-code", self.state, now=self.now,
                             db_path=self.missing_db, extra_cost_usd=0.7)
        self.assertEqual(res["decision"], "deny")
        self.assertEqual(res["rule"], "limit:max_spend_usd")
        self.assertEqual(res["policy_version"], self.version)
        # under cap stays allowed
        self.assertIsNone(enforce_limits(self.doc, "claude-code", self.state, now=self.now,
                                         db_path=self.missing_db, extra_cost_usd=0.1))
        # other agent has its own 30 USD cap
        self.assertIsNone(enforce_limits(self.doc, "opencode", self.state, now=self.now,
                                         db_path=self.missing_db, extra_cost_usd=0.7))

    def test_cli_check_records_usage_and_enforces_spend_cap(self):
        policy_file = os.path.join(self.tmp.name, "p.yaml")
        with open(policy_file, "w", encoding="utf-8") as fh:
            fh.write(DEFAULT_POLICY_YAML.replace("max_spend_usd: 50", "max_spend_usd: 1.0"))
        argv = ["check", "--file", policy_file, "--state-dir", self.state, "--no-ship",
                "--agent", "claude-code", "--tool", "read_file", "--arg", "src/a.py"]
        with mock.patch.dict(os.environ, {"TOOLGATE_DB": self.missing_db}):
            # call 1: $0.60 -> allowed, spend today $0.60
            out = io.StringIO()
            with contextlib.redirect_stdout(out):
                code1 = cli.main(argv + ["--tokens-in", "200000", "--tokens-out", "0"])
            event1 = json.loads(out.getvalue().strip().splitlines()[-1])
            self.assertEqual(code1, 0)
            self.assertEqual(event1["meta"]["usage"]["input_tokens"], 200000)
            self.assertAlmostEqual(event1["meta"]["usage"]["cost_usd"], 0.6)

            # call 2: upcoming $0.60 -> 0.60 + 0.60 >= 1.00 -> deny limit:max_spend_usd
            out = io.StringIO()
            with contextlib.redirect_stdout(out):
                code2 = cli.main(argv + ["--tokens-in", "200000", "--tokens-out", "0"])
            event2 = json.loads(out.getvalue().strip().splitlines()[-1])
            self.assertEqual(code2, 13)
            self.assertEqual(event2["decision"], "deny")
            self.assertEqual(event2["rule"], "limit:max_spend_usd")

            # call 3: a cheap call ($0.30) still fits (0.60 + 0.30 = 0.90) -> allowed
            out = io.StringIO()
            with contextlib.redirect_stdout(out):
                code3 = cli.main(argv + ["--tokens-in", "100000", "--tokens-out", "0"])
            self.assertEqual(code3, 0)

            # call 4: upcoming $0.15 -> 0.90 + 0.15 >= 1.00 -> deny
            out = io.StringIO()
            with contextlib.redirect_stdout(out):
                code4 = cli.main(argv + ["--tokens-in", "50000", "--tokens-out", "0"])
            event4 = json.loads(out.getvalue().strip().splitlines()[-1])
            self.assertEqual(code4, 13)
            self.assertEqual(event4["rule"], "limit:max_spend_usd")


if __name__ == "__main__":
    unittest.main()
