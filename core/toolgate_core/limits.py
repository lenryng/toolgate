"""Per-agent runtime limits enforced by the gate itself.

Two checks run before the policy rules:

* ``limit:paused``            — the agent's kill switch is on in the dashboard (agents_state.paused).
* ``limit:max_calls_per_day`` — the agent already used today's call budget from ``limits``.
* ``limit:max_spend_usd``     — today's estimated token spend reached ``limits.max_spend_usd``.

All depend only on local state: the JSONL audit log and the server's SQLite file (read-only).
"""
from __future__ import annotations

import datetime
import json
import os
import sqlite3

from .policy import policy_version


def _today_utc(now: datetime.datetime | None = None) -> str:
    return (now or datetime.datetime.now(datetime.timezone.utc)).strftime("%Y-%m-%d")


def _default_db_path() -> str:
    here = os.path.dirname(os.path.abspath(__file__))  # core/toolgate_core
    root = os.path.dirname(os.path.dirname(here))
    return os.environ.get("TOOLGATE_DB") or os.path.join(root, "server", "data", "toolgate.db")


def count_calls_today(state_dir: str, agent: str, now: datetime.datetime | None = None) -> int:
    """Count non-limit events for ``agent`` in the local JSONL log whose UTC date is today."""
    path = os.path.join(os.path.expanduser(state_dir), "events.jsonl")
    if not os.path.isfile(path):
        return 0
    day = _today_utc(now)
    count = 0
    try:
        with open(path, "r", encoding="utf-8") as fh:
            for line in fh:
                line = line.strip()
                if not line:
                    continue
                try:
                    event = json.loads(line)
                except ValueError:
                    continue
                if not isinstance(event, dict) or event.get("agent") != agent:
                    continue
                if str(event.get("ts", ""))[:10] != day:
                    continue
                if str(event.get("rule", "")).startswith("limit:"):
                    continue  # limit denials don't consume budget
                count += 1
    except OSError:
        return 0
    return count


def spend_today(state_dir: str, agent: str, now: datetime.datetime | None = None) -> float:
    """Sum meta.usage.cost_usd over today's non-limit events for ``agent`` in the local JSONL log."""
    path = os.path.join(os.path.expanduser(state_dir), "events.jsonl")
    if not os.path.isfile(path):
        return 0.0
    day = _today_utc(now)
    total = 0.0
    try:
        with open(path, "r", encoding="utf-8") as fh:
            for line in fh:
                line = line.strip()
                if not line:
                    continue
                try:
                    event = json.loads(line)
                except ValueError:
                    continue
                if not isinstance(event, dict) or event.get("agent") != agent:
                    continue
                if str(event.get("ts", ""))[:10] != day:
                    continue
                if str(event.get("rule", "")).startswith("limit:"):
                    continue
                meta = event.get("meta")
                usage = meta.get("usage") if isinstance(meta, dict) else None
                if isinstance(usage, dict):
                    cost = usage.get("cost_usd")
                    if isinstance(cost, (int, float)) and not isinstance(cost, bool):
                        total += float(cost)
    except OSError:
        return 0.0
    return total


def is_paused(agent: str, db_path: str | None = None) -> bool:
    """True when the dashboard kill switch has paused ``agent`` (best effort, local read-only)."""
    path = os.path.expanduser(db_path or _default_db_path())
    if not os.path.isfile(path):
        return False
    try:
        con = sqlite3.connect("file:%s?mode=ro" % path, uri=True, timeout=0.2)
        try:
            row = con.execute("SELECT paused FROM agents_state WHERE name = ?", (agent,)).fetchone()
        finally:
            con.close()
        return bool(row and row[0])
    except sqlite3.Error:
        return False


def enforce_limits(doc: dict, agent: str, state_dir: str,
                   now: datetime.datetime | None = None,
                   db_path: str | None = None,
                   extra_cost_usd: float = 0.0) -> dict | None:
    """Return a deny decision when a runtime limit is hit, else ``None``."""
    version = policy_version(doc)
    if is_paused(agent, db_path=db_path):
        return {"decision": "deny", "rule": "limit:paused", "policy_version": version}
    body = (doc.get("agents") or {}).get(agent) or {}
    limits = body.get("limits") if isinstance(body, dict) else None
    cap = limits.get("max_calls_per_day") if isinstance(limits, dict) else None
    if isinstance(cap, int) and not isinstance(cap, bool) and cap > 0:
        if count_calls_today(state_dir, agent, now=now) >= cap:
            return {"decision": "deny", "rule": "limit:max_calls_per_day", "policy_version": version}
    spend_cap = limits.get("max_spend_usd") if isinstance(limits, dict) else None
    if isinstance(spend_cap, (int, float)) and not isinstance(spend_cap, bool) and spend_cap > 0:
        try:
            upcoming = float(extra_cost_usd or 0.0)
        except (TypeError, ValueError):
            upcoming = 0.0
        if spend_today(state_dir, agent, now=now) + upcoming >= float(spend_cap):
            return {"decision": "deny", "rule": "limit:max_spend_usd", "policy_version": version}
    return None
