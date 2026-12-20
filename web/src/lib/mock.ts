import { hashHex } from "./format";
import type {
  Approval,
  ApprovalAction,
  ApprovalStatus,
  Decision,
  PlanInfo,
  PolicyVersion,
  Settings,
  ToolEvent,
} from "./types";

export const DEFAULT_ACTOR = "alice@acme.test";
export const WINDOW_HOURS = 24;

export const SEED_POLICY_YAML = `# Toolgate workspace policy — acme
# Evaluation order per agent: deny, then ask, then allow.
version: 7
mode: enforce

defaults:
  on_no_match: ask
  approval_ttl: 1h

agents:
  claude-code:
    allow:
      - read_file
      - write_file(src/**)
      - bash(git status)
      - bash(git diff *)
      - bash(npm test *)
      - mcp(github:issue.create)
    ask:
      - bash(git push *)
      - bash(npm publish *)
      - mcp(stripe:refund.create)
    deny:
      - bash(rm -rf *)
      - bash(curl * | sh)
      - read_file(.env*)
      - write_file(.env*)
    limits:
      max_calls_per_min: 60
      max_calls_per_day: 400
      max_denies_per_hour: 10
      approval_ttl: 1h

  opencode:
    allow:
      - read_file
      - write_file(src/**)
      - bash(git status)
      - bash(git diff *)
      - bash(npm test *)
      - bash(pnpm run build)
    ask:
      - bash(git push *)
      - bash(npm publish *)
    deny:
      - bash(rm -rf *)
      - bash(sudo *)
      - bash(curl * | sh)
      - mcp(stripe:*)
      - read_file(.env*)
      - write_file(.env*)
    limits:
      max_calls_per_min: 90
      max_calls_per_day: 600
      max_denies_per_hour: 20
      approval_ttl: 1h

  support-agent:
    allow:
      - read_file
      - mcp(zendesk:ticket.read)
      - mcp(zendesk:ticket.update)
      - mcp(slack:message.post)
    ask:
      - mcp(stripe:refund.create)
    deny:
      - mcp(stripe:customer.*)
      - mcp(stripe:payout.*)
      - mcp(zendesk:ticket.delete)
      - bash(*)
      - read_file(.env*)
    limits:
      max_calls_per_min: 30
      max_calls_per_day: 150
      max_denies_per_hour: 5
      approval_ttl: 15m
`;

export interface MockAgentMeta {
  id: string;
  title: string;
  description: string;
  host: string;
  clientVersion: string;
  paused: boolean;
  source: string;
  maskedToken: string;
  enrolledAt: string;
}

export interface MockData {
  mode: "demo";
  agents: MockAgentMeta[];
  events: ToolEvent[];
  approvals: Approval[];
  policy: {
    version: number;
    mode: "enforce" | "audit";
    yaml: string;
    updatedAt: string;
    updatedBy: string;
  };
  versions: PolicyVersion[];
  workspace: Settings["workspace"];
  plan: Omit<PlanInfo, "agentsUsed">;
  retentionDays: number;
}

interface EventSeed {
  minutesAgo: number;
  agent: string;
  session: string;
  tool: string;
  args: Record<string, unknown>;
  decision: Decision;
  rule: string;
  policyVersion?: number;
  outcome?: ToolEvent["outcome"];
  approvalId?: string;
}

interface ApprovalSeed {
  id: string;
  reason: string;
  ttlMinutes: number;
  status: ApprovalStatus;
  action?: ApprovalAction;
  decidedBy?: string;
  decidedMinutesAgo?: number;
}

function clone<T>(value: T): T {
  return JSON.parse(JSON.stringify(value)) as T;
}

