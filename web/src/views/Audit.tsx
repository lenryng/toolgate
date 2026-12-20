import { useState } from "react";
import type { FormEvent } from "react";
import {
  Card,
  DecisionBadge,
  EmptyState,
  ErrorState,
  Icon,
  InlineError,
  LoadingState,
} from "../components/ui";
import {
  AUDIT_WINDOW_HOURS,
  auditCsvUrl,
  getAgents,
  getAudit,
} from "../lib/data";
import {
  classNames,
  dayTime,
  errorMessage,
  formatNumber,
  fullTime,
  localInputToIso,
  relativeTime,
  toLocalInputValue,
} from "../lib/format";
import { useAsync } from "../lib/hooks";
import type {
  AuditApprovalInfo,
  AuditFilter,
  DecisionFilter,
  ViewProps,
} from "../lib/types";

interface FilterForm {
  from: string;
  to: string;
  agent: string;
  decision: DecisionFilter;
}

const DECISION_OPTIONS: Array<{ id: DecisionFilter; label: string }> = [
  { id: "all", label: "All decisions" },
  { id: "allow", label: "Allow" },
  { id: "ask", label: "Ask" },
  { id: "deny", label: "Deny" },
];

function defaultForm(): FilterForm {
  const now = Date.now();
  return {
    from: toLocalInputValue(new Date(now - AUDIT_WINDOW_HOURS * 3600_000)),
    to: toLocalInputValue(new Date(now)),
    agent: "all",
    decision: "all",
  };
}

function toQuery(form: FilterForm): AuditFilter {
  return {
    from: localInputToIso(form.from),
    to: localInputToIso(form.to),
    agent: form.agent === "all" ? undefined : form.agent,
    decision: form.decision,
  };
}

function ApprovalCell({ approval }: { approval: AuditApprovalInfo }) {
  const tone =
    approval.status === "allowed"
      ? "allow"
      : approval.status === "pending"
        ? "ask"
        : approval.status === "denied"
          ? "deny"
          : "neutral";
  return (
    <span className="approval-cell">
      <span className={classNames("badge", `badge-${tone}`)}>{approval.status}</span>
      <span className="mono approval-approver">{approval.approver ?? "—"}</span>
    </span>
  );
}

