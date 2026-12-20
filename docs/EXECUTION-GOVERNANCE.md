# Execution governance

ToolGate is a gate, not a sandbox. It governs tool calls that are routed through it and relies on the calling integration to honour its decision.

## Call paths

- **Claude Code hook** (`adapters/claude_code_hook.py`): registered as `PreToolUse`; maps Bash/Read/Write/Edit/MultiEdit/Grep/Glob to ToolGate tools; allow runs, deny blocks with rule name, ask returns deny with a pending approval id. Missing/broken policy fails closed. Install with `./toolgate hook install --scope project --file ./toolgate.policy.yaml` (or `--scope user`).
- **CLI `check`**: evaluate, append local JSONL event, ship to API when reachable. `--preview` / `--no-ship` available.
- **CLI `wrap`**: gate then run the command in the same process boundary; allow runs, ask exits 10 with pending approval, deny blocks.
- **Local API ingest**: clients can POST events; policy updates are stored server-side. An OpenCode adapter and a generic MCP proxy are **not yet implemented**.

## Runtime limits (before policy rules)

| Limit | Behaviour |
|---|---|
| `paused` (dashboard kill switch) | Refuses calls for that agent (`limit:paused`) |
| `max_calls_per_day` | Refuses once today's recorded calls reach the cap |
| `max_spend_usd` | Refuses once estimated token spend today reaches the cap (Claude Code transcript usage or `--tokens-in/--tokens-out`) |

Limits are per agent and evaluated before allow/ask/deny rules. Usage is derived from local state (`~/.toolgate` or `TOOLGATE_STATE_DIR`) and/or the SQLite event history when available.

## Guarantees and non-guarantees

- Guaranteed when the hook/CLI is the execution path: fail-closed evaluation, explicit rule attribution, local audit event, approval gating for `ask`.
- Not guaranteed: an agent or shell that does not route through the hook/wrap can bypass ToolGate; the dashboard is visibility and control-plane, not an enforcement intercept; no OS sandbox or network blocking.
- The hook adapter is implemented for Claude Code. Other agents require a supported integration path (CLI wrap today).
