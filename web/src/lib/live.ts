/**
 * Live data adapter: maps the Toolgate local API (`/api/*`) onto the dashboard's view types.
 * Falls back to the mock fixtures in `data.ts` when the API is unreachable.
 */

import { WINDOW_HOURS } from "./mock";
import type {
  AgentDetail,
  AgentLimits,
  AgentSummary,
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
  Impact,
  Overview,
  Policy,
  PolicyMeta,
  PolicyRule,
  PolicySaveResult,
  PolicyVersion,
  Settings,
  ToolEvent,
} from "./types";

/* ------------------------------------------------------------------ transport */

export class ApiError extends Error {
  status: number;
  constructor(message: string, status: number) {
    super(message);
    this.name = "ApiError";
    this.status = status;
  }
}

const CANDIDATES = ["", "http://127.0.0.1:8787"];
let probePromise: Promise<string | null> | null = null;

async function probe(): Promise<string | null> {
  for (const base of CANDIDATES) {
    try {
      const controller = new AbortController();
      const timer = setTimeout(() => controller.abort(), 1500);
      const res = await fetch(`${base}/api/health`, { signal: controller.signal });
      clearTimeout(timer);
      if (!res.ok) continue;
      const body = (await res.json().catch(() => null)) as { status?: string } | null;
      if (body && body.status === "ok") return base;
    } catch {
      /* try the next candidate */
    }
  }
  return null;
}

export function isLive(): Promise<boolean> {
  if (!probePromise) probePromise = probe();
  return probePromise.then(base => base !== null);
}

let apiBase = "";
const TOKEN_KEY = "toolgate_token";

/** Workspace bearer token: from ?token=… (remembered) or localStorage. Empty for local mode. */
function authToken(): string | null {
  try {
    const fromUrl = new URLSearchParams(window.location.search).get("token");
    if (fromUrl) {
      window.localStorage.setItem(TOKEN_KEY, fromUrl);
      return fromUrl;
    }
    return window.localStorage.getItem(TOKEN_KEY);
  } catch {
    return null;
  }
}

async function api<T>(path: string, init?: RequestInit): Promise<T> {
  const base = await (probePromise ?? (probePromise = probe()));
  if (base === null) throw new ApiError("Toolgate API is not reachable.", 0);
  apiBase = base;
  const headers: Record<string, string> = {
    ...((init?.headers as Record<string, string> | undefined) ?? {}),
  };
  if (init?.body) headers["Content-Type"] = "application/json";
  const token = authToken();
  if (token) headers["Authorization"] = `Bearer ${token}`;
  const res = await fetch(`${base}/api${path}`, {
    ...init,
    headers: Object.keys(headers).length ? headers : undefined,
  });
  const text = await res.text();
  let body: unknown = null;
  try {
    body = text ? JSON.parse(text) : null;
  } catch {
    body = null;
  }
  if (!res.ok) {
    const message =
      (body as { error?: string } | null)?.error ?? `${res.status} ${res.statusText}`;
    throw new ApiError(message, res.status);
  }
  return body as T;
}

/* ------------------------------------------------------------------ API shapes */

type ApiDecision = "allow" | "ask" | "deny";
type ApiApprovalStatus = "pending" | "approved" | "denied" | "expired";

interface ApiEvent {
  id: string;
  ts: string;
  workspace: string;
  agent: string;
  tool: string;
  args_digest: string;
  args_preview: string;
  args: Record<string, unknown> | null;
  decision: ApiDecision;
  rule: string;
  policy_version: string;
  source: string;
  duration_ms: number | null;
  approval_status: "none" | ApiApprovalStatus;
  approver: string | null;
  decided_at: string | null;
  meta?: Record<string, unknown> | null;
}

interface ApiAgent {
  name: string;
  status: "online" | "idle" | "paused";
  last_seen: string | null;
  calls_24h: number;
  blocked_24h: number;
  pending_approvals: number;
  paused: boolean;
  policy_version: string;
}

