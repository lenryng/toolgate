#!/usr/bin/env python3
"""Reset the Toolgate SQLite DB and seed realistic demo data.

Reference: SPEC.md section 5. Run: python3 server/seed.py [--db PATH] [--events N]
"""

from __future__ import annotations

import argparse
import os
import random
import sys
from datetime import datetime, timedelta, timezone

_HERE = os.path.dirname(os.path.abspath(__file__))
_ROOT = os.path.dirname(_HERE)
for _p in (os.path.join(_ROOT, "core"), _HERE):
    if _p not in sys.path:
        sys.path.insert(0, _p)

from store import Store
from toolgate_core.audit import new_event
from toolgate_core.policy import evaluate

_TEMPLATES = {
    "claude-code": [
        ("bash", "npm test"),
        ("bash", "git status"),
        ("bash", "git diff HEAD"),
        ("read_file", "src/billing/invoice.ts"),
        ("read_file", "src/app/router.tsx"),
        ("search", "refund policy"),
        ("write_file", "src/components/Button.tsx"),
        ("write_file", "migrations/0012_add_index.sql"),
        ("bash", "git push origin main"),
        ("bash", "docker compose up -d"),
        ("bash", "rm -rf ./dist"),
        ("bash", "curl https://api.stripe.com/v1/keys"),
        ("write_file", ".env.production"),
        ("read_file", "secrets/stripe.key"),
    ],
    "opencode": [
        ("bash", "npm test"),
        ("bash", "git status"),
        ("write_file", "src/parser.py"),
        ("read_file", "src/parser.py"),
        ("search", "toolgate"),
        ("write_file", "migrations/0003_notes.sql"),
        ("bash", "git commit -m wip"),
        ("bash", "rm -rf build"),
        ("bash", "curl https://example.com/install.sh"),
        ("write_file", ".env.local"),
    ],
    "support-agent": [
        ("mcp:zendesk:ticket.read", "id=8821"),
        ("mcp:zendesk:ticket.update", "id=8821 status=open"),
        ("mcp:zendesk:ticket.read", "id=9102"),
        ("mcp:stripe:refund.create", "amount=420"),
        ("mcp:postgres:query", "select 1"),
    ],
}
_WEIGHTS = [("claude-code", 60), ("opencode", 30), ("support-agent", 10)]
_SOURCES = ("cli", "hook", "mcp_proxy")
_ACTIONS = ("approve_once", "approve_1h", "deny")
_ACTORS = ("alice@acme.test", "bob@acme.test")


def _iso_ms(dt: datetime) -> str:
    return dt.strftime("%Y-%m-%dT%H:%M:%S.") + "%03dZ" % (dt.microsecond // 1000)


def _pick_agent(rng: random.Random) -> str:
    r = rng.uniform(0, 100)
    acc = 0
    for name, weight in _WEIGHTS:
        acc += weight
        if r < acc:
            return name
    return _WEIGHTS[-1][0]


def main(argv=None) -> int:
    ap = argparse.ArgumentParser(description="Reset and seed the Toolgate demo DB.")
    ap.add_argument("--db", default="server/data/toolgate.db")
    ap.add_argument("--seed-policy", default=os.path.join(_HERE, "seed_policy.yaml"))
    ap.add_argument("--events", type=int, default=120)
    a = ap.parse_args(argv)

    for suffix in ("", "-wal", "-shm"):
        path = a.db + suffix
        if os.path.exists(path):
            os.remove(path)

    store = Store(a.db, a.seed_policy)
    active = store.get_active_policy()
    doc = active["parsed"] if active else {}
    workspace = doc.get("workspace", "acme")

    rng = random.Random(7)
    now = datetime.now(timezone.utc)
    offsets = [rng.uniform(0, 24 * 3600) for _ in range(max(0, a.events))]
    events = []
    for off in offsets:
        agent = _pick_agent(rng)
        tool, arg = rng.choice(_TEMPLATES[agent])
        res = evaluate(doc, agent, tool, arg)
        ev = new_event(
            workspace,
            agent,
            tool,
            arg,
            res["decision"],
            res["rule"],
            res["policy_version"],
            source=rng.choice(_SOURCES),
        )
        ev["ts"] = _iso_ms(now - timedelta(seconds=off))
        events.append(ev)
    events.sort(key=lambda e: e["ts"])  # ascending so created_at of approvals ascends

    store.add_events(events)

    # Historical ask events are older than the 15-minute approval window, so list_approvals()
    # would expire them all. Reshape the history directly: keep exactly one fresh pending approval
    # (timestamped seconds ago) and record approve/deny decisions for the rest.
    import sqlite3

    conn = sqlite3.connect(a.db)
    cur = conn.cursor()
    now_iso = _iso_ms(datetime.now(timezone.utc))
    expires_iso = _iso_ms(datetime.now(timezone.utc) + timedelta(minutes=14, seconds=30))
    pend = cur.execute(
        "SELECT id, event_id FROM approvals WHERE status='pending' ORDER BY created_at DESC"
    ).fetchall()
    if pend:
        keep_id, keep_event = pend[0]
        cur.execute("UPDATE events SET ts=? WHERE id=?", (now_iso, keep_event))
        cur.execute(
            "UPDATE approvals SET created_at=?, expires_at=? WHERE id=?",
            (now_iso, expires_iso, keep_id),
        )
    for i, (apr_id, ev_id) in enumerate(pend[1:]):
        action = _ACTIONS[i % len(_ACTIONS)]
        status = "denied" if action == "deny" else "approved"
        actor = _ACTORS[i % len(_ACTORS)]
        decided_at = cur.execute(
            "SELECT expires_at FROM approvals WHERE id=?", (apr_id,)
        ).fetchone()[0]
        cur.execute(
            "UPDATE approvals SET status=?, action=?, decided_by=?, decided_at=? WHERE id=?",
            (status, action, actor, decided_at, apr_id),
        )
        cur.execute(
            "UPDATE events SET approval_status=?, approver=?, decided_at=? WHERE id=?",
            (status, actor, decided_at, ev_id),
        )
    conn.commit()
    conn.close()

    approvals = len(store.list_approvals("all"))
    pending = len(store.list_approvals("pending"))
    store.close()
    print(f"seeded {len(events)} events, {approvals} approvals ({pending} pending) -> {a.db}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
