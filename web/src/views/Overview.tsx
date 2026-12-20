import { useState } from "react";
import type { ReactNode } from "react";
import {
  Card,
  DecisionBadge,
  EmptyState,
  ErrorState,
  Icon,
  InlineError,
  LoadingState,
  PauseButton,
} from "../components/ui";
import type { IconName } from "../components/ui";
import { getOverview, setAgentPaused } from "../lib/data";
import {
  classNames,
  clockTime,
  errorMessage,
  formatNumber,
  formatPercent,
  fullTime,
  prettyJson,
  summarizeArgs,
} from "../lib/format";
import { useAsync } from "../lib/hooks";
import type { AgentSummary, ToolEvent, ViewProps } from "../lib/types";

type TileTone = "accent" | "allow" | "ask" | "deny";

function Tile({
  icon,
  label,
  value,
  note,
  tone,
  children,
}: {
  icon: IconName;
  label: string;
  value: string;
  note: string;
  tone: TileTone;
  children?: ReactNode;
}) {
  return (
    <article className="tile">
      <header className="tile-head">
        <span className="tile-label">{label}</span>
        <span className={classNames("tile-icon", `tile-icon-${tone}`)}>
          <Icon name={icon} />
        </span>
      </header>
      <div className="tile-value mono-num">{value}</div>
      {children}
      <p className="tile-note">{note}</p>
    </article>
  );
}

function SplitBar({ allow, ask, deny }: { allow: number; ask: number; deny: number }) {
  const total = allow + ask + deny;
  if (total <= 0) return <div className="split-bar" aria-hidden="true" />;
  return (
    <div className="split-bar" aria-hidden="true">
      {allow > 0 && <span className="split-seg split-allow" style={{ flexGrow: allow }} />}
      {ask > 0 && <span className="split-seg split-ask" style={{ flexGrow: ask }} />}
      {deny > 0 && <span className="split-seg split-deny" style={{ flexGrow: deny }} />}
    </div>
  );
}

function EventDetails({ event }: { event: ToolEvent }) {
  const outcomeTone =
    event.outcome === "ok" ? "allow" : event.outcome === "pending" ? "ask" : "deny";
  return (
    <div className="event-detail">
      <div className="event-detail-args">
        <div className="detail-label">Arguments</div>
        <pre className="code-block mono">{prettyJson(event.args)}</pre>
      </div>
      <dl className="detail-meta">
        <div>
          <dt>Event id</dt>
          <dd className="mono">{event.id}</dd>
        </div>
        <div>
          <dt>Policy version</dt>
          <dd className="mono">v{event.policyVersion}</dd>
        </div>
        <div>
          <dt>Args digest</dt>
          <dd className="mono hash">{event.argsDigest}</dd>
        </div>
        <div>
          <dt>Source</dt>
          <dd className="mono">{event.source}</dd>
        </div>
        <div>
          <dt>Rule</dt>
          <dd className="mono">{event.rule}</dd>
        </div>
        <div>
          <dt>Time</dt>
          <dd className="mono" title={fullTime(event.ts)}>
            {fullTime(event.ts)}
          </dd>
        </div>
        <div className="span-2">
          <dt>Outcome</dt>
          <dd>
            <span className={classNames("badge", `badge-${outcomeTone}`)}>{event.outcome}</span>
          </dd>
        </div>
      </dl>
    </div>
  );
}

