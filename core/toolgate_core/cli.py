"""Toolgate CLI (argparse + stdlib only).

Reference: SPEC.md section 4.
Launch with: PYTHONPATH=core python3 -m toolgate_core.cli
"""

from __future__ import annotations

import argparse
import json
import os
import subprocess
import sys
import urllib.error
import urllib.parse
import urllib.request

from .policy import (
    DEFAULT_POLICY_YAML,
    PolicyError,
    evaluate,
    load_policy,
    policy_version,
)
from .audit import append_event, args_digest, new_event, read_events, ship_events, ship_events_response
from .limits import enforce_limits
from .usage import make_usage

EXIT_ALLOW = 0
EXIT_ASK = 10
EXIT_DENY = 13
DECISION_EXIT = {"allow": EXIT_ALLOW, "ask": EXIT_ASK, "deny": EXIT_DENY}


def _default_state_dir() -> str:
    raw = os.environ.get("TOOLGATE_STATE_DIR") or "~/.toolgate"
    return os.path.expanduser(raw)


def _load(path: str):
    """Read policy text from file, parse and validate. None on any error."""
    try:
        with open(path, "r", encoding="utf-8") as fh:
            return load_policy(fh.read())
    except (OSError, PolicyError) as exc:
        print("error: %s" % exc, file=sys.stderr)
        return None


def _add_common(parser: argparse.ArgumentParser) -> None:
    parser.add_argument("--file", default=argparse.SUPPRESS,
                        help="path to policy YAML (default: ./toolgate.policy.yaml)")
    parser.add_argument("--state-dir", default=argparse.SUPPRESS,
                        help="state directory (default: $TOOLGATE_STATE_DIR or ~/.toolgate)")


def _resolve(args) -> str:
    state_dir = getattr(args, "state_dir", None)
    return state_dir if state_dir else _default_state_dir()


def _server(args) -> str:
    return (getattr(args, "server", None) or os.environ.get("TOOLGATE_SERVER")
            or "http://127.0.0.1:8787").rstrip("/")


def _token(state_dir: str) -> str | None:
    env = os.environ.get("TOOLGATE_TOKEN")
    if env and env.strip():
        return env.strip()
    try:
        with open(os.path.join(os.path.expanduser(state_dir), "token"), "r", encoding="utf-8") as fh:
            return fh.read().strip() or None
    except OSError:
        return None


def _auth_headers(token: str | None, json_body: bool = True) -> dict:
    headers = {"Content-Type": "application/json"} if json_body else {}
    if token:
        headers["Authorization"] = "Bearer %s" % token
    return headers


def _check_grant(server: str, token: str | None, agent: str, tool: str, digest: str,
                 timeout: float = 2.0) -> dict | None:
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


def _pending_approval_id(response, event_id: str) -> str | None:
    if not isinstance(response, dict):
        return None
    created = response.get("approvals")
    if not isinstance(created, list):
        return None
    for item in created:
        if isinstance(item, dict) and item.get("event_id") == event_id and item.get("id"):
            return str(item["id"])
    return None


def _do_check(args) -> int:
    doc = _load(args.file)
    if doc is None:
        return 1
    state_dir = _resolve(args)
    usage = None
    if getattr(args, "tokens_in", 0) or getattr(args, "tokens_out", 0):
        usage = make_usage(args.tokens_in, args.tokens_out)
    extra_cost = usage["cost_usd"] if usage else 0.0
    result = enforce_limits(doc, args.agent, state_dir, extra_cost_usd=extra_cost) or evaluate(
        doc, args.agent, args.tool, args.arg
    )
    meta = {"usage": usage} if usage else None
    event = new_event(
        workspace=doc["workspace"],
        agent=args.agent,
        tool=args.tool,
        arg=args.arg,
        decision=result["decision"],
        rule=result["rule"],
        policy_version=result["policy_version"],
        source=args.source,
        args_preview=args.preview,
        meta=meta,
    )
    try:
        append_event(state_dir, event)
    except OSError as exc:
        print("error: cannot write audit log: %s" % exc, file=sys.stderr)
    if not args.no_ship:
        ship_events(_server(args), [event], token=_token(state_dir))
    print(json.dumps(event, ensure_ascii=False))
    return DECISION_EXIT[result["decision"]]


