# Human approvals

An `ask` decision blocks the tool call and creates a pending approval bound to that call.

## Lifecycle

1. Agent call matches an `ask` rule → hook answers the agent with deny + pending approval id; event recorded with `approval_status: pending`.
2. Human reviews in **Approvals** (dashboard) or via CLI `toolgate approve <id> --action once|1h|deny --by NAME`.
3. `approved` with `once`: the exact retry (matching call digest) is allowed once with rule `approval:<id>`; consumed after use.
4. `approved` with `1h`: reusable for one hour for that call, then expires.
5. `denied`: the call remains blocked.
6. Expiry: approvals expire after the configured timeout (`defaults.approval_timeout_minutes`) and are marked expired; expired approvals do not authorise retries.
7. Approval outcomes are mirrored onto the related event (`approval_status`, `approver`, `decided_at`).

## Server API

`GET /api/approvals`, `POST /api/approvals/{id}/decide`, `POST /api/approvals/check` (see `contracts/api.yaml`). In team mode these routes require the bearer token. `TOOLGATE_TOKEN` can be set for CLI approval against a token-protected server.

## Security properties

- Approvals are tied to the specific call digest, not a blanket permission.
- The agent cannot approve its own ask; approval requires a human action (dashboard/CLI with token access).
- Approval time windows are bounded (`once` / 1 hour) and expire by default.
- Audit records approval id, status, approver and decision timestamp.

Limitations: anyone with dashboard/CLI/API access under the same token can approve; there is no per-approver identity verification or SSO. UI copy should be reviewed before relying on it for a high-stakes environment.
