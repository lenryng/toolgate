# Security Policy

## Supported versions

| Version | Supported |
|---|---|
| 0.2.x | Yes — current local-first prototype |
| < 0.2 | No |

## Reporting a vulnerability

Once this repository is public, please report security issues **privately** through GitHub's **Security → Report a vulnerability** (private vulnerability reporting) rather than opening a public issue. Include a description, reproduction steps and affected version. Please do not include real credentials or personal data in reports; use synthetic examples.

This is a local-first prototype maintained on a best-effort basis. There is no bug bounty, SLA or commercial support commitment.

## Security model (summary)

- **Trust boundary:** the local machine and its user. The default server binds `127.0.0.1:8787`; there is no cloud component or telemetry.
- **Enforcement:** tool calls routed through the Claude Code hook, CLI `check`/`wrap`, or API ingest are evaluated deny → ask → allow → default; runtime limits are checked first; missing or broken policy fails closed.
- **Human approval:** `ask` blocks and requires a human decision (dashboard or CLI). Approvals bind to the call digest, expire, and `once` is consumed.
- **Audit:** events store tool name, args digest, ≤200-character preview, decision, rule, policy version, approval metadata **and the full argument object** in local JSONL (`args`) and SQLite (`args_json`) in v0.2.0. The UI's “metadata-only” label is inaccurate for this build; the `capture_args` note in the event contract is not enforced by the current code. Do not pass secrets as tool arguments.
- **Team mode:** optional bearer token (`TOOLGATE_API_TOKEN`) is required for non-loopback binding. The dashboard stores a supplied token in browser `localStorage`.
- **Local-mode web exposure:** the local API sends `Access-Control-Allow-Origin: *` and has no token by default, so a malicious web page could potentially read `/api/audit` or modify policy/pause/approval state on `127.0.0.1:8787`; use a token and trusted browsing, and treat this as a prototype limitation.
- **Not provided:** TLS, SSO, RBAC, multi-tenancy, rate limiting, signed/tamper-evident audit logs, secrets scanning, sandbox isolation, Windows support or third-party penetration testing.

## Safe use

- Keep the default loopback binding; use `toolgate wrap` or the Claude Code hook so calls actually pass through ToolGate (the dashboard does not intercept calls by itself).
- Protect the SQLite database and `~/.toolgate` state directory with normal OS file permissions.
- Review policies before enabling `allow` rules; prefer explicit allowlists and default deny.
- Never commit real API keys, tokens or personal data to policies, tests or issues.
- See `docs/SECURITY-MODEL.md` for assumptions, limitations and the full trust boundary.
