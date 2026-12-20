import { csvCell, hashHex, summarizeArgs } from "./format";
import { DEFAULT_ACTOR, WINDOW_HOURS, createMockData } from "./mock";
import { evaluatePolicy, parsePolicyYaml } from "./policy";
import type {
  AgentDetail,
  AgentLimits,
  Impact,
  AgentStatus,
  AgentSummary,
  AgentUsage,
  Approval,
  ApprovalAction,
  ApprovalsQueue,
  AuditFilter,
  AuditResult,
  AuditRow,
  DryRunResult,
  DryRunRow,
  EnrollmentRow,
  EventFilter,
  Overview,
  Policy,
  PolicyMeta,
  PolicyRule,
  PolicySaveResult,
  PolicyVersion,
  Settings,
  ToolEvent,
} from "./types";

export const AUDIT_WINDOW_HOURS = WINDOW_HOURS;
export const DASHBOARD_WINDOW_HOURS = WINDOW_HOURS;

const LATENCY_MS = 150;
const ONLINE_WITHIN_MINUTES = 20;
const state = createMockData();

function wait(): Promise<void> {
  return new Promise(resolve => {
    setTimeout(resolve, LATENCY_MS);
  });
}

function clone<T>(value: T): T {
  return JSON.parse(JSON.stringify(value)) as T;
}

function policyMeta(): PolicyMeta {
  return {
    version: state.policy.version,
    label: `v${state.policy.version}`,
    mode: state.policy.mode,
    updatedAt: state.policy.updatedAt,
    updatedBy: state.policy.updatedBy,
  };
}

function policySnapshot(): Policy {
  return { ...policyMeta(), yaml: state.policy.yaml, versions: clone(state.versions) };
}

function expireApprovals(now: number = Date.now()): void {
  for (const approval of state.approvals) {
    if (approval.status === "pending" && Date.parse(approval.expiresAt) <= now) {
      approval.status = "expired";
      const event = state.events.find(item => item.id === approval.eventId);
      if (event) event.outcome = "blocked";
    }
  }
}

function peakPerMinute(events: ToolEvent[]): number {
  const times = events.map(event => Date.parse(event.ts)).sort((a, b) => a - b);
  let peak = 0;
  let start = 0;
  for (let end = 0; end < times.length; end += 1) {
    while (times[end] - times[start] >= 60_000) start += 1;
    peak = Math.max(peak, end - start + 1);
  }
  return peak;
}

function summarizeAgents(): AgentSummary[] {
  const now = Date.now();
  const windowStart = now - WINDOW_HOURS * 3600_000;
  const dayStart = new Date(now);
  dayStart.setHours(0, 0, 0, 0);
  const dayStartMs = dayStart.getTime();
  return state.agents.map(agent => {
    const agentEvents = state.events.filter(event => event.agent === agent.id);
    const recent = agentEvents.filter(event => Date.parse(event.ts) >= windowStart);
    const callsToday = agentEvents.filter(event => Date.parse(event.ts) >= dayStartMs).length;
    const blocked24h = recent.filter(event => event.outcome === "blocked").length;
    const lastEvent = agentEvents[0];
    const lastSeenAt = lastEvent ? lastEvent.ts : agent.enrolledAt;
    const status: AgentStatus = agent.paused
      ? "paused"
      : now - Date.parse(lastSeenAt) <= ONLINE_WITHIN_MINUTES * 60_000
        ? "online"
        : "idle";
    const pendingApprovals = state.approvals.filter(
      approval => approval.status === "pending" && approval.agent === agent.id,
    ).length;
    return {
      id: agent.id,
      title: agent.title,
      description: agent.description,
      host: agent.host,
      clientVersion: agent.clientVersion,
      status,
      paused: agent.paused,
      calls24h: recent.length,
      callsToday,
      blocked24h,
      pendingApprovals,
      lastSeenAt,
      policyVersion: state.policy.version,
    };
  });
}

function matchesFilter(event: ToolEvent, filter: EventFilter): boolean {
  const fromMs = filter.from ? Date.parse(filter.from) : Number.NaN;
  const toMs = filter.to ? Date.parse(filter.to) : Number.NaN;
  const decision = filter.decision ?? "all";
  const time = Date.parse(event.ts);
  if (!Number.isNaN(fromMs) && time < fromMs) return false;
  if (!Number.isNaN(toMs) && time > toMs) return false;
  if (filter.agent && filter.agent !== "all" && event.agent !== filter.agent) return false;
  if (decision !== "all" && event.decision !== decision) return false;
  return true;
}

