import type { AgentLimits, Decision } from "./types";

export interface PolicyAgentBlock {
  agent: string;
  allow: string[];
  ask: string[];
  deny: string[];
  limits: AgentLimits;
}

export interface ParsedPolicy {
  version: number | null;
  mode: "enforce" | "audit";
  defaults: { onNoMatch: Decision; approvalTtl: string };
  agents: PolicyAgentBlock[];
}

export interface Evaluation {
  decision: Decision;
  rule: string;
}

interface RawLine {
  indent: number;
  text: string;
  lineNo: number;
}

type YamlValue = string | number | boolean | null | YamlValue[] | { [key: string]: YamlValue };

function stripComment(line: string): string {
  let inSingle = false;
  let inDouble = false;
  for (let index = 0; index < line.length; index += 1) {
    const char = line[index];
    if (char === "'" && !inDouble) inSingle = !inSingle;
    else if (char === '"' && !inSingle) inDouble = !inDouble;
    else if (char === "#" && !inSingle && !inDouble && (index === 0 || /\s/.test(line[index - 1]))) {
      return line.slice(0, index);
    }
  }
  return line;
}

function parseScalar(raw: string): string | number | boolean | null {
  const text = raw.trim();
  if (text === "" || text === "~" || text === "null") return null;
  if (
    (text.startsWith('"') && text.endsWith('"') && text.length >= 2) ||
    (text.startsWith("'") && text.endsWith("'") && text.length >= 2)
  ) {
    return text.slice(1, -1);
  }
  if (text === "true") return true;
  if (text === "false") return false;
  if (/^-?\d+$/.test(text)) return Number.parseInt(text, 10);
  if (/^-?\d+\.\d+$/.test(text)) return Number.parseFloat(text);
  return text;
}

function parseYamlSubset(source: string): YamlValue {
  const lines: RawLine[] = [];
  source.split(/\r?\n/).forEach((raw, index) => {
    if (raw.includes("\t")) {
      throw new Error(`Tabs are not allowed for indentation (line ${index + 1}). Use spaces.`);
    }
    const stripped = stripComment(raw);
    if (!stripped.trim()) return;
    const indent = stripped.length - stripped.trimStart().length;
    lines.push({ indent, text: stripped.trim(), lineNo: index + 1 });
  });
  if (lines.length === 0) throw new Error("Policy YAML is empty.");

  let cursor = 0;

  function parseList(indent: number): YamlValue[] {
    const items: YamlValue[] = [];
    while (cursor < lines.length) {
      const line = lines[cursor];
      if (line.indent < indent) break;
      if (line.indent > indent) throw new Error(`Unexpected indentation on line ${line.lineNo}.`);
      if (!line.text.startsWith("-")) break;
      const rest = line.text.slice(1).trim();
      cursor += 1;
      if (rest === "") {
        if (cursor < lines.length && lines[cursor].indent > indent) {
          items.push(parseBlock(lines[cursor].indent));
        } else {
          items.push(null);
        }
      } else {
        items.push(parseScalar(rest));
      }
    }
    return items;
  }

  function parseMap(indent: number): Record<string, YamlValue> {
    const map: Record<string, YamlValue> = {};
    while (cursor < lines.length) {
      const line = lines[cursor];
      if (line.indent < indent) break;
      if (line.indent > indent) throw new Error(`Unexpected indentation on line ${line.lineNo}.`);
      if (line.text.startsWith("-")) break;
      const colon = line.text.indexOf(":");
      if (colon <= 0) throw new Error(`Expected "key: value" on line ${line.lineNo}.`);
      const key = line.text.slice(0, colon).trim();
      const rest = line.text.slice(colon + 1).trim();
      cursor += 1;
      if (rest === "") {
        if (cursor < lines.length && lines[cursor].indent > indent) {
          map[key] = parseBlock(lines[cursor].indent);
        } else {
          map[key] = null;
        }
      } else {
        map[key] = parseScalar(rest);
      }
    }
    return map;
  }

  function parseBlock(indent: number): YamlValue {
    const first = lines[cursor];
    return first.text.startsWith("-") ? parseList(indent) : parseMap(indent);
  }

  const value = parseBlock(lines[0].indent);
  if (cursor < lines.length) {
    throw new Error(`Unexpected content on line ${lines[cursor].lineNo}.`);
  }
  return value;
}

function isRecord(value: unknown): value is Record<string, YamlValue> {
  return typeof value === "object" && value !== null && !Array.isArray(value);
}

function readRuleList(value: YamlValue | undefined, agentId: string, key: string): string[] {
  if (value === null || value === undefined) return [];
  if (!Array.isArray(value)) {
    throw new Error(`Agent "${agentId}": \`${key}\` must be a list of rules.`);
  }
  return value.map((item, index) => {
    if (typeof item !== "string" || item.trim() === "") {
      throw new Error(`Agent "${agentId}": \`${key}\` entry ${index + 1} must be a non-empty rule string.`);
    }
    return item.trim();
  });
}

function readLimitNumber(value: YamlValue | undefined, agentId: string, key: string): number | undefined {
  if (value === undefined || value === null) return undefined;
  if (typeof value !== "number" || Number.isNaN(value)) {
    throw new Error(`Agent "${agentId}": \`${key}\` must be a number.`);
  }
  return value;
}