export function OverviewView({ dataVersion, onDataChanged, onNavigate }: ViewProps) {
  const overview = useAsync(() => getOverview(), [dataVersion]);
  const [expandedId, setExpandedId] = useState<string | null>(null);
  const [busyAgentId, setBusyAgentId] = useState<string | null>(null);
  const [actionError, setActionError] = useState<string | null>(null);

  async function toggleAgent(agent: AgentSummary) {
    if (busyAgentId) return;
    setBusyAgentId(agent.id);
    setActionError(null);
    try {
      await setAgentPaused(agent.id, !agent.paused);
      onDataChanged();
    } catch (error) {
      setActionError(errorMessage(error));
    } finally {
      setBusyAgentId(null);
    }
  }

  if (overview.loading && !overview.data) return <LoadingState label="Loading overview…" />;
  if (overview.error && !overview.data) {
    return <ErrorState message={overview.error} onRetry={overview.reload} />;
  }
  if (!overview.data) {
    return (
      <EmptyState
        icon="info"
        title="Nothing to show"
        message="The dashboard has no overview data for this workspace yet."
      />
    );
  }

  const data = overview.data;
  const { totals } = data;

  return (
    <>
      {overview.error && <InlineError message={overview.error} className="view-banner" />}
      <div className="tiles">
        <Tile
          icon="audit"
          label={`Tool calls · ${data.windowHours}h`}
          value={formatNumber(totals.calls)}
          tone="accent"
          note={`${formatNumber(totals.allowed)} allow · ${formatNumber(totals.asked)} ask · ${formatNumber(totals.denied)} deny`}
        >
          <SplitBar allow={totals.allowed} ask={totals.asked} deny={totals.denied} />
        </Tile>
        <Tile
          icon="shield"
          label={`Blocked · ${data.windowHours}h`}
          value={formatNumber(totals.blocked)}
          tone="deny"
          note={`${formatPercent(totals.blocked, totals.calls)} of tool calls stopped by policy or a human`}
        >
          <button type="button" className="link tile-link" onClick={() => onNavigate("map")}>
            Before/after numbers <Icon name="chevronRight" size={13} />
          </button>
        </Tile>
        <Tile
          icon="clock"
          label="Awaiting approval"
          value={formatNumber(totals.pendingApprovals)}
          tone="ask"
          note={
            totals.pendingApprovals > 0
              ? "Waiting on a human decision"
              : "Queue is clear — nothing is waiting"
          }
        >
          {totals.pendingApprovals > 0 && (
            <button
              type="button"
              className="link tile-link"
              onClick={() => onNavigate("approvals")}
            >
              Review queue <Icon name="chevronRight" size={13} />
            </button>
          )}
        </Tile>
        <Tile
          icon="agents"
          label="Active agents"
          value={`${formatNumber(totals.activeAgents)} of ${formatNumber(totals.totalAgents)}`}
          tone="allow"
          note={
            totals.activeAgents === totals.totalAgents
              ? "Every enrolled agent is running"
              : `${formatNumber(totals.totalAgents - totals.activeAgents)} paused by the kill switch`
          }
        />
      </div>

      <div className="overview-grid">
        <Card
          title="Decision feed"
          subtitle={`${formatNumber(data.events.length)} tool calls in the last ${data.windowHours}h · click a row for event details`}
          icon="audit"
          bodyClassName="card-body-flush"
        >
          {data.events.length === 0 ? (
            <EmptyState
              icon="search"
              title="No tool calls"
              message="Nothing has been recorded in this window yet."
            />
          ) : (
            <div className="feed">
              {data.events.map(event => {
                const open = expandedId === event.id;
                return (
                  <div className={classNames("feed-item", open && "is-open")} key={event.id}>
                    <button
                      type="button"
                      className="feed-row"
                      aria-expanded={open}
                      onClick={() => setExpandedId(open ? null : event.id)}
                    >
                      <span className="feed-time mono">{clockTime(event.ts)}</span>
                      <span className="feed-main">
                        <span className="feed-call mono">
                          <span className="feed-agent">{event.agent}</span>
                          <span className="feed-tool">{event.tool}</span>
                          <span className="feed-args">{summarizeArgs(event.args)}</span>
                        </span>
                        <span className="feed-rule mono">{event.rule}</span>
                      </span>
                      <span className="feed-side">
                        <DecisionBadge decision={event.decision} />
                        <Icon name="chevronDown" size={14} className="feed-chev" />
                      </span>
                    </button>
                    {open && <EventDetails event={event} />}
                  </div>
                );
              })}
            </div>
          )}
        </Card>

        <Card
          title="Agents"
          subtitle="The kill switch pauses every tool call for an agent."
          icon="agents"
          bodyClassName="card-body-flush"
          action={
            <button
              type="button"
              className="btn btn-ghost btn-sm"
              onClick={() => onNavigate("agents")}
            >
              View all
            </button>
          }
        >
          {actionError && <InlineError message={actionError} className="inline-pad" />}
          {data.agents.length === 0 ? (
            <EmptyState
              icon="agents"
              title="No agents enrolled"
              message="Enroll an agent to start routing its tool calls through Toolgate."
            />
          ) : (
            data.agents.map(agent => (
              <div className="roster-row" key={agent.id}>
                <div className="roster-top">
                  <div className="roster-id">
                    <span
                      className={classNames("status-dot", `is-${agent.status}`)}
                      title={agent.status}
                    />
                    <div className="roster-text">
                      <button
                        type="button"
                        className="link mono roster-name"
                        onClick={() => onNavigate("agents", { agentId: agent.id })}
                      >
                        {agent.id}
                      </button>
                      <span className="roster-sub">
                        {agent.status} · {agent.host}
                      </span>
                    </div>
                  </div>
                  <PauseButton
                    paused={agent.paused}
                    busy={busyAgentId === agent.id}
                    onToggle={() => void toggleAgent(agent)}
                  />
                </div>
                <div className="roster-stats">
                  <span className="roster-stat">
                    <b className="mono-num">{formatNumber(agent.calls24h)}</b> calls · {data.windowHours}h
                  </span>
                  {agent.pendingApprovals > 0 && (
                    <button
                      type="button"
                      className="link roster-pending mono"
                      onClick={() => onNavigate("approvals")}
                    >
                      {agent.pendingApprovals} pending
                    </button>
                  )}
                </div>
              </div>
            ))
          )}
        </Card>
      </div>
    </>
  );
}
