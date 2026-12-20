#!/usr/bin/env python3
"""Toolgate hook for Claude Code (PreToolUse).

Claude Code calls this script before a tool runs. The script reads the hook JSON on stdin, maps the
Claude Code tool to a Toolgate tool call, loads the policy (local file, or pulled from a Toolgate
server with fallback to the cached copy), enforces runtime limits (paused / calls-per-day / spend),
evaluates the policy, records a metadata-only event, ships it to the Toolgate API (best effort),
and answers Claude Code.

Decision semantics (closed loop):
  allow  -> the call runs.
  deny   -> the call is blocked; the reason names the rule.
  ask    -> the call is NOT run now. The event creates a pending approval in the dashboard; the hook
            answers Claude Code with ``deny`` and an explanation naming the approval id and the
            command to approve it (``toolgate approve apr_xxx --once``). After approval, Claude Code
            retries the exact same call and the hook lets it through with rule ``approval:apr_xxx``.

Fail-closed: a missing or invalid policy, or a server that cannot be reached while the policy is
pulled from it, answers ``deny`` (never ``ask``/allow). Only an explicitly valid policy with
``defaults.outage: fail_open`` defers an evaluation error to ``ask``.

Register it in `.claude/settings.json` (or `~/.claude/settings.json`) — run `--print-config`:

    python3 adapters/claude_code_hook.py --file ~/my-repo/toolgate.policy.yaml --print-config

Team mode (policy pulled from a server, events shipped with a token):

    python3 adapters/claude_code_hook.py --server http://127.0.0.1:8787 --from-server --print-config

Manual smoke test:

    echo '{"tool_name":"Bash","tool_input":{"command":"git push origin main"},"session_id":"s1"}' \\
      | python3 adapters/claude_code_hook.py --file server/seed_policy.yaml --no-ship
"""
from __future__ import annotations

import argparse
import json
import os
import sys
import urllib.request

_HERE = os.path.dirname(os.path.abspath(__file__))
_ROOT = os.path.dirname(_HERE)
_CORE = os.path.join(_ROOT, "core")
if _CORE not in sys.path:
    sys.path.insert(0, _CORE)

from toolgate_core.audit import append_event, args_digest, new_event, ship_events_response  # noqa: E402
from toolgate_core.limits import enforce_limits  # noqa: E402
from toolgate_core.policy import PolicyError, evaluate, load_policy  # noqa: E402
from toolgate_core.usage import usage_from_transcript  # noqa: E402

DEFAULT_SERVER = os.environ.get("TOOLGATE_SERVER", "http://127.0.0.1:8787")
EXIT_OK = 0

# Claude Code tool name -> (Toolgate tool, argument extractor)
_MAPPINGS = {
    "Bash": ("bash", lambda ti: str(ti.get("command", ""))),
    "Read": ("read_file", lambda ti: str(ti.get("file_path", ""))),
    "Write": ("write_file", lambda ti: str(ti.get("file_path", ""))),
    "Edit": ("write_file", lambda ti: str(ti.get("file_path", ""))),
    "MultiEdit": ("write_file", lambda ti: str(ti.get("file_path", ""))),
    "NotebookEdit": ("write_file", lambda ti: str(ti.get("file_path", ""))),
    "Grep": ("search", lambda ti: str(ti.get("pattern", ""))),
    "Glob": ("search", lambda ti: str(ti.get("pattern", ""))),
}


def _hook_output(decision: str, reason: str) -> None:
    print(
        json.dumps(
            {
                "hookSpecificOutput": {
                    "hookEventName": "PreToolUse",
                    "permissionDecision": decision,
                    "permissionDecisionReason": reason,
                }
            }
        )
    )


def _print_config(script: str, args, state_dir: str) -> None:
    if args.from_server:
        tail = "--server %s --from-server" % (args.server or DEFAULT_SERVER)
    else:
        tail = "--file %s" % os.path.abspath(os.path.expanduser(args.file))
    snippet = {
        "hooks": {
            "PreToolUse": [
                {
                    "matcher": "Bash|Read|Write|Edit|MultiEdit|NotebookEdit|Grep|Glob",
                    "hooks": [
                        {
                            "type": "command",
                            "command": "python3 %s --state-dir %s %s" % (script, state_dir, tail),
                        }
                    ],
                }
            ]
        }
    }
    print(json.dumps(snippet, indent=2))


