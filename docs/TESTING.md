# Testing

## Automated suites

```sh
PYTHONPATH=core python3 -m unittest discover -s core/tests          # 60 tests
PYTHONPATH=core:server python3 -m unittest discover -s server/tests  # 13 tests
```

Verified result on v0.2.0: **73 tests, 0 failures** (also re-run during the public-release preparation on an isolated copy).

| Suite | Files | Focus |
|---|---|---|
| Core (60) | `test_policy.py`, `test_limits.py`, `test_spend.py`, `test_audit.py`, `test_cli.py`, `test_approval_loop.py`, `test_hook_failclosed.py`, `test_hook_install.py` | Policy parsing/evaluation/globs/MCP, limits and spend caps, JSONL audit, CLI exit codes, approval loop and expiry, fail-closed hook, safe hook install |
| Server (13) | `test_api.py`, `test_auth_approvals.py`, `test_impact.py` | API contract, policy versions/dry-run, approvals, token auth, impact metrics |

## Demo and end-to-end

- `python3 demo/run_demo.py` — scripted 11-call demo (allow/ask/deny + approval decision and mirror verification).
- `scripts/e2e.sh` — runs core+server suites, policy validation, seed and demo (expects local server where applicable).
- `bench/run.py` — reproducible local benchmark producing `bench/latest.json`.

## Release archive

`release/toolgate-0.2.0.tar.gz` SHA-256 `4e7e0e0101798ab68f2cc6a53ff695943824df7c79eab3a60e20fce494edc924` (verified against its `.sha256`). Build a fresh archive with `scripts/release.sh`; it excludes VCS, node_modules, caches, runtime DB/state and release directory.

## What is not covered

No browser automation test suite is included; no penetration test; no Windows run; no load/soak testing; the Claude Code hook is tested by unit/simulation rather than against every Claude Code version. See `docs/LIMITATIONS.md`.
