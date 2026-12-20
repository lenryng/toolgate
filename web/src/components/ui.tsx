import type { ReactNode } from "react";
import { classNames } from "../lib/format";
import type { ToastMessage } from "../lib/hooks";
import type { Decision } from "../lib/types";

export type IconName =
  | "overview"
  | "agents"
  | "policies"
  | "approvals"
  | "audit"
  | "settings"
  | "pause"
  | "play"
  | "check"
  | "x"
  | "alert"
  | "clock"
  | "download"
  | "refresh"
  | "search"
  | "chevronRight"
  | "chevronDown"
  | "lock"
  | "shield"
  | "key"
  | "gate"
  | "bolt"
  | "copy"
  | "info"
  | "workspace";

const ICONS: Record<IconName, ReactNode> = {
  overview: (
    <>
      <rect x="2.5" y="2.5" width="4.6" height="4.6" rx="1.2" />
      <rect x="8.9" y="2.5" width="4.6" height="4.6" rx="1.2" />
      <rect x="2.5" y="8.9" width="4.6" height="4.6" rx="1.2" />
      <rect x="8.9" y="8.9" width="4.6" height="4.6" rx="1.2" />
    </>
  ),
  agents: (
    <>
      <rect x="4.6" y="4.6" width="6.8" height="6.8" rx="1.6" />
      <path d="M6.6 1.9v2.7M9.4 1.9v2.7M6.6 11.4v2.7M9.4 11.4v2.7M1.9 6.6h2.7M1.9 9.4h2.7M11.4 6.6h2.7M11.4 9.4h2.7" />
    </>
  ),
  policies: (
    <>
      <path d="M8 1.8 13 3.6v4.1c0 3-2.1 5.2-5 6.5-2.9-1.3-5-3.5-5-6.5V3.6L8 1.8Z" />
      <path d="M5.8 8.1 7.4 9.7 10.4 6.4" />
    </>
  ),
  approvals: (
    <>
      <path d="M2.5 9.2V4.2a1.7 1.7 0 0 1 1.7-1.7h7.6a1.7 1.7 0 0 1 1.7 1.7v5" />
      <path d="M2.5 9.2h3.2l.9 1.9h2.8l.9-1.9h3.2v2.6a1.7 1.7 0 0 1-1.7 1.7H4.2a1.7 1.7 0 0 1-1.7-1.7V9.2Z" />
    </>
  ),
  audit: (
    <>
      <path d="M2.5 4.2h11M2.5 8h11M2.5 11.8h6.4" />
      <circle cx="12.1" cy="11.8" r="1.5" />
    </>
  ),
  settings: (
    <>
      <path d="M2.5 4.5h11M2.5 8h11M2.5 11.5h11" />
      <circle cx="5.4" cy="4.5" r="1.6" fill="var(--tg-panel)" />
      <circle cx="10.3" cy="8" r="1.6" fill="var(--tg-panel)" />
      <circle cx="6.6" cy="11.5" r="1.6" fill="var(--tg-panel)" />
    </>
  ),
  pause: (
    <>
      <rect x="4.1" y="3" width="2.8" height="10" rx="1" fill="currentColor" stroke="none" />
      <rect x="9.1" y="3" width="2.8" height="10" rx="1" fill="currentColor" stroke="none" />
    </>
  ),
  play: <path d="M5 3.2 12.2 8 5 12.8Z" fill="currentColor" stroke="none" />,
  check: <path d="M3 8.4 6.3 11.7 13 4.6" />,
  x: <path d="M3.6 3.6 12.4 12.4M12.4 3.6 3.6 12.4" />,
  alert: (
    <>
      <path d="M8 2.4 14 12.8H2L8 2.4Z" />
      <path d="M8 6.4v3.2M8 11.3v.2" />
    </>
  ),
  clock: (
    <>
      <circle cx="8" cy="8" r="5.6" />
      <path d="M8 4.9V8l2.2 1.4" />
    </>
  ),
  download: <path d="M8 2.5v7.6M4.8 7.2 8 10.4l3.2-3.2M2.8 13.2h10.4" />,
  refresh: (
    <>
      <path d="M12.8 8A4.8 4.8 0 1 1 8 3.2c1.4 0 2.6.6 3.5 1.5" />
      <path d="M11.9 2.2v2.7H9.2" />
    </>
  ),
  search: (
    <>
      <circle cx="7" cy="7" r="4.2" />
      <path d="M10.1 10.1 13.8 13.8" />
    </>
  ),
  chevronRight: <path d="M6 3.5 10.5 8 6 12.5" />,
  chevronDown: <path d="M3.5 6 8 10.5 12.5 6" />,
  lock: (
    <>
      <rect x="3.2" y="7" width="9.6" height="6.6" rx="1.6" />
      <path d="M5.4 7V5.2a2.6 2.6 0 0 1 5.2 0V7" />
    </>
  ),
  shield: <path d="M8 1.8 13 3.6v4.1c0 3-2.1 5.2-5 6.5-2.9-1.3-5-3.5-5-6.5V3.6L8 1.8Z" />,
  key: (
    <>
      <circle cx="5.4" cy="10.6" r="2.6" />
      <path d="M7.4 8.8 13 3.2M10.6 5.6l1.8 1.8" />
    </>
  ),
  gate: <path d="M3 13.5V4.4L8 2l5 2.4v9.1M5.8 13.5V8.7h4.4v4.8" />,
  bolt: <path d="M9.2 1.8 3.6 8.8h3.6l-.8 5.4 5.9-7.4H8.6l.6-5Z" />,
  copy: (
    <>
      <rect x="5.4" y="5.4" width="7.8" height="7.8" rx="1.6" />
      <path d="M10.6 5.4V4.2a1.4 1.4 0 0 0-1.4-1.4H4.2a1.4 1.4 0 0 0-1.4 1.4v5a1.4 1.4 0 0 0 1.4 1.4h1.2" />
    </>
  ),
  info: (
    <>
      <circle cx="8" cy="8" r="5.6" />
      <path d="M8 7.2v3.4M8 5v.2" />
    </>
  ),
  workspace: (
    <>
      <path d="M8 1.9 13.4 4.8v6.4L8 14.1 2.6 11.2V4.8L8 1.9Z" />
      <path d="M2.8 4.9 8 7.7l5.2-2.8M8 7.7v6.2" />
    </>
  ),
};

