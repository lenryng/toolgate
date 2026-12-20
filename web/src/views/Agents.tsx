import { useState } from "react";
import { EmptyState, ErrorState, Icon, InlineError, LoadingState } from "../components/ui";
import { DASHBOARD_WINDOW_HOURS, getAgents } from "../lib/data";
import { classNames, formatNumber, relativeTime } from "../lib/format";
import { useAsync } from "../lib/hooks";
import type { ViewProps } from "../lib/types";
import { AgentDetailView } from "./AgentDetail";

export function AgentsView({
  dataVersion,
  onDataChanged,
  initialAgentId,
}: ViewProps & { initialAgentId?: string | null }) {
  const agents = useAsync(() => getAgents(), [dataVersion]);
  const [selectedId, setSelectedId] = useState<string | null>(initialAgentId ?? null);

  if (agents.loading && !agents.data) return <LoadingState label="Loading agents…" />;
  if (agents.error && !agents.data) {
    return <ErrorState message={agents.error} onRetry={agents.reload} />;
  }

  const list = agents.data ?? [];
  if (list.length === 0) {
    return (
      <EmptyState
        icon="agents"
        title="No agents enrolled"
        message="Enroll an agent with the Toolgate CLI to route its tool calls through policy."
      />
    );
  }

  const selected = selectedId ? list.find(agent => agent.id === selectedId) ?? null : null;
  if (selected) {
    return (
      <AgentDetailView
        agentId={selected.id}
        dataVersion={dataVersion}
        onDataChanged={onDataChanged}
        onBack={() => setSelectedId(null)}
      />
    );
  }

  return (
    <>
      {agents.error && <InlineError message={agents.error} className="view-banner" />}
      <div className="agent-cards">
        {list.map(agent => (
          <button
            key={agent.id}
            type="button"
            className="agent-card"
            onClick={() => setSelectedId(agent.id)}
          >
            <div className="agent-card-top">
              <div className="roster-id">
                <span className={classNames("status-dot", `is-${agent.status}`)} title={agent.status} />
                <div className="roster-text">
                  <span className="mono agent-card-name">{agent.id}</span>
                  <span className="roster-sub">{agent.title}</span>
                </div>
              </div>
              <Icon name="chevronRight" size={15} className="agent-card-chev" />
            </div>
            <p className="agent-card-desc">{agent.description}</p>
            <div className="agent-card-stats">
              <span className="agent-card-stat">
                <b className="mono-num">{formatNumber(agent.calls24h)}</b> calls ·{" "}
                {DASHBOARD_WINDOW_HOURS}h
              </span>
              <span className="agent-card-stat">
                <b className="mono-num">{formatNumber(agent.blocked24h)}</b> blocked
              </span>
              {agent.pendingApprovals > 0 && (
                <span className="badge badge-ask">{agent.pendingApprovals} pending</span>
              )}
              {agent.paused && <span className="badge badge-deny">paused</span>}
              <span className="agent-card-stat">{relativeTime(agent.lastSeenAt)}</span>
            </div>
          </button>
        ))}
      </div>
    </>
  );
}
