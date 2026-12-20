# ToolGate

**Local-first governance for AI agent tool calls — policy decisions, human approvals and a local audit trail on your own laptop.**

![ToolGate banner](docs/assets/banner.svg)

`v0.2.0` · Python 3.10+ / PyYAML · React dashboard · SQLite · `127.0.0.1:8787` · 73 automated tests passing

ToolGate is a working prototype that sits between an AI coding agent and the tools it wants to use. It evaluates each tool call against a YAML policy (`allow` / `ask` / `deny`), enforces per-agent runtime limits, records an audit event, and routes risky calls to a human approval queue. It runs entirely on the local machine — no cloud service, no telemetry, no external dependencies beyond Python, PyYAML and the bundled dashboard build.

> **Project status:** local-first prototype, not an enterprise security product. It is not certified, not penetration-tested and has not been evaluated for multi-tenant or internet-facing deployments. See [Known limitations](#known-limitations).

---

## The problem

AI coding agents can run shell commands, edit files and call MCP tools on your machine. Without a control point:

- A single careless command (`rm -rf ./data`, `git push --force`, `curl … | sh`) executes before a human notices.
- There is no consistent, reviewable record of what an agent did and which rule allowed it.
- There is no simple way to require human approval for the risky subset while letting routine calls run.
- Per-agent guardrails are buried in prompts instead of being enforced as code.

ToolGate puts a small, inspectable policy gate in front of tool execution and gives you a dashboard to see and approve what happened.

## Intended users

- **Developers and power users** running Claude Code or shell-wrapped agents who want local guardrails and an audit trail.
- **AI engineers** who want a worked example of policy-as-code, human-in-the-loop approval and agent execution governance.
- **Security, IT governance and platform reviewers** evaluating practical controls for AI agent tool use.
- **Recruiters and hiring managers** reviewing a concrete, tested, end-to-end AI engineering project.

## What is implemented

Verified against the v0.2.0 codebase and test suite:

- **Policy-as-code engine** — per-agent `allow` / `ask` / `deny` rules with glob patterns (e.g. `bash(npm *)`, `write_file(.env*)`, `mcp(stripe:*)`), evaluation order deny → ask → allow → default, deterministic 12-character policy version hash.
- **Runtime limits checked before policy rules** — `limit:paused` kill switch, `limit:max_calls_per_day`, `limit:max_spend_usd` (estimated from recorded token usage).
- **Fail-closed hook** — missing or broken policy and evaluation errors deny.
- **CLI** — `init`, `policy validate`, `policy test`, `check`, `wrap`, `log`, `approve`, `hook install|status|uninstall`.
- **Local API + SQLite store** — events, agents, policies and versions, dry-run, approvals, audit and CSV export on `127.0.0.1:8787`; OpenAPI-style contract in `contracts/api.yaml`.
- **Human approval loop** — an `ask` blocks the call and creates a pending approval; approving once or for one hour allows the retry of that exact call (`approval:<id>`); approvals expire and are mirrored onto events.
- **Claude Code `PreToolUse` hook adapter** — maps `Bash`, `Read`, `Write`/`Edit`/`MultiEdit`, `Grep`/`Glob` to ToolGate tools; installs into project or user settings with backup; optional `--from-server` policy pull with local cache.
- **React dashboard** — Overview, Clear map (before/after impact), Agents, Policies, Approvals, Audit, Settings and How it works views served from the bundled build.
- **Local audit trail** — JSONL locally and SQLite events with args digest, truncated preview (≤200 characters), decision, rule, policy version and approval status. **Important:** the v0.2.0 implementation stores the full argument object in the local `args` / `args_json` field (the UI label “metadata-only” is inaccurate for this build); see [Security model](#security-model).
- **Team-mode bearer token** — when `TOOLGATE_API_TOKEN` is set, all `/api/*` routes except `/api/health` require `Authorization: Bearer …`; the server refuses a non-loopback host without a token.
- **Reproducible release script and benchmark** — archive with SHA-256; before/after measurement tool.

Full feature inventory and non-goals: [docs/ARCHITECTURE.md](docs/ARCHITECTURE.md) and [docs/LIMITATIONS.md](docs/LIMITATIONS.md).

## Screenshots

Actual dashboard screenshots from the verified v0.2.0 build, running with synthetic demo data:

| Overview | Clear map |
|---|---|
| ![Overview dashboard](docs/assets/screenshots/01-overview.png) | ![Clear map](docs/assets/screenshots/02-clear-map.png) |

| Policies | Approvals |
|---|---|
| ![Policies view](docs/assets/screenshots/04-policies.png) | ![Approvals queue](docs/assets/screenshots/05-approvals.png) |

| Audit trail | How it works |
|---|---|
| ![Audit view](docs/assets/screenshots/06-audit.png) | ![How it works](docs/assets/screenshots/07-how-it-works-install.png) |

## Architecture

![ToolGate architecture](docs/assets/architecture.svg)

A tool call enters through the Claude Code hook, the CLI (`check` / `wrap`) or the local API. The core engine checks runtime limits, evaluates the YAML policy, and emits an event. Events go to a local JSONL log and — when the local server is running — to SQLite for the dashboard, approvals and audit views. Missing policy or evaluation errors fail closed. See [docs/ARCHITECTURE.md](docs/ARCHITECTURE.md) for components, data flow and design decisions.

### Human approval workflow

![Approval workflow](docs/assets/approval-workflow.svg)

A blocked `ask` creates a pending approval; a human approves (once or for an hour) or denies it from the dashboard or CLI. Approved retries pass with rule `approval:<id>`. Full behaviour: [docs/APPROVALS.md](docs/APPROVALS.md).

## Technology stack

| Layer | Technology |
|---|---|
| Core engine / CLI | Python 3.10+ standard library + PyYAML |
| Local API / storage | Python stdlib `http.server` + SQLite (WAL/JSON events) |
| Dashboard | React 19 + TypeScript + Vite, plain CSS with custom properties, inline SVG icons |
| Agent adapter | Claude Code `PreToolUse` hook (`adapters/claude_code_hook.py`) |
| Tests | Python `unittest` — 60 core + 13 server tests |
| Distribution | Built dashboard in `web/dist` (no Node needed to run), release tarball + SHA-256 |

## Installation requirements

- macOS or Linux laptop (developed and tested on macOS, Python 3.11)
- Python 3.10+ with PyYAML (`python3 -m pip install pyyaml`)
- A modern browser for the dashboard
- Port `8787` free on `127.0.0.1` (another port can be passed)
- Optional: Claude Code for the automatic hook
- No Node.js needed at runtime — the dashboard build is included
- ~5 MB plus the local SQLite database

## Getting started

```sh
# 1. Enter the project directory (after cloning)
cd toolgate

# 2. Start the local API + dashboard (seeds synthetic demo data on first run)
./start.sh
# → ToolGate: http://127.0.0.1:8787   (Ctrl-C to stop)

# 3. In a second terminal, try a policy decision
./toolgate policy test --file server/seed_policy.yaml --agent claude-code --tool bash --arg "npm test"
./toolgate policy test --file server/seed_policy.yaml --agent claude-code --tool bash --arg "git push origin main"

# 4. Gate a call: deny, ask, allow (exit codes 13 / 10 / 0)
./toolgate check --file server/seed_policy.yaml --agent claude-code --tool bash --arg "rm -rf ./data"
./toolgate check --file server/seed_policy.yaml --agent claude-code --tool bash --arg "git push origin main"

# 5. Refresh the dashboard — the event is in the feed and the ask is in Approvals
```

Clean start without demo events: `TOOLGATE_DEMO=0 ./start.sh`. Stop the server with `Ctrl-C` or `./start.sh`'s foreground process termination. See [docs/INSTALLATION.md](docs/INSTALLATION.md) for hook installation, upgrade and uninstall.

## Example governance workflow

Synthetic example — nothing leaves your machine:

1. A policy gives `claude-code` `allow: bash(npm test *)`, `ask: bash(git push *)` and `deny: bash(rm -rf *)`.
2. The agent asks to run `git push origin feature/verify`. ToolGate evaluates limits, then the policy → `ask`. The hook answers the agent with a deny containing a pending approval id; an event is recorded.
3. You open **Approvals** in the dashboard and approve once. The approval is mirrored onto the event.
4. The agent retries the same call. ToolGate matches the approval (`approval:<id>`) and allows it once; the retry is recorded.
5. A later `rm -rf ./data` call matches the deny rule and is blocked; the rule name is recorded in the audit trail.

Walkthrough with screenshots: [docs/DEMO-WALKTHROUGH.md](docs/DEMO-WALKTHROUGH.md).

## Configuration

A policy is a YAML file (default `./toolgate.policy.yaml`; starter: `./toolgate init`):

```yaml
version: 1
defaults:
  outcome: deny          # deny | ask | allow when nothing matches
  outage: fail_closed    # behaviour when policy is missing/broken
  approval_timeout_minutes: 30
agents:
  claude-code:
    allow: ["read_file", "bash(npm test *)", "bash(git status)"]
    ask:   ["bash(git push *)", "write_file(migrations/*)"]
    deny:  ["bash(rm -rf *)", "bash(curl * | sh)", "mcp(stripe:*)"]
    limits:
      max_calls_per_day: 200
      max_spend_usd: 5
```

- State defaults: `--file ./toolgate.policy.yaml`, `--state-dir $TOOLGATE_STATE_DIR` or `~/.toolgate`, `--server $TOOLGATE_SERVER` or `http://127.0.0.1:8787`.
- Team mode: `TOOLGATE_HOST=0.0.0.0 TOOLGATE_API_TOKEN=<secret> ./start.sh` (the server refuses non-loopback hosts without a token). Point agents at it with `toolgate hook install --from-server --server http://host:8787 --token <secret>`.
- Environment variables: `TOOLGATE_PORT`, `TOOLGATE_DB`, `TOOLGATE_HOST`, `TOOLGATE_DEMO`, `TOOLGATE_API_TOKEN`, `TOOLGATE_STATE_DIR`, `TOOLGATE_SERVER`.

More: [docs/POLICY-EVALUATION.md](docs/POLICY-EVALUATION.md), [docs/DASHBOARD.md](docs/DASHBOARD.md), [SECURITY.md](SECURITY.md).

## Security model

- **Local by default:** server binds `127.0.0.1:8787`; no cloud, telemetry or external calls in the runtime path.
- **Fail-closed:** missing/broken policy and evaluation errors deny; the hook fails closed if neither server nor cached policy is available.
- **Deny → ask → allow → default:** explicit deny wins; `ask` blocks until a human decides.
- **Approval binding:** approvals are scoped to the specific call digest and expire; `once` is consumed, `1h` is reusable for one hour.
- **Audit storage is local but not metadata-only in v0.2.0:** each event stores the tool, args digest, a ≤200-character preview **and the full argument object** (`args` in JSONL, `args_json` in SQLite). The dashboard's “metadata-only” label is inaccurate for this build. Do not put secrets in tool arguments; local stores are unencrypted and can be read or modified by anyone with local access. The `contracts/events.schema.json` note about optional `capture_args` is not enforced by the current code.
- **Optional bearer auth for team mode:** required for non-loopback binding; the dashboard stores a supplied token in browser `localStorage`.
- **Local-mode API is unauthenticated with permissive CORS (`Access-Control-Allow-Origin: *`):** any web page open in your browser could potentially read `/api/audit` or send policy/pause/approval changes to `127.0.0.1:8787`. Do not browse untrusted sites while local mode is running without a token, and do not treat local mode as a security boundary.
- **Other limitations:** no TLS termination, no SSO/RBAC/multi-tenancy, no rate limiting, no signed/tamper-evident audit log; the Claude Code hook is the only adapter implemented; team-mode pause/limits are enforced from local state, not centrally on remote agents. A local prototype, not an enterprise security boundary.

Read [SECURITY.md](SECURITY.md) and [docs/SECURITY-MODEL.md](docs/SECURITY-MODEL.md) for assumptions, threat boundaries and reporting.

## Human approval mechanisms

- `ask` decisions create pending approvals with an expiry (configurable; default 30 minutes).
- Decide in the dashboard **Approvals** view or with `toolgate approve <id> --action once|1h|deny --by NAME`.
- An approval allows the retry of the exact call (`approval:<id>`); a `once` approval is consumed, a `1h` approval can be reused for an hour. Denials block.
- Approvals and their outcomes are mirrored onto audit events; expired approvals are marked expired.
- The agent itself never approves its own call.

## Automated testing

```sh
PYTHONPATH=core python3 -m unittest discover -s core/tests          # 60 tests
PYTHONPATH=core:server python3 -m unittest discover -s server/tests  # 13 tests
```

Verified on the v0.2.0 baseline: **73 tests, 0 failures** (policy, limits, spend, audit, CLI, approval loop, hook fail-closed behaviour, hook install, API, auth/approvals, impact). Also included: `demo/run_demo.py` (scripted 11-call demo), `scripts/e2e.sh`. Test evidence is summarised in [docs/TESTING.md](docs/TESTING.md).

## Verified performance measurements

From the reproducible local benchmark (`bench/latest.json`, run 2026-12-18; estimates use chars/4 as a token proxy, **not** exact tokenizer counts):

| Measurement | Value | Basis |
|---|---|---|
| ToolGate token overhead | 0 tokens | Policy is evaluated locally; no extra model call |
| Policy instruction estimate | ~289 tokens | policy YAML chars / 4 |
| Denied output kept out of context (median) | ~2,222 tokens | 3 representative deterministic outputs (1,807–2,372 est. tokens) |
| Audit storage | ~450 bytes/event | mean stored event row, 133 events measured |
| Policy evaluation latency | 16.9 µs mean | 2,000 in-process iterations |
| Local `GET /api/health` | 3.2 ms mean | localhost round trip |

These are single-machine measurements of the prototype, not production SLAs.

## Release version

- **Version:** `0.2.0` (git tag `v0.2.0`, baseline commit `447e7ad`)
- **Release notes:** [CHANGELOG.md](CHANGELOG.md)
- **Archive integrity:** verified upstream `toolgate-0.2.0.tar.gz` SHA-256 `4e7e0e0101798ab68f2cc6a53ff695943824df7c79eab3a60e20fce494edc924`

## Known limitations

Honest scope of the prototype ([full list](docs/LIMITATIONS.md)):

- Not enterprise-grade security: no TLS, SSO, RBAC, multi-tenant isolation, rate limiting or tamper-evident/signed logs; not penetration-tested or certified.
- Claude Code is the only agent hook implemented; an OpenCode adapter, a generic MCP proxy server and webhook/Slack alerts are not yet built.
- "Any shell" use is through the explicit `toolgate wrap` CLI, not automatic interception.
- Tested on macOS / Python 3.11 only; Windows is untested.
- The dashboard's built-in "demo data" fallback uses synthetic fixtures; the live views read the local API when available.
- Audit events store full tool arguments locally in v0.2.0, not only a preview; never pass secrets to agents and protect `~/.toolgate` and the SQLite database. Local mode has permissive CORS; see [SECURITY.md](SECURITY.md).
- Not commercially launched; no production deployments or customer adoption are claimed.

## License

Proposed **MIT License** — see [LICENSE](LICENSE) and [THIRD-PARTY-NOTICES.md](THIRD-PARTY-NOTICES.md). License selection is subject to owner approval before public distribution.

## Author and credits

**Lenry Nguyen** — product direction, architecture, engineering supervision and project ownership.

Developed as part of the AI Lab portfolio with **AI-assisted engineering** (Hermes as engineering assistant for implementation, testing and documentation). Built with React, Vite, TypeScript, Python and SQLite; thanks to the open-source maintainers of those projects.
