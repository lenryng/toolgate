"""Toolgate policy: load, validate, version and evaluate (PyYAML + stdlib only).

Reference: SPEC.md section 4 and contracts/policy.schema.json (including x-rule-syntax).
"""

from __future__ import annotations

import fnmatch
import hashlib
import json
import posixpath

import yaml


class PolicyError(Exception):
    """Raised for invalid policy documents or invalid rule syntax."""


TOOLS = ("bash", "read_file", "write_file", "search")
TOP_KEYS = {"schema_version", "workspace", "defaults", "agents"}
DEFAULT_KEYS = {"outcome", "outage", "approval_timeout_minutes"}
AGENT_KEYS = {"allow", "ask", "deny", "limits"}
LIMIT_KEYS = {"max_calls_per_day", "max_spend_usd"}
OUTCOMES = ("allow", "ask", "deny")
OUTAGES = ("fail_open", "fail_closed")

DEFAULT_POLICY_YAML = """\
schema_version: 1
workspace: acme
defaults:
  outcome: deny
  outage: fail_closed
  approval_timeout_minutes: 15
agents:
  claude-code:
    allow:
      - read_file
      - search
      - bash(git status)
      - bash(git diff *)
      - bash(npm *)
      - bash(docker compose up *)
    ask:
      - bash(git push *)
      - write_file(migrations/*)
      - bash(docker compose down *)
    deny:
      - bash(rm -rf *)
      - bash(curl *)
      - write_file(.env*)
      - read_file(secrets/*)
      - read_file(*.pem)
    limits:
      max_calls_per_day: 5000
      max_spend_usd: 50
  opencode:
    allow:
      - read_file
      - search
      - write_file(src/*)
      - bash(npm test*)
      - bash(git status)
    ask:
      - bash(git commit *)
      - write_file(migrations/*)
    deny:
      - bash(rm -rf *)
      - bash(curl *)
      - write_file(.env*)
      - read_file(secrets/*)
    limits:
      max_calls_per_day: 3000
      max_spend_usd: 30
  support-agent:
    allow:
      - mcp(zendesk:ticket.read)
      - mcp(zendesk:ticket.update)
    deny:
      - mcp(stripe:*)
      - mcp(postgres:*)
    limits:
      max_calls_per_day: 20000
"""


def load_policy(text: str) -> dict:
    """Parse YAML text and return a validated policy document."""
    try:
        doc = yaml.safe_load(text)
    except yaml.YAMLError as exc:
        raise PolicyError("invalid YAML: %s" % exc) from exc
    validate_policy(doc)
    return doc


def validate_policy(doc) -> None:
    """Validate a policy document, raising PolicyError with a clear message."""
    if not isinstance(doc, dict):
        raise PolicyError("policy must be a mapping, got %s" % type(doc).__name__)

    unknown = set(doc) - TOP_KEYS
    if unknown:
        raise PolicyError("unknown top-level key(s): %s" % ", ".join(sorted(unknown)))

    version = doc.get("schema_version")
    if isinstance(version, bool) or version != 1:
        raise PolicyError("schema_version must be the integer 1, got %r" % (version,))

    workspace = doc.get("workspace")
    if not isinstance(workspace, str) or not workspace:
        raise PolicyError("workspace must be a non-empty string, got %r" % (workspace,))

    defaults = doc.get("defaults")
    if not isinstance(defaults, dict):
        raise PolicyError("defaults must be a mapping, got %s" % type(defaults).__name__)
    unknown = set(defaults) - DEFAULT_KEYS
    if unknown:
        raise PolicyError("unknown defaults key(s): %s" % ", ".join(sorted(unknown)))
    outcome = defaults.get("outcome")
    if outcome not in OUTCOMES:
        raise PolicyError(
            "defaults.outcome must be one of allow|ask|deny, got %r" % (outcome,)
        )
    outage = defaults.get("outage")
    if outage not in OUTAGES:
        raise PolicyError(
            "defaults.outage must be one of fail_open|fail_closed, got %r" % (outage,)
        )
    if "approval_timeout_minutes" in defaults:
        timeout = defaults["approval_timeout_minutes"]
        if isinstance(timeout, bool) or not isinstance(timeout, int) or timeout < 1:
            raise PolicyError(
                "defaults.approval_timeout_minutes must be a positive integer, got %r"
                % (timeout,)
            )

    agents = doc.get("agents")
    if not isinstance(agents, dict) or not agents:
        raise PolicyError("agents must be a non-empty mapping")

    for name, body in agents.items():
        if not isinstance(body, dict):
            raise PolicyError("agents.%s must be a mapping, got %s" % (name, type(body).__name__))
        unknown = set(body) - AGENT_KEYS
        if unknown:
            raise PolicyError(
                "unknown key(s) in agents.%s: %s" % (name, ", ".join(sorted(unknown)))
            )
        for list_name in ("allow", "ask", "deny"):
            if list_name not in body:
                continue
            rules = body[list_name]
            if not isinstance(rules, list):
                raise PolicyError(
                    "agents.%s.%s must be a list, got %s" % (name, list_name, type(rules).__name__)
                )
            for rule in rules:
                if not isinstance(rule, str) or not rule.strip():
                    raise PolicyError(
                        "agents.%s.%s entries must be non-empty strings, got %r"
                        % (name, list_name, rule)
                    )
                parse_rule(rule)
        limits = body.get("limits")
        if limits is None:
            continue
        if not isinstance(limits, dict):
            raise PolicyError(
                "agents.%s.limits must be a mapping, got %s" % (name, type(limits).__name__)
            )
        unknown = set(limits) - LIMIT_KEYS
        if unknown:
            raise PolicyError(
                "unknown key(s) in agents.%s.limits: %s" % (name, ", ".join(sorted(unknown)))
            )
        if "max_calls_per_day" in limits:
            calls = limits["max_calls_per_day"]
            if isinstance(calls, bool) or not isinstance(calls, int) or calls < 1:
                raise PolicyError(
                    "agents.%s.limits.max_calls_per_day must be an integer >= 1, got %r"
                    % (name, calls)
                )
        if "max_spend_usd" in limits:
            spend = limits["max_spend_usd"]
            if isinstance(spend, bool) or not isinstance(spend, (int, float)) or spend < 0:
                raise PolicyError(
                    "agents.%s.limits.max_spend_usd must be a number >= 0, got %r" % (name, spend)
                )


