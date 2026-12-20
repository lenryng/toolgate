import { useState } from "react";
import {
  Badge,
  Card,
  DecisionBadge,
  EmptyState,
  ErrorState,
  Icon,
  InlineError,
  LoadingState,
  PauseButton,
  ProgressBar,
} from "../components/ui";
import { DASHBOARD_WINDOW_HOURS, getAgent, setAgentPaused } from "../lib/data";
import {
  classNames,
  dayTime,
  errorMessage,
  formatNumber,
  fullTime,
  relativeTime,
  summarizeArgs,
} from "../lib/format";
import { useAsync } from "../lib/hooks";
import type { AgentSummary, Decision, ViewProps } from "../lib/types";

const RULE_GROUPS: Array<{ decision: Decision; label: string }> = [
  { decision: "deny", label: "Deny" },
  { decision: "ask", label: "Ask" },
  { decision: "allow", label: "Allow" },
];

function Meter({ label, value, limit }: { label: string; value: number; limit?: number }) {
  if (limit === undefined) return null;
  const ratio = limit > 0 ? value / limit : 0;
  const tone = ratio >= 0.85 ? "deny" : ratio >= 0.6 ? "ask" : "allow";
  return (
    <div className="usage-meter">
      <div className="usage-head">
        <span>{label}</span>
        <b>
          {formatNumber(value)} / {formatNumber(limit)}
        </b>
      </div>
      <ProgressBar value={value} max={limit} tone={tone} />
    </div>
  );
}