export function AuditView({ dataVersion }: ViewProps) {
  const [form, setForm] = useState<FilterForm>(() => defaultForm());
  const [applied, setApplied] = useState<FilterForm>(form);
  const [exporting, setExporting] = useState(false);
  const [exportError, setExportError] = useState<string | null>(null);
  const agents = useAsync(() => getAgents(), [dataVersion]);
  const audit = useAsync(
    () => getAudit(toQuery(applied)),
    [dataVersion, applied.from, applied.to, applied.agent, applied.decision],
  );

  function applyFilters(event: FormEvent<HTMLFormElement>) {
    event.preventDefault();
    setApplied({ ...form });
  }

  function resetFilters() {
    const next = defaultForm();
    setForm(next);
    setApplied(next);
  }

  async function handleExport() {
    if (exporting) return;
    setExporting(true);
    setExportError(null);
    try {
      const url = await auditCsvUrl(toQuery(applied));
      const link = document.createElement("a");
      const stamp = new Date().toISOString().slice(0, 19).replace(/[:T]/g, "-");
      link.href = url;
      link.download = `toolgate-audit-${stamp}.csv`;
      document.body.appendChild(link);
      link.click();
      link.remove();
    } catch (error) {
      setExportError(errorMessage(error));
    } finally {
      setExporting(false);
    }
  }

  const result = audit.data;
  const agentOptions = agents.data ?? [];

  return (
    <>
      <Card
        className="filters-card"
        title="Filters"
        subtitle="Narrow the audit log by time window, agent and decision."
        icon="search"
      >
        <form className="filters" onSubmit={applyFilters}>
          <label className="field">
            <span className="field-label">From</span>
            <input
              className="input mono"
              type="datetime-local"
              value={form.from}
              onChange={event => setForm({ ...form, from: event.target.value })}
            />
          </label>
          <label className="field">
            <span className="field-label">To</span>
            <input
              className="input mono"
              type="datetime-local"
              value={form.to}
              onChange={event => setForm({ ...form, to: event.target.value })}
            />
          </label>
          <label className="field">
            <span className="field-label">Agent</span>
            <select
              className="input mono"
              value={form.agent}
              onChange={event => setForm({ ...form, agent: event.target.value })}
            >
              <option value="all">All agents</option>
              {agentOptions.map(agent => (
                <option key={agent.id} value={agent.id}>
                  {agent.id}
                </option>
              ))}
            </select>
          </label>
          <label className="field">
            <span className="field-label">Decision</span>
            <select
              className="input mono"
              value={form.decision}
              onChange={event =>
                setForm({ ...form, decision: event.target.value as DecisionFilter })
              }
            >
              {DECISION_OPTIONS.map(option => (
                <option key={option.id} value={option.id}>
                  {option.label}
                </option>
              ))}
            </select>
          </label>
          <div className="field field-actions">
            <button type="submit" className="btn btn-primary">
              <Icon name="search" size={15} />
              Apply
            </button>
            <button type="button" className="btn btn-ghost" onClick={resetFilters}>
              Reset
            </button>
          </div>
        </form>
      </Card>

      {audit.loading && !result ? (
        <LoadingState label="Loading audit log…" />
      ) : audit.error && !result ? (
        <ErrorState message={audit.error} onRetry={audit.reload} />
      ) : result ? (
        <>
          {audit.error && <InlineError message={audit.error} className="view-banner" />}
          <Card className="audit-banner-card">
            <div className="audit-banner">
              <div className="audit-banner-main">
                <span className="glyph-tile glyph-tile-sm">
                  <Icon name="lock" />
                </span>
                <div>
                  <p className="audit-banner-title">
                    Policy {result.policy.label} in force
                    <span className="badge badge-accent">{result.policy.mode}</span>
                  </p>
                  <p className="audit-banner-sub">
                    Activated {relativeTime(result.policy.updatedAt)} by {result.policy.updatedBy}.
                    Rows recorded before that were decided by the policy version shown in their
                    event record.
                  </p>
                </div>
              </div>
              <div className="audit-banner-side">
                <div className="audit-summary">
                  <span className="summary-chip">
                    total <b className="mono-num">{formatNumber(result.total)}</b>
                  </span>
                  <span className="summary-chip is-allow">
                    allowed <b className="mono-num">{formatNumber(result.allowed)}</b>
                  </span>
                  <span className="summary-chip is-ask">
                    asked <b className="mono-num">{formatNumber(result.asked)}</b>
                  </span>
                  <span className="summary-chip is-deny">
                    denied <b className="mono-num">{formatNumber(result.denied)}</b>
                  </span>
                </div>
                <button
                  type="button"
                  className="btn btn-ghost"
                  onClick={() => void handleExport()}
                  disabled={exporting}
                >
                  <Icon
                    name={exporting ? "refresh" : "download"}
                    size={15}
                    className={exporting ? "spin" : undefined}
                  />
                  {exporting ? "Exporting…" : "Export CSV"}
                </button>
              </div>
            </div>
            {exportError && <InlineError message={exportError} />}
          </Card>

          <Card
            className="audit-table-card"
            title="Audit log"
            subtitle={`${formatNumber(result.total)} events · ${dayTime(result.window.from)} → ${dayTime(result.window.to)}`}
            icon="audit"
            bodyClassName="card-body-flush"
          >
            {result.rows.length === 0 ? (
              <EmptyState
                icon="search"
                title="No events match"
                message="Try widening the time window or clearing the agent and decision filters."
                action={
                  <button type="button" className="btn btn-ghost btn-sm" onClick={resetFilters}>
                    Reset filters
                  </button>
                }
              />
            ) : (
              <div className="table-wrap">
                <table className="table audit-table">
                  <thead>
                    <tr>
                      <th>Time</th>
                      <th>Agent</th>
                      <th>Tool</th>
                      <th>Arguments</th>
                      <th>Decision</th>
                      <th>Rule</th>
                      <th>Approval</th>
                    </tr>
                  </thead>
                  <tbody>
                    {result.rows.map(row => (
                      <tr key={row.id}>
                        <td className="mono nowrap" title={fullTime(row.ts)}>
                          {dayTime(row.ts)}
                        </td>
                        <td className="mono nowrap">{row.agent}</td>
                        <td className="mono cell-tool">{row.tool}</td>
                        <td className="mono cell-args" title={row.argsPreview}>
                          {row.argsPreview}
                        </td>
                        <td>
                          <DecisionBadge decision={row.decision} />
                        </td>
                        <td className="mono cell-rule">{row.rule}</td>
                        <td>
                          {row.approval ? (
                            <ApprovalCell approval={row.approval} />
                          ) : (
                            <span className="dim">—</span>
                          )}
                        </td>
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
          icon="audit"
          title="No audit data"
          message="Nothing has been recorded for this workspace yet."
        />
      )}
    </>
  );
}
