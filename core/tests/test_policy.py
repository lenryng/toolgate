"""Tests for toolgate_core.policy (unittest only)."""

import copy
import unittest

from toolgate_core.policy import (
    DEFAULT_POLICY_YAML,
    PolicyError,
    evaluate,
    load_policy,
    parse_rule,
    policy_version,
    validate_policy,
)


def seed_doc() -> dict:
    return load_policy(DEFAULT_POLICY_YAML)


class TestPolicyVersion(unittest.TestCase):
    def test_version_stable_and_changes_after_edit(self):
        doc = seed_doc()
        v1 = policy_version(doc)
        self.assertEqual(v1, policy_version(load_policy(DEFAULT_POLICY_YAML)))
        self.assertEqual(len(v1), 12)

        edited = copy.deepcopy(doc)
        edited["workspace"] = "acme2"
        self.assertNotEqual(policy_version(edited), v1)


class TestValidation(unittest.TestCase):
    def assert_invalid(self, doc, needle):
        with self.assertRaises(PolicyError) as ctx:
            validate_policy(doc)
        self.assertIn(needle, str(ctx.exception))
        return ctx.exception

    def test_load_policy_rejects_non_yaml_mapping(self):
        for text in ("", "[]", "- a\n- b\n", "null"):
            with self.assertRaises(PolicyError):
                load_policy(text)

    def test_validate_rejects_non_mapping_documents(self):
        for doc in (None, [], "policy", 1):
            with self.assertRaises(PolicyError):
                validate_policy(doc)

    def _mutations(self):
        def set_default(key, value):
            return lambda d: d["defaults"].update({key: value})

        def add_new_agent(body):
            return lambda d: d["agents"].update({"bot": body})

        def set_claude_list(key, value):
            return lambda d: d["agents"]["claude-code"].update({key: value})

        def set_limits(key, value):
            return lambda d: d["agents"]["claude-code"]["limits"].update({key: value})

        return [
            ("unknown top-level", lambda d: d.update(extra={"a": 1}), "unknown top-level"),
            ("schema_version not 1", lambda d: d.update(schema_version=2), "schema_version"),
            ("schema_version missing", lambda d: d.pop("schema_version"), "schema_version"),
            ("workspace missing", lambda d: d.pop("workspace"), "workspace"),
            ("workspace empty", lambda d: d.update(workspace=""), "workspace"),
            ("workspace non-str", lambda d: d.update(workspace=3), "workspace"),
            ("defaults missing", lambda d: d.pop("defaults"), "defaults"),
            ("defaults non-mapping", lambda d: d.update(defaults=[]), "defaults"),
            ("defaults unknown key", lambda d: d["defaults"].update(bogus=1), "unknown defaults key"),
            ("outcome bad", set_default("outcome", "maybe"), "defaults.outcome"),
            ("outcome missing", lambda d: d["defaults"].pop("outcome"), "defaults.outcome"),
            ("outage bad", set_default("outage", "fail_up"), "defaults.outage"),
            ("timeout zero", set_default("approval_timeout_minutes", 0), "approval_timeout_minutes"),
            ("timeout non-int", set_default("approval_timeout_minutes", "15"), "approval_timeout_minutes"),
            ("timeout bool", set_default("approval_timeout_minutes", True), "approval_timeout_minutes"),
            ("agents missing", lambda d: d.pop("agents"), "agents"),
            ("agents empty", lambda d: d.update(agents={}), "agents"),
            ("agents non-mapping", lambda d: d.update(agents=[]), "agents"),
            ("agent body non-mapping", add_new_agent([1]), "must be a mapping"),
            ("agent body unknown key", add_new_agent({"foo": []}), "unknown key"),
            ("allow not a list", set_claude_list("allow", "read_file"), "allow must be a list"),
            ("allow non-str entry", set_claude_list("allow", [5]), "non-empty strings"),
            ("allow empty entry", set_claude_list("allow", ["read_file", ""]), "non-empty strings"),
            ("rule unknown tool", set_claude_list("deny", ["nope"]), "unknown tool"),
            ("rule unbalanced parens", set_claude_list("deny", ["bash(rm -rf"]), "unbalanced"),
            ("rule bare mcp", lambda d: d["agents"].update({"bot": {"allow": ["mcp"]}}), "bare mcp"),
            ("limits unknown key", set_limits("foo", 1), "unknown key"),
            ("limits calls zero", set_limits("max_calls_per_day", 0), "max_calls_per_day"),
            ("limits calls non-int", set_limits("max_calls_per_day", "5"), "max_calls_per_day"),
            ("limits spend negative", set_limits("max_spend_usd", -1), "max_spend_usd"),
            ("limits spend non-number", set_limits("max_spend_usd", "5"), "max_spend_usd"),
        ]

    def test_validation_error_classes(self):
        for name, mutate, needle in self._mutations():
            with self.subTest(case=name):
                doc = seed_doc()
                mutate(doc)
                self.assert_invalid(doc, needle)

    def test_policy_loads_valid_seed(self):
        doc = seed_doc()
        self.assertEqual(doc["workspace"], "acme")
        self.assertEqual(
            policy_version(doc),
            policy_version(load_policy(DEFAULT_POLICY_YAML)),
        )