function filterEvents(filter: EventFilter): ToolEvent[] {
  return state.events.filter(event => matchesFilter(event, filter));
}

function approvalForEvent(eventId: string): Approval | undefined {
  return state.approvals.find(approval => approval.eventId === eventId);
}

export async function getOverview(): Promise<Overview> {
  await wait();
  const now = Date.now();
  expireApprovals(now);
  const windowStart = now - WINDOW_HOURS * 3600_000;
  const events = state.events.filter(event => Date.parse(event.ts) >= windowStart);
  const agents = summarizeAgents();
  const allowed = events.filter(event => event.decision === "allow").length;
  const asked = events.filter(event => event.decision === "ask").length;
  const denied = events.filter(event => event.decision === "deny").length;
  const blocked = events.filter(event => event.outcome === "blocked").length;
  const pendingApprovals = state.approvals.filter(approval => approval.status === "pending").length;
  return {
    mode: state.mode,
    generatedAt: new Date(now).toISOString(),
    windowHours: WINDOW_HOURS,
    policyVersion: state.policy.version,
    policyLabel: `v${state.policy.version}`,
    totals: {
      calls: events.length,
      allowed,
      asked,
      denied,
      blocked,
      pendingApprovals,
      activeAgents: agents.filter(agent => !agent.paused).length,
      totalAgents: agents.length,
    },
    events: clone(events),
    agents: clone(agents),
  };
}

export async function getEvents(filter: EventFilter = {}): Promise<ToolEvent[]> {
  await wait();
  const limit = filter.limit ?? 200;
  return clone(filterEvents(filter).slice(0, limit));
}

export async function getAgents(): Promise<AgentSummary[]> {
  await wait();
  return clone(summarizeAgents());
}

export async function getAgent(agentId: string): Promise<AgentDetail | null> {
  await wait();
  const summary = summarizeAgents().find(agent => agent.id === agentId);
  const meta = state.agents.find(agent => agent.id === agentId);
  if (!summary || !meta) return null;
  const parsed = parsePolicyYaml(state.policy.yaml);
  const block = parsed.agents.find(item => item.agent === agentId);
  const rules: PolicyRule[] = [];
  const limits: AgentLimits = block ? block.limits : {};
  if (block) {
    for (const rule of block.deny) rules.push({ decision: "deny", rule, raw: `deny:${rule}` });
    for (const rule of block.ask) rules.push({ decision: "ask", rule, raw: `ask:${rule}` });
    for (const rule of block.allow) rules.push({ decision: "allow", rule, raw: `allow:${rule}` });
  }
  const now = Date.now();
  const agentEvents = state.events.filter(event => event.agent === agentId);
  const recent = agentEvents.filter(event => Date.parse(event.ts) >= now - WINDOW_HOURS * 3600_000);
  const hourAgo = now - 3600_000;
  const deniesLastHour = recent.filter(
    event => event.decision === "deny" && Date.parse(event.ts) >= hourAgo,
  ).length;
  const usage: AgentUsage = {
    calls24h: summary.calls24h,
    callsToday: summary.callsToday,
    blocked24h: summary.blocked24h,
    peakCallsPerMin: peakPerMinute(recent),
    deniesLastHour,
    limits,
  };
  return clone({
    ...summary,
    policy: policyMeta(),
    rules,
    limits,
    usage,
    recentEvents: agentEvents.slice(0, 8),
    maskedToken: meta.maskedToken,
    enrolledAt: meta.enrolledAt,
  });
}

export async function setAgentPaused(agentId: string, paused: boolean): Promise<AgentSummary> {
  await wait();
  const meta = state.agents.find(agent => agent.id === agentId);
  if (!meta) throw new Error(`Agent "${agentId}" was not found.`);
  meta.paused = paused;
  const summary = summarizeAgents().find(agent => agent.id === agentId);
  if (!summary) throw new Error(`Agent "${agentId}" was not found.`);
  return clone(summary);
}

export async function getPolicy(): Promise<Policy> {
  await wait();
  return clone(policySnapshot());
}

