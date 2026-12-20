# Toolgate — install & setup guide

**For:** engineers installing Toolgate on a laptop.
**What you get:** a local policy gate for AI coding agents (Claude Code, and anything that shells out), a human
approval queue, a local audit log, and a dashboard — all on `http://127.0.0.1:8787`. Nothing leaves your
machine; there is no cloud service and no telemetry.

---

## 1. What you need

| Requirement | Details |
|---|---|
| Computer | macOS or Linux laptop (tested on macOS, Python 3.11) |
| Python | **3.10+** with **PyYAML** — `python3 -m pip install pyyaml` |
| Browser | any modern browser (dashboard is served locally) |
| Claude Code (optional) | only if you want the automatic `PreToolUse` hook |
| Port | `8787` free on `127.0.0.1` (use another port if taken: `./start.sh 8788`) |
| Disk | ~5 MB + your database (`server/data/toolgate.db`) |

No Node.js needed: the built dashboard is included in the archive.

## 2. Install (2 minutes)

You should have received `toolgate-0.2.0.tar.gz` and `toolgate-0.2.0.tar.gz.sha256`.

```sh
# 1) verify the archive
shasum -a 256 -c toolgate-0.2.0.tar.gz.sha256

# 2) unpack it somewhere permanent
mkdir -p ~/Applications && tar -xzf toolgate-0.2.0.tar.gz -C ~/Applications
cd ~/Applications/toolgate

# 3) start it (first run: seeds a small demo dataset so every screen has content)
./start.sh
```

Open **http://127.0.0.1:8787/** — the pill in the top-right should read **LIVE**.
Stop the server with `Ctrl-C`; start it again any time with `./start.sh`.

**Prefer a clean, empty install (no demo events)?**

```sh
rm -f server/data/toolgate.db
TOOLGATE_DEMO=0 ./start.sh
```

That gives you an empty database with the starter policy active and a dashboard showing
"0 calls". Use this for real work; use the demo mode for a first look.

Optional — put the CLI on your `PATH`:

```sh
printf 'export PATH="$HOME/Applications/toolgate:$PATH"\n' >> ~/.zshrc && source ~/.zshrc
toolgate --help
```

## 3. Connect Claude Code (optional, 1 minute)

From the project where you use Claude Code:

```sh
cd ~/my-project
cp ~/Applications/toolgate/server/seed_policy.yaml ./toolgate.policy.yaml   # or: toolgate init
# edit toolgate.policy.yaml — see section 4

~/Applications/toolgate/toolgate hook install --scope project --file ./toolgate.policy.yaml
~/Applications/toolgate/toolgate hook status
```

That writes the PreToolUse hook into `./.claude/settings.json` (use `--scope user` for
`~/.claude/settings.json`). It merges with existing settings, keeps other hooks, and saves a timestamped
`.bak-…` backup first. **Restart Claude Code.**

Now, before every Bash / Read / Write / Edit / MultiEdit / NotebookEdit / Grep / Glob call:

- a call matching a `deny` rule is blocked before it runs, and the reason names the rule;
- a call matching an `ask` rule is **blocked** and a pending approval appears in **Approvals** in the
  dashboard. Approve it there (Allow once / Allow 1h) or from the terminal —
  `toolgate approve apr_xxxxxxxxxxxx --once` — then ask Claude Code to retry that same call: it now runs
  and is recorded with rule `approval:apr_…`. "Allow once" works for a single retry; "Allow 1h" covers
  the same exact call for an hour;
- a call matching an `allow` rule runs and is recorded;
- anything unlisted falls back to `defaults.outcome` (deny);
- if the policy file is missing or invalid, the hook **fails closed** (the call is denied) — nothing runs
  without a working policy.

If the server is not running when an `ask` happens, the call is denied too ("approval server unavailable")
— nothing slips through while nobody can approve it.

Check it worked: open the dashboard → **Overview** or **Audit** — new calls from Claude Code appear there.
Remove the hook any time:

```sh
~/Applications/toolgate/toolgate hook uninstall --scope project
```

## 4. Write your policy (`toolgate.policy.yaml`)

