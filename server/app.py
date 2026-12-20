"""HTTP API for Toolgate — Python stdlib only.

Reference: SPEC.md section 5, contracts/api.yaml (frozen routes).
Run: PYTHONPATH=core:server python3 server/app.py --port 8787
"""

from __future__ import annotations

import argparse
import hmac
import json
import mimetypes
import os
import sys
import threading
import urllib.parse
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer

_HERE = os.path.dirname(os.path.abspath(__file__))
_ROOT = os.path.dirname(_HERE)
_WEB_DIST = os.path.join(_ROOT, "web", "dist")
for _p in (os.path.join(_ROOT, "core"), _HERE):
    if _p not in sys.path:
        sys.path.insert(0, _p)

from store import Store
from toolgate_core.policy import PolicyError
_ACTIONS = ("approve_once", "approve_1h", "deny")


class _Server(ThreadingHTTPServer):
    allow_reuse_address = True
    daemon_threads = True


def make_server(host: str = "127.0.0.1",
                port: int = 8787,
                db_path: str = "server/data/toolgate.db",
                seed_policy_path: str | None = None,
                token: str | None = None) -> ThreadingHTTPServer:
    """Create the ThreadingHTTPServer with an attached Store, lock and optional bearer token."""
    if seed_policy_path is None:
        seed_policy_path = os.path.join(_HERE, "seed_policy.yaml")
    store = Store(db_path, seed_policy_path)
    server = _Server((host, port), Handler)
    server.store = store
    server.lock = threading.Lock()
    server.token = token.strip() if isinstance(token, str) and token.strip() else None
    return server