def _resolve_token(args, state_dir: str) -> str | None:
    if getattr(args, "token", None):
        return str(args.token).strip() or None
    env = os.environ.get("TOOLGATE_TOKEN")
    if env and env.strip():
        return env.strip()
    path = os.path.join(state_dir, "token")
    try:
        with open(path, "r", encoding="utf-8") as fh:
            return fh.read().strip() or None
    except OSError:
        return None


def _auth_headers(token: str | None) -> dict:
    headers = {"Content-Type": "application/json"}
    if token:
        headers["Authorization"] = "Bearer %s" % token
    return headers


def _load_policy_doc(args, state_dir: str, token: str | None):
    """Return (doc, source) or (None, error_message). Never raises."""
    if args.from_server:
        server = (args.server or DEFAULT_SERVER).rstrip("/")
        cache = os.path.join(state_dir, "policy.cache.yaml")
        try:
            req = urllib.request.Request(server + "/api/policy", headers=_auth_headers(token), method="GET")
            with urllib.request.urlopen(req, timeout=2.0) as resp:
                payload = json.loads(resp.read().decode("utf-8", errors="replace"))
            yaml_text = payload.get("yaml") if isinstance(payload, dict) else None
            if not isinstance(yaml_text, str) or not yaml_text.strip():
                raise ValueError("server returned no policy yaml")
            doc = load_policy(yaml_text)
            try:
                os.makedirs(state_dir, exist_ok=True)
                with open(cache, "w", encoding="utf-8") as fh:
                    fh.write(yaml_text)
            except OSError:
                pass
            return doc, "server"
        except Exception as exc:  # unreachable, 401, bad yaml...
            if os.path.isfile(cache):
                try:
                    with open(cache, "r", encoding="utf-8") as fh:
                        return load_policy(fh.read()), "cache"
                except (OSError, PolicyError):
                    pass
            return None, "cannot fetch policy from %s (%s) and no local cache" % (server, exc)

    policy_path = os.path.abspath(os.path.expanduser(args.file))
    if not os.path.isfile(policy_path):
        return None, "policy not found at %s" % policy_path
    try:
        with open(policy_path, "r", encoding="utf-8") as fh:
            return load_policy(fh.read()), "file"
    except (OSError, PolicyError) as exc:
        return None, "policy error (%s)" % exc


def _check_approval_grant(server: str, token: str | None, agent: str, tool: str,
                          digest: str, timeout: float = 2.0) -> dict | None:
    """Ask the server for an approved grant matching this exact call (consumes approve-once)."""
    url = server.rstrip("/") + "/api/approvals/check"
    body = json.dumps({"agent": agent, "tool": tool, "args_digest": digest}).encode("utf-8")
    try:
        req = urllib.request.Request(url, data=body, headers=_auth_headers(token), method="POST")
        with urllib.request.urlopen(req, timeout=timeout) as resp:
            payload = json.loads(resp.read().decode("utf-8", errors="replace"))
        if isinstance(payload, dict) and payload.get("approved"):
            return payload
    except Exception:
        return None
    return None


def _find_pending_approval(ship_response, event_id: str) -> str | None:
    if not isinstance(ship_response, dict):
        return None
    created = ship_response.get("approvals")
    if not isinstance(created, list):
        return None
    for item in created:
        if isinstance(item, dict) and item.get("event_id") == event_id and item.get("id"):
            return str(item["id"])
    return None