def _do_wrap(args) -> int:
    command = list(args.command)
    if command and command[0] == "--":
        command = command[1:]
    arg = " ".join(command)
    doc = _load(args.file)
    if doc is None:
        return 1
    state_dir = _resolve(args)
    server = _server(args)
    token = _token(state_dir)
    result = enforce_limits(doc, args.agent, state_dir) or evaluate(doc, args.agent, "bash", arg)
    decision = result["decision"]
    rule = result["rule"]
    version = result["policy_version"]
    grant = None
    original_rule = None
    if decision == "ask" and not args.no_ship:
        grant = _check_grant(server, token, args.agent, "bash", args_digest(arg))
        if grant:
            original_rule = rule
            decision = "allow"
            rule = "approval:%s" % grant["approval_id"]
    meta = None
    if grant:
        meta = {"approval_id": grant["approval_id"], "approval_action": grant.get("action"),
                "original_rule": original_rule}
    event = new_event(
        workspace=doc["workspace"],
        agent=args.agent,
        tool="bash",
        arg=arg,
        decision=decision,
        rule=rule,
        policy_version=version,
        source="cli",
        meta=meta,
    )
    try:
        append_event(state_dir, event)
    except OSError as exc:
        print("error: cannot write audit log: %s" % exc, file=sys.stderr)
    pending_id = None
    if not args.no_ship:
        response = ship_events_response(server, [event], token=token)
        if decision == "ask":
            pending_id = _pending_approval_id(response, event["id"])
    if decision == "allow":
        if not command:
            return 0
        return subprocess.run(command).returncode
    if decision == "ask":
        if pending_id:
            print("approval required (%s): pending approval %s — run: toolgate approve %s --once, then rerun this command"
                  % (rule, pending_id, pending_id), file=sys.stderr)
        else:
            print("approval required (%s) — approval server unavailable (fail closed)" % rule, file=sys.stderr)
        return EXIT_ASK
    print("blocked by policy (%s)" % rule, file=sys.stderr)
    return EXIT_DENY


def build_parser() -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(prog="toolgate", description="Toolgate policy gatekeeper CLI")
    parser.add_argument("--file", default="toolgate.policy.yaml",
                        help="path to policy YAML (default: ./toolgate.policy.yaml)")
    parser.add_argument("--state-dir", default=None,
                        help="state directory (default: $TOOLGATE_STATE_DIR or ~/.toolgate)")
    sub = parser.add_subparsers(dest="subcommand", metavar="{init,policy,check,wrap,log,approve,hook}")

    p_init = sub.add_parser("init", help="write the starter policy file")
    p_init.add_argument("--file", default=argparse.SUPPRESS, help="policy path (default: ./toolgate.policy.yaml)")

    p_policy = sub.add_parser("policy", help="policy subcommands")
    policy_sub = p_policy.add_subparsers(dest="policy_command", metavar="{validate,test}")
    p_validate = policy_sub.add_parser("validate", help="validate a policy file")
    p_validate.add_argument("--file", default=argparse.SUPPRESS, help="policy path")
    p_test = policy_sub.add_parser("test", help="evaluate one call against the policy (no logging)")
    p_test.add_argument("--agent", required=True)
    p_test.add_argument("--tool", required=True)
    p_test.add_argument("--arg", required=True)
    p_test.add_argument("--file", default=argparse.SUPPRESS, help="policy path")

    p_check = sub.add_parser("check", help="evaluate, log and ship one event")
    p_check.add_argument("--agent", required=True)
    p_check.add_argument("--tool", required=True)
    p_check.add_argument("--arg", required=True)
    p_check.add_argument("--source", default="cli")
    p_check.add_argument("--server", default=None)
    p_check.add_argument("--preview", default=None, help="override args_preview text")
    p_check.add_argument("--tokens-in", type=int, default=0, help="tokens used for this call (cost estimate)")
    p_check.add_argument("--tokens-out", type=int, default=0, help="output tokens for this call (cost estimate)")
    p_check.add_argument("--no-ship", action="store_true")
    _add_common(p_check)

    p_wrap = sub.add_parser("wrap", help="gate then run one command")
    p_wrap.add_argument("--agent", required=True)
    p_wrap.add_argument("--server", default=None)
    p_wrap.add_argument("--no-ship", action="store_true")
    p_wrap.add_argument("command", nargs=argparse.REMAINDER)
    _add_common(p_wrap)

    p_log = sub.add_parser("log", help="print last N events from the audit log")
    p_log.add_argument("-n", type=int, default=20)
    _add_common(p_log)

    p_approve = sub.add_parser("approve", help="approve or deny a pending ask (from the CLI)")
    p_approve.add_argument("approval_id")
    p_approve.add_argument("--action", choices=("once", "1h", "deny"), default="once",
                           help="once (single use), 1h (valid for an hour), deny")
    p_approve.add_argument("--by", default=os.environ.get("TOOLGATE_ACTOR", "cli"))
    p_approve.add_argument("--server", default=None)
    _add_common(p_approve)

    p_hook = sub.add_parser("hook", help="install/remove the Claude Code PreToolUse hook")
    hook_sub = p_hook.add_subparsers(dest="hook_command", metavar="{install,uninstall,status}")
    for hname in ("install", "uninstall", "status"):
        hp = hook_sub.add_parser(hname, help="%s the Claude Code hook" % hname)
        hp.add_argument("--scope", choices=("project", "user"), default="project",
                        help="project (./.claude/settings.json) or user (~/.claude/settings.json)")
        hp.add_argument("--claude-dir", default=None, help="override the .claude directory")
        if hname == "install":
            hp.add_argument("--file", default=argparse.SUPPRESS,
                            help="policy file the hook should enforce (default: ./toolgate.policy.yaml)")
            hp.add_argument("--from-server", action="store_true",
                            help="pull the active policy from a Toolgate server (team mode)")
            hp.add_argument("--server", default=None, help="Toolgate server URL for --from-server")
            hp.add_argument("--token", default=None,
                            help="workspace API token; stored in <state-dir>/token (0600)")
            hp.add_argument("--state-dir", default=argparse.SUPPRESS,
                            help="state directory for the hook (default: ~/.toolgate)")

    return parser


