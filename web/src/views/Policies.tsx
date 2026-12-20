import { useEffect, useState } from "react";
import {
  Card,
  DecisionBadge,
  EmptyState,
  ErrorState,
  Icon,
  InlineError,
  LoadingState,
  Toast,
} from "../components/ui";
import { dryRunPolicy, getPolicy, savePolicy } from "../lib/data";
import {
  classNames,
  errorMessage,
  formatNumber,
  relativeTime,
  shortDate,
} from "../lib/format";
import { useAsync, useToast } from "../lib/hooks";
import type { DryRunResult, ViewProps } from "../lib/types";

export function PoliciesView({ dataVersion, onDataChanged }: ViewProps) {
  const policy = useAsync(() => getPolicy(), [dataVersion]);
  const [draft, setDraft] = useState<string | null>(null);
  const [validation, setValidation] = useState<{ ok: boolean; message: string } | null>(null);
  const [dryRun, setDryRun] = useState<DryRunResult | null>(null);
  const [dryError, setDryError] = useState<string | null>(null);
  const [validating, setValidating] = useState(false);
  const [running, setRunning] = useState(false);
  const [saving, setSaving] = useState(false);
  const [saveError, setSaveError] = useState<string | null>(null);
  const { toast, showToast, dismissToast } = useToast();

  const latest = policy.data;

  useEffect(() => {
    if (latest) setDraft(latest.yaml);
  }, [latest]);

  async function handleValidate() {
    if (draft === null || validating) return;
    setValidating(true);
    try {
      const result = await dryRunPolicy(draft);
      setValidation({
        ok: true,
        message: `Policy YAML is valid — ${formatNumber(result.evaluated)} recorded calls evaluated.`,
      });
    } catch (error) {
      setValidation({ ok: false, message: errorMessage(error) });
    } finally {
      setValidating(false);
    }
  }

  async function handleDryRun() {
    if (draft === null || running) return;
    setRunning(true);
    setDryError(null);
    try {
      const result = await dryRunPolicy(draft);
      setDryRun(result);
    } catch (error) {
      setDryRun(null);
      setDryError(errorMessage(error));
    } finally {
      setRunning(false);
    }
  }

  async function handleSave() {
    if (draft === null || saving) return;
    setSaving(true);
    setSaveError(null);
    try {
      const result = await savePolicy(draft);
      setDraft(result.policy.yaml);
      setValidation(null);
      setDryRun(null);
      setDryError(null);
      showToast("ok", `Policy ${result.version.label} active`);
      onDataChanged();
    } catch (error) {
      setSaveError(errorMessage(error));
    } finally {
      setSaving(false);
    }
  }

  if (policy.loading && !policy.data) return <LoadingState label="Loading policy…" />;
  if (policy.error && !policy.data) {
    return <ErrorState message={policy.error} onRetry={policy.reload} />;
  }
  if (!latest || draft === null) {
    return (
      <EmptyState
        icon="policies"
        title="No policy found"
        message="This workspace has no policy yet. Save a YAML policy to start gating tool calls."
      />
    );
  }

  return (
    <>
      {policy.error && <InlineError message={policy.error} className="view-banner" />}
      <div className="policies-layout">
        <Card
          title="Versions"
          subtitle="Every save creates a new immutable version."
          icon="clock"
          bodyClassName="card-body-flush"
        >
          {latest.versions.length === 0 ? (
            <EmptyState
              icon="clock"
              title="No versions yet"
              message="Save the policy to create the first version."
            />
          ) : (
            <ol className="version-list">
              {latest.versions.map(version => (
                <li
                  key={version.version}
                  className={classNames("version-row", version.active && "is-active")}
                >
                  <div className="version-top">
                    <span className="mono version-hash">{version.hash}</span>
                    <span className="mono version-meta">{shortDate(version.createdAt)}</span>
                    {version.active && <span className="badge badge-accent version-pill">active</span>}
                  </div>
                  <div className="version-sub">
                    <span className="mono">{version.label}</span> · {version.author}
                  </div>
                  <p className="version-note">{version.note}</p>
                </li>
              ))}
            </ol>
          )}
        </Card>

        <div className="policies-main">
          <Card
            className="editor-card"
            title="Policy editor"
            subtitle={`Active: Policy ${latest.label} · ${latest.mode} mode · saved ${relativeTime(latest.updatedAt)} by ${latest.updatedBy}`}
            icon="policies"
            action={<span className="mono editor-version">{latest.label}</span>}
          >
            <div className="editor-shell">
              <textarea
                className="editor"
                value={draft}
                spellCheck={false}
                aria-label="Policy YAML"
                onChange={event => {
                  setDraft(event.target.value);
                  setValidation(null);
                }}
              />
            </div>
            {saveError && <InlineError message={saveError} />}
            {validation && (
              <div
                className={classNames("editor-status", validation.ok ? "is-ok" : "is-error")}
                role="status"
              >
                <Icon name={validation.ok ? "check" : "alert"} size={14} />
                <span>{validation.message}</span>
              </div>
            )}
            <div className="editor-foot">
              <span className="editor-hint mono">
                Deny wins over ask, ask wins over allow. Saving activates the draft as a new version.
              </span>
              <div className="editor-actions">
                <button
                  type="button"
                  className="btn btn-ghost"
                  onClick={() => void handleValidate()}
                  disabled={validating || saving}
                >
                  <Icon
                    name={validating ? "refresh" : "check"}
                    size={15}
                    className={validating ? "spin" : undefined}
                  />
                  {validating ? "Validating…" : "Validate"}
                </button>
                <button
                  type="button"
                  className="btn btn-primary"
                  onClick={() => void handleSave()}
                  disabled={saving || validating}
                >
                  <Icon
                    name={saving ? "refresh" : "policies"}
                    size={15}
                    className={saving ? "spin" : undefined}
                  />
                  {saving ? "Saving…" : "Save & activate"}
                </button>
              </div>
            </div>
          </Card>

          <Card
            className="dryrun-card"
            title="Dry-run"
            subtitle="Replay recorded tool calls against the YAML in the editor. Nothing is enforced."
            icon="bolt"
            action={
              <button
                type="button"
                className="btn btn-primary"
                onClick={() => void handleDryRun()}
                disabled={running || saving}
              >
                <Icon
                  name={running ? "refresh" : "bolt"}
                  size={15}
                  className={running ? "spin" : undefined}
                />
                {running ? "Testing…" : "Test against last 500 calls"}
              </button>
            }
          >
            {dryError && <InlineError message={dryError} />}
            {!dryRun && !dryError && (
              <EmptyState
                icon="bolt"
                title="Nothing tested yet"
                message="Run a dry-run to see how the draft policy would score recent calls and which decisions would change."
              />
            )}
            {dryRun && (
              <>
                <div className="dry-counts">
                  <div className="dry-count">
                    <span className="detail-label">Evaluated</span>
                    <span className="dry-num mono-num">{formatNumber(dryRun.evaluated)}</span>
                  </div>
                  <div className="dry-count is-allow">
                    <span className="detail-label">Would allow</span>
                    <span className="dry-num mono-num">{formatNumber(dryRun.wouldAllow)}</span>
                  </div>
                  <div className="dry-count is-ask">
                    <span className="detail-label">Would ask</span>
                    <span className="dry-num mono-num">{formatNumber(dryRun.wouldAsk)}</span>
                  </div>
                  <div className="dry-count is-deny">
                    <span className="detail-label">Would deny</span>
                    <span className="dry-num mono-num">{formatNumber(dryRun.wouldDeny)}</span>
                  </div>
                  <div className="dry-count is-changed">
                    <span className="detail-label">Changed</span>
                    <span className="dry-num mono-num">{formatNumber(dryRun.changed.length)}</span>
                  </div>
                </div>
                <div className="dry-result-head">
                  <h3 className="dry-result-title">Changed rows</h3>
                  <span className="mono dry-result-meta">
                    evaluated {relativeTime(dryRun.evaluatedAt)} · re-run after editing the YAML
                  </span>
                </div>
                {dryRun.changed.length === 0 ? (
                  <EmptyState
                    icon="check"
                    title="No decisions would change"
                    message="Every recorded call still lands on the same decision under this draft."
                  />
                ) : (
                  <div className="table-wrap">
                    <table className="table">
                      <thead>
                        <tr>
                          <th>Agent</th>
                          <th>Tool &amp; arguments</th>
                          <th>From → To</th>
                          <th>Rule</th>
                        </tr>
                      </thead>
                      <tbody>
                        {dryRun.changed.map(row => (
                          <tr key={row.eventId}>
                            <td className="mono nowrap">{row.agent}</td>
                            <td>
                              <div className="mono cell-tool">{row.tool}</div>
                              <div className="mono cell-args" title={row.argsPreview}>
                                {row.argsPreview}
                              </div>
                            </td>
                            <td>
                              <span className="arrow-cell">
                                <DecisionBadge decision={row.from} />
                                <Icon name="chevronRight" size={12} />
                                <DecisionBadge decision={row.to} />
                              </span>
                            </td>
                            <td>
                              <div className="mono cell-rule">{row.rule}</div>
                              <div className="mono cell-args" title={row.previousRule}>
                                was {row.previousRule}
                              </div>
                            </td>
                          </tr>
                        ))}
                      </tbody>
                    </table>
                  </div>
                )}
              </>
            )}
          </Card>
        </div>
      </div>
      <Toast toast={toast} onDismiss={dismissToast} />
    </>
  );
}
