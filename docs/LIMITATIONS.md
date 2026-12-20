# Known limitations

- **Prototype, not enterprise security product:** no TLS, SSO, RBAC, multi-tenant isolation, rate limiting, WAF, signed/tamper-evident audit logs, independent penetration test or certification.
- **Enforcement requires routing:** only calls through the Claude Code hook or `toolgate wrap` are governed; the dashboard is not an intercepting proxy. An OpenCode adapter and a generic MCP proxy server are not implemented.
- **Approval identity:** approver names are labels; anyone with dashboard/CLI/API access (and token in team mode) can approve. Approval is bound to the call digest and expires, but there is no strong identity provider.
- **Audit privacy (important):** v0.2.0 stores the **full tool argument object** in `events.jsonl`/SQLite (`args`/`args_json`) plus a ≤200-char preview; the dashboard's “metadata-only” label is inaccurate for this build, and the `capture_args` contract note is not enforced. Local stores are unencrypted and modifiable; never pass secrets in tool arguments.
- **Local-mode web exposure:** no token by default and permissive CORS (`*`) mean a webpage in the same browser could attempt to read `/api/audit` or change policy/approvals on `127.0.0.1:8787`.
- **UI copy drift:** dashboard text claims “metadata-only” and “prompts are never stored”; these claims do not match the v0.2.0 persistence code.
- **Dashboard demo fallback:** if the API is unavailable, the dashboard can display bundled synthetic demo data labelled as demo; it is not live telemetry. Rebuilding the dashboard needs Node/pnpm, though the prebuilt `web/dist` is included.
- **Platform coverage:** developed/tested on macOS with Python 3.11; Linux expected to work but not part of the recorded test run; Windows untested.
- **Testing scope:** 73 Python unit/integration tests and a scripted demo; no browser automation suite, no cross-version Claude Code matrix, no load/soak testing (see `docs/TESTING.md`).
- **Benchmark scope:** measured locally on one machine; token counts use chars/4 proxy estimates, not a model tokenizer; latency figures are local microbenchmarks, not SLAs.
- **Commercial status:** not commercially launched; no production deployments, customers or revenue are claimed. No Slack/webhook alerts, SSO, billing, PDF export or multi-tenant hosting yet.
- **Third-party licenses:** direct dependencies are MIT/Apache-2.0; transitive dependency license texts should be generated and reviewed before public distribution.
