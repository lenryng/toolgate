# Supported integrations

| Integration | Status | How |
|---|---|---|
| Claude Code hook | Implemented & tested (unit/simulation) | `toolgate hook install --scope project|user --file ./toolgate.policy.yaml`; PreToolUse maps Bash/Read/Write/Edit/MultiEdit/Grep/Glob. `--from-server` pulls policy with cache and fails closed offline. |
| Shell commands | Implemented | `./toolgate wrap --file POLICY --agent NAME -- <command...>` gates then runs (exit 0 allow / 10 ask / 13 deny). |
| CLI / scripts | Implemented | `toolgate check ...` and `toolgate policy test ...`; `--no-ship` for local-only. |
| Local API clients | Implemented | `POST /api/events/ingest`, policy/approvals/audit endpoints (see `contracts/api.yaml`); optional bearer token. |
| MCP proxy server | Not implemented | MCP tool names can appear in policies and demo events, but ToolGate does not proxy MCP traffic yet. |
| OpenCode adapter | Not implemented | An OpenCode adapter is listed as future work; sample events use "opencode" as a demo agent name. |
| Webhooks / Slack alerts | Not implemented | Listed as future work. |
| SSO / billing / PDF export / multi-tenant hosting | Not implemented | Out of scope for the local prototype. |

ToolGate is agent-agnostic at the policy level but only the paths above are wired today. Do not describe it as universally compatible.
