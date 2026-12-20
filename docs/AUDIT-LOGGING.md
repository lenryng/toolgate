# Audit logging

ToolGate records one event per evaluated tool call.

## Where

- **Local JSONL:** `~/.toolgate/events.jsonl` (or `--state-dir`). Appended by the CLI/hook; independent of the server.
- **SQLite:** `server/data/toolgate.db` (or `--db`). Used by the API, dashboard, approvals and audit views; populated when the CLI/hook ships events (`POST /api/events/ingest`).

## Event fields (`contracts/events.schema.json`)

`id`, `ts` (UTC ISO-8601), `workspace`, `agent`, `tool`, `args_digest` (sha256 of arguments), `args_preview` (≤200 chars, human-readable), `args` (**full raw argument object — the current v0.2.0 implementation always includes it in JSONL/SQLite**, despite the UI “metadata-only” label and the `capture_args` wording in `contracts/events.schema.json`), `decision` (`allow`/`ask`/`deny`), `rule` (e.g. `deny:bash(rm -rf *)`), `policy_version` (12-char hash), `source` (`cli`/`hook`/`mcp_proxy`/`demo`), `duration_ms`, `approval_status` (`none`/`pending`/`approved`/`denied`/`expired`), `approver`, `decided_at`, `meta`.

## Audit and export

- Dashboard **Audit** view supports filters and `GET /api/audit/export.csv`.
- `toolgate log [-n N]` tails the local JSONL log.
- Storage measured at ~450 bytes/event on the demo dataset (133 events) in `bench/latest.json`.

## Privacy and integrity

- **Not metadata-only in v0.2.0:** digest + ≤200-char preview are stored, but the complete argument object is also persisted locally in both `events.jsonl` and SQLite `args_json`. Do not pass secrets in tool args; policies should deny commands that handle credentials, and protect/retain local audit files accordingly.
- The contract note about optional `capture_args` is an intended future control, not implemented in this build.
- The local SQLite/JSONL files are not encrypted, signed or tamper-evident; protect them with OS permissions and backups.