export function AgentDetailView({
  agentId,
  dataVersion,
  onDataChanged,
  onBack,
}: {
  agentId: string;
  dataVersion: number;
  onDataChanged: () => void;
  onBack: () => void;
}) {
  const detail = useAsync(() => getAgent(agentId), [dataVersion, agentId]);
  const [busy, setBusy] = useState(false);
  const [actionError, setActionError] = useState<string | null>(null);

  async function togglePause(agent: AgentSummary) {
    if (busy) return;
    setBusy(true);
    setActionError(null);
    try {
      await setAgentPaused(agent.id, !agent.paused);
      onDataChanged();
    } catch (error) {
      setActionError(errorMessage(error));
    } finally {
      setBusy(false);
    }
  }

  return (
    <div className="agent-detail">
      <div className="agent-back-row">
        <button type="button" className="btn btn-ghost btn-sm" onClick={onBack}>
          <Icon name="chevronRight" size={13} className="flip-x" />
          All agents
        </button>
      </div>

      {detail.loading && !detail.data ? (
        <LoadingState label="Loading agent…" />
      ) : detail.error && !detail.data ? (
        <ErrorState message={detail.error} onRetry={detail.reload} />
      ) : detail.data ? (
        <>
          {detail.error && <InlineError message={detail.error} className="view-banner" />}
          <Card className="agent-head-card">
            <div className="agent-head">
              <div className="agent-head-main">
                <span className="glyph-tile">
                  <Icon name="agents" />
                </span>
                <div>
                  <div className="agent-title-row">
                    <h2 className="mono agent-name">{detail.data.id}</h2>
                    <Badge
                      tone={
                        detail.data.paused ? "deny" : detail.data.status === "online" ? "allow" : "neutral"
                      }
                    >
                      {detail.data.status}
                    </Badge>
                  </div>
                  <p className="agent-sub">
                    {detail.data.title} · {detail.data.description}
                  </p>
                  <p className="mono agent-meta">
                    {detail.data.host} · client {detail.data.clientVersion} · enrolled{" "}
                    {relativeTime(detail.data.enrolledAt)} · last seen{" "}
                    {relativeTime(detail.data.lastSeenAt)}
                  </p>
                </div>
              </div>
              <div className="agent-head-actions">
                <PauseButton
                  paused={detail.data.paused}
                  busy={busy}
                  onToggle={() => void togglePause(detail.data as AgentSummary)}
                />
              </div>
            </div>
            {actionError && <InlineError message={actionError} />}
            {detail.data.paused && (
              <p className="agent-paused-note">
                <Icon name="pause" size={13} />
                Every tool call from this agent is blocked until you resume it.
              </p>
            )}
          </Card>

          <div className="agent-grid">
            <Card
              title="Policy in force"
              subtitle={`Policy ${detail.data.policy.label} · ${detail.data.policy.mode} mode · updated ${relativeTime(detail.data.policy.updatedAt)} by ${detail.data.policy.updatedBy}`}
              icon="policies"
            >
              {detail.data.rules.length === 0 ? (
                <EmptyState
                  icon="policies"
                  title="No rules for this agent"
                  message="This agent has no rules in the active policy and falls back to the default decision."
                />
              ) : (
                RULE_GROUPS.map(group => {
                  const rules = detail.data?.rules.filter(rule => rule.decision === group.decision) ?? [];
                  if (rules.length === 0) return null;
                  return (
                    <div className="rule-group" key={group.decision}>
                      <div className="rule-group-label">
                        <span className={`dot dot-${group.decision}`} />
                        {group.label} · {rules.length}
                      </div>
                      <div className="rule-chips">
                        {rules.map(rule => (
                          <code className={classNames("rule-chip", `is-${group.decision}`)} key={rule.raw}>
                            {rule.rule}
                          </code>
                        ))}
                      </div>
                    </div>
                  );
                })
              )}
              <div className="limits">
                <div className="limit">
                  <span className="detail-label">Max calls / min</span>
                  <span>{detail.data.limits.maxCallsPerMin ?? "—"}</span>
                </div>
                <div className="limit">
                  <span className="detail-label">Max calls / day</span>
                  <span>{detail.data.limits.maxCallsPerDay ?? "—"}</span>
                </div>
                <div className="limit">
                  <span className="detail-label">Max denies / hour</span>
                  <span>{detail.data.limits.maxDeniesPerHour ?? "—"}</span>
                </div>
                <div className="limit">
                  <span className="detail-label">Approval TTL</span>
                  <span>{detail.data.limits.approvalTtl ?? "—"}</span>
                </div>
              </div>
            </Card>

            <Card
              title="Usage"
              subtitle={`Activity over the last ${DASHBOARD_WINDOW_HOURS}h compared with this agent's limits`}
              icon="overview"
            >
              <div className="mini-stats">
                <div className="mini-stat">
                  <span className="detail-label">Calls · {DASHBOARD_WINDOW_HOURS}h</span>
                  <span className="mini-stat-value mono-num">
                    {formatNumber(detail.data.usage.calls24h)}
                  </span>
                </div>
                <div className="mini-stat">
                  <span className="detail-label">Calls today</span>
                  <span className="mini-stat-value mono-num">
                    {formatNumber(detail.data.usage.callsToday)}
                  </span>
                </div>
                <div className="mini-stat">
                  <span className="detail-label">Blocked · {DASHBOARD_WINDOW_HOURS}h</span>
                  <span className="mini-stat-value is-deny mono-num">
                    {formatNumber(detail.data.usage.blocked24h)}
                  </span>
                </div>
              </div>
              <div className="usage-bars">
                <Meter
                  label="Peak calls per minute"
                  value={detail.data.usage.peakCallsPerMin}
                  limit={detail.data.limits.maxCallsPerMin}
                />
                <Meter
                  label="Calls today"
                  value={detail.data.usage.callsToday}
                  limit={detail.data.limits.maxCallsPerDay}
                />
                <Meter
                  label="Denies in the last hour"
                  value={detail.data.usage.deniesLastHour}
                  limit={detail.data.limits.maxDeniesPerHour}
                />
              </div>
            </Card>
          </div>

          <Card
            title="Recent calls"
            subtitle={`Latest ${detail.data.recentEvents.length} of ${formatNumber(detail.data.calls24h)} calls in the last ${DASHBOARD_WINDOW_HOURS}h`}
            icon="clock"
            bodyClassName="card-body-flush"
          >
            {detail.data.recentEvents.length === 0 ? (
              <EmptyState
                icon="clock"
                title="No calls yet"
                message="This agent has not called a tool in the current window."
              />
            ) : (
              <div className="table-wrap">
                <table className="table">
                  <thead>
                    <tr>
                      <th>Time</th>
                      <th>Tool &amp; arguments</th>
                      <th>Decision</th>
                      <th>Rule</th>
                    </tr>
                  </thead>
                  <tbody>
                    {detail.data.recentEvents.map(event => (
                      <tr key={event.id}>
                        <td className="mono nowrap" title={fullTime(event.ts)}>
                          {dayTime(event.ts)}
                        </td>
                        <td>
                          <div className="mono cell-tool">{event.tool}</div>
                          <div className="mono cell-args" title={summarizeArgs(event.args)}>
                            {summarizeArgs(event.args)}
                          </div>
                        </td>
                        <td>
                          <DecisionBadge decision={event.decision} />
                        </td>
                        <td className="mono cell-rule">{event.rule}</td>
                      </tr>
                    ))}
                  </tbody>
                </table>
              </div>
            )}
          </Card>
        </>
      ) : (
        <EmptyState
          icon="agents"
          title="Agent not found"
          message="This agent is not enrolled in the workspace. It may have been removed."
        />
      )}
    </div>
  );
}