interface ApiApproval {
  id: string;
  event_id: string;
  agent: string;
  tool: string;
  args_preview: string;
  rule: string;
  status: ApiApprovalStatus;
  created_at: string;
  expires_at: string;
  decided_by: string | null;
  decided_at: string | null;
  action: string | null;
}

interface ApiVersion {
  version: string;
  created_at: string;
  active: boolean;
  note?: string;
}

interface ApiPolicy {
  version: string;
  yaml: string;
  parsed: {
    workspace?: string;
    defaults?: { outcome?: string; outage?: string; approval_timeout_minutes?: number };
    agents?: Record<
      string,
      {
        allow?: string[];
        ask?: string[];
        deny?: string[];
        limits?: { max_calls_per_day?: number; max_spend_usd?: number };
      }
    >;
  };
}

interface ApiOverview {
  stats: {
    calls_24h: number;
    blocked_24h: number;
    pending_approvals: number;
    active_agents: number;
  };
  agents: ApiAgent[];
  recent_events: ApiEvent[];
  policy_version: string;
}

interface ApiAudit {
  rows: ApiEvent[];
  summary: { total: number; allowed: number; asked: number; denied: number };
  policy_versions: { version: string; created_at: string; active: boolean }[];
}

interface ApiDryRun {
  evaluated: number;
  would_allow: number;
  would_ask: number;
  would_deny: number;
  changed: {
    event_id: string;
    agent: string;
    tool: string;
    args_preview: string;
    from: ApiDecision;
    to: ApiDecision;
    rule: string;
  }[];
}

interface ApiAgentDetail {
  agent: ApiAgent;
  policy: {
    allow: string[];
    ask: string[];
    deny: string[];
    limits: { max_calls_per_day?: number; max_spend_usd?: number };
  };
  usage: { calls_24h: number; calls_today: number; blocked_24h: number };
  events: ApiEvent[];
}

/* ------------------------------------------------------------------ mapping */

const ACTOR = "alice@acme.test";

const AGENT_TITLES: Record<string, string> = {
  "claude-code": "Claude Code",
  opencode: "OpenCode",
  "support-agent": "Support Agent",
};

interface VersionInfo {
  at: number;
  map: Map<string, number>;
  asc: ApiVersion[];
  active: ApiVersion | null;
}

let versionCache: VersionInfo | null = null;

async function getVersions(force = false): Promise<VersionInfo> {
  if (!force && versionCache && Date.now() - versionCache.at < 2500) return versionCache;
  const resp = await api<{ versions: ApiVersion[] }>("/policy/versions");
  const asc = [...resp.versions].sort((a, b) => Date.parse(a.created_at) - Date.parse(b.created_at));
  const map = new Map<string, number>();
  asc.forEach((v, i) => map.set(v.version, i + 1));
  const active = resp.versions.find(v => v.active) ?? asc[asc.length - 1] ?? null;
  versionCache = { at: Date.now(), map, asc, active };
  return versionCache;
}

function versionNumber(map: Map<string, number>, hash: string): number {
  return map.get(hash) ?? (map.size || 1);
}

function policyMetaOf(info: VersionInfo): PolicyMeta {
  const n = info.active ? versionNumber(info.map, info.active.version) : Math.max(1, info.map.size);
  return {
    version: n,
    label: `v${n}`,
    mode: "enforce",
    updatedAt: info.active?.created_at ?? new Date().toISOString(),
    updatedBy: ACTOR,
  };
}

