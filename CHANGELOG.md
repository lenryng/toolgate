# Changelog

All notable changes to ToolGate are documented here. Format inspired by Keep a Changelog; versioning follows the repository `VERSION` file.

## [0.2.0] — 2026-12-18

### Added
- Closed approval loop: `ask` decisions create pending approvals; approving `once` or `1h` lets the exact retry pass via `approval:<id>` (once consumed, 1h reusable); deny blocks; approvals expire and mirror onto events.
- Fail-closed Claude Code `PreToolUse` hook adapter with project/user install, backup, `hook status`/`uninstall`, and `--from-server` policy pull with local cache.
- Team mode bearer authentication: `TOOLGATE_API_TOKEN` protects `/api/*` except `/api/health`; non-loopback host binding is refused without a token; dashboard token support.
- Runtime limits enforced before policy rules: `limit:max_calls_per_day`, `limit:max_spend_usd` (estimated from recorded token usage) and `limit:paused`; pause control per agent.
- Impact endpoint (`GET /api/impact`) and reproducible benchmark (`bench/run.py`, `bench/latest.json`).
- Dashboard views: Overview, Clear map, Agents, Policies, Approvals, Audit, Settings, How it works; approval queue and audit export.
- Hook installer CLI (`toolgate hook install|status|uninstall`) and client installation guide (`CLIENT-INSTALL.md`).
- Release script producing `release/toolgate-<version>.tar.gz` + `.sha256`.

### Changed
- Dashboard status copy and How-it-works install snippets updated for 0.2.0; favicon 404 fixed; stale test count corrected.

## [0.1.0] — 2026-12-17

### Added
- Initial local vertical slice: YAML policy evaluator (`allow`/`ask`/`deny`, globs, MCP wildcard patterns), CLI (`init`, `policy validate|test`, `check`, `wrap`, `log`, `approve`), JSONL audit log, local HTTP API + SQLite store, seeded demo data, React dashboard, contracts and design tokens.
