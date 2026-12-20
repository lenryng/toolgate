# ToolGate v0.2.0 — Release Notes

**Release date:** 2026-12-18 · **Tag:** `v0.2.0` · **VERSION:** 0.2.0 · **Baseline commit (preparation source):** `447e7ad`

## Highlights

ToolGate v0.2.0 turns the v0.1 local vertical slice into a closed-loop governance prototype for AI agent tool calls:

- **Closed approval loop** — `ask` blocks and creates a pending approval; approve `once` or `1h` in the dashboard or CLI; exact-call retry is allowed with `approval:<id>`; approvals expire, denials block, outcomes mirror onto audit events.
- **Fail-closed Claude Code hook** — project/user `PreToolUse` installer with backup, status/uninstall, optional `--from-server` policy pull with cache and offline fail-closed.
- **Runtime limits before policy** — daily call cap, estimated spend cap and per-agent pause kill switch.
- **Team mode** — optional bearer-token auth on `/api/*`, refuses non-loopback host without token; dashboard token support.
- **Impact + benchmark** — `/api/impact` and `bench/run.py` produce reproducible before/after measurements.
- **Dashboard and client install** — Overview, Clear map, Agents, Policies, Approvals, Audit, Settings, How it works; `CLIENT-INSTALL.md`, hook installer, release script.

## Verification and integrity

- **Audit privacy note:** v0.2.0 stores full tool arguments locally in JSONL/SQLite (the UI “metadata-only” label is inaccurate for this build); see `docs/LIMITATIONS.md` and `SECURITY.md`.
- 73/73 automated tests passing (60 core + 13 server), re-run on an isolated copy for release preparation.
- Upstream release archive `toolgate-0.2.0.tar.gz` SHA-256: `4e7e0e0101798ab68f2cc6a53ff695943824df7c79eab3a60e20fce494edc924` (matches `.sha256`).
- Performance snapshot (local benchmark, chars/4 token estimates): 0 toolgate token overhead, ~16.9 µs mean policy evaluation, ~3.2 ms health round trip, ~450 bytes/event storage.

## Known limitations

Prototype scope: local-first, no TLS/SSO/RBAC/multi-tenancy, Claude Code hook only, no MCP proxy/OpenCode adapter, untested Windows, not penetration-tested or commercially deployed. Full list: `docs/LIMITATIONS.md`.

## Upgrade notes

No data migration required from 0.1.0; keep your policy file and `~/.toolgate` state. See `docs/INSTALLATION.md`.
