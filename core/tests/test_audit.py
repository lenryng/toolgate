"""Tests for toolgate_core.audit (stdlib unittest only)."""

import re
import tempfile
import unittest

from toolgate_core import audit

TS_RE = re.compile(r"^\d{4}-\d{2}-\d{2}T\d{2}:\d{2}:\d{2}\.\d{3}Z$")
ID_RE = re.compile(r"^evt_[0-9a-f]{12}$")
DIGEST_RE = re.compile(r"^sha256:[0-9a-f]{64}$")

DEAD_URL = "http://127.0.0.1:1"  # port 1: connection refused quickly


def make_event(**overrides):
    kwargs = dict(
        workspace="acme",
        agent="claude-code",
        tool="bash",
        arg="ls -la",
        decision="allow",
        rule="default:allow",
        policy_version="0123456789ab",
    )
    kwargs.update(overrides)
    return audit.new_event(**kwargs)


class TestNewEvent(unittest.TestCase):
    def test_exact_key_set(self):
        expected = {
            "id", "ts", "workspace", "agent", "tool", "args_digest", "args_preview",
            "args", "decision", "rule", "policy_version", "source", "duration_ms",
            "approval_status", "approver", "decided_at", "meta",
        }
        event = make_event()
        self.assertEqual(set(event.keys()), expected)
        self.assertEqual(len(event), 17)

    def test_id_pattern(self):
        for _ in range(5):
            self.assertRegex(make_event()["id"], ID_RE)

    def test_ts_millisecond_z(self):
        self.assertRegex(make_event()["ts"], TS_RE)

    def test_args_digest_deterministic(self):
        event = make_event()
        self.assertRegex(event["args_digest"], DIGEST_RE)
        # same args -> same digest
        self.assertEqual(make_event()["args_digest"], event["args_digest"])
        # default args_obj is {"arg": arg}
        self.assertEqual(event["args"], {"arg": "ls -la"})
        # different args -> different digest
        other = make_event(args={"cmd": "ls", "cwd": "/tmp"})
        self.assertRegex(other["args_digest"], DIGEST_RE)
        self.assertNotEqual(other["args_digest"], event["args_digest"])
        self.assertEqual(other["args"], {"cmd": "ls", "cwd": "/tmp"})

    def test_args_preview_truncated_to_200(self):
        event = make_event(arg="y" * 500)
        self.assertEqual(event["args_preview"], "y" * 200)
        self.assertEqual(len(event["args_preview"]), 200)
        custom = make_event(args_preview="short")
        self.assertEqual(custom["args_preview"], "short")

    def test_approval_status(self):
        self.assertEqual(make_event(decision="ask")["approval_status"], "pending")
        self.assertEqual(make_event(decision="allow")["approval_status"], "none")
        self.assertEqual(make_event(decision="deny")["approval_status"], "none")

    def test_misc_fields(self):
        event = make_event(duration_ms=42, meta={"cwd": "/tmp"})
        self.assertEqual(event["duration_ms"], 42)
        self.assertEqual(event["meta"], {"cwd": "/tmp"})
        self.assertIsNone(event["approver"])
        self.assertIsNone(event["decided_at"])
        self.assertEqual(event["source"], "cli")


class TestPersistence(unittest.TestCase):
    def test_append_read_roundtrip(self):
        with tempfile.TemporaryDirectory() as state_dir:
            path = audit.append_event(state_dir, make_event())
            self.assertTrue(str(path).endswith("events.jsonl"))
            audit.append_event(state_dir, make_event(arg="second"))
            events = audit.read_events(state_dir)
            self.assertEqual(len(events), 2)
            self.assertEqual([e["args_preview"] for e in events], ["ls -la", "second"])

    def test_read_limit_last_n_chronological(self):
        with tempfile.TemporaryDirectory() as state_dir:
            for i in range(5):
                audit.append_event(state_dir, make_event(arg="cmd%d" % i))
            events = audit.read_events(state_dir, limit=2)
            self.assertEqual(len(events), 2)
            self.assertEqual([e["args_preview"] for e in events], ["cmd3", "cmd4"])

    def test_read_missing_dir(self):
        with tempfile.TemporaryDirectory() as base:
            self.assertEqual(audit.read_events(base + "/does-not-exist"), [])


class TestShipEvents(unittest.TestCase):
    def test_unreachable_url_returns_false_no_raise(self):
        events = [make_event()]
        result = audit.ship_events(DEAD_URL, events, timeout=0.3)
        self.assertFalse(result)


if __name__ == "__main__":
    unittest.main()