function mapEvent(e: ApiEvent, map: Map<string, number>): ToolEvent {
  const outcome: ToolEvent["outcome"] =
    e.decision === "allow"
      ? "ok"
      : e.decision === "deny"
        ? "blocked"
        : e.approval_status === "pending"
          ? "pending"
          : e.approval_status === "approved"
            ? "ok"
            : "blocked";
  const sessionId =
    e.meta && typeof e.meta["session"] === "string" ? (e.meta["session"] as string) : "";
  return {
    id: e.id,
    ts: e.ts,
    agent: e.agent,
    sessionId,
    tool: e.tool,
    args: e.args ?? { arg: e.args_preview },
    argsDigest: e.args_digest,
    decision: e.decision,
    rule: e.rule,
    policyVersion: versionNumber(map, e.policy_version),
    source: e.source,
    outcome,
  };
}

function mapAgent(a: ApiAgent, info: VersionInfo): AgentSummary {
  return {
    id: a.name,
    title:
      AGENT_TITLES[a.name] ?? a.name.replace(/[-_]/g, " ").replace(/\b\w/g, c => c.toUpperCase()),
    description: "Governed by the active Toolgate policy.",
    host: "local",
    clientVersion: "hook",
    status: a.status,
    paused: a.paused,
    calls24h: a.calls_24h,
    callsToday: a.calls_24h,
    blocked24h: a.blocked_24h,
    pendingApprovals: a.pending_approvals,
    lastSeenAt: a.last_seen ?? "",
    policyVersion: versionNumber(info.map, a.policy_version),
  };
}

function mapApprovalStatus(status: ApiApprovalStatus): Approval["status"] {
  return status === "approved" ? "allowed" : status;
}

function mapAction(action: string | null): ApprovalAction | undefined {
  if (action === "approve_once") return "allow_once";
  if (action === "approve_1h") return "allow_1h";
  if (action === "deny") return "deny";
  return undefined;
}

function mapApproval(a: ApiApproval): Approval {
  return {
    id: a.id,
    eventId: a.event_id,
    agent: a.agent,
    tool: a.tool,
    args: { arg: a.args_preview },
    rule: a.rule,
    reason: "",
    requestedAt: a.created_at,
    expiresAt: a.expires_at,
    status: mapApprovalStatus(a.status),
    action: mapAction(a.action),
    decidedBy: a.decided_by ?? undefined,
    decidedAt: a.decided_at ?? undefined,
  };
}

function buildQuery(params: Record<string, string | number | undefined>): string {
  const parts: string[] = [];
  for (const [key, value] of Object.entries(params)) {
    if (value === undefined || value === "") continue;
    parts.push(`${encodeURIComponent(key)}=${encodeURIComponent(String(value))}`);
  }
  return parts.length ? `?${parts.join("&")}` : "";
}

interface ApiImpact {
  generated_at: string;
  policy_version: string;
  live: {
    total_events: number;
    denied_before_execution: number;
    asks_paused: number;
    approved: number;
    expired: number;
    limit_stops: number;
    bytes_per_event: number;
    events_today: number;
    spend_today_usd?: number;
    tokens_today?: number;
  };
  claims: { id: string; label: string; before: string; after: string; note: string }[];
  bench: unknown;
}

/* ------------------------------------------------------------------ functions */

export async function getImpact(): Promise<Impact> {
  const r = await api<ApiImpact>("/impact");
  return {
    mode: "live",
    generatedAt: r.generated_at,
    claims: r.claims,
    live: {
      totalEvents: r.live.total_events,
      deniedBeforeExecution: r.live.denied_before_execution,
      asksPaused: r.live.asks_paused,
      approved: r.live.approved,
      expired: r.live.expired,
      limitStops: r.live.limit_stops,
      bytesPerEvent: r.live.bytes_per_event,
      eventsToday: r.live.events_today,
      spendTodayUsd: r.live.spend_today_usd ?? 0,
      tokensToday: r.live.tokens_today ?? 0,
    },
  };
}

