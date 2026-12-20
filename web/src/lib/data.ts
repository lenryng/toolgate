/**
 * Data facade for the dashboard.
 *
 * When the local Toolgate API answers (same origin `/api/health`, or http://127.0.0.1:8787),
 * every call goes to the live adapter in `live.ts`. Otherwise the screen runs on the demo
 * fixtures in `mockData.ts`, so the design still works without the server.
 */

import * as live from "./live";
import * as mock from "./mockData";
import type {
  AgentDetail,
  AgentSummary,
  Approval,
  ApprovalAction,
  ApprovalsQueue,
  AuditFilter,
  AuditResult,
  DryRunResult,
  EventFilter,
  Impact,
  Overview,
  Policy,
  PolicySaveResult,
  Settings,
  ToolEvent,
} from "./types";

export const AUDIT_WINDOW_HOURS = mock.AUDIT_WINDOW_HOURS;
export const DASHBOARD_WINDOW_HOURS = mock.DASHBOARD_WINDOW_HOURS;

export async function getOverview(): Promise<Overview> {
  return (await live.isLive()) ? live.getOverview() : mock.getOverview();
}

export async function getEvents(filter: EventFilter = {}): Promise<ToolEvent[]> {
  return (await live.isLive()) ? live.getEvents(filter) : mock.getEvents(filter);
}

export async function getAgents(): Promise<AgentSummary[]> {
  return (await live.isLive()) ? live.getAgents() : mock.getAgents();
}

export async function getAgent(agentId: string): Promise<AgentDetail | null> {
  return (await live.isLive()) ? live.getAgent(agentId) : mock.getAgent(agentId);
}

export async function setAgentPaused(agentId: string, paused: boolean): Promise<AgentSummary> {
  return (await live.isLive())
    ? live.setAgentPaused(agentId, paused)
    : mock.setAgentPaused(agentId, paused);
}

export async function getPolicy(): Promise<Policy> {
  return (await live.isLive()) ? live.getPolicy() : mock.getPolicy();
}

export async function savePolicy(yaml: string): Promise<PolicySaveResult> {
  return (await live.isLive()) ? live.savePolicy(yaml) : mock.savePolicy(yaml);
}

export async function dryRunPolicy(yaml: string): Promise<DryRunResult> {
  return (await live.isLive()) ? live.dryRunPolicy(yaml) : mock.dryRunPolicy(yaml);
}

export async function getApprovals(): Promise<ApprovalsQueue> {
  return (await live.isLive()) ? live.getApprovals() : mock.getApprovals();
}

export async function decideApproval(
  approvalId: string,
  action: ApprovalAction,
  actor: string,
): Promise<Approval> {
  return (await live.isLive())
    ? live.decideApproval(approvalId, action, actor)
    : mock.decideApproval(approvalId, action, actor);
}

export async function getAudit(filter: AuditFilter = {}): Promise<AuditResult> {
  return (await live.isLive()) ? live.getAudit(filter) : mock.getAudit(filter);
}

export async function auditCsvUrl(filter: AuditFilter = {}): Promise<string> {
  return (await live.isLive()) ? live.auditCsvUrl(filter) : mock.auditCsvUrl(filter);
}

export async function getSettings(): Promise<Settings> {
  return (await live.isLive()) ? live.getSettings() : mock.getSettings();
}

export async function getImpact(): Promise<Impact> {
  return (await live.isLive()) ? live.getImpact() : mock.getImpact();
}
