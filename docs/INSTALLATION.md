# Installation and local operation

See also the client-focused `CLIENT-INSTALL.md` in the repository root.

## Requirements

macOS or Linux laptop (tested on macOS, Python 3.11); Python 3.10+ with PyYAML (`python3 -m pip install pyyaml`); a modern browser; port 8787 free on `127.0.0.1` (or pass another port). No Node.js is needed to run the bundled dashboard.

## Start and stop

```sh
cd toolgate
./start.sh            # seeds synthetic demo data on first run, serves API + dashboard
# open http://127.0.0.1:8787
# Ctrl-C stops the server
```

- Clean start without demo events: `TOOLGATE_DEMO=0 ./start.sh`.
- Another port: `./start.sh 8788`.
- Reset demo data: `python3 server/seed.py` (destructive for the local demo DB; use a throwaway DB for testing).
- `./start.sh` runs in the foreground; stopping it ends the local API and dashboard. No background service or LaunchAgent is installed by this project.

## Install the Claude Code hook

```sh
cp server/seed_policy.yaml ./toolgate.policy.yaml   # edit to match your workspace
./toolgate hook install --scope project --file ./toolgate.policy.yaml   # or --scope user
./toolgate hook status
# restart Claude Code
./toolgate hook uninstall --scope project                                # remove
```

The installer merges into Claude Code settings safely and backs up the settings file. A missing/broken policy fails closed (deny). Smoke test without Claude Code:

```sh
echo '{"tool_name":"Bash","tool_input":{"command":"git push origin main"},"session_id":"s1"}'   | python3 adapters/claude_code_hook.py --file server/seed_policy.yaml --no-ship
```

## Team mode (optional)

```sh
TOOLGATE_HOST=0.0.0.0 TOOLGATE_API_TOKEN=<secret> ./start.sh
```

The server refuses a non-loopback host without a token; protect the token and use a trusted network/TLS terminator (not included).

## Upgrade and uninstall

- Upgrade: replace the application directory with the new release, keeping your `toolgate.policy.yaml` and `~/.toolgate` state. Verify the archive SHA-256 before extracting.
- Uninstall: remove the hook with `./toolgate hook uninstall --scope project|user`; remove the application directory. Remove `~/.toolgate` and `server/data/toolgate.db` if you also want to delete local audit data.