export async function getOverview(): Promise<Overview> {
  const [ov, evResp, info] = await Promise.all([
    api<ApiOverview>("/overview"),
    api<{ events: ApiEvent[] }>("/events?limit=200"),
    getVersions(),
  ]);
  const windowStart = Date.now() - WINDOW_HOURS * 3600_000;
  const events = evResp.events
    .map(e => mapEvent(e, info.map))
    .filter(e => (Date.parse(e.ts) || 0) >= windowStart);
  const agents = ov.agents.map(a => mapAgent(a, info));
  const allowed = events.filter(e => e.decision === "allow").length;
  const asked = events.filter(e => e.decision === "ask").length;
  const denied = events.filter(e => e.decision === "deny").length;
  const blocked = events.filter(e => e.outcome === "blocked").length;
  const meta = policyMetaOf(info);
  return {
    mode: "live",
    generatedAt: new Date().toISOString(),
    windowHours: WINDOW_HOURS,
    policyVersion: meta.version,
    policyLabel: meta.label,
    totals: {
      calls: events.length,
      allowed,
      asked,
      denied,
      blocked,
      pendingApprovals: ov.stats.pending_approvals,
      activeAgents: agents.filter(a => !a.paused).length,
      totalAgents: agents.length,
    },
    events,
    agents,
  };
}

export async function getEvents(filter: EventFilter = {}): Promise<ToolEvent[]> {
  const [info, resp] = await Promise.all([
    getVersions(),
    api<{ events: ApiEvent[]; total: number }>(
      `/events${buildQuery({
        agent: filter.agent && filter.agent !== "all" ? filter.agent : undefined,
        decision: filter.decision && filter.decision !== "all" ? filter.decision : undefined,
        limit: filter.limit ?? 200,
      })}`,
    ),
  ]);
  return resp.events.map(e => mapEvent(e, info.map));
}

export async function getAgents(): Promise<AgentSummary[]> {
  const [info, resp] = await Promise.all([
    getVersions(),
    api<{ agents: ApiAgent[] }>("/agents"),
  ]);
  return resp.agents.map(a => mapAgent(a, info));
}

export async function getAgent(agentId: string): Promise<AgentDetail | null> {
  const info = await getVersions();
  let resp: ApiAgentDetail;
  try {
    resp = await api<ApiAgentDetail>(`/agents/${encodeURIComponent(agentId)}`);
  } catch (err) {
    if (err instanceof ApiError && err.status === 404) return null;
    throw err;
  }
  const summary = mapAgent(resp.agent, info);
  const rules: PolicyRule[] = [];
  for (const rule of resp.policy.deny ?? []) rules.push({ decision: "deny", rule, raw: `deny:${rule}` });
  for (const rule of resp.policy.ask ?? []) rules.push({ decision: "ask", rule, raw: `ask:${rule}` });
  for (const rule of resp.policy.allow ?? []) rules.push({ decision: "allow", rule, raw: `allow:${rule}` });
  const limits: AgentLimits = {};
  if (resp.policy.limits?.max_calls_per_day !== undefined) {
    limits.maxCallsPerDay = resp.policy.limits.max_calls_per_day;
  }
  return {
    ...summary,
    policy: policyMetaOf(info),
    rules,
    limits,
    usage: {
      calls24h: resp.usage.calls_24h,
      callsToday: resp.usage.calls_today,
      blocked24h: resp.usage.blocked_24h,
      peakCallsPerMin: 0,
      deniesLastHour: 0,
      limits,
    },
    recentEvents: resp.events.map(e => mapEvent(e, info.map)).slice(0, 8),
    maskedToken: `tg_${summary.id}_••••••••`,
    enrolledAt: "",
  };
}

export async function setAgentPaused(agentId: string, paused: boolean): Promise<AgentSummary> {
  const info = await getVersions();
  const resp = await api<{ agent: ApiAgent }>(`/agents/${encodeURIComponent(agentId)}/pause`, {
    method: "POST",
    body: JSON.stringify({ paused }),
  });
  versionCache = null;
  return mapAgent(resp.agent, info);
}