function readLimits(value: YamlValue | undefined, agentId: string): AgentLimits {
  if (value === null || value === undefined) return {};
  if (!isRecord(value)) throw new Error(`Agent "${agentId}": \`limits\` must be a mapping.`);
  const limits: AgentLimits = {};
  const maxCallsPerMin = readLimitNumber(value.max_calls_per_min, agentId, "max_calls_per_min");
  if (maxCallsPerMin !== undefined) limits.maxCallsPerMin = maxCallsPerMin;
  const maxCallsPerDay = readLimitNumber(value.max_calls_per_day, agentId, "max_calls_per_day");
  if (maxCallsPerDay !== undefined) limits.maxCallsPerDay = maxCallsPerDay;
  const maxDeniesPerHour = readLimitNumber(value.max_denies_per_hour, agentId, "max_denies_per_hour");
  if (maxDeniesPerHour !== undefined) limits.maxDeniesPerHour = maxDeniesPerHour;
  const approvalTtl = value.approval_ttl;
  if (approvalTtl !== undefined && approvalTtl !== null) {
    if (typeof approvalTtl !== "string") {
      throw new Error(`Agent "${agentId}": \`approval_ttl\` must be a duration like 1h or 15m.`);
    }
    limits.approvalTtl = approvalTtl;
  }
  return limits;
}

export function parsePolicyYaml(source: string): ParsedPolicy {
  const root = parseYamlSubset(source);
  if (!isRecord(root)) throw new Error("Policy must be a YAML mapping with an `agents:` section.");
  const version = typeof root.version === "number" ? root.version : null;
  const modeRaw = root.mode ?? "enforce";
  if (modeRaw !== "enforce" && modeRaw !== "audit") {
    throw new Error('`mode` must be "enforce" or "audit".');
  }
  const defaultsRaw = isRecord(root.defaults) ? root.defaults : {};
  const onNoMatchRaw = defaultsRaw.on_no_match ?? "ask";
  if (onNoMatchRaw !== "allow" && onNoMatchRaw !== "ask" && onNoMatchRaw !== "deny") {
    throw new Error("`defaults.on_no_match` must be allow, ask, or deny.");
  }
  const approvalTtlRaw = defaultsRaw.approval_ttl;
  if (approvalTtlRaw !== undefined && approvalTtlRaw !== null && typeof approvalTtlRaw !== "string") {
    throw new Error("`defaults.approval_ttl` must be a duration like 1h or 15m.");
  }
  const approvalTtl = typeof approvalTtlRaw === "string" ? approvalTtlRaw : "1h";
  const agentsRaw = root.agents;
  if (!isRecord(agentsRaw) || Object.keys(agentsRaw).length === 0) {
    throw new Error("Policy must define at least one agent under `agents:`.");
  }
  const agents: PolicyAgentBlock[] = Object.entries(agentsRaw).map(([agentId, block]) => {
    if (!isRecord(block)) {
      throw new Error(`Agent "${agentId}" must be a mapping with allow, ask, and deny lists.`);
    }
    return {
      agent: agentId,
      allow: readRuleList(block.allow, agentId, "allow"),
      ask: readRuleList(block.ask, agentId, "ask"),
      deny: readRuleList(block.deny, agentId, "deny"),
      limits: readLimits(block.limits, agentId),
    };
  });
  return {
    version,
    mode: modeRaw,
    defaults: { onNoMatch: onNoMatchRaw, approvalTtl },
    agents,
  };
}

const RULE_PATTERN = /^([a-z_]+)(?:\((.*)\))?$/;

function escapeRegExp(value: string): string {
  return value.replace(/[.*+?^${}()|[\]\\]/g, "\\$&");
}

function globMatches(pattern: string, value: string): boolean {
  const source = `^${pattern.trim().split(/\*+/).map(escapeRegExp).join(".*")}$`;
  return new RegExp(source).test(value);
}

function argumentFor(base: string, args: Record<string, unknown>): string | null {
  if (base === "bash") return typeof args.command === "string" ? args.command : null;
  return typeof args.path === "string" ? args.path : null;
}

export function ruleMatches(rule: string, tool: string, args: Record<string, unknown>): boolean {
  const match = RULE_PATTERN.exec(rule.trim());
  if (!match) return false;
  const base = match[1];
  const pattern = match[2];
  if (base === "mcp") {
    if (!tool.startsWith("mcp:")) return false;
    if (pattern === undefined) return true;
    return globMatches(`mcp:${pattern}`, tool);
  }
  if (tool !== base) return false;
  if (pattern === undefined) return true;
  const target = argumentFor(base, args);
  if (target === null) return false;
  return globMatches(pattern, target);
}

export function evaluatePolicy(
  policy: ParsedPolicy,
  agentId: string,
  tool: string,
  args: Record<string, unknown>,
): Evaluation {
  const block = policy.agents.find(item => item.agent === agentId);
  if (!block) {
    const fallback = policy.defaults.onNoMatch;
    return { decision: fallback, rule: `default:${fallback}` };
  }
  const layers: Array<{ decision: Decision; rules: string[] }> = [
    { decision: "deny", rules: block.deny },
    { decision: "ask", rules: block.ask },
    { decision: "allow", rules: block.allow },
  ];
  for (const layer of layers) {
    for (const rule of layer.rules) {
      if (ruleMatches(rule, tool, args)) {
        return { decision: layer.decision, rule: `${layer.decision}:${rule}` };
      }
    }
  }
  const fallback = policy.defaults.onNoMatch;
  return { decision: fallback, rule: `default:${fallback}` };
}