def main(argv=None) -> int:
    ap = argparse.ArgumentParser(description="Toolgate PreToolUse hook for Claude Code")
    ap.add_argument("--file", default=os.environ.get("TOOLGATE_POLICY", "toolgate.policy.yaml"),
                    help="policy file (default: $TOOLGATE_POLICY or ./toolgate.policy.yaml)")
    ap.add_argument("--from-server", action="store_true",
                    help="pull the active policy from --server (GET /api/policy); cache it; fail closed if unavailable")
    ap.add_argument("--agent", default="claude-code", help="Toolgate agent name (default: claude-code)")
    ap.add_argument("--state-dir", default=None,
                    help="audit log dir (default: $TOOLGATE_STATE_DIR or ~/.toolgate)")
    ap.add_argument("--server", default=DEFAULT_SERVER, help="Toolgate API base URL")
    ap.add_argument("--token", default=None,
                    help="API bearer token (default: $TOOLGATE_TOKEN or <state-dir>/token)")
    ap.add_argument("--no-ship", action="store_true",
                    help="do not POST events / ask for approvals (offline mode)")
    ap.add_argument("--print-config", action="store_true", help="print a Claude Code settings snippet")
    args = ap.parse_args(argv)

    state_dir = os.path.expanduser(args.state_dir or os.environ.get("TOOLGATE_STATE_DIR") or "~/.toolgate")
    if args.print_config:
        _print_config(os.path.abspath(__file__), args, state_dir)
        return EXIT_OK

    token = _resolve_token(args, state_dir)

    try:
        raw = sys.stdin.read()
        hook = json.loads(raw) if raw.strip() else {}
    except ValueError:
        hook = {}
    if not isinstance(hook, dict):
        hook = {}
    tool_name = str(hook.get("tool_name", ""))
    tool_input = hook.get("tool_input") if isinstance(hook.get("tool_input"), dict) else {}

    if tool_name not in _MAPPINGS:
        # Not a tool Toolgate governs — let Claude Code run its own permission flow.
        _hook_output("ask", "Toolgate: no mapping for tool %s; deferring to Claude Code" % (tool_name or "?"))
        return EXIT_OK

    doc, source = _load_policy_doc(args, state_dir, token)
    if doc is None:
        # Fail closed: no usable policy means nothing runs.
        _hook_output("deny", "Toolgate: %s — failing closed (fix the policy with: toolgate init)" % source)
        return EXIT_OK

    tool, arg = _MAPPINGS[tool_name]
    arg = arg(tool_input) if callable(arg) else str(arg)
    digest = args_digest(arg)

    usage = usage_from_transcript(hook.get("transcript_path"))
    extra_cost = float(usage["cost_usd"]) if usage else 0.0

    try:
        result = enforce_limits(doc, args.agent, state_dir, extra_cost_usd=extra_cost) or evaluate(
            doc, args.agent, tool, arg
        )
    except Exception as exc:  # unexpected evaluation failure — honor defaults.outage
        outage = (doc.get("defaults") or {}).get("outage", "fail_closed")
        if outage == "fail_open":
            _hook_output("ask", "Toolgate: evaluation error (%s); defaults.outage=fail_open — deferring" % exc)
        else:
            _hook_output("deny", "Toolgate: evaluation error (%s) — failing closed" % exc)
        return EXIT_OK

    decision = result["decision"]
    rule = result["rule"]
    version = result["policy_version"]
    grant = None
    original_rule = None

    if decision == "ask":
        if not args.no_ship:
            grant = _check_approval_grant(args.server or DEFAULT_SERVER, token, args.agent, tool, digest)
        if grant:
            original_rule = rule
            decision = "allow"
            rule = "approval:%s" % grant["approval_id"]

    meta = {"cwd": str(hook.get("cwd", os.getcwd())), "session": hook.get("session_id", ""),
            "policy_source": source}
    if usage:
        meta["usage"] = usage
    if grant:
        meta["approval_id"] = grant["approval_id"]
        meta["approval_action"] = grant.get("action")
        meta["original_rule"] = original_rule

    event = new_event(
        doc["workspace"],
        args.agent,
        tool,
        arg,
        decision,
        rule,
        version,
        source="hook",
        args_preview=arg[:200],
        meta=meta,
    )
    try:
        append_event(state_dir, event)
    except OSError as exc:
        print("toolgate hook: cannot write audit log: %s" % exc, file=sys.stderr)

    pending_id = None
    if not args.no_ship:
        response = ship_events_response(args.server or DEFAULT_SERVER, [event], token=token)
        if decision == "ask":
            pending_id = _find_pending_approval(response, event["id"])

    if decision == "ask":
        if pending_id:
            _hook_output(
                "deny",
                "Toolgate: approval required (%s). Pending approval %s — approve it in the dashboard "
                "(Approvals) or run: toolgate approve %s --once, then retry this exact call." % (rule, pending_id, pending_id),
            )
        else:
            _hook_output(
                "deny",
                "Toolgate: approval required (%s) — approval server unavailable, failing closed. "
                "Start the Toolgate server and retry." % rule,
            )
        return EXIT_OK

    if grant:
        _hook_output("allow", "Toolgate: allow (%s, approved by %s)" % (rule, grant.get("approver") or "human"))
        return EXIT_OK

    _hook_output(decision, "Toolgate: %s (%s)" % (decision, rule))
    return EXIT_OK


if __name__ == "__main__":
    sys.exit(main())