export async function getPolicy(): Promise<Policy> {
  const [p, versionsResp] = await Promise.all([
    api<ApiPolicy>("/policy"),
    api<{ versions: ApiVersion[] }>("/policy/versions"),
  ]);
  const asc = [...versionsResp.versions].sort(
    (a, b) => Date.parse(a.created_at) - Date.parse(b.created_at),
  );
  const map = new Map<string, number>();
  asc.forEach((v, i) => map.set(v.version, i + 1));
  const active = versionsResp.versions.find(v => v.active) ?? asc[asc.length - 1] ?? null;
  versionCache = { at: Date.now(), map, asc, active };
  const n = active ? versionNumber(map, active.version) : Math.max(1, map.size);
  const meta: PolicyMeta = {
    version: n,
    label: `v${n}`,
    mode: "enforce",
    updatedAt: active?.created_at ?? new Date().toISOString(),
    updatedBy: ACTOR,
  };
  const versions: PolicyVersion[] = versionsResp.versions
    .map(v => ({
      version: versionNumber(map, v.version),
      label: `v${versionNumber(map, v.version)}`,
      hash: v.version,
      createdAt: v.created_at,
      author: ACTOR,
      note: v.note ?? "",
      active: v.active,
    }))
    .sort((a, b) => b.version - a.version);
  return { ...meta, yaml: p.yaml, versions };
}

export async function savePolicy(yaml: string): Promise<PolicySaveResult> {
  await api<{ version: string; previous_version: string | null; created_at: string }>("/policy", {
    method: "PUT",
    body: JSON.stringify({ yaml }),
  });
  versionCache = null;
  const policy = await getPolicy();
  const version = policy.versions.find(v => v.active) ?? policy.versions[0];
  return { policy, version };
}

export async function dryRunPolicy(yaml: string): Promise<DryRunResult> {
  let result: ApiDryRun;
  try {
    result = await api<ApiDryRun>("/policy/dry-run", {
      method: "POST",
      body: JSON.stringify({ yaml }),
    });
  } catch (err) {
    if (err instanceof ApiError) throw new Error(err.message);
    throw err;
  }
  const evResp = await api<{ events: ApiEvent[] }>("/events?limit=500");
  const tsById = new Map(evResp.events.map(e => [e.id, e.ts]));
  const changed: DryRunRow[] = result.changed.map(c => ({
    eventId: c.event_id,
    ts: tsById.get(c.event_id) ?? "",
    agent: c.agent,
    tool: c.tool,
    argsPreview: c.args_preview,
    from: c.from,
    to: c.to,
    previousRule: "",
    rule: c.rule,
  }));
  changed.sort((a, b) => (Date.parse(b.ts) || 0) - (Date.parse(a.ts) || 0));
  return {
    evaluatedAt: new Date().toISOString(),
    evaluated: result.evaluated,
    wouldAllow: result.would_allow,
    wouldAsk: result.would_ask,
    wouldDeny: result.would_deny,
    changed,
  };
}

export async function getApprovals(): Promise<ApprovalsQueue> {
  const [pend, all] = await Promise.all([
    api<{ approvals: ApiApproval[] }>("/approvals?status=pending"),
    api<{ approvals: ApiApproval[] }>("/approvals?status=all"),
  ]);
  const pending = pend.approvals
    .map(mapApproval)
    .sort((a, b) => Date.parse(a.expiresAt) - Date.parse(b.expiresAt));
  const decided = all.approvals
    .filter(a => a.status !== "pending")
    .map(mapApproval)
    .sort(
      (a, b) => Date.parse(b.decidedAt ?? b.requestedAt) - Date.parse(a.decidedAt ?? a.requestedAt),
    );
  return { pending, decided, actingAs: ACTOR };
}

