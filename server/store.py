"""SQLite data layer for the Toolgate local API.

Reference: SPEC.md section 5, contracts/api.yaml (x-storage), contracts/events.schema.json.
"""

from __future__ import annotations

import csv
import io
import json
import os
import secrets
import sqlite3
from datetime import datetime, timedelta, timezone

import yaml

from toolgate_core.policy import (
    PolicyError,
    evaluate,
    load_policy,
    policy_version,
    validate_policy,
)

_VERSION = "0.2.0"

_SCHEMA = """
CREATE TABLE IF NOT EXISTS events (
    id TEXT PRIMARY KEY,
    ts TEXT,
    workspace TEXT,
    agent TEXT,
    tool TEXT,
    args_digest TEXT,
    args_preview TEXT,
    args_json TEXT NULL,
    decision TEXT,
    rule TEXT,
    policy_version TEXT,
    source TEXT,
    duration_ms INTEGER NULL,
    approval_status TEXT,
    approver TEXT NULL,
    decided_at TEXT NULL,
    meta_json TEXT NULL
);
CREATE TABLE IF NOT EXISTS policies (
    version TEXT PRIMARY KEY,
    yaml TEXT,
    created_at TEXT,
    active INTEGER,
    note TEXT
);
CREATE TABLE IF NOT EXISTS approvals (
    id TEXT PRIMARY KEY,
    event_id TEXT,
    agent TEXT,
    tool TEXT,
    args_preview TEXT,
    rule TEXT,
    status TEXT,
    created_at TEXT,
    expires_at TEXT,
    decided_by TEXT NULL,
    decided_at TEXT NULL,
    action TEXT NULL,
    consumed_at TEXT NULL
);
CREATE TABLE IF NOT EXISTS agents_state (
    name TEXT PRIMARY KEY,
    paused INTEGER DEFAULT 0
);
"""


