# Architecture

## Overview

``` 
Agent (Claude Code hook / CLI check·wrap / local API client)
   │ tool call
   ▼
ToolGate core (core/toolgate_core)  ← YAML policy + state dir
   │ limits → policy → event
   ├─► ~/.toolgate/events.jsonl (local JSONL audit)
   └─► POST /api/events/ingest
             ▼
Local server (server/app.py + store.py, stdlib HTTP + SQLite, 127.0.0.1:8787)
   ├─► SQLite (events, approvals, policies, policy versions, agents)
   └─► Dashboard SPA (web/dist) — Overview, Clear map, Agents, Policies, Approvals, Audit, Settings, How it works
```

Optional team mode adds a bearer token on `/api/*` (except health), refuses non-loopback binding without it, and lets the Claude Code hook pull policy with a local cache.

## Components

| Path | Responsibility |
|---|---|
| `core/toolgate_core/policy.py` | YAML load/validate, version hash, deny→ask→allow→default evaluation, glob and MCP matching |
| `core/toolgate_core/limits.py`, `usage.py` | Per-agent call/day limits, estimated spend and pause enforcement before rules |
| `core/toolgate_core/audit.py` | Event builder, JSONL append, args digest and truncated preview |
| `core/toolgate_core/cli.py` | CLI commands (`init`, `policy`, `check`, `wrap`, `log`, `approve`, `hook`) |
| `core/toolgate_core/hook_claude.py` | Claude Code PreToolUse hook logic and installer (settings merge + backup) |
| `server/app.py` | Threaded stdlib HTTP server, auth check, API routes, static dashboard serving |
| `server/store.py` | SQLite persistence and queries; demo seed and schema |
| `adapters/claude_code_hook.py` | Executable hook entry point; maps Claude tools to ToolGate tools and fails closed |
| `web/src`, `web/dist` | React + TypeScript dashboard source and bundled build |
| `contracts/` | Frozen API/event/policy schemas |
| `bench/`, `demo/` | Reproducible benchmark and scripted demo |
| `design/` | Design tokens and screen specifications |

## Key design decisions

- **Small dependency surface:** Python stdlib + PyYAML for the core; no Node needed to run the bundled dashboard.
- **Policy as data:** YAML per-agent allow/ask/deny lists with deterministic version hash; policy versions and dry-run are stored server-side.
- **Fail closed at the boundary:** the hook denies when policy is missing/broken or evaluation fails, and when neither server nor cached policy is reachable in `--from-server` mode.
- **Limits precede rules:** paused/max calls/day/max spend are enforced before rule matching so a loose allowlist cannot bypass operational limits.
- **Human-in-the-loop approvals:** ask blocks; approval binds to the call digest, expires, and mirrors onto events.
- **Local audit:** digest + ≤200-char preview plus the full argument object in v0.2.0 (`args`/`args_json`); the “metadata-only” UI label is inaccurate for this build.
- **Local-first API:** loopback default, SQLite single-file store, optional bearer token for team mode.

## Data flow summary

1. Hook/CLI normalises a tool call into `(agent, tool, arg)`.
2. State + limits are checked (local JSONL/SQLite usage, optional transcript usage).
3. Policy evaluates to allow / ask / deny with a rule string; missing policy or error → fail closed.
4. Event is written locally (`events.jsonl`) and shipped to the API when configured.
5. `ask` creates an approval; a human decision updates the approval and is mirrored on the event.
6. The hook returns allow/deny to the agent; CLI exits 0/10/13.

See `SPEC.md` history in the private repo (not included here) for the original v0 build contract; `contracts/` holds the frozen public contracts.
