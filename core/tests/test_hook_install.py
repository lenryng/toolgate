"""Tests for toolgate_core.hook_claude (Claude Code hook installer)."""

import contextlib
import io
import json
import os
import tempfile
import unittest

from toolgate_core import cli
from toolgate_core.hook_claude import MATCHER, install, settings_path, status, uninstall


class HookInstallTest(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.claude_dir = os.path.join(self.tmp.name, ".claude")
        self.policy = os.path.join(self.tmp.name, "toolgate.policy.yaml")
        with open(self.policy, "w", encoding="utf-8") as fh:
            fh.write("schema_version: 1\n")
        self.settings = settings_path("project", claude_dir=self.claude_dir)

    def tearDown(self):
        self.tmp.cleanup()

    def _read(self):
        with open(self.settings, encoding="utf-8") as fh:
            return json.load(fh)

    def test_install_creates_settings_with_hook(self):
        res = install("project", self.policy, claude_dir=self.claude_dir)
        self.assertTrue(os.path.isfile(self.settings))
        data = self._read()
        groups = data["hooks"]["PreToolUse"]
        self.assertEqual(len(groups), 1)
        self.assertEqual(groups[0]["matcher"], MATCHER)
        command = groups[0]["hooks"][0]["command"]
        self.assertIn("claude_code_hook.py", command)
        self.assertIn(os.path.abspath(self.policy), command)
        self.assertEqual(res["command"], command)
        self.assertFalse(res["updated"])

    def test_install_is_idempotent(self):
        first = install("project", self.policy, claude_dir=self.claude_dir)
        second = install("project", self.policy, claude_dir=self.claude_dir)
        groups = self._read()["hooks"]["PreToolUse"]
        self.assertEqual(len(groups), 1)
        self.assertEqual(len(groups[0]["hooks"]), 1)
        self.assertEqual(first["command"], second["command"])
        self.assertTrue(second["updated"])

    def test_install_preserves_other_settings_and_hooks(self):
        os.makedirs(self.claude_dir, exist_ok=True)
        original = {
            "model": "sonnet",
            "permissions": {"allow": ["Bash(npm test)"]},
            "hooks": {
                "PostToolUse": [{"matcher": "Write", "hooks": [{"type": "command", "command": "echo post"}]}],
                "PreToolUse": [{"matcher": "Other", "hooks": [{"type": "command", "command": "echo other"}]}],
            },
        }
        with open(self.settings, "w", encoding="utf-8") as fh:
            json.dump(original, fh)
        res = install("project", self.policy, claude_dir=self.claude_dir)
        self.assertTrue(res["backup"] and os.path.isfile(res["backup"]))
        data = self._read()
        self.assertEqual(data["model"], "sonnet")
        self.assertEqual(data["permissions"], {"allow": ["Bash(npm test)"]})
        self.assertEqual(data["hooks"]["PostToolUse"], original["hooks"]["PostToolUse"])
        pre = data["hooks"]["PreToolUse"]
        self.assertEqual(len(pre), 2)
        self.assertEqual(pre[0]["hooks"][0]["command"], "echo other")
        self.assertIn("claude_code_hook.py", pre[1]["hooks"][0]["command"])

    def test_uninstall_removes_only_toolgate_hook(self):
        os.makedirs(self.claude_dir, exist_ok=True)
        with open(self.settings, "w", encoding="utf-8") as fh:
            json.dump(
                {"hooks": {"PreToolUse": [{"matcher": "Other", "hooks": [{"type": "command", "command": "echo other"}]}]}},
                fh,
            )
        install("project", self.policy, claude_dir=self.claude_dir)
        res = uninstall("project", claude_dir=self.claude_dir)
        self.assertEqual(res["removed"], 1)
        pre = self._read()["hooks"]["PreToolUse"]
        self.assertEqual(len(pre), 1)
        self.assertEqual(pre[0]["hooks"][0]["command"], "echo other")

    def test_uninstall_missing_file_is_noop(self):
        res = uninstall("project", claude_dir=self.claude_dir)
        self.assertEqual(res["removed"], 0)
        self.assertFalse(res["existed"])
        self.assertFalse(os.path.exists(self.settings))

    def test_status_reports_installed_and_missing(self):
        self.assertFalse(status("project", claude_dir=self.claude_dir)["installed"])
        install("project", self.policy, claude_dir=self.claude_dir)
        st = status("project", claude_dir=self.claude_dir)
        self.assertTrue(st["installed"])
        self.assertIn("claude_code_hook.py", st["command"])

    def test_cli_hook_commands_roundtrip(self):
        out = io.StringIO()
        with contextlib.redirect_stdout(out):
            code = cli.main(["hook", "install", "--claude-dir", self.claude_dir, "--file", self.policy])
        self.assertEqual(code, 0)
        self.assertIn("installed Claude Code hook", out.getvalue())
        self.assertTrue(status("project", claude_dir=self.claude_dir)["installed"])

        out = io.StringIO()
        with contextlib.redirect_stdout(out):
            code = cli.main(["hook", "status", "--claude-dir", self.claude_dir])
        self.assertEqual(code, 0)
        self.assertIn("installed in", out.getvalue())

        out = io.StringIO()
        with contextlib.redirect_stdout(out):
            code = cli.main(["hook", "uninstall", "--claude-dir", self.claude_dir])
        self.assertEqual(code, 0)
        self.assertIn("removed 1", out.getvalue())
        self.assertFalse(status("project", claude_dir=self.claude_dir)["installed"])


if __name__ == "__main__":
    unittest.main()
