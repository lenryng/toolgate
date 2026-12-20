"""Audit event helpers for toolgate.

Stdlib only. Events follow contracts/events.schema.json.
"""

import datetime
import hashlib
import json
import os
import secrets
import sys
import urllib.request
import urllib.error
from typing import Any, Dict, List, Optional

__all__ = ["new_event", "append_event", "read_events", "ship_events", "ship_events_response", "args_digest"]

EVENT_KEYS = (
    "id", "ts", "workspace", "agent", "tool", "args_digest", "args_preview",
    "args", "decision", "rule", "policy_version", "source", "duration_ms",
    "approval_status", "approver", "decided_at", "meta",
)

PREVIEW_MAX = 200


def new_event(
    workspace: str,
    agent: str,
    tool: str,
    arg: str,
    decision: str,
    rule: str,
    policy_version: str,
    source: str = "cli",
    args: Optional[Dict[str, Any]] = None,
    args_preview: Optional[str] = None,
    duration_ms: Optional[int] = None,
    meta: Optional[Dict[str, Any]] = None,
) -> Dict[str, Any]:
    """Build one audit event dict with exactly the contract key set."""
    event_id = "evt_" + secrets.token_hex(6)  # 12 lowercase hex chars
    now = datetime.datetime.now(datetime.timezone.utc)
    ts = now.strftime("%Y-%m-%dT%H:%M:%S.") + "%03dZ" % (now.microsecond // 1000)

    args_obj = args if isinstance(args, dict) else {"arg": arg}
    digest_payload = json.dumps(
        args_obj, sort_keys=True, separators=(",", ":"), ensure_ascii=False
    ).encode("utf-8")
    args_digest = "sha256:" + hashlib.sha256(digest_payload).hexdigest()

    preview = args_preview if args_preview is not None else str(arg)
    preview = preview[:PREVIEW_MAX]

    approval_status = "pending" if decision == "ask" else "none"

    event = {
        "id": event_id,
        "ts": ts,
        "workspace": workspace,
        "agent": agent,
        "tool": tool,
        "args_digest": args_digest,
        "args_preview": preview,
        "args": args_obj,
        "decision": decision,
        "rule": rule,
        "policy_version": policy_version,
        "source": source,
        "duration_ms": duration_ms,
        "approval_status": approval_status,
        "approver": None,
        "decided_at": None,
        "meta": meta if isinstance(meta, dict) else {},
    }
    return event


def args_digest(arg: str) -> str:
    """Digest for a single-argument tool call — identical to what new_event computes."""
    payload = json.dumps({"arg": arg}, sort_keys=True, separators=(",", ":"), ensure_ascii=False)
    return "sha256:" + hashlib.sha256(payload.encode("utf-8")).hexdigest()


def append_event(state_dir: str, event: Dict[str, Any]) -> str:
    """Append one event as a JSON line to <state_dir>/events.jsonl; return path."""
    os.makedirs(state_dir, exist_ok=True)
    path = os.path.join(state_dir, "events.jsonl")
    line = json.dumps(event, ensure_ascii=False) + "\n"
    with open(path, "a", encoding="utf-8") as fh:
        fh.write(line)
    return path


def read_events(state_dir: str, limit: Optional[int] = None) -> List[Dict[str, Any]]:
    """Read events from <state_dir>/events.jsonl. Missing file -> []."""
    path = os.path.join(state_dir, "events.jsonl")
    if not os.path.isfile(path):
        return []
    events: List[Dict[str, Any]] = []
    with open(path, "r", encoding="utf-8") as fh:
        for line in fh:
            stripped = line.strip()
            if not stripped:
                continue
            events.append(json.loads(stripped))
    if limit is not None:
        events = events[-int(limit):]
    return events


def ship_events_response(server_url: str, events: List[Dict[str, Any]], timeout: float = 2.0,
                         token: Optional[str] = None) -> Optional[Dict[str, Any]]:
    """POST events to <server>/api/events/ingest. Parsed JSON dict on 2xx, None on any error."""
    url = server_url.rstrip("/") + "/api/events/ingest"
    body = json.dumps({"events": events}).encode("utf-8")
    headers = {"Content-Type": "application/json"}
    if token:
        headers["Authorization"] = "Bearer %s" % token
    req = urllib.request.Request(url, data=body, headers=headers, method="POST")
    try:
        with urllib.request.urlopen(req, timeout=timeout) as resp:
            raw = resp.read().decode("utf-8", errors="replace")
            try:
                parsed = json.loads(raw) if raw.strip() else {}
            except ValueError:
                parsed = {}
            return parsed if isinstance(parsed, dict) else {}
    except urllib.error.HTTPError as exc:
        print("toolgate: ship failed: %s" % exc, file=sys.stderr)
        return None
    except Exception as exc:  # URLError, timeouts, anything else
        print("toolgate: ship failed: %s" % exc, file=sys.stderr)
        return None


def ship_events(server_url: str, events: List[Dict[str, Any]], timeout: float = 2.0,
                token: Optional[str] = None) -> bool:
    """POST events to <server>/api/events/ingest. True on 2xx, False on any error."""
    return ship_events_response(server_url, events, timeout=timeout, token=token) is not None