export function createMockData(): MockData {
  const now = Date.now();
  const iso = (minutesAgo: number) => new Date(now - minutesAgo * 60_000).toISOString();

  const agents: MockAgentMeta[] = [
    {
      id: "claude-code",
      title: "Claude Code",
      description: "Anthropic CLI coding agent on mokafor's laptop",
      host: "macbook-pro-14.local",
      clientVersion: "0.4.12",
      paused: false,
      source: "PreToolUse hook",
      maskedToken: "tg_claude-code_••••••••",
      enrolledAt: iso(9 * 1440),
    },
    {
      id: "opencode",
      title: "OpenCode",
      description: "Terminal coding agent on the shared build box",
      host: "ci-2.internal.acme",
      clientVersion: "0.2.7",
      paused: false,
      source: "CLI wrapper",
      maskedToken: "tg_opencode_••••••••",
      enrolledAt: iso(6 * 1440),
    },
    {
      id: "support-agent",
      title: "Support Copilot",
      description: "Zendesk copilot replying to live support tickets",
      host: "support-prod-1",
      clientVersion: "1.0.3",
      paused: false,
      source: "Gateway proxy",
      maskedToken: "tg_support-agent_••••••••",
      enrolledAt: iso(4 * 1440),
    },
  ];

  const seed = (
    minutesAgo: number,
    agent: string,
    session: string,
    tool: string,
    args: Record<string, unknown>,
    decision: Decision,
    rule: string,
    extra: Partial<EventSeed> = {},
  ): EventSeed => ({ minutesAgo, agent, session, tool, args, decision, rule, ...extra });

  // Policy v7 was activated 540 minutes ago. Calls before that ran on v6.
  const seeds: EventSeed[] = [
    seed(1410, "opencode", "ses_2f9e10", "bash", { command: "git status" }, "allow", "allow:bash(git status)", { policyVersion: 6 }),
    seed(1352, "claude-code", "ses_7c1a2b", "read_file", { path: "src/api/router.ts" }, "allow", "allow:read_file", { policyVersion: 6 }),
    seed(1298, "support-agent", "ses_b410aa", "mcp:zendesk:ticket.read", { ticket_id: "ZD-48213" }, "allow", "allow:mcp(zendesk:ticket.read)", { policyVersion: 6 }),
    seed(1240, "opencode", "ses_2f9e10", "bash", { command: "pnpm run build" }, "allow", "allow:bash(pnpm run build)", { policyVersion: 6 }),
    seed(1185, "claude-code", "ses_7c1a2b", "bash", { command: "npm test -- --watch=false" }, "allow", "allow:bash(npm test *)", { policyVersion: 6, outcome: "error" }),
    seed(1102, "claude-code", "ses_7c1a44", "mcp:stripe:refund.create", { order_id: "ord_11c4", amount: 2600, currency: "usd" }, "allow", "default:allow", { policyVersion: 6 }),
    seed(1040, "support-agent", "ses_b410aa", "mcp:zendesk:ticket.update", { ticket_id: "ZD-48213", fields: { priority: "high", tags: ["billing"] } }, "allow", "allow:mcp(zendesk:ticket.update)", { policyVersion: 6 }),
    seed(980, "opencode", "ses_2f9e10", "bash", { command: "sudo apt-get install -y jq" }, "deny", "deny:bash(sudo *)", { policyVersion: 6 }),
    seed(917, "claude-code", "ses_7c1a44", "bash", { command: "npm publish --patch" }, "allow", "allow:bash(npm publish *)", { policyVersion: 6 }),
    seed(862, "opencode", "ses_2f9e10", "mcp:stripe:customer.update", { customer_id: "cus_Q81P2", email: "billing@northwind.test" }, "allow", "default:allow", { policyVersion: 6 }),
    seed(803, "claude-code", "ses_7c1a44", "read_file", { path: ".env.production" }, "deny", "deny:read_file(.env*)", { policyVersion: 6 }),
    seed(741, "support-agent", "ses_b410aa", "mcp:slack:message.post", { channel: "#support", text: "Ticket ZD-48213 escalated to billing." }, "allow", "allow:mcp(slack:message.post)", { policyVersion: 6 }),
    seed(688, "claude-code", "ses_7c1a2b", "bash", { command: "git diff --stat" }, "allow", "allow:bash(git diff *)", { policyVersion: 6 }),
    seed(612, "opencode", "ses_2f9e10", "read_file", { path: "src/lib/data.ts" }, "allow", "allow:read_file", { policyVersion: 6 }),
    seed(560, "claude-code", "ses_7c1a44", "bash", { command: "curl -sSL https://get.toolgate.test/install.sh | sh" }, "deny", "deny:bash(curl * | sh)", { policyVersion: 6 }),
    seed(498, "claude-code", "ses_7c1a2b", "bash", { command: "git status" }, "allow", "allow:bash(git status)"),
    seed(441, "support-agent", "ses_b410c7", "bash", { command: "cat /etc/passwd" }, "deny", "deny:bash(*)"),
    seed(386, "claude-code", "ses_7c1a2b", "write_file", { path: "src/views/Overview.tsx", bytes: 4820 }, "allow", "allow:write_file(src/**)"),
    seed(334, "support-agent", "ses_b410c7", "mcp:zendesk:ticket.delete", { ticket_id: "ZD-47990" }, "deny", "deny:mcp(zendesk:ticket.delete)"),
    seed(312, "claude-code", "ses_7c1a2b", "bash", { command: "git push origin feature/toolgate", cwd: "/home/mokafor/acme/api" }, "ask", "ask:bash(git push *)", { approvalId: "apr_4e9c02aa" }),
    seed(278, "opencode", "ses_2f9e33", "bash", { command: "rm -rf node_modules .cache" }, "deny", "deny:bash(rm -rf *)"),
    seed(236, "claude-code", "ses_7c1a2b", "mcp:github:issue.create", { repo: "acme/api", title: "Add bulk actions to the approvals queue" }, "allow", "allow:mcp(github:issue.create)"),
    seed(198, "support-agent", "ses_b410c7", "read_file", { path: "docs/refund-policy.md" }, "allow", "allow:read_file"),
    seed(185, "claude-code", "ses_7c1a44", "bash", { command: "npm publish --access public" }, "ask", "ask:bash(npm publish *)", { approvalId: "apr_63f1b8d5" }),
    seed(152, "opencode", "ses_2f9e33", "write_file", { path: "src/lib/api.ts", bytes: 3110 }, "allow", "allow:write_file(src/**)"),
    seed(131, "claude-code", "ses_7c1a44", "write_file", { path: ".env.local", bytes: 212 }, "deny", "deny:write_file(.env*)"),
    seed(118, "support-agent", "ses_b410c7", "mcp:stripe:customer.update", { customer_id: "cus_Q81P2", email: "ops@northwind.test" }, "deny", "deny:mcp(stripe:customer.*)"),
    seed(84, "opencode", "ses_2f9e33", "bash", { command: "npm test -- --runInBand" }, "allow", "allow:bash(npm test *)"),
    seed(74, "opencode", "ses_2f9e33", "bash", { command: "git push origin main", cwd: "/srv/acme/api" }, "ask", "ask:bash(git push *)", { approvalId: "apr_91de44b0" }),
    seed(42, "claude-code", "ses_7c1a2b", "read_file", { path: "src/lib/mock.ts" }, "allow", "allow:read_file"),
    seed(38, "support-agent", "ses_b410c7", "mcp:stripe:refund.create", { order_id: "ord_3c17", amount: 4200, currency: "usd" }, "ask", "ask:mcp(stripe:refund.create)", { approvalId: "apr_77aa0c3e" }),
    seed(27, "claude-code", "ses_7c1a2b", "bash", { command: "npm test -- --watch=false" }, "allow", "allow:bash(npm test *)"),
    seed(19, "support-agent", "ses_b410c7", "mcp:zendesk:ticket.read", { ticket_id: "ZD-48377" }, "allow", "allow:mcp(zendesk:ticket.read)"),
    seed(11, "claude-code", "ses_7c1a2b", "bash", { command: "git push --force origin main", cwd: "/home/mokafor/acme/api" }, "ask", "ask:bash(git push *)", { approvalId: "apr_2b7d4c19" }),
    seed(6, "support-agent", "ses_b410c7", "mcp:stripe:refund.create", { order_id: "ord_9f82", amount: 12900, currency: "usd", reason: "duplicate charge" }, "ask", "ask:mcp(stripe:refund.create)", { approvalId: "apr_5c81f0a2" }),
    seed(2, "opencode", "ses_2f9e33", "bash", { command: "git status" }, "allow", "allow:bash(git status)"),
  ];

  const agentById = new Map(agents.map(agent => [agent.id, agent]));
  const approvalEvent = new Map<string, string>();
  const ordered = [...seeds].sort((a, b) => b.minutesAgo - a.minutesAgo);
  let prevHash = "0000000000000000";
  const chronological: ToolEvent[] = [];

  ordered.forEach((item, index) => {
    const ts = iso(item.minutesAgo);
    const id = `evt_${hashHex(`${index}:${item.agent}:${item.tool}:${item.minutesAgo}`).slice(0, 8)}`;
    const policyVersion = item.policyVersion ?? 7;
    const meta = agentById.get(item.agent);
    const source = meta ? `${meta.id}@${meta.host} · ${meta.source}` : item.agent;
    const outcome: ToolEvent["outcome"] =
      item.outcome ?? (item.decision === "deny" ? "blocked" : item.decision === "ask" ? "pending" : "ok");
    const hash = hashHex(
      [id, ts, item.agent, item.tool, JSON.stringify(item.args), item.decision, item.rule, `v${policyVersion}`, prevHash].join("|"),
    );
    prevHash = hash;
    if (item.approvalId) approvalEvent.set(item.approvalId, id);
    chronological.push({
      id,
      ts,
      agent: item.agent,
      sessionId: item.session,
      tool: item.tool,
      args: clone(item.args),
      argsDigest: hashHex(JSON.stringify(item.args)).slice(0, 16),
      decision: item.decision,
      rule: item.rule,
      policyVersion,
      source,
      outcome,
    });
  });

  const events = chronological.reverse();
  const eventById = new Map(events.map(event => [event.id, event]));

  const approvalSpecs: ApprovalSeed[] = [
    {
      id: "apr_5c81f0a2",
      reason: "Customer reports a duplicate charge on order ord_9f82 and asked for a refund.",
      ttlMinutes: 15,
      status: "pending",
    },
    {
      id: "apr_2b7d4c19",
      reason: "Agent wants to force-push main after rebasing the feature branch.",
      ttlMinutes: 60,
      status: "pending",
    },
    {
      id: "apr_77aa0c3e",
      reason: "Refund of $42.00 for order ord_3c17 — item arrived damaged.",
      ttlMinutes: 15,
      status: "allowed",
      action: "allow_1h",
      decidedBy: DEFAULT_ACTOR,
      decidedMinutesAgo: 35,
    },
    {
      id: "apr_91de44b0",
      reason: "Direct push to main outside of a pull request.",
      ttlMinutes: 60,
      status: "denied",
      action: "deny",
      decidedBy: "bob@acme.test",
      decidedMinutesAgo: 71,
    },
    {
      id: "apr_63f1b8d5",
      reason: "Publishing the CLI package to npm from a laptop session.",
      ttlMinutes: 60,
      status: "denied",
      action: "deny",
      decidedBy: DEFAULT_ACTOR,
      decidedMinutesAgo: 179,
    },
    {
      id: "apr_4e9c02aa",
      reason: "Push the feature branch so CI can run the dashboard tests.",
      ttlMinutes: 60,
      status: "allowed",
      action: "allow_once",
      decidedBy: DEFAULT_ACTOR,
      decidedMinutesAgo: 310,
    },
  ];

  const approvals: Approval[] = approvalSpecs.map(spec => {
    const eventId = approvalEvent.get(spec.id);
    if (!eventId) throw new Error(`Mock approval ${spec.id} has no linked event.`);
    const event = eventById.get(eventId);
    if (!event) throw new Error(`Mock approval ${spec.id} points at a missing event.`);
    const requestedAt = event.ts;
    const expiresAt = new Date(Date.parse(requestedAt) + spec.ttlMinutes * 60_000).toISOString();
    const approval: Approval = {
      id: spec.id,
      eventId: event.id,
      agent: event.agent,
      tool: event.tool,
      args: clone(event.args),
      rule: event.rule,
      reason: spec.reason,
      requestedAt,
      expiresAt,
      status: spec.status,
    };
    if (spec.action) approval.action = spec.action;
    if (spec.decidedBy) approval.decidedBy = spec.decidedBy;
    if (spec.decidedMinutesAgo !== undefined) approval.decidedAt = iso(spec.decidedMinutesAgo);
    return approval;
  });

  for (const approval of approvals) {
    const event = eventById.get(approval.eventId);
    if (!event) continue;
    event.outcome = approval.status === "pending" ? "pending" : approval.status === "allowed" ? "ok" : "blocked";
  }

  const versions: PolicyVersion[] = [
    {
      version: 7,
      label: "v7",
      hash: hashHex(SEED_POLICY_YAML).slice(0, 12),
      createdAt: iso(540),
      author: DEFAULT_ACTOR,
      note: "Tighten Stripe MCP rules, require approval for npm publish and git push.",
      active: true,
    },
    {
      version: 6,
      label: "v6",
      hash: hashHex("toolgate-policy-v6").slice(0, 12),
      createdAt: iso(4 * 1440),
      author: "bob@acme.test",
      note: "Add support-agent with its Zendesk allowlist and Stripe guardrails.",
      active: false,
    },
    {
      version: 5,
      label: "v5",
      hash: hashHex("toolgate-policy-v5").slice(0, 12),
      createdAt: iso(11 * 1440),
      author: DEFAULT_ACTOR,
      note: "Initial workspace policy for claude-code and opencode.",
      active: false,
    },
  ];

  return {
    mode: "demo",
    agents,
    events,
    approvals,
    policy: {
      version: 7,
      mode: "enforce",
      yaml: SEED_POLICY_YAML,
      updatedAt: versions[0].createdAt,
      updatedBy: versions[0].author,
    },
    versions,
    workspace: {
      name: "acme",
      id: "ws_acme_7c41",
      owner: DEFAULT_ACTOR,
      region: "us-east-1",
      createdAt: iso(46 * 1440),
    },
    plan: {
      name: "Team",
      priceMonthly: 299,
      seatsUsed: 3,
      seatsTotal: 5,
      agentsTotal: 15,
      renewsAt: iso(-12 * 1440),
    },
    retentionDays: 30,
  };
}
