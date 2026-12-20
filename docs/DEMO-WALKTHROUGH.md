# Product demonstration walkthrough

A short tour for reviewers (all data is synthetic; no cloud calls).

1. **Start locally:** `./start.sh` → `http://127.0.0.1:8787`. First run seeds 120 demo events and 20 approvals (1 pending) in a local SQLite DB.
2. **Overview:** see 24-hour tool calls, blocked count (policy/human), awaiting approvals and active agents; decision feed shows allow/ask/deny with rule attribution. Screenshot: `docs/assets/screenshots/01-overview.png`.
3. **Policies:** view/edit YAML, validate, dry-run a call and inspect policy versions. Screenshot: `04-policies.png`.
4. **Ask → approval loop:** trigger an ask (e.g. `./toolgate check --file server/seed_policy.yaml --agent claude-code --tool bash --arg "git push origin main"`), open **Approvals**, approve once; retry the exact call is allowed via `approval:<id>`. Screenshot: `05-approvals.png`.
5. **Deny path:** `./toolgate check --file server/seed_policy.yaml --agent claude-code --tool bash --arg "rm -rf ./data"` → exit 13 and a deny event with `deny:bash(rm -rf *)`.
6. **Clear map / impact:** before/after numbers from `/api/impact` and `bench/run.py`. Screenshots: `02-clear-map.png`, `03-clear-map-impact.png`.
7. **Audit:** filter the event trail and export CSV. Screenshot: `06-audit.png`.
8. **How it works:** in-app explanation and hook install commands. Screenshot: `07-how-it-works-install.png`.
9. **CLI check:** `PYTHONPATH=core python3 -m unittest discover -s core/tests` (60 tests) and server tests (13) — 73/73 passing.

What this demonstrates: policy-as-code evaluation, limit enforcement, human-in-the-loop approval, auditability, a local API/SQLite persistence layer and a TypeScript/React dashboard.