export async function savePolicy(yaml: string): Promise<PolicySaveResult> {
  await wait();
  const parsed = parsePolicyYaml(yaml);
  const nextVersion = state.policy.version + 1;
  const nowIso = new Date().toISOString();
  const normalized = /^version:\s*\d+\s*$/m.test(yaml)
    ? yaml.replace(/^version:\s*\d+\s*$/m, `version: ${nextVersion}`)
    : yaml;
  state.policy = {
    version: nextVersion,
    mode: parsed.mode,
    yaml: normalized,
    updatedAt: nowIso,
    updatedBy: DEFAULT_ACTOR,
  };
  const version: PolicyVersion = {
    version: nextVersion,
    label: `v${nextVersion}`,
    hash: hashHex(normalized).slice(0, 12),
    createdAt: nowIso,
    author: DEFAULT_ACTOR,
    note: "Saved from the dashboard policy editor.",
    active: true,
  };
  state.versions = [version, ...state.versions.map(item => ({ ...item, active: false }))];
  return { policy: clone(policySnapshot()), version: clone(version) };
}

export async function dryRunPolicy(yaml: string): Promise<DryRunResult> {
  await wait();
  const parsed = parsePolicyYaml(yaml);
  const corpus = state.events.slice(0, 500);
  let wouldAllow = 0;
  let wouldAsk = 0;
  let wouldDeny = 0;
  const changed: DryRunRow[] = [];
  for (const event of corpus) {
    const evaluation = evaluatePolicy(parsed, event.agent, event.tool, event.args);
    if (evaluation.decision === "allow") wouldAllow += 1;
    else if (evaluation.decision === "ask") wouldAsk += 1;
    else wouldDeny += 1;
    if (evaluation.decision !== event.decision) {
      changed.push({
        eventId: event.id,
        ts: event.ts,
        agent: event.agent,
        tool: event.tool,
        argsPreview: summarizeArgs(event.args),
        from: event.decision,
        to: evaluation.decision,
        previousRule: event.rule,
        rule: evaluation.rule,
      });
    }
  }
  changed.sort((a, b) => Date.parse(b.ts) - Date.parse(a.ts));
  return {
    evaluatedAt: new Date().toISOString(),
    evaluated: corpus.length,
    wouldAllow,
    wouldAsk,
    wouldDeny,
    changed,
  };
}

export async function getApprovals(): Promise<ApprovalsQueue> {
  await wait();
  expireApprovals();
  const pending = state.approvals
    .filter(approval => approval.status === "pending")
    .sort((a, b) => Date.parse(a.expiresAt) - Date.parse(b.expiresAt));
  const decided = state.approvals
    .filter(approval => approval.status !== "pending")
    .sort(
      (a, b) =>
        Date.parse(b.decidedAt ?? b.requestedAt) - Date.parse(a.decidedAt ?? a.requestedAt),
    );
  return { pending: clone(pending), decided: clone(decided), actingAs: DEFAULT_ACTOR };
}

export async function decideApproval(
  approvalId: string,
  action: ApprovalAction,
  actor: string,
): Promise<Approval> {
  await wait();
  expireApprovals();
  const approval = state.approvals.find(item => item.id === approvalId);
  if (!approval) throw new Error(`Approval ${approvalId} was not found.`);
  if (approval.status !== "pending") throw new Error("This approval is no longer pending.");
  const approver = actor.trim();
  if (!approver || !approver.includes("@")) {
    throw new Error("Enter the email you are acting as before deciding.");
  }
  approval.status = action === "deny" ? "denied" : "allowed";
  approval.action = action;
  approval.decidedBy = approver;
  approval.decidedAt = new Date().toISOString();
  const event = state.events.find(item => item.id === approval.eventId);
  if (event) event.outcome = approval.status === "allowed" ? "ok" : "blocked";
  return clone(approval);
}

