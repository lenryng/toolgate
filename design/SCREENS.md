# Toolgate dashboard — screen specs (v0)

React SPA, single page, client-side navigation between 6 views (state or hash router, no page reloads).
Sidebar (224px) always visible: logo + workspace switcher “acme” at top; nav: Overview, Agents, Policies,
Approvals (with pending count badge), Audit, Settings; footer: `Policy v{version}` pill + “metadata only” note.

Every view must handle three data states with a consistent pattern: **loading** (skeleton or “Loading…” mono),
**error** (panel with mono message + Retry button), **empty** (centered mono line, e.g. “No pending approvals”).
A small data-source pill sits in the top bar: “Live” (green dot) when the API answers, “Demo data” (amber) when
falling back to `mock.ts`.

Data layer: `src/lib/data.ts` exports typed async functions — the ONLY place views get data from:
`getOverview()`, `getEvents({agent?, decision?, limit?, offset?})`, `getAgents()`, `getAgent(name)`,
`setAgentPaused(name, paused)`, `getPolicy()`, `savePolicy(yaml, note?)`, `dryRunPolicy(yaml)`,
`getApprovals(status)`, `decideApproval(id, action, by)`, `getAudit(filters)`, `auditCsvUrl(filters)`.
`src/lib/api.ts` implements them against `http://127.0.0.1:8787/api`; `src/lib/mock.ts` holds demo fixtures;
`data.ts` tries the API (2s timeout) and falls back to mock (and remembers the mode). Types in `src/lib/types.ts`
mirror `contracts/api.yaml` / `events.schema.json`.

## 1. Overview (default view)

- Page header: “Overview”, subtitle “acme · last 24 hours”.
- 4 stat tiles in a row (equal width): **Tool calls (24h)**, **Blocked (24h)** (deny color number when >0), **Awaiting approval** (ask color, count, secondary “oldest 3m” if any), **Active agents** (“3 of 4”).
- Below, two columns (≈ 1.6fr / 1fr):
  - **Live decision feed** card: rows newest first, max 20. Each row: time `HH:MM:SS` (dim mono), agent (muted), tool + `args_preview` (mono, truncated with ellipsis), decision badge right-aligned. Second line in dim mono: the `rule` string. Clicking a row expands it inline: event id, policy_version, args_digest (truncated mono), source, duration_ms, approval status/approver.
  - **Agents** card: one row per agent: name, status dot+label (online = allow green, idle = dim, paused = deny red), `calls_24h` calls, pending count if >0 (ask badge), and a pause/resume icon button (kill switch). Clicking name → Agent detail.

## 2. Agents

- `/agents`: grid or list of agent cards (name, status, policy version, calls 24h, blocked 24h, pending). Click → detail.
- `/agents/:name`: header with agent name + status + pause/resume button (danger ghost “Pause agent” / accent “Resume agent”), confirmation is inline (second click confirms or a small popover — keep simple: toggle with optimistic update).
  - **Policy in force** card: three columns or rows Allow / Ask / Deny, each listing its rules as mono chips colored by list; plus Limits row (`max_calls_per_day`, `max_spend_usd`).
  - **Usage** card: calls 24h, calls today, blocked 24h; progress bars against limits if present.
  - **Recent calls** table: ts · tool + args_preview · decision badge · rule · approval (status / approver).

## 3. Policies

- Layout: left column (260px) version list: each version = hash (mono, 12 chars), created_at (short date), “active” pill on the active one; click a version to view its YAML (read-only view is fine; editing applies to a copy).
- Main column:
  - **Editor** card: kicker “toolgate.policy.yaml”, mono textarea (min-height 420px, `--tg-code-bg`, line-height 1.6, no syntax highlighting required). Top-right buttons: **Validate** (ghost; calls validate via `savePolicy`? NO — validation happens by dry-run or save; simplest: a local “Validate” calls `dryRunPolicy` and reports valid/invalid + rule counts) and **Save & activate** (primary; PUT, disabled while saving). A small note input optional. On save success: toast “Policy {version} active”, refresh versions + active pill. On 422: inline error panel with the server message.
  - **Dry-run** card: button “Test against last 500 calls” → shows evaluated count, three counts (would allow / would ask / would deny) and a table of changed rows: agent · tool + args_preview · `from → to` badges · rule.
  - **Version diff** (lightweight): when editor text differs from active YAML, show a small mono diff summary (lines added/removed count) — optional if time is short.

## 4. Approvals

- Tabs: **Pending** (default, with count) / **Decided**.
- Pending: stack of cards, one per approval: top row agent + tool (mono) and countdown `expires in mm:ss` right (ask color); `args_preview` in a code block; second line “rule: {rule}” mono dim; footer: created time; buttons right: **Deny** (danger ghost), **Allow 1h** (ghost), **Allow once** (primary).
- Clicking a button calls `decideApproval(id, action, by)` — `by` comes from a small “acting as” text input at the top of the view, default `alice@acme.test`. On success the card leaves Pending; switch to Decided shows status badge (approved/denied), decided_by, decided_at.
- Empty pending state: “No pending approvals — nothing is waiting on a human.”

## 5. Audit

- Filter bar: From (datetime-local), To (datetime-local), Agent (select populated from agents + “all”), Decision (allow/ask/deny/all), **Apply** (ghost), **Export CSV** (primary ghost) — export builds `http://127.0.0.1:8787/api/audit/export.csv?...` (opens/downloads; in demo mode generate CSV client-side).
- Banner card: “Policy v{active} in force” + active version’s created_at + summary counts (total / allowed / asked / denied).
- Table: ts · agent · tool · args_preview · decision badge · rule · approval (status + approver). Monospace for everything except ts. Sticky header row. Scrolls with page.
- Empty state: “No events in this range.”

## 6. Settings

- **Workspace** card: name `acme`, active policy version, data source mode.
- **Agent enrollment** card: one row per agent: name, placeholder token `tg_{agent}_••••••••` with a copy icon, “last seen”. (Static demo — buttons may copy.)
- **Plan** card: “Team — $299/mo”, seats used 3/5, agents used N/15, progress bars; link-styled “Manage billing” (inert).
- **Data** card: “Metadata only — prompts and model outputs are never stored” (static), retention “30 days”, toggle disabled/checked.
