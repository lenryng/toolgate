"""Integration tests for the Toolgate HTTP API (server/app.py).

Run: PYTHONPATH=core:server python3 -m unittest discover -s server/tests -v
Reference: contracts/api.yaml (frozen routes).
"""

import json
import os
import re
import sys
import tempfile
import threading
import unittest
import urllib.error
import urllib.request

_HERE = os.path.dirname(os.path.abspath(__file__))  # <repo>/server/tests
SERVER_DIR = os.path.dirname(_HERE)                 # <repo>/server
ROOT = os.path.dirname(SERVER_DIR)                  # <repo>
for _p in (os.path.join(ROOT, "core"), SERVER_DIR):
    if _p not in sys.path:
        sys.path.insert(0, _p)

from app import make_server  # noqa: E402
from toolgate_core import policy as policy_mod  # noqa: E402
from toolgate_core.audit import new_event  # noqa: E402

SEED_POLICY_PATH = os.path.join(SERVER_DIR, "seed_policy.yaml")
with open(SEED_POLICY_PATH, "r", encoding="utf-8") as _fh:
    SEED_POLICY_TEXT = _fh.read()


class ToolgateApiTests(unittest.TestCase):
    """HTTP integration tests against a server on an ephemeral port."""

    def setUp(self):
        self._tmp = tempfile.TemporaryDirectory()
        self.srv = make_server(
            "127.0.0.1",
            0,
            db_path=os.path.join(self._tmp.name, "t.db"),
            seed_policy_path=SEED_POLICY_PATH,
        )
        self._thread = threading.Thread(target=self.srv.serve_forever, daemon=True)
        self._thread.start()
        self.base = "http://127.0.0.1:%d" % self.srv.server_address[1]

    def tearDown(self):
        self.srv.shutdown()
        self.srv.server_close()
        self._thread.join(timeout=5)
        self._tmp.cleanup()

    # ---------------------------------------------------------------- helpers

    def request(self, method, path, body=None):
        """Return (status, headers, body_bytes); HTTPError is not raised."""
        if isinstance(body, (dict, list)):
            data = json.dumps(body).encode("utf-8")
        elif isinstance(body, str):
            data = body.encode("utf-8")
        else:
            data = body
        req = urllib.request.Request(self.base + path, data=data, method=method)
        if data is not None:
            req.add_header("Content-Type", "application/json")
        try:
            with urllib.request.urlopen(req) as resp:
                return resp.status, resp.headers, resp.read()
        except urllib.error.HTTPError as exc:
            return exc.code, exc.headers, exc.read()

    @staticmethod
    def jbody(raw):
        return json.loads(raw.decode("utf-8"))

    @staticmethod
    def build_events():
        """Build the canonical allow/ask/deny trio via core audit + policy."""
        doc = policy_mod.load_policy(SEED_POLICY_TEXT)
        workspace = doc.get("workspace", "acme")
        calls = [
            ("claude-code", "bash", "npm test"),             # expect allow
            ("claude-code", "bash", "git push origin main"),  # expect ask
            ("claude-code", "bash", "rm -rf ./dist"),        # expect deny
        ]
        events = []
        for agent, tool, arg in calls:
            res = policy_mod.evaluate(doc, agent, tool, arg)
            events.append(
                new_event(
                    workspace, agent, tool, arg,
                    res["decision"], res["rule"], res["policy_version"],
                    source="cli",
                )
            )
        return events

    def ingest_three(self):
        events = self.build_events()
        status, _, raw = self.request("POST", "/api/events/ingest", {"events": events})
        self.assertEqual(status, 200)
        body = self.jbody(raw)
        self.assertEqual(body.get("accepted"), 3)
        self.assertEqual(body.get("duplicates"), 0)
        self.assertEqual(body.get("approvals_created"), 1)
        self.assertEqual(len(body.get("approvals") or []), 1)
        ask_ids = [e["id"] for e in events if e["decision"] == "ask"]
        self.assertEqual(len(ask_ids), 1)
        self.assertEqual(body["approvals"][0]["event_id"], ask_ids[0])
        return events

    # ------------------------------------------------------------------ tests

    def test_health(self):
        status, _, raw = self.request("GET", "/api/health")
        self.assertEqual(status, 200)
        data = self.jbody(raw)
        self.assertEqual(data["status"], "ok")
        self.assertRegex(data["policy_version"], r"^[0-9a-f]{12}$")

    def test_overview_and_agents(self):
        status, _, raw = self.request("GET", "/api/overview")
        self.assertEqual(status, 200)
        data = self.jbody(raw)
        for key in ("calls_24h", "blocked_24h", "pending_approvals", "active_agents"):
            self.assertIn(key, data["stats"])
        self.assertIsInstance(data["agents"], list)

        status, _, raw = self.request("GET", "/api/agents")
        self.assertEqual(status, 200)
        names = [a["name"] for a in self.jbody(raw)["agents"]]
        for expected in ("claude-code", "opencode", "support-agent"):
            self.assertIn(expected, names)

    def test_ingest_and_approvals(self):
        events = self.ingest_three()

        status, _, raw = self.request("POST", "/api/events/ingest", {"events": events})
        self.assertEqual(status, 200)
        res = self.jbody(raw)
        self.assertEqual(res["accepted"], 0)
        self.assertEqual(res["duplicates"], 3)

        status, _, raw = self.request("GET", "/api/events?decision=deny")
        self.assertEqual(status, 200)
        self.assertEqual(self.jbody(raw)["total"], 1)

        status, _, raw = self.request("GET", "/api/approvals")
        self.assertEqual(status, 200)
        approvals = self.jbody(raw)["approvals"]
        self.assertEqual(len(approvals), 1)
        self.assertEqual(approvals[0]["status"], "pending")
        self.assertIn("event_id", approvals[0])
        approval_id = approvals[0]["id"]

        status, _, raw = self.request(
            "POST", "/api/approvals/%s/decide" % approval_id,
            {"action": "approve_once", "by": "alice@acme.test"},
        )
        self.assertEqual(status, 200)
        self.assertEqual(self.jbody(raw)["approval"]["status"], "approved")

        status, _, raw = self.request(
            "POST", "/api/approvals/%s/decide" % approval_id,
            {"action": "approve_once", "by": "alice@acme.test"},
        )
        self.assertEqual(status, 409)

        status, _, raw = self.request(
            "POST", "/api/approvals/apr_nope/decide",
            {"action": "approve_once", "by": "alice@acme.test"},
        )
        self.assertEqual(status, 404)

        status, _, raw = self.request(
            "POST", "/api/approvals/%s/decide" % approval_id,
            {"action": "bogus", "by": "alice@acme.test"},
        )
        self.assertEqual(status, 400)

    def test_agent_detail_and_pause(self):
        status, _, raw = self.request("GET", "/api/agents/claude-code")
        self.assertEqual(status, 200)
        data = self.jbody(raw)
        for key in ("agent", "policy", "usage", "events"):
            self.assertIn(key, data)

        status, _, raw = self.request("GET", "/api/agents/nope")
        self.assertEqual(status, 404)

        status, _, raw = self.request(
            "POST", "/api/agents/claude-code/pause", {"paused": True}
        )
        self.assertEqual(status, 200)
        self.assertEqual(self.jbody(raw)["agent"]["status"], "paused")

        status, _, raw = self.request(
            "POST", "/api/agents/claude-code/pause", {"paused": False}
        )
        self.assertEqual(status, 200)
        self.assertNotEqual(self.jbody(raw)["agent"]["status"], "paused")

    def test_policy_versioning(self):
        status, _, raw = self.request("GET", "/api/policy")
        self.assertEqual(status, 200)
        pol = self.jbody(raw)
        for key in ("version", "yaml", "parsed"):
            self.assertIn(key, pol)
        old_version = pol["version"]

        status, _, raw = self.request("PUT", "/api/policy", {"yaml": "nope: ["})
        self.assertEqual(status, 422)
        self.assertIn("error", self.jbody(raw))

        modified = pol["yaml"].replace("workspace: acme", "workspace: acme2")
        self.assertNotEqual(modified, pol["yaml"])
        status, _, raw = self.request(
            "PUT", "/api/policy", {"yaml": modified, "note": "test change"}
        )
        self.assertEqual(status, 200)
        res = self.jbody(raw)
        new_version = res["version"]
        self.assertNotEqual(new_version, old_version)
        self.assertEqual(res["previous_version"], old_version)

        status, _, raw = self.request("PUT", "/api/policy", {"yaml": modified})
        self.assertEqual(status, 200)
        self.assertEqual(self.jbody(raw)["version"], new_version)

        status, _, raw = self.request("GET", "/api/policy/versions")
        self.assertEqual(status, 200)
        versions = self.jbody(raw)["versions"]
        self.assertGreaterEqual(len(versions), 2)
        self.assertEqual(sum(1 for v in versions if v["active"]), 1)

    def test_policy_dry_run(self):
        self.ingest_three()

        _, _, raw = self.request("GET", "/api/policy")
        pol = self.jbody(raw)
        modified = pol["yaml"].replace("workspace: acme", "workspace: acme2")
        status, _, _ = self.request("PUT", "/api/policy", {"yaml": modified})
        self.assertEqual(status, 200)

        status, _, raw = self.request(
            "POST", "/api/policy/dry-run", {"yaml": SEED_POLICY_TEXT}
        )
        self.assertEqual(status, 200)
        res = self.jbody(raw)
        self.assertEqual(res["evaluated"], 3)
        self.assertEqual(res["would_allow"], 1)
        self.assertEqual(res["would_ask"], 1)
        self.assertEqual(res["would_deny"], 1)

        status, _, raw = self.request("POST", "/api/policy/dry-run", {"yaml": "nope: ["})
        self.assertEqual(status, 422)

    def test_audit_summary_and_csv_export(self):
        self.ingest_three()

        status, _, raw = self.request("GET", "/api/audit")
        self.assertEqual(status, 200)
        summary = self.jbody(raw)["summary"]
        self.assertEqual(summary, {"total": 3, "allowed": 1, "asked": 1, "denied": 1})

        status, headers, raw = self.request("GET", "/api/audit/export.csv")
        self.assertEqual(status, 200)
        self.assertTrue(headers.get("Content-Type", "").startswith("text/csv"))
        lines = raw.decode("utf-8").splitlines()
        self.assertIn("args_preview", lines[0])
        self.assertEqual(len(lines), 4)  # 1 header + 3 rows

    def test_cors_preflight(self):
        status, headers, _ = self.request("OPTIONS", "/api/policy")
        self.assertEqual(status, 204)
        self.assertEqual(headers.get("Access-Control-Allow-Origin"), "*")

    def test_unknown_route_and_bad_json(self):
        status, _, raw = self.request("GET", "/api/nope")
        self.assertEqual(status, 404)
        self.assertIn("error", self.jbody(raw))

        status, _, raw = self.request("POST", "/api/events/ingest", "not json")
        self.assertEqual(status, 400)
        self.assertIn("error", self.jbody(raw))


if __name__ == "__main__":
    unittest.main(verbosity=2)