One YAML file per project/workspace. Three lists per agent — checked in the order **deny → ask → allow →
default**:

```yaml
schema_version: 1
workspace: acme
defaults:
  outcome: deny              # nothing listed is blocked
  outage: fail_closed        # gate unreachable = block
  approval_timeout_minutes: 15
agents:
  claude-code:               # matches the hook's agent name (default: claude-code)
    allow: [read_file, search, bash(git status), bash(npm *)]
    ask:   [bash(git push *), write_file(migrations/*)]
    deny:  [bash(rm -rf *), bash(curl *), write_file(.env*), read_file(secrets/*)]
    limits: {max_calls_per_day: 5000, max_spend_usd: 50}
  support-agent:
    allow: [mcp(zendesk:ticket.read), mcp(zendesk:ticket.update)]
    deny:  [mcp(stripe:*)]
```

Rule syntax: `tool` or `tool(glob)` for `bash` (matches the command), `read_file`/`write_file`/`search`
(matches path or file name), and `mcp(server:tool)` / `mcp(server:*)` / `mcp(*)` for MCP tools.

Validate before saving:

```sh
toolgate policy validate --file toolgate.policy.yaml     # prints: valid <hash>
```

In the dashboard you can also open **Policies** → edit → **Validate** / **Test against last 500 calls**
(dry-run, nothing enforced) → **Save & activate**. Every save is a new version with its own hash, and that
hash is stamped on every event it produced.

## 5. Day-to-day

| I want to… | Do this |
|---|---|
| Start the dashboard + API | `./start.sh` → http://127.0.0.1:8787 |
| Run a one-off policy check | `toolgate policy test --file toolgate.policy.yaml --agent claude-code --tool bash --arg "git push origin main"` |
| Gate a shell command | `toolgate wrap --file toolgate.policy.yaml --agent claude-code -- <cmd>` |
| Approve / deny paused calls | Dashboard → **Approvals** → Allow once / Allow 1h / Deny, or `toolgate approve <id> --once\|--1h\|--deny` |
| See today's token spend | Dashboard → **Clear map** → "Before → After" (Budget row) or `GET /api/impact` → `live.spend_today_usd` |
| Approve from a script | `TOOLGATE_TOKEN=… toolgate approve <id> --once --server http://host:8787` |
| Pause an agent (kill switch) | Dashboard → **Agents** → click the agent → Pause |
| Export audit evidence | Dashboard → **Audit** → Export CSV, or `GET /api/audit/export.csv` |
| See the big picture | Dashboard → **Clear map** and **How it works** |
| Reset the demo data | `python3 server/seed.py` (replaces the DB) |

Files that matter:

- Policy: your `toolgate.policy.yaml` (keep it in git).
- Local audit log: `~/.toolgate/events.jsonl`.
- Server database: `server/data/toolgate.db` (back it up by copying the file).
- Claude Code hook: `.claude/settings.json` (or `~/.claude/settings.json`).

## 6. Team mode (one shared server)

By default everything is on `127.0.0.1` and needs no login. To share one dashboard / one policy across a
team, run the server on a machine the team can reach **with a token** — it refuses to listen on a
non-loopback address without one:

```sh
# on the shared machine (or a small VM), from the toolgate folder:
TOOLGATE_HOST=0.0.0.0 TOOLGATE_API_TOKEN='<long-random-secret>' ./start.sh
# open once on any laptop:  http://<server>:8787/?token=<long-random-secret>   (the browser remembers it)
```

On each developer's laptop:

```sh
./toolgate hook install --scope project --from-server \
  --server http://<server>:8787 --token '<long-random-secret>'
```

What that does: the hook pulls the active policy from `GET /api/policy` on every call, caches the last
good copy in `~/.toolgate/policy.cache.yaml`, ships events and approval lookups with the bearer token,
and fails closed if neither the server nor the cache can be read. The token is stored in
`~/.toolgate/token` (mode 0600), not in `.claude/settings.json`. Policy edits made in the dashboard apply
to every hook on the next call. Without `TOOLGATE_API_TOKEN`, the API is open — use that only on
`127.0.0.1`.

## 7. Upgrade / uninstall

