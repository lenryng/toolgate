"""API auth (bearer token) + /api/approvals/check semantics."""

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
from toolgate_core.audit import args_digest, new_event  # noqa: E402
from toolgate_core.policy import load_policy, policy_version  # noqa: E402

SEED_POLICY = os.path.join(_SERVER, "seed_policy.yaml")


class AuthAndApprovalsCheckTest(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.db = os.path.join(self.tmp.name, "t.db")
        self.srv = make_server("127.0.0.1", 0, self.db, SEED_POLICY, token="s3cret-token")
        self.thread = threading.Thread(target=self.srv.serve_forever, daemon=True)
        self.thread.start()
        self.base = "http://127.0.0.1:%d" % self.srv.server_address[1]
        with open(SEED_POLICY, encoding="utf-8") as fh:
            self.doc = load_policy(fh.read())
        self.version = policy_version(self.doc)
        self.auth = {"Authorization": "Bearer s3cret-token", "Content-Type": "application/json"}

    def tearDown(self):
        self.srv.shutdown()
        self.srv.server_close()
        self.tmp.cleanup()

    def _req(self, method, path, body=None, headers=None):
        data = json.dumps(body).encode("utf-8") if body is not None else None
        req = urllib.request.Request(self.base + path, data=data, method=method, headers=headers or {})
        try:
            with urllib.request.urlopen(req, timeout=5) as resp:
                raw = resp.read().decode("utf-8")
                try:
                    return resp.status, json.loads(raw)
                except ValueError:
                    return resp.status, raw
        except urllib.error.HTTPError as exc:
            raw = exc.read().decode("utf-8")
            try:
                return exc.code, json.loads(raw)
            except ValueError:
                return exc.code, raw

    def test_api_requires_bearer_token_except_health_and_static(self):
        for method, path, body in [
            ("GET", "/api/overview", None),
            ("GET", "/api/events", None),
            ("GET", "/api/policy", None),
            ("POST", "/api/events/ingest", {"events": []}),
            ("POST", "/api/approvals/check", {"agent": "a", "tool": "t", "args_digest": "d"}),
        ]:
            code, payload = self._req(method, path, body, {"Content-Type": "application/json"})
            self.assertEqual(code, 401, path)
            self.assertEqual(payload.get("error"), "unauthorized")

        code, _ = self._req("GET", "/api/health")
        self.assertEqual(code, 200)
        code, _ = self._req("GET", "/")
        self.assertEqual(code, 200)

        code, payload = self._req("GET", "/api/overview", headers=self.auth)
        self.assertEqual(code, 200)
        self.assertIn("stats", payload)

        code, payload = self._req("GET", "/api/overview", headers={"Authorization": "Bearer wrong"})
        self.assertEqual(code, 401)

    def test_check_approval_consumes_once_and_reuses_1h(self):
        def ingest_ask(arg):
            event = new_event("acme", "claude-code", "bash", arg, "ask", "ask:bash(git push *)", self.version)
            code, payload = self._req("POST", "/api/events/ingest", {"events": [event]}, self.auth)
            self.assertEqual(code, 200)
            return payload["approvals"][0]["id"]

        main_digest = args_digest("git push origin main")
        dev_digest = args_digest("git push origin dev")

        # no approval yet
        code, payload = self._req("POST", "/api/approvals/check",
                                  {"agent": "claude-code", "tool": "bash", "args_digest": main_digest}, self.auth)
        self.assertEqual(code, 200)
        self.assertEqual(payload, {"approved": False})

        # approve_once -> one grant, then consumed
        apr_once = ingest_ask("git push origin main")
        code, _ = self._req("POST", "/api/approvals/%s/decide" % apr_once,
                            {"action": "approve_once", "by": "alice@acme.test"}, self.auth)
        self.assertEqual(code, 200)
        code, payload = self._req("POST", "/api/approvals/check",
                                  {"agent": "claude-code", "tool": "bash", "args_digest": main_digest}, self.auth)
        self.assertEqual(code, 200)
        self.assertTrue(payload["approved"])
        self.assertEqual(payload["approval_id"], apr_once)
        self.assertEqual(payload["scope"], "once")
        self.assertEqual(payload["approver"], "alice@acme.test")
        code, payload = self._req("POST", "/api/approvals/check",
                                  {"agent": "claude-code", "tool": "bash", "args_digest": main_digest}, self.auth)
        self.assertFalse(payload["approved"])

        # approve_1h -> reusable for the exact call only
        apr_1h = ingest_ask("git push origin main")
        code, _ = self._req("POST", "/api/approvals/%s/decide" % apr_1h,
                            {"action": "approve_1h", "by": "alice@acme.test"}, self.auth)
        self.assertEqual(code, 200)
        for _ in range(2):
            code, payload = self._req("POST", "/api/approvals/check",
                                      {"agent": "claude-code", "tool": "bash", "args_digest": main_digest}, self.auth)
            self.assertTrue(payload["approved"])
            self.assertEqual(payload["approval_id"], apr_1h)
            self.assertEqual(payload["scope"], "1h")
        code, payload = self._req("POST", "/api/approvals/check",
                                  {"agent": "claude-code", "tool": "bash", "args_digest": dev_digest}, self.auth)
        self.assertFalse(payload["approved"])
        # other agent is never covered
        code, payload = self._req("POST", "/api/approvals/check",
                                  {"agent": "opencode", "tool": "bash", "args_digest": main_digest}, self.auth)
        self.assertFalse(payload["approved"])


if __name__ == "__main__":
    unittest.main()