def parse_rule(rule: str) -> tuple[str, str | None]:
    """Parse a rule string into (tool, pattern); pattern is None for bare tools."""
    if not isinstance(rule, str) or not rule.strip():
        raise PolicyError("rule must be a non-empty string, got %r" % (rule,))
    text = rule.strip()
    if text in TOOLS:
        return text, None
    if text == "mcp":
        raise PolicyError(
            "bare mcp rule is invalid: use mcp(server:tool), mcp(server:*) or mcp(*)"
        )
    if "(" not in text:
        raise PolicyError(
            "unknown tool in rule %r: expected one of %s or mcp(...)"
            % (rule, ", ".join(TOOLS))
        )
    name, _, rest = text.partition("(")
    if name not in TOOLS and name != "mcp":
        raise PolicyError("unknown tool %r in rule %r" % (name, rule))
    if not rest.endswith(")"):
        raise PolicyError("unbalanced parentheses in rule %r" % (rule,))
    pattern = rest[:-1]
    depth = 0
    for ch in pattern:
        if ch == "(":
            depth += 1
        elif ch == ")":
            depth -= 1
            if depth < 0:
                raise PolicyError("unbalanced parentheses in rule %r" % (rule,))
    if depth != 0:
        raise PolicyError("unbalanced parentheses in rule %r" % (rule,))
    if name == "mcp":
        if pattern == "*":
            return "mcp", pattern
        server, sep, tool = pattern.partition(":")
        if not sep or not server or not tool:
            raise PolicyError(
                "mcp rule must be mcp(server:tool), mcp(server:*) or mcp(*), got %r" % (rule,)
            )
        return "mcp", pattern
    if not pattern:
        raise PolicyError("empty pattern in rule %r" % (rule,))
    return name, pattern


def policy_version(doc: dict) -> str:
    """First 12 hex chars of sha256 over the canonical JSON of the document."""
    payload = json.dumps(doc, sort_keys=True, separators=(",", ":"), ensure_ascii=False)
    return hashlib.sha256(payload.encode("utf-8")).hexdigest()[:12]


def _rule_matches(tool: str, pattern: str | None, call_tool: str, arg: str) -> bool:
    if tool == "mcp":
        parts = call_tool.split(":", 2) if isinstance(call_tool, str) else []
        if len(parts) != 3 or parts[0] != "mcp":
            return False
        remainder = parts[1] + ":" + parts[2]
        return fnmatch.fnmatchcase(remainder, pattern)
    if call_tool != tool:
        return False
    if pattern is None:
        return True
    if tool == "bash":
        return fnmatch.fnmatchcase(arg.strip(), pattern)
    path = arg.replace("\\", "/")
    if path.startswith("./"):  # strip a single leading "./" once
        path = path[2:]
    norm = posixpath.normpath(path)
    return fnmatch.fnmatchcase(norm, pattern) or fnmatch.fnmatchcase(
        posixpath.basename(norm), pattern
    )


def evaluate(doc: dict, agent: str, tool: str, arg: str) -> dict:
    """Evaluate one call; returns {"decision", "rule", "policy_version"}."""
    agents = doc.get("agents") or {}
    body = agents.get(agent) or {}
    arg_str = arg if isinstance(arg, str) else ""
    for list_name in ("deny", "ask", "allow"):
        for text in body.get(list_name) or []:
            rule_tool, pattern = parse_rule(text)
            if _rule_matches(rule_tool, pattern, tool, arg_str):
                return {
                    "decision": list_name,
                    "rule": "%s:%s" % (list_name, text),
                    "policy_version": policy_version(doc),
                }
    outcome = (doc.get("defaults") or {}).get("outcome", "deny")
    return {
        "decision": outcome,
        "rule": "default:%s" % outcome,
        "policy_version": policy_version(doc),
    }
