export type Decision = "allow" | "ask" | "deny";
export type DecisionFilter = Decision | "all";
export type ApprovalAction = "deny" | "allow_once" | "allow_1h";
export type ApprovalStatus = "pending" | "allowed" | "denied" | "expired";
export type AgentStatus = "online" | "idle" | "paused";

export interface ToolEvent {
  id: string;
  ts: string;
  agent: string;
  sessionId: string;
  tool: string;
  args: Record<string, unknown>;
  argsDigest: string;
  decision: Decision;
  rule: string;
  policyVersion: number;
  source: string;
  outcome: "ok" | "blocked" | "error" | "pending";
}

export interface EventFilter {
  agent?: string;
  decision?: DecisionFilter;
  from?: string;
  to?: string;
  limit?: number;
}

export interface Approval {
  id: string;
  eventId: string;
  agent: string;
  tool: string;
  args: Record<string, unknown>;
  rule: string;
  reason: string;
  requestedAt: string;
  expiresAt: string;
  status: ApprovalStatus;
  action?: ApprovalAction;
  decidedBy?: string;
  decidedAt?: string;
}

export interface ApprovalsQueue {
  pending: Approval[];
  decided: Approval[];
  actingAs: string;
}

export interface AgentSummary {
  id: string;
  title: string;
  description: string;
  host: string;
  clientVersion: string;
  status: AgentStatus;
  paused: boolean;
  calls24h: number;
  callsToday: number;
  blocked24h: number;
  pendingApprovals: number;
  lastSeenAt: string;
  policyVersion: number;
}

export interface AgentLimits {
  maxCallsPerMin?: number;
  maxCallsPerDay?: number;
  maxDeniesPerHour?: number;
  approvalTtl?: string;
}

export interface PolicyRule {
  decision: Decision;
  rule: string;
  raw: string;
}

export interface AgentUsage {
  calls24h: number;
  callsToday: number;
  blocked24h: number;
  peakCallsPerMin: number;
  deniesLastHour: number;
  limits: AgentLimits;
}

export interface AgentDetail extends AgentSummary {
  policy: PolicyMeta;
  rules: PolicyRule[];
  limits: AgentLimits;
  usage: AgentUsage;
  recentEvents: ToolEvent[];
  maskedToken: string;
  enrolledAt: string;
}

export interface PolicyMeta {
  version: number;
  label: string;
  mode: "enforce" | "audit";
  updatedAt: string;
  updatedBy: string;
}

export interface PolicyVersion {
  version: number;
  label: string;
  hash: string;
  createdAt: string;
  author: string;
  note: string;
  active: boolean;
}

export interface Policy extends PolicyMeta {
  yaml: string;
  versions: PolicyVersion[];
}

export interface PolicySaveResult {
  policy: Policy;
  version: PolicyVersion;
}

export interface DryRunRow {
  eventId: string;
  ts: string;
  agent: string;
  tool: string;
  argsPreview: string;
  from: Decision;
  to: Decision;
  previousRule: string;
  rule: string;
}

export interface DryRunResult {
  evaluatedAt: string;
  evaluated: number;
  wouldAllow: number;
  wouldAsk: number;
  wouldDeny: number;
  changed: DryRunRow[];
}

export interface OverviewTotals {
  calls: number;
  allowed: number;
  asked: number;
  denied: number;
  blocked: number;
  pendingApprovals: number;
  activeAgents: number;
  totalAgents: number;
}

export interface Overview {
  mode: "demo" | "live";
  generatedAt: string;
  windowHours: number;
  policyVersion: number;
  policyLabel: string;
  totals: OverviewTotals;
  events: ToolEvent[];
  agents: AgentSummary[];
}

export interface AuditFilter {
  from?: string;
  to?: string;
  agent?: string;
  decision?: DecisionFilter;
}

export interface AuditApprovalInfo {
  id: string;
  status: ApprovalStatus;
  approver: string | null;
}

export interface AuditRow {
  id: string;
  ts: string;
  agent: string;
  tool: string;
  argsPreview: string;
  decision: Decision;
  rule: string;
  policyVersion: number;
  approval: AuditApprovalInfo | null;
}

export interface AuditResult {
  rows: AuditRow[];
  total: number;
  allowed: number;
  asked: number;
  denied: number;
  policy: PolicyMeta;
  window: { from: string; to: string };
}

export interface EnrollmentRow {
  agent: string;
  host: string;
  maskedToken: string;
  enrolledAt: string;
  lastUsedAt: string | null;
  status: "active" | "revoked";
}

export interface PlanInfo {
  name: string;
  priceMonthly: number;
  seatsUsed: number;
  seatsTotal: number;
  agentsUsed: number;
  agentsTotal: number;
  renewsAt: string;
}

export interface Settings {
  workspace: {
    name: string;
    id: string;
    owner: string;
    region: string;
    createdAt: string;
  };
  policy: PolicyMeta;
  dataSource: {
    mode: "demo" | "live";
    label: string;
    eventsStored: number;
    retentionDays: number;
  };
  enrollment: EnrollmentRow[];
  plan: PlanInfo;
}

export interface ImpactClaim {
  id: string;
  label: string;
  before: string;
  after: string;
  note: string;
}

export interface ImpactLive {
  totalEvents: number;
  deniedBeforeExecution: number;
  asksPaused: number;
  approved: number;
  expired: number;
  limitStops: number;
  bytesPerEvent: number;
  eventsToday: number;
  spendTodayUsd: number;
  tokensToday: number;
}

export interface Impact {
  mode: "demo" | "live";
  generatedAt: string;
  claims: ImpactClaim[];
  live: ImpactLive;
}

export type ViewId = "overview" | "map" | "agents" | "policies" | "approvals" | "audit" | "settings" | "guide";

export interface ViewProps {
  dataVersion: number;
  onDataChanged: () => void;
  onNavigate: (view: ViewId, target?: { agentId?: string }) => void;
}
