# Policy evaluation

Policies are YAML. A starter is written by `toolgate init`; the demo policy is `server/seed_policy.yaml`.

## Structure

- `version` (policy schema version), `defaults.outcome` (`deny` recommended), `defaults.outage` (`fail_closed`), `defaults.approval_timeout_minutes`.
- `agents.<name>` with `allow`, `ask`, `deny` lists and optional `limits` (`max_calls_per_day`, `max_spend_usd`).
- Patterns use glob matching per tool: `bash(npm test *)`, `read_file(src/**)`, `write_file(.env*)`, `mcp(stripe:*)` (MCP server wildcard), or a bare tool name (`read_file`).

## Evaluation order

1. **Runtime limits** (checked before rules): `limit:paused`, `limit:max_calls_per_day`, `limit:max_spend_usd`.
2. **Deny list** — first match denies.
3. **Ask list** — first match returns ask with the matching rule; a pending approval is created.
4. **Allow list** — first match allows.
5. **Default outcome** — from `defaults.outcome` (demo default deny).

A 12-character policy version hash is computed from the policy content; events and dashboard versions reference it. Missing or malformed policy, or evaluation errors, fail closed (deny).

## Validation and testing

```sh
./toolgate policy validate --file toolgate.policy.yaml    # prints "valid <version-hash>"
./toolgate policy test --agent claude-code --tool bash --arg "git push origin main"  # exit 10 = ask
```

Exit codes: `0` allow, `10` ask, `13` deny. The server exposes `POST /api/policy/dry-run` and stores policy versions. See `contracts/policy.schema.json` and tests in `core/tests/test_policy.py`, `test_limits.py`, `test_spend.py`.