```sh
# Upgrade: stop the server, unpack the new archive over the old folder (keeps server/data and policies)
tar -xzf toolgate-0.1.1.tar.gz -C ~/Applications
# Uninstall: remove the hook, then delete the folder
~/Applications/toolgate/toolgate hook uninstall --scope project
rm -rf ~/Applications/toolgate ~/.toolgate
```

## 8. Troubleshooting

| Symptom | Fix |
|---|---|
| `Address already in use` | another port: `./start.sh 8788` (then open `http://127.0.0.1:8788`) |
| `ModuleNotFoundError: yaml` | `python3 -m pip install pyyaml` |
| `permission denied: ./start.sh` | `chmod +x start.sh toolgate` |
| Dashboard says **Demo data** instead of **LIVE** | the API isn't reachable — is `./start.sh` still running on port 8787? |
| Claude Code doesn't seem gated | `toolgate hook status --scope project`, check the settings file path, restart Claude Code |
| Hook says `policy not found … failing closed` | pass an absolute `--file` path when installing the hook, or run `toolgate init` in the project |
| Hook says `approval required … Pending approval apr_…` | approve it: dashboard → Approvals → Allow once, or `toolgate approve apr_… --once`, then retry the call |
| Hook says `approval server unavailable` | start `./start.sh` (or the team server) — asks cannot be approved while the API is down |
| `401 unauthorized` from the API or dashboard | that server has `TOOLGATE_API_TOKEN` set: open `http://host:8787/?token=…` once, and pass the token to CLI calls |
| Calls denied with `limit:max_spend_usd` | today's estimated token spend reached `limits.max_spend_usd` — raise the cap in the policy or wait for the UTC day to roll over |
| Policy editor says invalid | `toolgate policy validate --file …` prints the exact reason |
| Calls stuck as "pending" | they expire after 15 min (`approval_timeout_minutes`); re-run with a shorter command or raise the timeout |

## 9. Privacy & scope (read before internal rollout)

- **Local audit note.** The v0.2.0 implementation stores the full args object locally in JSONL/SQLite (the UI's “metadata-only” label is inaccurate for this build). Events store: agent, tool, args preview (≤200 chars), args (full object), args digest, decision, rule,
  policy version, source, approval status/approver, and — when available — token counts + an estimated
  USD cost. Prompt and response text are never captured.
- **Local by default.** The server binds to `127.0.0.1`, makes no outbound calls, writes only
  `server/data/` and `~/.toolgate/`. Team mode (`TOOLGATE_HOST` + `TOOLGATE_API_TOKEN`) is opt-in and
  requires a bearer token; the dashboard is served from the same origin, so the token stays in the
  browser's local storage, not in shared config.
- **What is enforced today:** policy allow / ask / deny for the mapped Claude Code tools; the closed
  approval loop (ask → pending approval → Allow once / Allow 1h → retry); `limit:max_calls_per_day`,
  `limit:max_spend_usd` (estimated token spend, rates overridable with `TOOLGATE_USD_PER_MTOK_INPUT` /
  `TOOLGATE_USD_PER_MTOK_OUTPUT`, default $3 / $15 per 1M) and `limit:paused`; fail-closed when the policy
  is missing or invalid; bearer-token auth and `--from-server` policy pull in team mode.
- **Not yet (be honest with your security team):** no Slack/webhook alerts; no MCP proxy server (MCP
  rules only apply to tool ids passed to `toolgate check`, e.g. `mcp:stripe:refund.create`); no
  OpenCode/Cursor/Codex adapters; no SSO / multi-tenant hosting; CSV export only (no PDF); cost is an
  estimate from token counts, not an invoice.

## 10. Getting help

Send your `toolgate --version`-equivalent (`VERSION` file), the output of `toolgate hook status`, and a
redacted snippet of the policy. Include `~/.toolgate/events.jsonl` lines only if you're comfortable sharing
them (they contain argument previews, never prompts).

---

**Release:** `toolgate-0.2.0.tar.gz` · built from the `toolgate` repository · verify with
`shasum -a 256 -c toolgate-0.2.0.tar.gz.sha256`.