class TestPrecedence(unittest.TestCase):
    def make_doc(self):
        return {
            "schema_version": 1,
            "workspace": "acme",
            "defaults": {"outcome": "deny", "outage": "fail_closed"},
            "agents": {
                "bot": {
                    "allow": ["bash(npm *)"],
                    "ask": ["bash(npm *)"],
                    "deny": ["bash(npm *)"],
                }
            },
        }

    def test_deny_beats_ask_beats_allow(self):
        doc = self.make_doc()
        res = evaluate(doc, "bot", "bash", "npm ci")
        self.assertEqual(res["decision"], "deny")
        self.assertEqual(res["rule"], "deny:bash(npm *)")
        self.assertEqual(res["policy_version"], policy_version(doc))

        del doc["agents"]["bot"]["deny"]
        self.assertEqual(evaluate(doc, "bot", "bash", "npm ci")["rule"], "ask:bash(npm *)")

        del doc["agents"]["bot"]["ask"]
        res = evaluate(doc, "bot", "bash", "npm ci")
        self.assertEqual(res["decision"], "allow")
        self.assertEqual(res["rule"], "allow:bash(npm *)")


class TestEvaluate(unittest.TestCase):
    def test_default_outcome_when_no_rule_matches(self):
        doc = {
            "schema_version": 1,
            "workspace": "acme",
            "defaults": {"outcome": "allow", "outage": "fail_open"},
            "agents": {"bot": {}},
        }
        res = evaluate(doc, "bot", "read_file", "src/main.py")
        self.assertEqual(res["decision"], "allow")
        self.assertEqual(res["rule"], "default:allow")

    def test_unknown_agent_falls_back_to_defaults(self):
        doc = seed_doc()
        res = evaluate(doc, "ghost", "bash", "git status")
        self.assertEqual(res["decision"], "deny")
        self.assertEqual(res["rule"], "default:deny")

    def test_bash_glob_matching(self):
        doc = seed_doc()
        res = evaluate(doc, "claude-code", "bash", "npm test")
        self.assertEqual((res["decision"], res["rule"]), ("allow", "allow:bash(npm *)"))

        res = evaluate(doc, "claude-code", "bash", "  git status  ")
        self.assertEqual(res["decision"], "allow")

        res = evaluate(doc, "claude-code", "bash", "git push origin main")
        self.assertEqual((res["decision"], res["rule"]), ("ask", "ask:bash(git push *)"))

        res = evaluate(doc, "claude-code", "bash", "npmx test")
        self.assertEqual(res["decision"], "deny")  # no matching rule

    def test_write_file_dotenv_basename_match(self):
        doc = seed_doc()
        res = evaluate(doc, "claude-code", "write_file", ".env.production")
        self.assertEqual((res["decision"], res["rule"]), ("deny", "deny:write_file(.env*)"))

    def test_write_file_nested_migration_match(self):
        doc = seed_doc()
        res = evaluate(doc, "claude-code", "write_file", "migrations/0001.py")
        self.assertEqual((res["decision"], res["rule"]), ("ask", "ask:write_file(migrations/*)"))

        res = evaluate(doc, "claude-code", "write_file", "src/app.py")
        self.assertEqual(res["decision"], "deny")  # write_file(src/*) is opencode only

    def test_mcp_exact_wildcard_and_deny(self):
        doc = seed_doc()
        res = evaluate(doc, "support-agent", "mcp:zendesk:ticket.read", "")
        self.assertEqual((res["decision"], res["rule"]), ("allow", "allow:mcp(zendesk:ticket.read)"))

        res = evaluate(doc, "support-agent", "mcp:stripe:charge.create", "")
        self.assertEqual((res["decision"], res["rule"]), ("deny", "deny:mcp(stripe:*)"))

        res = evaluate(doc, "support-agent", "mcp:github:issues.list", "")
        self.assertEqual(res["decision"], "deny")
        self.assertEqual(res["rule"], "default:deny")


class TestParseRule(unittest.TestCase):
    def test_valid_rules(self):
        self.assertEqual(parse_rule("read_file"), ("read_file", None))
        self.assertEqual(parse_rule("bash(git status)"), ("bash", "git status"))
        self.assertEqual(parse_rule("mcp(zendesk:ticket.read)"), ("mcp", "zendesk:ticket.read"))
        self.assertEqual(parse_rule("mcp(stripe:*)"), ("mcp", "stripe:*"))
        self.assertEqual(parse_rule("mcp(*)"), ("mcp", "*"))

    def test_invalid_rules(self):
        cases = ["nope", "bash(npm *", "mcp", "mcp(no-server)", "bash()"]
        for rule in cases:
            with self.subTest(rule=rule):
                with self.assertRaises(PolicyError):
                    parse_rule(rule)


if __name__ == "__main__":
    unittest.main()