export function Icon({
  name,
  size = 16,
  className,
}: {
  name: IconName;
  size?: number;
  className?: string;
}) {
  return (
    <svg
      className={className}
      width={size}
      height={size}
      viewBox="0 0 16 16"
      fill="none"
      stroke="currentColor"
      strokeWidth={1.6}
      strokeLinecap="round"
      strokeLinejoin="round"
      aria-hidden="true"
      focusable="false"
    >
      {ICONS[name]}
    </svg>
  );
}

export type BadgeTone = "allow" | "ask" | "deny" | "accent" | "neutral";

export function Badge({
  tone = "neutral",
  children,
  className,
  title,
}: {
  tone?: BadgeTone;
  children: ReactNode;
  className?: string;
  title?: string;
}) {
  return (
    <span className={classNames("badge", `badge-${tone}`, className)} title={title}>
      {children}
    </span>
  );
}

export function DecisionBadge({ decision }: { decision: Decision }) {
  return <Badge tone={decision}>{decision}</Badge>;
}

export function Card({
  title,
  subtitle,
  icon,
  action,
  children,
  className,
  bodyClassName,
}: {
  title?: string;
  subtitle?: string;
  icon?: IconName;
  action?: ReactNode;
  children: ReactNode;
  className?: string;
  bodyClassName?: string;
}) {
  return (
    <section className={classNames("card", className)}>
      {(title || action) && (
        <header className="card-head">
          <div className="card-heading">
            {title && (
              <h2 className="card-title">
                {icon && <Icon name={icon} className="card-title-icon" />}
                {title}
              </h2>
            )}
            {subtitle && <p className="card-sub">{subtitle}</p>}
          </div>
          {action && <div className="card-action">{action}</div>}
        </header>
      )}
      <div className={classNames("card-body", bodyClassName)}>{children}</div>
    </section>
  );
}