class Handler(BaseHTTPRequestHandler):
    server_version = "toolgate/0.2.0"
    protocol_version = "HTTP/1.1"

    # ------------------------------------------------------------- plumbing

    def log_message(self, fmt, *args):  # keep console output clean
        pass

    def _cors(self) -> None:
        self.send_header("Access-Control-Allow-Origin", "*")
        self.send_header("Access-Control-Allow-Methods", "GET, POST, PUT, OPTIONS")
        self.send_header("Access-Control-Allow-Headers", "Content-Type, Authorization")

    def _send_json(self, status: int, obj) -> None:
        body = json.dumps(obj).encode("utf-8")
        self.send_response(status)
        self.send_header("Content-Type", "application/json; charset=utf-8")
        self._cors()
        self.send_header("Content-Length", str(len(body)))
        self.end_headers()
        self.wfile.write(body)

    def _send_csv(self, text: str, filename: str = "toolgate-audit.csv") -> None:
        body = text.encode("utf-8")
        self.send_response(200)
        self.send_header("Content-Type", "text/csv; charset=utf-8")
        self.send_header("Content-Disposition", f'attachment; filename="{filename}"')
        self._cors()
        self.send_header("Content-Length", str(len(body)))
        self.end_headers()
        self.wfile.write(body)

    # ------------------------------------------------------------ static UI

    def _serve_static(self, path: str) -> None:
        """Serve the built dashboard (web/dist) with SPA fallback to index.html."""
        dist = getattr(self.server, "web_dist", _WEB_DIST)
        if not os.path.isdir(dist):
            self._send_json(
                404,
                {"error": "not found", "hint": "build the dashboard: cd web && pnpm install && pnpm build"},
            )
            return
        rel = urllib.parse.unquote(path.lstrip("/"))
        if rel in ("", "/"):
            rel = "index.html"
        candidate = os.path.normpath(os.path.join(dist, rel))
        dist_norm = os.path.normpath(dist)
        if candidate != dist_norm and not candidate.startswith(dist_norm + os.sep):
            self._send_json(404, {"error": "not found"})
            return
        if not os.path.isfile(candidate):
            if os.path.splitext(rel)[1]:
                self._send_json(404, {"error": "not found"})
                return
            candidate = os.path.join(dist, "index.html")
            if not os.path.isfile(candidate):
                self._send_json(404, {"error": "not found"})
                return
        ctype = mimetypes.guess_type(candidate)[0] or "application/octet-stream"
        if ctype.startswith("text/") or ctype in ("application/javascript", "application/json", "image/svg+xml"):
            ctype += "; charset=utf-8"
        with open(candidate, "rb") as fh:
            body = fh.read()
        self.send_response(200)
        self.send_header("Content-Type", ctype)
        self.send_header("Content-Length", str(len(body)))
        if candidate.endswith("index.html"):
            self.send_header("Cache-Control", "no-cache")
        self.end_headers()
        self.wfile.write(body)

    def _json_body(self) -> dict | None:
        try:
            length = int(self.headers.get("Content-Length") or 0)
        except ValueError:
            self._send_json(400, {"error": "invalid json"})
            return None
        raw = self.rfile.read(length) if length > 0 else b""
        try:
            obj = json.loads(raw.decode("utf-8"))
        except (ValueError, UnicodeDecodeError):
            self._send_json(400, {"error": "invalid json"})
            return None
        if not isinstance(obj, dict):
            self._send_json(400, {"error": "invalid json"})
            return None
        return obj

    @staticmethod
    def _q(q: dict, key: str, default: str | None = None) -> str | None:
        vals = q.get(key)
        if not vals:
            return default
        return vals[0]

    # ----------------------------------------------------------- dispatch

    def do_GET(self) -> None:
        self._dispatch("GET")

    def do_POST(self) -> None:
        self._dispatch("POST")

    def do_PUT(self) -> None:
        self._dispatch("PUT")

    def do_OPTIONS(self) -> None:
        self.send_response(204)
        self._cors()
        self.send_header("Content-Length", "0")
        self.end_headers()

    def _authorized(self, path: str) -> bool:
        """When a token is configured, every /api/* route except /api/health needs a bearer token."""
        token = getattr(self.server, "token", None)
        if not token:
            return True
        if not path.startswith("/api/") or path == "/api/health":
            return True
        header = self.headers.get("Authorization") or ""
        return hmac.compare_digest(header, "Bearer " + token)

    def _dispatch(self, method: str) -> None:
        try:
            parsed = urllib.parse.urlparse(self.path)
            path = parsed.path
            q = urllib.parse.parse_qs(parsed.query)
            if not self._authorized(path):
                self._send_json(401, {"error": "unauthorized"})
                return
            if method == "GET":
                self._route_get(path, q)
            elif method == "POST":
                self._route_post(path, q)
            elif method == "PUT":
                self._route_put(path, q)
            else:
                self._send_json(404, {"error": "not found"})
        except PolicyError as e:
            self._send_json(422, {"error": str(e)})
        except Exception:
            try:
                self._send_json(500, {"error": "internal error"})
            except Exception:
                pass

    # ------------------------------------------------------------- routes

    def _route_get(self, path: str, q: dict) -> None:
        store = self.server.store
        if path == "/api/health":
            with self.server.lock:
                self._send_json(200, store.health())
            return
        if path == "/api/overview":
            with self.server.lock:
                self._send_json(200, store.overview())
            return
        if path == "/api/impact":
            with self.server.lock:
                self._send_json(200, store.impact())
            return
        if path == "/api/events":
            try:
                limit = int(self._q(q, "limit", "50"))
                offset = int(self._q(q, "offset", "0"))
            except ValueError:
                self._send_json(400, {"error": "invalid limit or offset"})
                return
            limit = max(0, min(limit, 500))
            offset = max(0, offset)
            with self.server.lock:
                events, total = store.list_events(
                    agent=self._q(q, "agent"),
                    decision=self._q(q, "decision"),
                    limit=limit,
                    offset=offset,
                )
            self._send_json(200, {"events": events, "total": total})
            return
        if path == "/api/agents":
            with self.server.lock:
                self._send_json(200, {"agents": store.list_agents()})
            return
        if path.startswith("/api/agents/"):
            name = urllib.parse.unquote(path[len("/api/agents/"):])
            if not name or "/" in name:
                self._send_json(404, {"error": "not found"})
                return
            with self.server.lock:
                agent = store.get_agent(name)
            if agent is None:
                self._send_json(404, {"error": "agent not found"})
            else:
                self._send_json(200, agent)
            return
        if path == "/api/policy":
            with self.server.lock:
                policy = store.get_active_policy()
            if policy is None:
                self._send_json(404, {"error": "no active policy"})
            else:
                self._send_json(200, policy)
            return
        if path == "/api/policy/versions":
            with self.server.lock:
                self._send_json(200, {"versions": store.list_policy_versions()})
            return
        if path == "/api/approvals":
            status = self._q(q, "status") or "pending"
            with self.server.lock:
                self._send_json(200, {"approvals": store.list_approvals(status)})
            return
        if path == "/api/audit":
            with self.server.lock:
                res = store.audit(
                    from_=self._q(q, "from"),
                    to=self._q(q, "to"),
                    agent=self._q(q, "agent"),
                    decision=self._q(q, "decision"),
                )
            self._send_json(200, res)
            return
        if path == "/api/audit/export.csv":
            filters = {
                "from": self._q(q, "from"),
                "to": self._q(q, "to"),
                "agent": self._q(q, "agent"),
                "decision": self._q(q, "decision"),
            }
            with self.server.lock:
                text = store.export_csv(filters)
            self._send_csv(text)
            return
        if path == "/favicon.ico":
            self.send_response(204)
            self._cors()
            self.send_header("Content-Length", "0")
            self.end_headers()
            return
        if not path.startswith("/api/"):
            self._serve_static(path)
            return
        self._send_json(404, {"error": "not found"})

    def _route_post(self, path: str, q: dict) -> None:
        store = self.server.store
        if path == "/api/events/ingest":
            body = self._json_body()
            if body is None:
                return
            events = body.get("events")
            if not isinstance(events, list):
                self._send_json(400, {"error": "events must be a list"})
                return
            with self.server.lock:
                res = store.add_events(events)
            self._send_json(200, res)
            return
        if path.startswith("/api/agents/") and path.endswith("/pause"):
            name = urllib.parse.unquote(path[len("/api/agents/"):-len("/pause")])
            if not name or "/" in name:
                self._send_json(404, {"error": "not found"})
                return
            body = self._json_body()
            if body is None:
                return
            if not isinstance(body.get("paused"), bool):
                self._send_json(400, {"error": "paused must be a boolean"})
                return
            with self.server.lock:
                agent = store.set_agent_paused(name, body["paused"])
            if agent is None:
                self._send_json(404, {"error": "agent not found"})
            else:
                self._send_json(200, {"agent": agent})
            return
        if path == "/api/policy/dry-run":
            body = self._json_body()
            if body is None:
                return
            if not isinstance(body.get("yaml"), str):
                self._send_json(400, {"error": "yaml is required"})
                return
            try:
                with self.server.lock:
                    res = store.dry_run(body["yaml"])
            except PolicyError as e:
                self._send_json(422, {"error": str(e)})
                return
            self._send_json(200, res)
            return
        if path == "/api/approvals/check":
            body = self._json_body()
            if body is None:
                return
            with self.server.lock:
                res = store.check_approval(
                    str(body.get("agent") or ""),
                    str(body.get("tool") or ""),
                    str(body.get("args_digest") or ""),
                )
            self._send_json(200, res)
            return
        if path.startswith("/api/approvals/") and path.endswith("/decide"):
            approval_id = urllib.parse.unquote(path[len("/api/approvals/"):-len("/decide")])
            if not approval_id or "/" in approval_id:
                self._send_json(404, {"error": "not found"})
                return
            body = self._json_body()
            if body is None:
                return
            action = body.get("action")
            if action not in _ACTIONS:
                self._send_json(400, {"error": "invalid action"})
                return
            by = body.get("by", "")
            with self.server.lock:
                status, payload = store.decide_approval(approval_id, action, by)
            self._send_json(status, payload)
            return
        self._send_json(404, {"error": "not found"})

    def _route_put(self, path: str, q: dict) -> None:
        store = self.server.store
        if path == "/api/policy":
            body = self._json_body()
            if body is None:
                return
            if not isinstance(body.get("yaml"), str):
                self._send_json(400, {"error": "yaml is required"})
                return
            note = body.get("note") or ""
            with self.server.lock:
                result, payload = store.save_policy(body["yaml"], note)
            if result == "invalid":
                self._send_json(422, payload)
            else:
                self._send_json(200, payload)
            return
        self._send_json(404, {"error": "not found"})


def main(argv=None) -> None:
    ap = argparse.ArgumentParser(description="Toolgate local HTTP API")
    ap.add_argument("--host", default="127.0.0.1")
    ap.add_argument("--port", type=int, default=8787)
    ap.add_argument("--db", default="server/data/toolgate.db")
    ap.add_argument("--seed-policy", default=None)
    ap.add_argument("--token", default=None,
                    help="bearer token for /api/* (default: $TOOLGATE_API_TOKEN); required for non-loopback hosts")
    args = ap.parse_args(argv)
    token = args.token or os.environ.get("TOOLGATE_API_TOKEN") or None
    if args.host not in ("127.0.0.1", "localhost", "::1") and not token:
        print("error: refusing to listen on %s without a token — set TOOLGATE_API_TOKEN or pass --token" % args.host,
              file=sys.stderr)
        sys.exit(2)
    server = make_server(args.host, args.port, args.db, args.seed_policy, token=token)
    print(f"toolgate api listening on http://{args.host}:{args.port}" + (" (auth required)" if server.token else ""))
    try:
        server.serve_forever()
    except KeyboardInterrupt:
        pass
    finally:
        server.store.close()
        server.server_close()


if __name__ == "__main__":
    main()
