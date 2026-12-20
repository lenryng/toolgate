#!/usr/bin/env python3
"""Reproducible measurements behind the Clear map "before → after" band.

Run:  python3 bench/run.py
Writes bench/latest.json (read by GET /api/impact) and prints a summary.

Every metric states its basis:
  overhead        — tokens of the policy YAML treated as an instruction block (chars / 4, an estimate)
                    vs 0, because Toolgate evaluates the file in code and never adds it to the prompt.
  denied_context  — tokens of representative tool output that a denied call keeps out of the context
                    (chars / 4 of three deterministic sample outputs; not a guarantee for a given call).
  storage         — mean size of stored event rows in server/data/toolgate.db (metadata only).
  latency         — mean time of evaluate() in-process over N iterations, plus an HTTP /api/health round trip.
"""
from __future__ import annotations

import datetime
import json
import os
import sqlite3
import subprocess
import sys
import time
import urllib.request

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, os.path.join(ROOT, "core"))

from toolgate_core.policy import evaluate, load_policy  # noqa: E402
from toolgate_core.audit import new_event  # noqa: E402

POLICY = os.path.join(ROOT, "server", "seed_policy.yaml")
DB = os.path.join(ROOT, "server", "data", "toolgate.db")
OUT = os.path.join(ROOT, "bench", "latest.json")
SERVER = os.environ.get("TOOLGATE_SERVER", "http://127.0.0.1:8787")
REQUESTS_PER_DAY = 200
WORKDAYS = 22
USD_PER_MTOK_INPUT = 3.0


def est_tokens(text: str) -> int:
    return max(1, len(text) // 4)


def measure_overhead(policy_text: str) -> dict:
    tokens = est_tokens(policy_text)
    monthly_before = tokens * REQUESTS_PER_DAY * WORKDAYS
    return {
        "policy_tokens_estimate": tokens,
        "toolgate_overhead_tokens": 0,
        "requests_per_day_assumed": REQUESTS_PER_DAY,
        "workdays_per_month_assumed": WORKDAYS,
        "monthly_tokens_before": monthly_before,
        "monthly_tokens_after": 0,
        "monthly_usd_before": round(monthly_before / 1_000_000 * USD_PER_MTOK_INPUT, 2),
        "basis": "policy YAML chars / 4 as an instruction block; input tokens at $3 per 1M",
    }


SAMPLES = [
    ("build log", "print('\\n'.join('step %d/400: ok (1.2s)' % i for i in range(400)))"),
    ("json api result", "import json; print(json.dumps([{'id': i, 'state': 'open'} for i in range(300)]))"),
    ("diff-like output", "print('\\n'.join('+ line %d: value = %d' % (i, i * 7) for i in range(300)))"),
]


def measure_denied_context() -> dict:
    samples = []
    for name, code in SAMPLES:
        out = subprocess.run([sys.executable, "-c", code], capture_output=True, text=True, timeout=30).stdout
        samples.append({"name": name, "chars": len(out), "tokens_estimate": est_tokens(out)})
    tokens = sorted(s["tokens_estimate"] for s in samples)
    median = tokens[len(tokens) // 2] if tokens else 0
    return {
        "samples": samples,
        "median_tokens_estimate": median,
        "basis": "stdout chars / 4 of representative deterministic tool outputs; one denied call keeps output of this size out of the context",
    }


def measure_storage() -> dict:
    if os.path.isfile(DB):
        try:
            con = sqlite3.connect("file:%s?mode=ro" % DB, uri=True, timeout=0.3)
            con.row_factory = sqlite3.Row
            rows = con.execute("SELECT * FROM events").fetchall()
            con.close()
            if rows:
                total = 0
                for r in rows:
                    d = dict(r)
                    total += len(json.dumps({
                        "id": d.get("id"), "ts": d.get("ts"), "workspace": d.get("workspace"),
                        "agent": d.get("agent"), "tool": d.get("tool"),
                        "args_digest": d.get("args_digest"), "args_preview": d.get("args_preview"),
                        "decision": d.get("decision"), "rule": d.get("rule"),
                        "policy_version": d.get("policy_version"), "source": d.get("source"),
                        "duration_ms": d.get("duration_ms"), "approval_status": d.get("approval_status"),
                        "approver": d.get("approver"), "decided_at": d.get("decided_at"),
                    }, ensure_ascii=False))
                return {
                    "bytes_per_event": int(round(total / len(rows))),
                    "events_measured": len(rows),
                    "source": "server/data/toolgate.db",
                    "basis": "mean json length of stored event rows (metadata only)",
                }
        except sqlite3.Error:
            pass
    sample = new_event("acme", "claude-code", "bash", "npm test", "allow",
                       "allow:bash(npm *)", "cf28c41d9a5e", source="cli")
    return {
        "bytes_per_event": len(json.dumps(sample, ensure_ascii=False)),
        "events_measured": 1,
        "source": "sample event",
        "basis": "json length of one metadata-only event",
    }


def measure_latency(policy_text: str) -> dict:
    doc = load_policy(policy_text)
    n = 2000
    start = time.perf_counter()
    for _ in range(n):
        evaluate(doc, "claude-code", "bash", "npm test")
    elapsed = time.perf_counter() - start
    http_ms = None
    try:
        timings = []
        for _ in range(5):
            t0 = time.perf_counter()
            with urllib.request.urlopen(SERVER + "/api/health", timeout=1.5) as resp:
                resp.read()
            timings.append((time.perf_counter() - t0) * 1000)
        http_ms = round(sum(timings) / len(timings), 1)
    except Exception:
        http_ms = None
    return {
        "evaluate_us_mean": round(elapsed / n * 1_000_000, 1),
        "evaluate_iterations": n,
        "http_health_ms_mean": http_ms,
        "basis": "time.perf_counter around evaluate() in-process; HTTP = GET /api/health round trip",
    }


def main() -> int:
    with open(POLICY, "r", encoding="utf-8") as fh:
        policy_text = fh.read()
    result = {
        "generated_at": datetime.datetime.now(datetime.timezone.utc).strftime("%Y-%m-%dT%H:%M:%S.") + "Z",
        "note": "Measured locally by bench/run.py. Estimates use chars/4 as the token proxy.",
        "overhead": measure_overhead(policy_text),
        "denied_context": measure_denied_context(),
        "storage": measure_storage(),
        "latency": measure_latency(policy_text),
    }
    os.makedirs(os.path.dirname(OUT), exist_ok=True)
    with open(OUT, "w", encoding="utf-8") as fh:
        json.dump(result, fh, indent=2, ensure_ascii=False)
        fh.write("\n")

    ov, dc, st, lt = result["overhead"], result["denied_context"], result["storage"], result["latency"]
    print("policy overhead : %d tokens/request -> 0  (instruction block estimate; %d tokens/mo, $%.2f/mo at 200 req/day)"
          % (ov["policy_tokens_estimate"], ov["monthly_tokens_before"], ov["monthly_usd_before"]))
    print("denied context  : median ~%d tokens kept out of context per denied call" % dc["median_tokens_estimate"])
    print("audit storage   : ~%d B per event (%d rows, metadata only)" % (st["bytes_per_event"], st["events_measured"]))
    lat = "%.1f us/decision in-process" % lt["evaluate_us_mean"]
    if lt["http_health_ms_mean"] is not None:
        lat += " | /api/health %.1f ms" % lt["http_health_ms_mean"]
    print("latency         : %s" % lat)
    print("written         : %s" % OUT)
    return 0


if __name__ == "__main__":
    sys.exit(main())