export function LoadingState({ label = "Loading…" }: { label?: string }) {
  return (
    <div className="state-box" role="status" aria-live="polite">
      <span className="spinner" aria-hidden="true" />
      <p className="state-text">{label}</p>
      <div className="skeleton-lines" aria-hidden="true">
        <span />
        <span />
        <span />
      </div>
    </div>
  );
}

export function ErrorState({ message, onRetry }: { message: string; onRetry: () => void }) {
  return (
    <div className="state-box state-error" role="alert">
      <span className="state-icon">
        <Icon name="alert" size={18} />
      </span>
      <p className="state-title">Something went wrong</p>
      <p className="state-text">{message}</p>
      <button type="button" className="btn btn-ghost btn-sm" onClick={onRetry}>
        <Icon name="refresh" size={14} />
        Try again
      </button>
    </div>
  );
}

export function InlineError({ message, className }: { message: string; className?: string }) {
  return (
    <div className={classNames("inline-error", className)} role="alert">
      <Icon name="alert" size={15} />
      <span>{message}</span>
    </div>
  );
}

export function EmptyState({
  icon = "info",
  title,
  message,
  action,
}: {
  icon?: IconName;
  title: string;
  message: string;
  action?: ReactNode;
}) {
  return (
    <div className="state-box">
      <span className="state-icon state-icon-muted">
        <Icon name={icon} size={18} />
      </span>
      <p className="state-title">{title}</p>
      <p className="state-text">{message}</p>
      {action && <div className="state-action">{action}</div>}
    </div>
  );
}

export function Toast({ toast, onDismiss }: { toast: ToastMessage | null; onDismiss: () => void }) {
  if (!toast) return null;
  return (
    <div className={classNames("toast", `toast-${toast.tone}`)} role="status" aria-live="polite">
      <span className="toast-icon">
        <Icon name={toast.tone === "ok" ? "check" : "alert"} size={15} />
      </span>
      <span className="toast-text">{toast.message}</span>
      <button type="button" className="toast-close" onClick={onDismiss} aria-label="Dismiss notification">
        <Icon name="x" size={14} />
      </button>
    </div>
  );
}

export function PauseButton({
  paused,
  busy,
  onToggle,
  className,
}: {
  paused: boolean;
  busy?: boolean;
  onToggle: () => void;
  className?: string;
}) {
  return (
    <button
      type="button"
      className={classNames("btn btn-sm kill-switch", paused ? "kill-resume" : "kill-pause", className)}
      onClick={onToggle}
      disabled={busy}
      aria-pressed={paused}
      title={paused ? "Resume this agent" : "Pause every tool call from this agent"}
    >
      <Icon name={paused ? "play" : "pause"} size={13} />
      {busy ? "Saving…" : paused ? "Resume" : "Pause"}
    </button>
  );
}

export function ProgressBar({
  value,
  max,
  tone = "accent",
}: {
  value: number;
  max: number;
  tone?: "accent" | "allow" | "ask" | "deny";
}) {
  const percent = max > 0 ? Math.min(100, Math.max(0, Math.round((value / max) * 100))) : 0;
  return (
    <div className="progress" role="progressbar" aria-valuemin={0} aria-valuemax={max} aria-valuenow={value}>
      <span className={classNames("progress-fill", `progress-${tone}`)} style={{ width: `${percent}%` }} />
    </div>
  );
}
