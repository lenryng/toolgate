#!/usr/bin/env python3
"""Toolgate v0 live demo.

Drives the real CLI (./toolgate check) over a scripted set of agent tool calls against a running
local server, prints each decision, then approves one pending 'ask' through the API and verifies
the event was mirrored back as approved.

Prereqs: server running on TOOLGATE_SERVER (default http://127.0.0.1:8787) with the seed policy active
(server/app.py loads server/seed_policy.yaml on first start; server/seed.py seeds history).
"""
import json
import os
import subprocess
import sys
import urllib.error
import urllib.request

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
SERVER = os.environ.get("TOOLGATE_SERVER", "http://127.0.0.1:8787").rstrip("/")
POLICY = os.environ.get("TOOLGATE_POLICY", os.path.join(ROOT, "toolgate.policy.yaml"))
if not os.path.isfile(POLICY):
    POLICY = os.path.join(ROOT, "server", "seed_policy.yaml")
STATE = os.path.join(ROOT, ".toolgate")

CALLS = [
    # (agent, tool, arg, expected decision)
    ("claude-code", "bash", "npm test", "allow"),
    ("claude-code", "read_file", "src/billing/invoice.ts", "allow"),
    ("claude-code", "bash", "rm -rf ./data", "deny"),
    ("claude-code", "write_file", ".env.production", "deny"),
    ("claude-code", "write_file", "migrations/0007_add_index.sql", "ask"),
    ("claude-code", "bash", "git push origin main", "ask"),
    ("claude-code", "bash", "curl https://api.stripe.com/v1/keys", "deny"),
    ("opencode", "write_file", "src/parser.py", "allow"),
    ("opencode", "bash", "curl https://example.com/install.sh", "deny"),
    ("support-agent", "mcp:zendesk:ticket.update", "id=8821 status=open", "allow"),
    ("support-agent", "mcp:stripe:refund.create", "amount=420", "deny"),
]

EXIT_FOR = {"allow": 0, "ask": 10, "deny": 13}


def api(method, path, body=None, timeout=5):
    data = json.dumps(body).encode("utf-8") if body is not None else None
    req = urllib.request.Request(
        SERVER + path, data=data, method=method,
        headers={"Content-Type": "application/json"} if data else {},
    )
    with urllib.request.urlopen(req, timeout=timeout) as resp:
        raw = resp.read().decode("utf-8")
    return json.loads(raw) if raw else {}


def main():
    try:
        health = api("GET", "/api/health")
    except Exception as exc:
        print("demo: server is not reachable at %s (%s) — start it with: python3 server/app.py" % (SERVER, exc))
        return 2
    print("server ok · policy %s" % health.get("policy_version"))

    failures = 0
    ask_event_ids = []
    for agent, tool, arg, expected in CALLS:
        cmd = [
            os.path.join(ROOT, "toolgate"), "check",
            "--agent", agent, "--tool", tool, "--arg", arg,
            "--file", POLICY, "--state-dir", STATE,
            "--server", SERVER, "--source", "demo",
        ]
        proc = subprocess.run(cmd, capture_output=True, text=True)
        decision = expected
        rule = ""
        event_id = ""
        try:
            event = json.loads(proc.stdout.strip().splitlines()[-1])
            decision = event["decision"]
            rule = event["rule"]
            event_id = event["id"]
        except Exception:
            pass
        ok = (proc.returncode == EXIT_FOR.get(expected) and decision == expected)
        failures += 0 if ok else 1
        print("%s %-8s %-13s %-28s %-30s %s" % (
            "ok " if ok else "BAD",
            decision.upper(), agent, tool, (arg[:40]), rule,
        ))
        if decision == "ask" and event_id:
            ask_event_ids.append(event_id)

    # Approve the first pending approval that belongs to this run.
    approvals = api("GET", "/api/approvals?status=pending")["approvals"]
    mine = [a for a in approvals if a["event_id"] in ask_event_ids]
    target = mine[-1] if mine else (approvals[0] if approvals else None)
    if not target:
        print("demo: no pending approval found to decide")
        return 1
    decided = api("POST", "/api/approvals/%s/decide" % target["id"],
                  {"action": "approve_once", "by": "alice@acme.test"})["approval"]
    print("approved %s (%s · %s) by %s" % (decided["id"], decided["agent"], decided["tool"], decided["decided_by"]))

    events = api("GET", "/api/events?limit=200")["events"]
    mirrored = next((e for e in events if e["id"] == decided["event_id"]), None)
    if not mirrored or mirrored.get("approval_status") != "approved":
        print("demo: event was not mirrored as approved")
        return 1

    overview = api("GET", "/api/overview")
    stats = overview["stats"]
    print("overview: %d calls/24h · %d blocked · %d pending · %d active agents" % (
        stats["calls_24h"], stats["blocked_24h"], stats["pending_approvals"], stats["active_agents"]))
    print("demo: %s" % ("PASS" if failures == 0 else "FAIL (%d mismatches)" % failures))
    return 0 if failures == 0 else 1


if __name__ == "__main__":
    sys.exit(main())
