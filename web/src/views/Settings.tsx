import { useEffect, useState } from "react";
import {
  Card,
  EmptyState,
  ErrorState,
  Icon,
  InlineError,
  LoadingState,
  ProgressBar,
} from "../components/ui";
import { getSettings } from "../lib/data";
import { classNames, formatNumber, relativeTime, shortDate } from "../lib/format";
import { useAsync } from "../lib/hooks";
import type { ViewProps } from "../lib/types";

export function SettingsView({ dataVersion }: ViewProps) {
  const settings = useAsync(() => getSettings(), [dataVersion]);
  const [copied, setCopied] = useState<string | null>(null);

  useEffect(() => {
    if (!copied) return;
    const timer = window.setTimeout(() => setCopied(null), 1800);
    return () => window.clearTimeout(timer);
  }, [copied]);

  async function copyToken(agent: string, token: string) {
    let ok = false;
    try {
      if (navigator.clipboard && window.isSecureContext) {
        await navigator.clipboard.writeText(token);
        ok = true;
      }
    } catch {
      ok = false;
    }
    if (!ok) {
      try {
        const area = document.createElement("textarea");
        area.value = token;
        area.setAttribute("readonly", "true");
        area.style.position = "fixed";
        area.style.opacity = "0";
        document.body.appendChild(area);
        area.select();
        ok = document.execCommand("copy");
        area.remove();
      } catch {
        ok = false;
      }
    }
    if (ok) setCopied(agent);
  }

  if (settings.loading && !settings.data) return <LoadingState label="Loading settings…" />;
  if (settings.error && !settings.data) {
    return <ErrorState message={settings.error} onRetry={settings.reload} />;
  }
  if (!settings.data) {
    return (
      <EmptyState
        icon="settings"
        title="No settings available"
        message="This workspace has no settings to show yet."
      />
    );
  }

  const data = settings.data;
  const { workspace, policy, dataSource, enrollment, plan } = data;

  return (
    <>
      {settings.error && <InlineError message={settings.error} className="view-banner" />}
      <div className="settings-grid">
        <Card title="Workspace" subtitle="Identity and data source for this dashboard." icon="workspace">
          <div className="workspace-hero">
            <span className="glyph-tile">
              <Icon name="workspace" />
            </span>
            <div>
              <h3 className="workspace-name">{workspace.name}</h3>
              <p className="mono workspace-slug">
                {workspace.id} · {workspace.region}
              </p>
            </div>
            <span className="badge badge-accent">{dataSource.mode}</span>
          </div>
          <dl className="kv">
            <div className="kv-row">
              <dt>Owner</dt>
              <dd className="mono">{workspace.owner}</dd>
            </div>
            <div className="kv-row">
              <dt>Created</dt>
              <dd className="mono">{relativeTime(workspace.createdAt)}</dd>
            </div>
            <div className="kv-row">
              <dt>Policy version</dt>
              <dd className="mono">
                Policy {policy.label} · {policy.mode}
              </dd>
            </div>
            <div className="kv-row">
              <dt>Data source</dt>
              <dd>{dataSource.label}</dd>
            </div>
            <div className="kv-row">
              <dt>Events stored</dt>
              <dd className="mono-num">{formatNumber(dataSource.eventsStored)}</dd>
            </div>
          </dl>
        </Card>

        <Card
          title="Plan"
          subtitle="Seats and enrolled agents for the current billing period."
          icon="bolt"
          action={<span className="badge badge-accent">{plan.name}</span>}
        >
          <div className="price-row">
            <span className="price-amount mono-num">${formatNumber(plan.priceMonthly)}</span>
            <span className="price-unit">/ month</span>
            <span className="mono price-currency">USD</span>
          </div>
          <p className="plan-renew">
            Renews {relativeTime(plan.renewsAt)} · {shortDate(plan.renewsAt)}
          </p>
          <div className="usage-bars">
            <div className="usage-meter">
              <div className="usage-head">
                <span>Seats</span>
                <b>
                  {formatNumber(plan.seatsUsed)} / {formatNumber(plan.seatsTotal)}
                </b>
              </div>
              <ProgressBar
                value={plan.seatsUsed}
                max={plan.seatsTotal}
                tone={plan.seatsUsed >= plan.seatsTotal ? "deny" : "accent"}
              />
            </div>
            <div className="usage-meter">
              <div className="usage-head">
                <span>Agents</span>
                <b>
                  {formatNumber(plan.agentsUsed)} / {formatNumber(plan.agentsTotal)}
                </b>
              </div>
              <ProgressBar
                value={plan.agentsUsed}
                max={plan.agentsTotal}
                tone={plan.agentsUsed >= plan.agentsTotal ? "deny" : "accent"}
              />
            </div>
          </div>
        </Card>

        <Card
          className="enrollment-card"
          title="Agent enrollment"
          subtitle="One token per host. Tokens are shown masked after creation."
          icon="key"
          bodyClassName="card-body-flush"
        >
          {enrollment.length === 0 ? (
            <EmptyState
              icon="key"
              title="No enrollment tokens"
              message="Run the enrollment flow to connect an agent host."
            />
          ) : (
            <div className="table-wrap">
              <table className="table enrollment-table">
                <thead>
                  <tr>
                    <th>Agent</th>
                    <th>Host</th>
                    <th>Enrollment token</th>
                    <th>Enrolled</th>
                    <th>Last used</th>
                  </tr>
                </thead>
                <tbody>
                  {enrollment.map(row => (
                    <tr key={row.agent}>
                      <td className="mono cell-tool">{row.agent}</td>
                      <td className="mono">{row.host}</td>
                      <td>
                        <div className="enrollment-token">
                          <span className="token-masked">{row.maskedToken}</span>
                          <button
                            type="button"
                            className={classNames(
                              "btn btn-ghost copy-btn",
                              copied === row.agent && "is-copied",
                            )}
                            onClick={() => void copyToken(row.agent, row.maskedToken)}
                          >
                            <Icon name={copied === row.agent ? "check" : "copy"} size={13} />
                            {copied === row.agent ? "Copied" : "Copy"}
                          </button>
                        </div>
                      </td>
                      <td className="mono nowrap">{shortDate(row.enrolledAt)}</td>
                      <td className="mono nowrap">
                        {row.lastUsedAt ? relativeTime(row.lastUsedAt) : "never"}
                      </td>
                    </tr>
                  ))}
                </tbody>
              </table>
            </div>
          )}
        </Card>

        <Card
          className="data-card"
          title="Data"
          subtitle="What Toolgate records on every tool call."
          icon="lock"
        >
          <p className="data-lead">
            Toolgate is metadata-only: it stores the tool name, its arguments, the matched rule, the
            decision, the approver and timing. Prompts and model outputs are never stored.
          </p>
          <div className="metadata-cols">
            <div>
              <h4 className="metadata-heading is-stored">
                <Icon name="check" size={14} />
                Stored
              </h4>
              <ul className="metadata-list">
                <li>Tool name and arguments</li>
                <li>Matched rule and decision</li>
                <li>Agent, session and timing</li>
                <li>Approver identity and timestamps</li>
              </ul>
            </div>
            <div>
              <h4 className="metadata-heading is-never">
                <Icon name="x" size={14} />
                Never stored
              </h4>
              <ul className="metadata-list">
                <li>Prompts or model outputs</li>
                <li>File contents</li>
                <li>Shell output or stdout</li>
                <li>Credentials and environment values</li>
              </ul>
            </div>
          </div>
          <p className="metadata-foot">
            Audit metadata is retained for{" "}
            <span className="mono">{formatNumber(dataSource.retentionDays)} days</span>, then deleted
            automatically.
          </p>
        </Card>
      </div>
    </>
  );
}