export async function decideApproval(
  approvalId: string,
  action: ApprovalAction,
  actor: string,
): Promise<Approval> {
  const apiAction = action === "allow_once" ? "approve_once" : action === "allow_1h" ? "approve_1h" : "deny";
  const resp = await api<{ approval: ApiApproval }>(`/approvals/${encodeURIComponent(approvalId)}/decide`, {
    method: "POST",
    body: JSON.stringify({ action: apiAction, by: actor }),
  });
  return mapApproval(resp.approval);
}

export async function getAudit(filter: AuditFilter = {}): Promise<AuditResult> {
  const query = buildQuery({
    from: filter.from,
    to: filter.to,
    agent: filter.agent && filter.agent !== "all" ? filter.agent : undefined,
    decision: filter.decision && filter.decision !== "all" ? filter.decision : undefined,
  });
  const [au, approvals, info] = await Promise.all([
    api<ApiAudit>(`/audit${query}`),
    api<{ approvals: ApiApproval[] }>("/approvals?status=all"),
    getVersions(),
  ]);
  const byEvent = new Map(approvals.approvals.map(a => [a.event_id, a]));
  const rows: AuditRow[] = au.rows.map(e => {
    const ap = byEvent.get(e.id);
    const approval: AuditRow["approval"] = ap
      ? { id: ap.id, status: mapApprovalStatus(ap.status), approver: ap.decided_by }
      : e.approval_status !== "none"
        ? {
            id: "",
            status: mapApprovalStatus(e.approval_status as ApiApprovalStatus),
            approver: e.approver,
          }
        : null;
    return {
      id: e.id,
      ts: e.ts,
      agent: e.agent,
      tool: e.tool,
      argsPreview: e.args_preview,
      decision: e.decision,
      rule: e.rule,
      policyVersion: versionNumber(info.map, e.policy_version),
      approval,
    };
  });
  const now = Date.now();
  return {
    rows,
    total: au.summary.total,
    allowed: au.summary.allowed,
    asked: au.summary.asked,
    denied: au.summary.denied,
    policy: policyMetaOf(info),
    window: {
      from: filter.from ?? new Date(now - WINDOW_HOURS * 3600_000).toISOString(),
      to: filter.to ?? new Date(now).toISOString(),
    },
  };
}

export async function auditCsvUrl(filter: AuditFilter = {}): Promise<string> {
  const base = await (probePromise ?? (probePromise = probe()));
  const query = buildQuery({
    from: filter.from,
    to: filter.to,
    agent: filter.agent && filter.agent !== "all" ? filter.agent : undefined,
    decision: filter.decision && filter.decision !== "all" ? filter.decision : undefined,
  });
  return `${base ?? apiBase}/api/audit/export.csv${query}`;
}

export async function getSettings(): Promise<Settings> {
  const [agentsResp, info, eventsResp] = await Promise.all([
    api<{ agents: ApiAgent[] }>("/agents"),
    getVersions(),
    api<{ total: number }>("/events?limit=1"),
  ]);
  const agents = agentsResp.agents.map(a => mapAgent(a, info));
  const enrollment: EnrollmentRow[] = agents.map(a => ({
    agent: a.id,
    host: "local",
    maskedToken: `tg_${a.id}_••••••••`,
    enrolledAt: "",
    lastUsedAt: a.lastSeenAt || null,
    status: "active",
  }));
  const now = Date.now();
  return {
    workspace: {
      name: info.asc[0]?.version ? "acme" : "acme",
      id: "ws_acme_local",
      owner: ACTOR,
      region: "local",
      createdAt: new Date(now - 47 * 86400_000).toISOString(),
    },
    policy: policyMetaOf(info),
    dataSource: {
      mode: "live",
      label: "Live API · local SQLite",
      eventsStored: eventsResp.total,
      retentionDays: 30,
    },
    enrollment,
    plan: {
      name: "Team",
      priceMonthly: 299,
      seatsUsed: 3,
      seatsTotal: 5,
      agentsUsed: agents.length,
      agentsTotal: 15,
      renewsAt: new Date(now + 11 * 86400_000).toISOString(),
    },
    };
}
