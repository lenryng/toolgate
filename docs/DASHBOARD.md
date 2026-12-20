# Dashboard operation

The dashboard is a built React SPA served by the local API server at `/` (default `http://127.0.0.1:8787`). No Node.js is required to run it; `web/dist` is included.

## Views

| View | Purpose |
|---|---|
| Overview | 24-hour tool calls, blocked count, awaiting approval, active agents, decision feed, agent list with pause control |
| Clear map | Before/after impact view and denied-context numbers (from `/api/impact`) |
| Agents | Per-agent detail, calls, limits and pause/resume |
| Policies | View/edit YAML policy, validate, dry-run, policy versions |
| Approvals | Pending/decided queue; approve once, approve 1h or deny |
| Audit | Filterable event log and CSV export |
| Settings | Server/connection and workspace settings |
| How it works | In-app explanation of the flow and hook install commands |

When the API is reachable the top bar shows **LIVE** and views read the local SQLite data. If the API is unavailable, the dashboard may fall back to bundled synthetic **demo data** (clearly indicated as demo in the UI); it is not real telemetry.

## Team mode

Open the dashboard with `http://host:8787/?token=<secret>` once; the token is stored in browser `localStorage` and sent as a bearer token on API requests. Clear browser storage to remove it.

## Development

The dashboard source is under `web/src` (React 19 + TypeScript + Vite, plain CSS custom properties, inline SVG icons, no external fonts/images/CDNs). Rebuilding requires Node/pnpm (not needed to run). See `design/DESIGN_TOKENS.md` and `design/SCREENS.md`.

Screenshots in `docs/assets/screenshots/` are captured from the running v0.2.0 build with synthetic demo data.
