"""Tests for GET /api/impact (the Clear map 'before → after' numbers)."""

import json
import os
import sys
import tempfile
import threading
import unittest
import urllib.error
import urllib.request

_HERE = os.path.dirname(os.path.abspath(__file__))
_SERVER = os.path.dirname(_HERE)
_ROOT = os.path.dirname(_SERVER)
for _p in (os.path.join(_ROOT, "core"), _SERVER):
    if _p not in sys.path:
        sys.path.insert(0, _p)

from app import make_server  # noqa: E402
from toolgate_core.audit import new_event  # noqa: E402
from toolgate_core.policy import load_policy, policy_version  # noqa: E402

SEED_POLICY = os.path.join(_SERVER, "seed_policy.yaml")


class ImpactApiTest(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.srv = make_server("127.0.0.1", 0, os.path.join(self.tmp.name, "t.db"), SEED_POLICY)
        self.thread = threading.Thread(target=self.srv.serve_forever, daemon=True)
        self.thread.start()
        self.base = "http://127.0.0.1:%d" % self.srv.server_address[1]

    def tearDown(self):
        self.srv.shutdown()
        self.srv.server_close()
        self.tmp.cleanup()

    def _json(self, method, path, body=None):
        data = json.dumps(body).encode("utf-8") if body is not None else None
        req = urllib.request.Request(
            self.base + path, data=data, method=method,
            headers={"Content-Type": "application/json"} if data else {},
        )
        try:
            with urllib.request.urlopen(req, timeout=5) as resp:
                return resp.status, json.loads(resp.read().decode("utf-8"))
        except urllib.error.HTTPError as exc:
            return exc.code, json.loads(exc.read().decode("utf-8"))

    def test_impact_shape_live_counts_and_claims(self):
        health = json.loads(urllib.request.urlopen(self.base + "/api/health", timeout=5).read().decode())
        with open(SEED_POLICY, encoding="utf-8") as fh:
            doc = load_policy(fh.read())
        version = policy_version(doc)
        events = [
            new_event("acme", "claude-code", "bash", "npm test", "allow", "allow:bash(npm *)", version),
            new_event("acme", "claude-code", "bash", "rm -rf ./data", "deny", "deny:bash(rm -rf *)", version),
            new_event("acme", "claude-code", "bash", "git push origin main", "ask", "ask:bash(git push *)", version),
            new_event("acme", "claude-code", "bash", "npm test", "deny", "limit:max_calls_per_day", version),
        ]
        code, body = self._json("POST", "/api/events/ingest", {"events": events})
        self.assertEqual(code, 200)
        self.assertEqual(body["accepted"], 4)

        code, data = self._json("GET", "/api/impact")
        self.assertEqual(code, 200)
        self.assertEqual(data["policy_version"], version)
        self.assertEqual(data["policy_version"], health["policy_version"])
        live = data["live"]
        self.assertEqual(live["total_events"], 4)
        self.assertEqual(live["denied_before_execution"], 2)  # deny event + limit stop
        self.assertEqual(live["asks_paused"], 1)
        self.assertEqual(live["limit_stops"], 1)
        self.assertGreater(live["bytes_per_event"], 50)
        self.assertEqual(live["events_today"], 4)

        ids = [c["id"] for c in data["claims"]]
        self.assertEqual(ids, ["overhead", "audit", "blocked", "budget"])
        for claim in data["claims"]:
            for key in ("label", "before", "after", "note"):
                self.assertTrue(claim[key].strip(), claim["id"])
        self.assertEqual(data["claims"][0]["after"], "0 tokens")
        self.assertIn("B", data["claims"][1]["after"])
        self.assertEqual(data["claims"][2]["after"], "2 calls")
        self.assertIn("1 limit stops", data["claims"][3]["after"])
        self.assertIn("bench", data)

    def test_impact_empty_database(self):
        code, data = self._json("GET", "/api/impact")
        self.assertEqual(code, 200)
        self.assertEqual(data["live"]["total_events"], 0)
        self.assertEqual(data["live"]["denied_before_execution"], 0)
        self.assertEqual(data["live"]["bytes_per_event"], 0)
        self.assertEqual([c["id"] for c in data["claims"]], ["overhead", "audit", "blocked", "budget"])


if __name__ == "__main__":
    unittest.main()
