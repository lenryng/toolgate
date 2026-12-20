"""CLI tests (unittest only). Reference: SPEC.md section 4.

Run: PYTHONPATH=core python3 -m unittest discover -s core/tests -v
"""

from __future__ import annotations

import contextlib
import io
import json
import os
import sys
import tempfile
import unittest

from toolgate_core import cli
from toolgate_core.policy import DEFAULT_POLICY_YAML


def run_cli(argv):
    """Call cli.main(argv) with captured stdout/stderr. Returns (code, out, err)."""
    out, err = io.StringIO(), io.StringIO()
    saved_out, saved_err = sys.stdout, sys.stderr
    sys.stdout, sys.stderr = out, err
    try:
        code = cli.main(list(argv))
    finally:
        sys.stdout, sys.stderr = saved_out, saved_err
    return code, out.getvalue(), err.getvalue()


class CLITestCase(unittest.TestCase):
    def setUp(self):
        self._tmp = tempfile.TemporaryDirectory()
        self.addCleanup(self._tmp.cleanup)
        self.tmp = self._tmp.name
        # Default policy file + isolated state dir for every test.
        self.policy = os.path.join(self.tmp, "toolgate.policy.yaml")
        with open(self.policy, "w", encoding="utf-8") as fh:
            fh.write(DEFAULT_POLICY_YAML)
        self.state_dir = os.path.join(self.tmp, "state")
        self.env_state = os.environ.get("TOOLGATE_STATE_DIR")
        os.environ["TOOLGATE_STATE_DIR"] = self.state_dir
        self.addCleanup(self._restore_env)

    def _restore_env(self):
        if self.env_state is None:
            os.environ.pop("TOOLGATE_STATE_DIR", None)
        else:
            os.environ["TOOLGATE_STATE_DIR"] = self.env_state

    def _events_path(self):
        return os.path.join(self.state_dir, "events.jsonl")

    def _check(self, tool, arg, *extra):
        """Run check --no-ship; returns (code, event_dict)."""
        code, out, _err = run_cli(
            ["check", "--agent", "claude-code", "--tool", tool, "--arg", arg,
             "--no-ship", "--state-dir", self.state_dir, "--file", self.policy, *extra]
        )
        return code, json.loads(out)

    def test_policy_test_exit_codes_and_json_keys(self):
        for arg, expected in (("npm test", 0), ("git push origin main", 10),
                              ("rm -rf ./data", 13)):
            code, out, _err = run_cli(
                ["policy", "test", "--agent", "claude-code", "--tool", "bash",
                 "--arg", arg, "--file", self.policy]
            )
            self.assertEqual(code, expected, arg)
            result = json.loads(out)
            self.assertEqual(set(result), {"decision", "rule", "policy_version"})
            self.assertEqual(result["decision"], {0: "allow", 10: "ask", 13: "deny"}[expected])
            self.assertTrue(result["rule"])

        code, out, _err = run_cli(
            ["policy", "test", "--agent", "claude-code", "--tool", "write_file",
             "--arg", ".env.production", "--file", self.policy]
        )
        self.assertEqual(code, 13)
        self.assertEqual(json.loads(out)["decision"], "deny")

    def test_policy_validate(self):
        code, out, err = run_cli(["policy", "validate", "--file", self.policy])
        self.assertEqual(code, 0)
        self.assertTrue(out.startswith("valid "))
        self.assertEqual(err, "")

        bad = os.path.join(self.tmp, "bad.yaml")
        with open(bad, "w", encoding="utf-8") as fh:
            fh.write("schema_version: 1\nworkspace: acme\n")
        code, out, err = run_cli(["policy", "validate", "--file", bad])
        self.assertEqual(code, 1)
        self.assertTrue(err.strip())
        self.assertNotIn("unknown", out)  # no junk on stdout

    def test_check_no_ship_appends_event(self):
        code, event = self._check("write_file", ".env.production")
        self.assertEqual(code, 13)
        with open(self._events_path(), encoding="utf-8") as fh:
            lines = [json.loads(line) for line in fh if line.strip()]
        self.assertEqual(len(lines), 1)
        self.assertEqual(lines[0], event)
        self.assertEqual(event["decision"], "deny")
        self.assertEqual(event["approval_status"], "none")

        code, event = self._check("bash", "git push origin main")
        self.assertEqual(code, 10)
        self.assertEqual(event["decision"], "ask")
        self.assertEqual(event["approval_status"], "pending")

        code, event = self._check("read_file", "src/main.py")
        self.assertEqual(code, 0)
        self.assertEqual(event["decision"], "allow")
        self.assertEqual(event["approval_status"], "none")

        code, event = self._check("bash", "npm test", "--preview", "custom preview")
        self.assertEqual(code, 0)
        self.assertEqual(event["args_preview"], "custom preview")

    def test_init_creates_and_never_overwrites(self):
        path = os.path.join(self.tmp, "p.yaml")
        code, out, err = run_cli(["init", "--file", path])
        self.assertEqual(code, 0)
        with open(path, encoding="utf-8") as fh:
            first = fh.read()
        self.assertEqual(first, DEFAULT_POLICY_YAML)
        self.assertIn(path, out)
        self.assertTrue(out.startswith(path + "\nvalid "))
        self.assertIn("valid ", out)
        self.assertEqual(err, "")

        with open(path, "a", encoding="utf-8") as fh:
            fh.write("# marker comment\n")
        code, out, _err = run_cli(["init", "--file", path])
        self.assertEqual(code, 0)
        self.assertTrue(out.startswith("exists "))
        self.assertIn(path, out)
        with open(path, encoding="utf-8") as fh:
            second = fh.read()
        # init must not overwrite: the appended marker comment survives
        self.assertEqual(second, first + "# marker comment\n")
        self.assertIn("# marker comment", second)

    def test_log_last_n(self):
        self._check("bash", "npm test")
        self._check("bash", "git status")
        code, out, _err = run_cli(["log", "-n", "1", "--state-dir", self.state_dir])
        self.assertEqual(code, 0)
        lines = [line for line in out.splitlines() if line.strip()]
        self.assertEqual(len(lines), 1)
        last_event = json.loads(lines[0])
        with open(self._events_path(), encoding="utf-8") as fh:
            all_events = [json.loads(line) for line in fh if line.strip()]
        self.assertEqual(all_events[-1], last_event)

    def test_wrap_decisions(self):
        target = os.path.join(self.tmp, "should_not_exist")
        code, out, err = run_cli(
            ["wrap", "--no-ship", "--agent", "claude-code", "--state-dir", self.state_dir,
             "--file", self.policy, "--", "touch", target]
        )
        self.assertEqual(code, 13)
        self.assertTrue(err.strip())
        self.assertFalse(os.path.exists(target))

        code, out, err = run_cli(
            ["wrap", "--no-ship", "--agent", "claude-code", "--state-dir", self.state_dir,
             "--file", self.policy, "--", "git", "push", "origin", "main"]
        )
        self.assertEqual(code, 10)
        self.assertIn("approval required", err)
        self.assertIn("ask:bash(git push *)", err)

        code, out, err = run_cli(
            ["wrap", "--no-ship", "--agent", "claude-code", "--state-dir", self.state_dir,
             "--file", self.policy, "--", "npm", "--version"]
        )
        self.assertEqual(code, 0)
        # subprocess output goes to the process fd, not the redirected Python stdout;
        # an allowed command must not print a block message.
        self.assertNotIn("blocked", err)

    def test_missing_policy_file(self):
        missing = os.path.join(self.tmp, "nope.yaml")
        for argv in (
            ["policy", "validate", "--file", missing],
            ["check", "--agent", "claude-code", "--tool", "bash", "--arg", "ls",
             "--no-ship", "--state-dir", self.state_dir, "--file", missing],
        ):
            code, out, err = run_cli(argv)
            self.assertEqual(code, 1, argv)
            self.assertTrue(err.strip(), argv)
            self.assertEqual(out, "", argv)

    def test_global_flag_order(self):
        code, out, _err = run_cli(
            ["--file", self.policy, "policy", "test", "--agent", "claude-code",
             "--tool", "bash", "--arg", "npm test"]
        )
        self.assertEqual(code, 0)
        self.assertEqual(json.loads(out)["decision"], "allow")


if __name__ == "__main__":
    unittest.main()
