# Security model and assumptions

## Trust boundary

ToolGate assumes a single trusted local user on a laptop. The default API binds `127.0.0.1:8787`. There is no cloud component, account system or telemetry. In team mode, a shared bearer token protects `/api/*` (except `/api/health`) and the server refuses to bind a non-loopback host without a token.

## Assets and controls

| Asset | Control |
|---|---|
| Agent tool execution | Policy allow/ask/deny, runtime limits, fail-closed hook/wrap; human approval for ask |
| Policy file | Local file; version hash and server-side versions; validation and dry-run |
| Audit data | Local JSONL + SQLite; args digest + truncated preview **and full raw args stored by v0.2.0 code** (not metadata-only; unencrypted, unsigned) |
| API access | Loopback default; optional bearer token in team mode; local mode has no token and `Access-Control-Allow-Origin: *` (permissive CORS) |
| Dashboard | Local static SPA; token in browser localStorage when team mode used |

## Assumptions

- The user installs the hook or uses `toolgate wrap`; calls outside those paths are not intercepted.
- The local machine, OS account and browser profile are trusted.
- The policy file and state directory are protected by OS file permissions.
- `ask` approvals are made by a human with dashboard/CLI access; approver names are self-declared labels, not cryptographically verified identities.
- Agents must not put secrets in tool arguments: v0.2.0 stores the full argument object and preview locally.

## Known weaknesses / hardening backlog

- No TLS; team mode must be placed behind a trusted reverse proxy or used on a trusted network.
- Permissive CORS (`Access-Control-Allow-Origin: *`) on the local API; no CSRF/Origin checks; any web page could attempt reads or state changes on loopback (S1).
- No SSO/RBAC/multi-tenancy; one shared token for team mode; dashboard token in localStorage.
- No signed or append-only tamper-evident audit; SQLite/JSONL can be modified by the local user.
- No rate limiting, request-size hardening beyond normal stdlib server limits, or formal DoS protection.
- The Claude Code hook is the only implemented adapter; no MCP proxy yet.
- Not penetration-tested, certified or audited; prototype status.

## Reporting

See `SECURITY.md`. Do not include real secrets or personal data in reports.
