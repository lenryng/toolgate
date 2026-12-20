import { useEffect, useState } from "react";
import {
  EmptyState,
  ErrorState,
  Icon,
  InlineError,
  LoadingState,
  Toast,
} from "../components/ui";
import { decideApproval, getApprovals } from "../lib/data";
import {
  argsEntries,
  classNames,
  errorMessage,
  formatCountdown,
  relativeTime,
} from "../lib/format";
import { useAsync, useToast } from "../lib/hooks";
import type { Approval, ApprovalAction, ApprovalsQueue, ViewProps } from "../lib/types";

const ACTION_LABELS: Record<ApprovalAction, string> = {
  deny: "Denied",
  allow_once: "Allowed once",
  allow_1h: "Allowed for 1h",
};

function useRemaining(expiresAt: string): number {
  const [remaining, setRemaining] = useState(() => Date.parse(expiresAt) - Date.now());
  useEffect(() => {
    setRemaining(Date.parse(expiresAt) - Date.now());
    const timer = window.setInterval(() => {
      setRemaining(Date.parse(expiresAt) - Date.now());
    }, 1000);
    return () => window.clearInterval(timer);
  }, [expiresAt]);
  return remaining;
}

function ArgsBlock({ args }: { args: Record<string, unknown> }) {
  const entries = argsEntries(args);
  return (
    <div className="args-preview mono">
      {entries.length === 0 ? (
        <span className="arg-empty">no arguments</span>
      ) : (
        entries.map(entry => (
          <div className="arg-row" key={entry.key}>
            <span className="arg-key">{entry.key}</span>
            <span className="arg-val">{entry.value}</span>
          </div>
        ))
      )}
    </div>
  );
}

function PendingCard({
  approval,
  busy,
  onDecide,
}: {
  approval: Approval;
  busy: boolean;
  onDecide: (action: ApprovalAction) => void;
}) {
  const remaining = useRemaining(approval.expiresAt);
  const expired = remaining <= 0;
  return (
    <article className="approval-card is-pending">
      <header className="approval-head">
        <div className="approval-who">
          <span className="glyph-tile glyph-tile-sm">
            <Icon name="approvals" />
          </span>
          <div>
            <div className="approval-title">
              <span className="mono approval-agent">{approval.agent}</span>
              <span className="approval-wants">wants to run</span>
            </div>
            <div className="mono approval-tool">{approval.tool}</div>
          </div>
        </div>
        <span className={classNames("badge", expired ? "badge-deny" : "badge-ask")}>
          <Icon name="clock" size={12} />
          {expired ? "expired" : `expires in ${formatCountdown(remaining)}`}
        </span>
      </header>
      <ArgsBlock args={approval.args} />
      <div className="approval-rule">
        <span className="rule-label">rule:</span> {approval.rule}
      </div>
      <p className="approval-reason">{approval.reason}</p>
      <footer className="approval-foot">
        <span className="mono approval-meta">
          {approval.id} · requested {relativeTime(approval.requestedAt)}
        </span>
        <div className="approval-actions">
          <button
            type="button"
            className="btn btn-sm btn-danger"
            onClick={() => onDecide("deny")}
            disabled={busy}
          >
            <Icon name="x" size={14} />
            Deny
          </button>
          <button
            type="button"
            className="btn btn-sm btn-ghost"
            onClick={() => onDecide("allow_1h")}
            disabled={busy || expired}
          >
            <Icon name="clock" size={14} />
            Allow 1h
          </button>
          <button
            type="button"
            className="btn btn-sm btn-primary"
            onClick={() => onDecide("allow_once")}
            disabled={busy || expired}
          >
            <Icon name="check" size={14} />
            Allow once
          </button>
        </div>
      </footer>
    </article>
  );
}