export async function getAudit(filter: AuditFilter = {}): Promise<AuditResult> {
  await wait();
  const now = Date.now();
  expireApprovals(now);
  const events = filterEvents(filter);
  const rows: AuditRow[] = events.map(event => {
    const approval = approvalForEvent(event.id);
    return {
      id: event.id,
      ts: event.ts,
      agent: event.agent,
      tool: event.tool,
      argsPreview: summarizeArgs(event.args),
      decision: event.decision,
      rule: event.rule,
      policyVersion: event.policyVersion,
      approval: approval
        ? { id: approval.id, status: approval.status, approver: approval.decidedBy ?? null }
        : null,
    };
  });
  const allowed = rows.filter(row => row.decision === "allow").length;
  const asked = rows.filter(row => row.decision === "ask").length;
  const denied = rows.filter(row => row.decision === "deny").length;
  return {
    rows: clone(rows),
    total: rows.length,
    allowed,
    asked,
    denied,
    policy: policyMeta(),
    window: {
      from: filter.from ?? new Date(now - WINDOW_HOURS * 3600_000).toISOString(),
      to: filter.to ?? new Date(now).toISOString(),
    },
  };
}

export async function auditCsvUrl(filter: AuditFilter = {}): Promise<string> {
  await wait();
  const events = filterEvents(filter).slice().reverse();
  const header = [
    "event_id",
    "timestamp",
    "agent",
    "tool",
    "args_preview",
    "decision",
    "rule",
    "policy_version",
    "approval_status",
    "approver",
  ];
  const lines = [header.map(csvCell).join(",")];
  for (const event of events) {
    const approval = approvalForEvent(event.id);
    lines.push(
      [
        event.id,
        event.ts,
        event.agent,
        event.tool,
        summarizeArgs(event.args),
        event.decision,
        event.rule,
        `v${event.policyVersion}`,
        approval ? approval.status : "",
        approval?.decidedBy ?? "",
      ]
        .map(csvCell)
        .join(","),
    );
  }
  const csv = `${lines.join("\r\n")}\r\n`;
  return `data:text/csv;charset=utf-8,${encodeURIComponent(csv)}`;
}

export async function getSettings(): Promise<Settings> {
  await wait();
  const enrollment: EnrollmentRow[] = state.agents.map(agent => {
    const latest = state.events.find(event => event.agent === agent.id);
    return {
      agent: agent.id,
      host: agent.host,
      maskedToken: agent.maskedToken,
      enrolledAt: agent.enrolledAt,
      lastUsedAt: latest ? latest.ts : null,
      status: "active",
    };
  });
  return {
    workspace: clone(state.workspace),
    policy: policyMeta(),
    dataSource: {
      mode: state.mode,
      label: "Demo fixtures (in-memory)",
      eventsStored: state.events.length,
      retentionDays: state.retentionDays,
    },
    enrollment,
    plan: { ...clone(state.plan), agentsUsed: state.agents.length },
  };
}


export async function getImpact(): Promise<Impact> {
  await wait();
  const total = state.events.length;
  const denied = state.events.filter(event => event.decision === "deny").length;
  const asks = state.events.filter(event => event.decision === "ask").length;
  const bytesPerEvent = 340;
  const tokens = Math.round(state.policy.yaml.length / 4);
  return {
    mode: state.mode,
    generatedAt: new Date().toISOString(),
    live: {
      totalEvents: total,
      deniedBeforeExecution: denied,
      asksPaused: asks,
      approved: state.approvals.filter(item => item.status === "allowed").length,
      expired: state.approvals.filter(item => item.status === "expired").length,
      limitStops: 0,
      bytesPerEvent,
      eventsToday: total,
      spendTodayUsd: 0,
      tokensToday: 0,
    },
    claims: [
      {
        id: "overhead",
        label: "Policy tokens per request",
        before: `~${tokens} tokens in the prompt`,
        after: "0 tokens",
        note: "instruction block = policy YAML chars / 4 (estimate); Toolgate evaluates the file in code, so nothing is added to the prompt",
      },
      {
        id: "audit",
        label: "Audit footprint per call",
        before: "KB-MB (full prompt/response trace)",
        after: `~${bytesPerEvent} B (metadata only)`,
        note: "mean size of stored event rows in this workspace; no prompt or response text is stored",
      },
      {
        id: "blocked",
        label: "Blocked before execution",
        before: "0",
        after: `${denied} calls`,
        note: "count of events with decision = deny (policy rules + limit stops)",
      },
      {
        id: "budget",
        label: "Budget & kill switch",
        before: "off — nothing stops a runaway agent",
        after: "on — 0 limit stops · $0.00 spent today",
        note: "enforced in check/hook before the policy rules: rule limit:max_calls_per_day, limit:paused",
      },
    ],
  };
}