def _resolve_file(args) -> str:
    return getattr(args, "file", None) or "toolgate.policy.yaml"


def main(argv=None) -> int:
    parser = build_parser()
    args = parser.parse_args(argv)

    if not getattr(args, "subcommand", None):
        parser.print_usage(sys.stderr)
        print("error: a subcommand is required", file=sys.stderr)
        return 2

    file_path = _resolve_file(args)
    state_dir = _resolve(args)

    cmd = args.subcommand
    if cmd == "init":
        path = file_path
        if os.path.exists(path):
            print("exists %s" % path)
            return 0
        parent = os.path.dirname(os.path.abspath(path))
        if parent:
            os.makedirs(parent, exist_ok=True)
        with open(path, "w", encoding="utf-8") as fh:
            fh.write(DEFAULT_POLICY_YAML)
        doc = _load(path)
        if doc is None:
            return 1
        print(path)
        print("valid %s" % policy_version(doc))
        return 0

    if cmd == "policy":
        if args.policy_command == "validate":
            doc = _load(file_path)
            if doc is None:
                return 1
            print("valid %s" % policy_version(doc))
            return 0
        if args.policy_command == "test":
            doc = _load(file_path)
            if doc is None:
                return 1
            result = evaluate(doc, args.agent, args.tool, args.arg)
            print(json.dumps(result, ensure_ascii=False))
            return DECISION_EXIT[result["decision"]]
        print("error: unknown policy subcommand", file=sys.stderr)
        return 2

    if cmd == "check":
        return _do_check(args)

    if cmd == "wrap":
        return _do_wrap(args)

    if cmd == "log":
        events = read_events(state_dir, limit=args.n)
        for event in events:
            print(json.dumps(event, ensure_ascii=False))
        return 0

    if cmd == "approve":
        action = {"once": "approve_once", "1h": "approve_1h", "deny": "deny"}[args.action]
        url = "%s/api/approvals/%s/decide" % (_server(args), urllib.parse.quote(args.approval_id))
        body = json.dumps({"action": action, "by": args.by}).encode("utf-8")
        req = urllib.request.Request(url, data=body, headers=_auth_headers(_token(state_dir)), method="POST")
        try:
            with urllib.request.urlopen(req, timeout=5) as resp:
                payload = json.loads(resp.read().decode("utf-8", errors="replace"))
        except urllib.error.HTTPError as exc:
            print("error: %s %s" % (exc.code, exc.read().decode("utf-8", "replace").strip()), file=sys.stderr)
            return 1
        except Exception as exc:
            print("error: cannot reach %s (%s)" % (_server(args), exc), file=sys.stderr)
            return 1
        approval = payload.get("approval", {}) if isinstance(payload, dict) else {}
        print("approval %s: %s (%s)" % (approval.get("id", args.approval_id), approval.get("status"), approval.get("action")))
        if approval.get("status") == "approved":
            print("approved by %s — retry the exact call; it will pass with rule approval:%s"
                  % (approval.get("decided_by") or args.by, approval.get("id", args.approval_id)))
        return 0

    if cmd == "hook":
        from .hook_claude import install, status as hook_status, uninstall

        action = getattr(args, "hook_command", None)
        if action == "install":
            try:
                res = install(args.scope, file_path, claude_dir=args.claude_dir,
                              server=args.server, from_server=args.from_server,
                              token=args.token, state_dir=getattr(args, "state_dir", None))
            except (OSError, ValueError) as exc:
                print("error: %s" % exc, file=sys.stderr)
                return 1
            verb = "updated" if res["updated"] else "installed"
            print("%s Claude Code hook in %s" % (verb, res["path"]))
            print("command: %s" % res["command"])
            if res.get("backup"):
                print("backup: %s" % res["backup"])
            if res.get("token_file"):
                print("token: stored in %s (0600)" % res["token_file"])
            elif args.from_server:
                print("note: no --token given; the hook reads $TOOLGATE_TOKEN or ~/.toolgate/token")
            if not args.from_server and not os.path.isfile(os.path.expanduser(file_path)):
                print("note: policy file %s does not exist yet - create it with: toolgate init" % file_path)
            return 0
        if action == "uninstall":
            try:
                res = uninstall(args.scope, claude_dir=args.claude_dir)
            except (OSError, ValueError) as exc:
                print("error: %s" % exc, file=sys.stderr)
                return 1
            print("removed %d Toolgate hook entry(ies) from %s" % (res["removed"], res["path"]))
            return 0
        if action == "status":
            res = hook_status(args.scope, claude_dir=args.claude_dir)
            if res["installed"]:
                print("installed in %s" % res["path"])
                print("command: %s" % res["command"])
            else:
                print("not installed (%s)" % res["path"])
            return 0
        print("error: unknown hook subcommand", file=sys.stderr)
        return 2

    print("error: unknown command %r" % (cmd,), file=sys.stderr)
    return 2


if __name__ == "__main__":
    sys.exit(main())