class Store:
    """SQLite-backed store for events, policies, approvals and agent state."""

    def __init__(self, db_path: str, seed_policy_path: str | None = None):
        d = os.path.dirname(db_path)
        if d:
            os.makedirs(d, exist_ok=True)
        self.conn = sqlite3.connect(db_path, check_same_thread=False)
        self.conn.row_factory = sqlite3.Row
        self.conn.executescript(_SCHEMA)
        cols = {row["name"] for row in self.conn.execute("PRAGMA table_info(approvals)").fetchall()}
        if "consumed_at" not in cols:
            self.conn.execute("ALTER TABLE approvals ADD COLUMN consumed_at TEXT NULL")
        self.conn.commit()
        n = self.conn.execute("SELECT COUNT(*) AS n FROM policies").fetchone()["n"]
        if n == 0 and seed_policy_path and os.path.exists(seed_policy_path):
            with open(seed_policy_path, "r", encoding="utf-8") as f:
                text = f.read()
            doc = load_policy(text)
            self.conn.execute(
                "INSERT INTO policies (version, yaml, created_at, active, note) "
                "VALUES (?, ?, ?, 1, 'seed')",
                (policy_version(doc), text, self._now_iso()),
            )
            self.conn.commit()

    # ------------------------------------------------------------------ helpers

    @staticmethod
    def _now_iso() -> str:
        dt = datetime.now(timezone.utc)
        return dt.strftime("%Y-%m-%dT%H:%M:%S") + ".%03dZ" % (dt.microsecond // 1000)

    @staticmethod
    def _event_row(row: sqlite3.Row) -> dict:
        args = json.loads(row["args_json"]) if row["args_json"] is not None else None
        meta = json.loads(row["meta_json"]) if row["meta_json"] is not None else None
        return {
            "id": row["id"],
            "ts": row["ts"],
            "workspace": row["workspace"],
            "agent": row["agent"],
            "tool": row["tool"],
            "args_digest": row["args_digest"],
            "args_preview": row["args_preview"],
            "args": args,
            "decision": row["decision"],
            "rule": row["rule"],
            "policy_version": row["policy_version"],
            "source": row["source"],
            "duration_ms": row["duration_ms"],
            "approval_status": row["approval_status"],
            "approver": row["approver"],
            "decided_at": row["decided_at"],
            "meta": meta,
        }

    def _active_policy_row(self) -> sqlite3.Row | None:
        return self.conn.execute(
            "SELECT * FROM policies WHERE active = 1 ORDER BY created_at DESC LIMIT 1"
        ).fetchone()

    def _approval_timeout_minutes(self) -> int:
        row = self._active_policy_row()
        if row:
            doc = yaml.safe_load(row["yaml"])
            if isinstance(doc, dict):
                return int((doc.get("defaults") or {}).get("approval_timeout_minutes") or 15)
        return 15

    # ------------------------------------------------------------------- events

    def add_events(self, events: list[dict]) -> dict:
        accepted = duplicates = approvals_created = 0
        created: list[dict] = []
        cur = self.conn.cursor()
        timeout_min = self._approval_timeout_minutes()
        now_iso = self._now_iso()
        for e in events:
            try:
                cur.execute(
                    "INSERT OR IGNORE INTO events ("
                    "id, ts, workspace, agent, tool, args_digest, args_preview, args_json, "
                    "decision, rule, policy_version, source, duration_ms, approval_status, "
                    "approver, decided_at, meta_json) "
                    "VALUES (?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?)",
                    (
                        e.get("id"),
                        e.get("ts"),
                        e.get("workspace"),
                        e.get("agent"),
                        e.get("tool"),
                        e.get("args_digest"),
                        e.get("args_preview"),
                        json.dumps(e["args"]) if e.get("args") is not None else None,
                        e.get("decision"),
                        e.get("rule"),
                        e.get("policy_version"),
                        e.get("source"),
                        e.get("duration_ms"),
                        e.get("approval_status", "none"),
                        e.get("approver"),
                        e.get("decided_at"),
                        json.dumps(e["meta"]) if e.get("meta") is not None else None,
                    ),
                )
            except sqlite3.IntegrityError:
                continue
            if cur.rowcount == 1:
                accepted += 1
                if e.get("approval_status") == "pending":
                    ts = e.get("ts") or now_iso
                    dt = datetime.strptime(ts.replace("Z", "+0000"), "%Y-%m-%dT%H:%M:%S.%f%z")
                    if dt.tzinfo is None:
                        dt = dt.replace(tzinfo=timezone.utc)
                    expires = (dt + timedelta(minutes=timeout_min)).astimezone(timezone.utc)
                    expires_at = expires.strftime("%Y-%m-%dT%H:%M:%S") + ".%03dZ" % (
                        expires.microsecond // 1000)
                    apr_id = "apr_" + secrets.token_hex(6)
                    cur.execute(
                        "INSERT INTO approvals (id, event_id, agent, tool, args_preview, rule, "
                        "status, created_at, expires_at, decided_by, decided_at, action) "
                        "VALUES (?,?,?,?,?,?,?,?,?,?,?,?)",
                        (
                            apr_id,
                            e.get("id"),
                            e.get("agent"),
                            e.get("tool"),
                            e.get("args_preview"),
                            e.get("rule"),
                            "pending",
                            ts,
                            expires_at,
                            None,
                            None,
                            None,
                        ),
                    )
                    created.append({"id": apr_id, "event_id": e.get("id")})
                    approvals_created += 1
            else:
                duplicates += 1
        self.conn.commit()
        return {"accepted": accepted, "duplicates": duplicates, "approvals_created": approvals_created,
                "approvals": created}

    def list_events(self, agent=None, decision=None, limit=50, offset=0):
        where, params = [], []
        if agent is not None:
            where.append("agent = ?")
            params.append(agent)
        if decision is not None:
            where.append("decision = ?")
            params.append(decision)
        sql = "SELECT * FROM events"
        where_sql = (" WHERE " + " AND ".join(where)) if where else ""
        total = self.conn.execute(
            "SELECT COUNT(*) AS n FROM events" + where_sql, params).fetchone()["n"]
        cur = self.conn.execute(
            sql + where_sql + " ORDER BY ts DESC, id DESC LIMIT ? OFFSET ?",
            params + [limit, offset],
        )
        return [self._event_row(r) for r in cur.fetchall()], total

    # ------------------------------------------------------------------- agents

    def list_agents(self) -> list[dict]:
        policy = self.get_active_policy()
        pagents = (policy["parsed"].get("agents") or {}) if policy else {}
        names = list(pagents.keys())
        for r in self.conn.execute("SELECT DISTINCT agent FROM events ORDER BY agent"):
            if r["agent"] not in names:
                names.append(r["agent"])
        now = datetime.now(timezone.utc)
        cutoff_24h = (now - timedelta(days=1)).strftime("%Y-%m-%dT%H:%M:%S")
        online_cutoff = (now - timedelta(minutes=15)).strftime("%Y-%m-%dT%H:%M:%S")
        pv = policy["version"] if policy else ""
        out = []
        for name in names:
            calls_24h = self.conn.execute(
                "SELECT COUNT(*) AS n FROM events WHERE agent = ? AND ts >= ?",
                (name, cutoff_24h),
            ).fetchone()["n"]
            blocked_24h = self.conn.execute(
                "SELECT COUNT(*) AS n FROM events WHERE agent = ? AND decision = 'deny' AND ts >= ?",
                (name, cutoff_24h),
            ).fetchone()["n"]
            pending = self.conn.execute(
                "SELECT COUNT(*) AS n FROM approvals WHERE agent = ? AND status = 'pending'",
                (name,),
            ).fetchone()["n"]
            last_seen = self.conn.execute(
                "SELECT MAX(ts) AS m FROM events WHERE agent = ?", (name,)
            ).fetchone()["m"]
            prow = self.conn.execute(
                "SELECT paused FROM agents_state WHERE name = ?", (name,)).fetchone()
            paused = bool(prow["paused"]) if prow else False
            if paused:
                status = "paused"
            elif last_seen and last_seen >= online_cutoff:
                status = "online"
            else:
                status = "idle"
            out.append({
                "name": name,
                "status": status,
                "last_seen": last_seen,
                "calls_24h": calls_24h,
                "blocked_24h": blocked_24h,
                "pending_approvals": pending,
                "paused": paused,
                "policy_version": pv,
            })
        return out

    def get_agent(self, name: str) -> dict | None:
        policy = self.get_active_policy()
        pagents = (policy["parsed"].get("agents") or {}) if policy else {}
        in_policy = name in pagents
        has_events = self.conn.execute(
            "SELECT 1 AS x FROM events WHERE agent = ? LIMIT 1", (name,)
        ).fetchone()
        if not in_policy and not has_events:
            return None
        body = pagents.get(name) or {}
        now = datetime.now(timezone.utc)
        cutoff_24h = (now - timedelta(days=1)).strftime("%Y-%m-%dT%H:%M:%S")
        midnight = now.strftime("%Y-%m-%d") + "T00:00:00.000Z"
        calls_24h = self.conn.execute(
            "SELECT COUNT(*) AS n FROM events WHERE agent = ? AND ts >= ?", (name, cutoff_24h)
        ).fetchone()["n"]
        calls_today = self.conn.execute(
            "SELECT COUNT(*) AS n FROM events WHERE agent = ? AND ts >= ?", (name, midnight)
        ).fetchone()["n"]
        blocked_24h = self.conn.execute(
            "SELECT COUNT(*) AS n FROM events WHERE agent = ? AND decision = 'deny' AND ts >= ?",
            (name, cutoff_24h),
        ).fetchone()["n"]
        last_seen = self.conn.execute(
            "SELECT MAX(ts) AS m FROM events WHERE agent = ?", (name,)
        ).fetchone()["m"]
        prow = self.conn.execute(
            "SELECT paused FROM agents_state WHERE name = ?", (name,)).fetchone()
        paused = bool(prow["paused"]) if prow else False
        pending = self.conn.execute(
            "SELECT COUNT(*) AS n FROM approvals WHERE agent = ? AND status = 'pending'",
            (name,),
        ).fetchone()["n"]
        online_cutoff = (now - timedelta(minutes=15)).strftime("%Y-%m-%dT%H:%M:%S")
        if paused:
            status = "paused"
        elif last_seen and last_seen >= online_cutoff:
            status = "online"
        else:
            status = "idle"
        summary = {
            "name": name,
            "status": status,
            "last_seen": last_seen,
            "calls_24h": calls_24h,
            "blocked_24h": blocked_24h,
            "pending_approvals": pending,
            "paused": paused,
            "policy_version": policy["version"] if policy else "",
        }
        events, _ = self.list_events(agent=name, limit=50)
        return {
            "agent": summary,
            "policy": {
                "allow": body.get("allow", []),
                "ask": body.get("ask", []),
                "deny": body.get("deny", []),
                "limits": body.get("limits", {}),
            },
            "usage": {"calls_24h": calls_24h, "calls_today": calls_today, "blocked_24h": blocked_24h},
            "events": events,
        }

    def set_agent_paused(self, name: str, paused: bool) -> dict | None:
        self.conn.execute(
            "INSERT INTO agents_state (name, paused) VALUES (?, ?) "
            "ON CONFLICT(name) DO UPDATE SET paused = excluded.paused",
            (name, int(bool(paused))),
        )
        self.conn.commit()
        for a in self.list_agents():
            if a["name"] == name:
                return a
        return None

    # ------------------------------------------------------------------- policy

    def get_active_policy(self) -> dict | None:
        row = self._active_policy_row()
        if not row:
            return None
        parsed = yaml.safe_load(row["yaml"])
        return {"version": row["version"], "yaml": row["yaml"], "parsed": parsed}

    def list_policy_versions(self) -> list[dict]:
        return [
            {
                "version": r["version"],
                "created_at": r["created_at"],
                "active": bool(r["active"]),
                "note": r["note"],
            }
            for r in self.conn.execute(
                "SELECT version, created_at, active, note FROM policies ORDER BY created_at DESC"
            )
        ]

    def save_policy(self, yaml_text: str, note: str = "") -> tuple[str, dict]:
        try:
            doc = load_policy(yaml_text)
        except PolicyError as e:
            return ("invalid", {"error": str(e)})
        version = policy_version(doc)
        row = self.conn.execute(
            "SELECT * FROM policies WHERE version = ? AND active = 1", (version,)
        ).fetchone()
        if row:
            return ("unchanged", {
                "version": version,
                "previous_version": version,
                "created_at": row["created_at"],
            })
        prev = self._active_policy_row()
        previous_version = prev["version"] if prev else None
        created_at = self._now_iso()
        self.conn.execute("UPDATE policies SET active = 0 WHERE active = 1")
        self.conn.execute(
            "INSERT INTO policies (version, yaml, created_at, active, note) VALUES (?, ?, ?, 1, ?)",
            (version, yaml_text, created_at, note),
        )
        self.conn.commit()
        return ("created", {
            "version": version,
            "previous_version": previous_version,
            "created_at": created_at,
        })

    def dry_run(self, yaml_text: str) -> dict:
        doc = load_policy(yaml_text)
        rows = self.conn.execute(
            "SELECT * FROM events ORDER BY ts DESC LIMIT 500").fetchall()
        evaluated = would_allow = would_ask = would_deny = 0
        changed = []
        for r in rows:
            raw = json.loads(r["args_json"]) if r["args_json"] is not None else None
            args = raw if isinstance(raw, dict) else {}
            arg = args.get("arg") if "arg" in args else r["args_preview"]
            if not isinstance(arg, str):
                arg = r["args_preview"]
            res = evaluate(doc, r["agent"], r["tool"], arg)
            decision = res["decision"]
            evaluated += 1
            if decision == "allow":
                would_allow += 1
            elif decision == "ask":
                would_ask += 1
            else:
                would_deny += 1
            if decision != r["decision"] and len(changed) < 50:
                changed.append({
                    "event_id": r["id"],
                    "agent": r["agent"],
                    "tool": r["tool"],
                    "args_preview": r["args_preview"],
                    "from": r["decision"],
                    "to": decision,
                    "rule": res["rule"],
                })
        return {
            "evaluated": evaluated,
            "would_allow": would_allow,
            "would_ask": would_ask,
            "would_deny": would_deny,
            "changed": changed,
        }

    # --------------------------------------------------------------- approvals

    def _approval_row(self, row: sqlite3.Row) -> dict:
        return {
            "id": row["id"],
            "event_id": row["event_id"],
            "agent": row["agent"],
            "tool": row["tool"],
            "args_preview": row["args_preview"],
            "rule": row["rule"],
            "status": row["status"],
            "created_at": row["created_at"],
            "expires_at": row["expires_at"],
            "decided_by": row["decided_by"],
            "decided_at": row["decided_at"],
            "action": row["action"],
            "consumed_at": row["consumed_at"],
        }

    def _expire(self) -> None:
        now = self._now_iso()
        self.conn.execute(
            "UPDATE approvals SET status = 'expired' "
            "WHERE status = 'pending' AND expires_at <= ?",
            (now,),
        )
        self.conn.execute(
            "UPDATE events SET approval_status = 'expired' "
            "WHERE approval_status = 'pending' AND id IN ("
            "SELECT event_id FROM approvals WHERE status = 'expired')"
        )
        self.conn.commit()

    def list_approvals(self, status: str = "pending") -> list[dict]:
        self._expire()
        if status == "all":
            rows = self.conn.execute(
                "SELECT * FROM approvals ORDER BY created_at DESC").fetchall()
        else:
            rows = self.conn.execute(
                "SELECT * FROM approvals WHERE status = ? ORDER BY created_at DESC",
                (status,),
            ).fetchall()
        return [self._approval_row(r) for r in rows]

    def decide_approval(self, approval_id: str, action: str, by: str) -> tuple[int, dict]:
        self._expire()
        row = self.conn.execute(
            "SELECT * FROM approvals WHERE id = ?", (approval_id,)).fetchone()
        if not row:
            return (404, {"error": "approval not found"})
        if row["status"] != "pending":
            return (409, {"error": "approval is not pending"})
        if action not in ("approve_once", "approve_1h", "deny"):
            return (400, {"error": "invalid action"})
        status = "approved" if action in ("approve_once", "approve_1h") else "denied"
        decided_at = self._now_iso()
        self.conn.execute(
            "UPDATE approvals SET status = ?, decided_by = ?, decided_at = ?, action = ? "
            "WHERE id = ?",
            (status, by, decided_at, action, approval_id),
        )
        self.conn.execute(
            "UPDATE events SET approval_status = ?, approver = ?, decided_at = ? "
            "WHERE id = ?",
            (status, by, decided_at, row["event_id"]),
        )
        self.conn.commit()
        updated = self.conn.execute(
            "SELECT * FROM approvals WHERE id = ?", (approval_id,)).fetchone()
        return (200, {"approval": self._approval_row(updated)})

    @staticmethod
    def _parse_iso(value: str | None):
        if not value:
            return None
        try:
            dt = datetime.strptime(value.replace("Z", "+0000"), "%Y-%m-%dT%H:%M:%S.%f%z")
        except (ValueError, AttributeError):
            return None
        return dt.astimezone(timezone.utc)

    def check_approval(self, agent: str, tool: str, args_digest: str) -> dict:
        """Find an approved grant for this exact call.

        ``approve_once`` is consumed by the first matching check; ``approve_1h`` is reusable for one
        hour after it was decided. Returns ``{"approved": True, ...}`` or ``{"approved": False}``.
        """
        self._expire()
        if not agent or not tool or not args_digest:
            return {"approved": False}
        rows = self.conn.execute(
            "SELECT a.*, e.args_digest AS args_digest FROM approvals a "
            "JOIN events e ON e.id = a.event_id "
            "WHERE a.status = 'approved' AND a.agent = ? AND a.tool = ? "
            "AND e.args_digest = ? AND a.consumed_at IS NULL "
            "ORDER BY a.decided_at ASC",
            (agent, tool, args_digest),
        ).fetchall()
        now = datetime.now(timezone.utc)
        now_iso = self._now_iso()
        for row in rows:
            action = row["action"]
            if action == "approve_once":
                self.conn.execute(
                    "UPDATE approvals SET consumed_at = ? WHERE id = ?", (now_iso, row["id"]))
                self.conn.commit()
                return {"approved": True, "approval_id": row["id"], "action": action,
                        "scope": "once", "approver": row["decided_by"]}
            if action == "approve_1h":
                decided = self._parse_iso(row["decided_at"])
                if decided is not None and (now - decided).total_seconds() <= 3600:
                    return {"approved": True, "approval_id": row["id"], "action": action,
                            "scope": "1h", "approver": row["decided_by"]}
        return {"approved": False}

    # ------------------------------------------------------------------- audit

    def _bounds(self, value: str, end: bool = False) -> str:
        if len(value) == 10:  # YYYY-MM-DD
            return value + ("T23:59:59.999Z" if end else "T00:00:00.000Z")
        return value

    def audit(self, from_=None, to=None, agent=None, decision=None) -> dict:
        where, params = [], []
        if from_:
            where.append("ts >= ?")
            params.append(self._bounds(from_))
        if to:
            where.append("ts <= ?")
            params.append(self._bounds(to, end=True))
        if agent:
            where.append("agent = ?")
            params.append(agent)
        if decision:
            where.append("decision = ?")
            params.append(decision)
        sql = "SELECT * FROM events"
        if where:
            sql += " WHERE " + " AND ".join(where)
        rows = self.conn.execute(sql + " ORDER BY ts DESC", params).fetchall()
        events = [self._event_row(r) for r in rows]
        summary = {
            "total": len(events),
            "allowed": sum(1 for e in events if e["decision"] == "allow"),
            "asked": sum(1 for e in events if e["decision"] == "ask"),
            "denied": sum(1 for e in events if e["decision"] == "deny"),
        }
        return {"rows": events, "summary": summary, "policy_versions": self.list_policy_versions()}

    def export_csv(self, filters: dict) -> str:
        res = self.audit(
            from_=filters.get("from"),
            to=filters.get("to"),
            agent=filters.get("agent"),
            decision=filters.get("decision"),
        )
        buf = io.StringIO()
        writer = csv.writer(buf)
        writer.writerow([
            "id", "ts", "workspace", "agent", "tool", "decision", "rule",
            "policy_version", "approval_status", "approver", "args_preview", "args_digest",
        ])
        for e in res["rows"]:
            writer.writerow([
                e["id"], e["ts"], e["workspace"], e["agent"], e["tool"], e["decision"],
                e["rule"], e["policy_version"], e["approval_status"], e["approver"] or "",
                e["args_preview"], e["args_digest"],
            ])
        return buf.getvalue()

    # ---------------------------------------------------- overview / health

    def overview(self) -> dict:
        agents = self.list_agents()
        cutoff = (datetime.now(timezone.utc) - timedelta(days=1)).strftime("%Y-%m-%dT%H:%M:%S")
        calls_24h = self.conn.execute(
            "SELECT COUNT(*) AS n FROM events WHERE ts >= ?", (cutoff,)).fetchone()["n"]
        blocked_24h = self.conn.execute(
            "SELECT COUNT(*) AS n FROM events WHERE ts >= ? AND decision = 'deny'",
            (cutoff,),
        ).fetchone()["n"]
        pending = self.conn.execute(
            "SELECT COUNT(*) AS n FROM approvals WHERE status = 'pending'").fetchone()["n"]
        policy = self.get_active_policy()
        recent = self.conn.execute(
            "SELECT * FROM events ORDER BY ts DESC, id DESC LIMIT 20").fetchall()
        return {
            "stats": {
                "calls_24h": calls_24h,
                "blocked_24h": blocked_24h,
                "pending_approvals": pending,
                "active_agents": sum(1 for a in agents if a["status"] == "online"),
            },
            "agents": agents,
            "recent_events": [self._event_row(r) for r in recent],
            "policy_version": policy["version"] if policy else "",
        }

    def health(self) -> dict:
        policy = self.get_active_policy()
        return {
            "status": "ok",
            "version": _VERSION,
            "policy_version": policy["version"] if policy else "",
        }

    # --------------------------------------------------------------- impact

    def impact(self, bench_path: str | None = None) -> dict:
        """Before/after numbers for the Clear map band. Every claim carries its formula."""
        active = self.get_active_policy()
        yaml_text = active["yaml"] if active else ""
        version = active["version"] if active else ""
        policy_tokens = max(1, len(yaml_text) // 4) if yaml_text else 0

        total = self.conn.execute("SELECT COUNT(*) AS n FROM events").fetchone()["n"]
        denied = self.conn.execute("SELECT COUNT(*) AS n FROM events WHERE decision = 'deny'").fetchone()["n"]
        asks = self.conn.execute("SELECT COUNT(*) AS n FROM events WHERE decision = 'ask'").fetchone()["n"]
        approved = self.conn.execute("SELECT COUNT(*) AS n FROM approvals WHERE status = 'approved'").fetchone()["n"]
        expired = self.conn.execute("SELECT COUNT(*) AS n FROM approvals WHERE status = 'expired'").fetchone()["n"]
        limit_stops = self.conn.execute("SELECT COUNT(*) AS n FROM events WHERE rule LIKE 'limit:%'").fetchone()["n"]
        today = datetime.now(timezone.utc).strftime("%Y-%m-%d")
        events_today = self.conn.execute(
            "SELECT COUNT(*) AS n FROM events WHERE substr(ts, 1, 10) = ?", (today,)
        ).fetchone()["n"]

        spend_today = 0.0
        tokens_today = 0
        for row in self.conn.execute(
            "SELECT meta_json FROM events WHERE substr(ts, 1, 10) = ? AND rule NOT LIKE 'limit:%'", (today,)
        ).fetchall():
            try:
                meta = json.loads(row["meta_json"] or "{}")
            except ValueError:
                meta = {}
            usage = meta.get("usage") if isinstance(meta, dict) else None
            if isinstance(usage, dict):
                cost = usage.get("cost_usd")
                if isinstance(cost, (int, float)) and not isinstance(cost, bool):
                    spend_today += float(cost)
                try:
                    tokens_today += int(usage.get("input_tokens") or 0) + int(usage.get("output_tokens") or 0)
                except (TypeError, ValueError):
                    pass

        rows = self.conn.execute("SELECT * FROM events").fetchall()
        if rows:
            bytes_per_event = int(round(
                sum(len(json.dumps(self._event_row(r), ensure_ascii=False)) for r in rows) / len(rows)
            ))
        else:
            bytes_per_event = 0

        bench = None
        if bench_path is None:
            root = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
            bench_path = os.path.join(root, "bench", "latest.json")
        if bench_path and os.path.isfile(bench_path):
            try:
                with open(bench_path, "r", encoding="utf-8") as fh:
                    bench = json.load(fh)
            except (OSError, ValueError):
                bench = None

        claims = [
            {
                "id": "overhead",
                "label": "Policy tokens per request",
                "before": ("~%d tokens in the prompt" % policy_tokens) if policy_tokens else "rules in the prompt",
                "after": "0 tokens",
                "note": "instruction block = policy YAML chars / 4 (estimate); Toolgate evaluates the file in code, so nothing is added to the prompt",
            },
            {
                "id": "audit",
                "label": "Audit footprint per call",
                "before": "KB-MB (full prompt/response trace)",
                "after": ("~%d B (metadata only)" % bytes_per_event) if bytes_per_event else "metadata only",
                "note": "mean size of stored event rows in this workspace; no prompt or response text is stored",
            },
            {
                "id": "blocked",
                "label": "Blocked before execution",
                "before": "0",
                "after": "%d calls" % denied,
                "note": "count of events with decision = deny (policy rules + limit stops)",
            },
            {
                "id": "budget",
                "label": "Budget & kill switch",
                "before": "off — nothing stops a runaway agent",
                "after": "on — %d limit stops · $%.2f spent today" % (limit_stops, spend_today),
                "note": "enforced in check/hook before the policy rules: limit:max_calls_per_day, limit:max_spend_usd, limit:paused",
            },
        ]

        return {
            "generated_at": self._now_iso(),
            "policy_version": version,
            "live": {
                "total_events": total,
                "denied_before_execution": denied,
                "asks_paused": asks,
                "approved": approved,
                "expired": expired,
                "limit_stops": limit_stops,
                "bytes_per_event": bytes_per_event,
                "events_today": events_today,
                "spend_today_usd": round(spend_today, 4),
                "tokens_today": tokens_today,
            },
            "claims": claims,
            "bench": bench,
        }

    def close(self) -> None:
        self.conn.close()