function DecidedCard({ approval }: { approval: Approval }) {
  const label =
    approval.status === "expired"
      ? "expired"
      : approval.status === "denied"
        ? "denied"
        : approval.action === "allow_1h"
          ? "allowed 1h"
          : "allowed once";
  const tone = approval.status === "allowed" ? "allow" : approval.status === "denied" ? "deny" : "neutral";
  return (
    <article className={classNames("approval-card", "is-decided", `is-${tone}`)}>
      <header className="approval-head">
        <div className="approval-who">
          <span className="glyph-tile glyph-tile-sm">
            <Icon name="agents" />
          </span>
          <div>
            <div className="approval-title">
              <span className="mono approval-agent">{approval.agent}</span>
              <span className="approval-wants">requested</span>
            </div>
            <div className="mono approval-tool">{approval.tool}</div>
          </div>
        </div>
        <span className={`badge badge-${tone}`}>{label}</span>
      </header>
      <ArgsBlock args={approval.args} />
      <div className="approval-rule">
        <span className="rule-label">rule:</span> {approval.rule}
      </div>
      <footer className="approval-foot">
        <span className="mono approval-meta">
          {approval.id} · requested {relativeTime(approval.requestedAt)}
        </span>
        <span className="mono approval-decision">
          {approval.decidedBy ? approval.decidedBy : "no decision"}
          {approval.decidedAt ? ` · ${relativeTime(approval.decidedAt)}` : ""}
        </span>
      </footer>
    </article>
  );
}

export function ApprovalsView({ dataVersion, onDataChanged }: ViewProps) {
  const queue = useAsync(() => getApprovals(), [dataVersion]);
  const [tab, setTab] = useState<"pending" | "decided">("pending");
  const [actor, setActor] = useState<string | null>(null);
  const [busyId, setBusyId] = useState<string | null>(null);
  const [actionError, setActionError] = useState<string | null>(null);
  const { toast, showToast, dismissToast } = useToast();

  async function decide(approval: Approval, action: ApprovalAction) {
    if (busyId) return;
    const effectiveActor = (actor ?? queue.data?.actingAs ?? "").trim();
    if (!effectiveActor || !effectiveActor.includes("@")) {
      setActionError("Enter the email you are acting as (for example alice@acme.test).");
      return;
    }
    setBusyId(approval.id);
    setActionError(null);
    try {
      await decideApproval(approval.id, action, effectiveActor);
      showToast(
        "ok",
        `${ACTION_LABELS[action]} · ${approval.agent} ${action === "deny" ? "was blocked" : "may proceed"}`,
      );
      onDataChanged();
    } catch (error) {
      setActionError(errorMessage(error));
    } finally {
      setBusyId(null);
    }
  }

  if (queue.loading && !queue.data) return <LoadingState label="Loading approvals…" />;
  if (queue.error && !queue.data) {
    return <ErrorState message={queue.error} onRetry={queue.reload} />;
  }
  const data: ApprovalsQueue | null = queue.data;
  if (!data) {
    return (
      <EmptyState
        icon="approvals"
        title="Nothing to review"
        message="No approvals were returned for this workspace."
      />
    );
  }

  const { pending, decided } = data;
  const effectiveActor = actor ?? data.actingAs;

  return (
    <>
      {queue.error && <InlineError message={queue.error} className="view-banner" />}
      <div className="toolbar">
        <div className="tabs" role="tablist" aria-label="Approval queues">
          <button
            type="button"
            role="tab"
            aria-selected={tab === "pending"}
            className={classNames("tab", tab === "pending" && "is-active")}
            onClick={() => setTab("pending")}
          >
            Pending <span className="tab-count">{pending.length}</span>
          </button>
          <button
            type="button"
            role="tab"
            aria-selected={tab === "decided"}
            className={classNames("tab", tab === "decided" && "is-active")}
            onClick={() => setTab("decided")}
          >
            Decided <span className="tab-count">{decided.length}</span>
          </button>
        </div>
        <label className="acting-as">
          <span className="field-label">Acting as</span>
          <input
            className="input mono"
            type="email"
            value={effectiveActor}
            spellCheck={false}
            onChange={event => setActor(event.target.value)}
            placeholder="you@acme.test"
            aria-label="Acting as email"
          />
        </label>
      </div>

      {actionError && <InlineError message={actionError} className="view-banner" />}

      {tab === "pending" ? (
        pending.length === 0 ? (
          <EmptyState
            icon="check"
            title="No pending approvals"
            message="No pending approvals - nothing is waiting on a human."
          />
        ) : (
          <div className="approval-list">
            {pending.map(approval => (
              <PendingCard
                key={approval.id}
                approval={approval}
                busy={busyId === approval.id}
                onDecide={action => void decide(approval, action)}
              />
            ))}
          </div>
        )
      ) : decided.length === 0 ? (
        <EmptyState
          icon="clock"
          title="No decided approvals"
          message="Decisions you make will appear here with who decided and when."
        />
      ) : (
        <div className="approval-list">
          {decided.map(approval => (
            <DecidedCard key={approval.id} approval={approval} />
          ))}
        </div>
      )}

      <Toast toast={toast} onDismiss={dismissToast} />
    </>
  );
}
