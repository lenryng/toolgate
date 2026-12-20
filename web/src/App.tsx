import { useCallback, useState } from "react";
import { Icon } from "./components/ui";
import type { IconName } from "./components/ui";
import { getOverview } from "./lib/data";
import { classNames } from "./lib/format";
import { useAsync } from "./lib/hooks";
import type { ViewId, ViewProps } from "./lib/types";
import { AgentsView } from "./views/Agents";
import { ApprovalsView } from "./views/Approvals";
import { AuditView } from "./views/Audit";
import { GuideView } from "./views/Guide";
import { MapView } from "./views/Map";
import { OverviewView } from "./views/Overview";
import { PoliciesView } from "./views/Policies";
import { SettingsView } from "./views/Settings";

interface NavItem {
  id: ViewId;
  label: string;
  icon: IconName;
}

const NAV_ITEMS: NavItem[] = [
  { id: "overview", label: "Overview", icon: "overview" },
  { id: "map", label: "Clear map", icon: "gate" },
  { id: "agents", label: "Agents", icon: "agents" },
  { id: "policies", label: "Policies", icon: "policies" },
  { id: "approvals", label: "Approvals", icon: "approvals" },
  { id: "audit", label: "Audit", icon: "audit" },
  { id: "settings", label: "Settings", icon: "settings" },
  { id: "guide", label: "How it works", icon: "info" },
];

const VIEW_TITLES: Record<ViewId, string> = {
  overview: "Overview",
  map: "Clear map",
  agents: "Agents",
  policies: "Policies",
  approvals: "Approvals",
  audit: "Audit",
  settings: "Settings",
  guide: "How it works",
};

export default function App() {
  const [view, setView] = useState<ViewId>("overview");
  const [agentTarget, setAgentTarget] = useState<string | null>(null);
  const [dataVersion, setDataVersion] = useState(0);
  const shell = useAsync(() => getOverview(), [dataVersion]);

  const onDataChanged = useCallback(() => {
    setDataVersion(value => value + 1);
  }, []);

  const handleNavigate = useCallback((next: ViewId, target?: { agentId?: string }) => {
    setAgentTarget(target?.agentId ?? null);
    setView(next);
    window.scrollTo({ top: 0 });
  }, []);

  const pendingCount = shell.data?.totals.pendingApprovals ?? 0;
  const policyLabel = shell.data?.policyLabel ?? null;
  const isLive = shell.data?.mode === "live";
  const viewProps: ViewProps = { dataVersion, onDataChanged, onNavigate: handleNavigate };

  return (
    <div className="app">
      <aside className="sidebar">
        <div className="sidebar-top">
          <div className="brand">
            <span className="brand-mark" aria-hidden="true">
              <span className="brand-bars">
                <i />
                <i />
                <i />
              </span>
            </span>
            <span className="brand-name">Toolgate</span>
          </div>
          <button
            type="button"
            className="workspace"
            onClick={() => handleNavigate("settings")}
            title="Workspace settings"
          >
            <span className="workspace-avatar" aria-hidden="true">
              a
            </span>
            <span className="workspace-text">
              <span className="workspace-label mono">acme</span>
              <span className="workspace-sub">workspace</span>
            </span>
            <Icon name="chevronRight" size={13} className="workspace-chev" />
          </button>
        </div>
        <nav className="nav" aria-label="Primary">
          {NAV_ITEMS.map(item => (
            <button
              key={item.id}
              type="button"
              className={classNames("nav-item", view === item.id && "is-active")}
              aria-current={view === item.id ? "page" : undefined}
              onClick={() => handleNavigate(item.id)}
            >
              <Icon name={item.icon} />
              <span className="nav-label">{item.label}</span>
              {item.id === "approvals" && pendingCount > 0 && (
                <span className="nav-count" title={`${pendingCount} pending approvals`}>
                  {pendingCount}
                </span>
              )}
            </button>
          ))}
        </nav>
        <div className="sidebar-foot">
          <button
            type="button"
            className="policy-pill"
            onClick={() => handleNavigate("policies")}
            title="Open the policy editor"
          >
            <span className="policy-pill-dot" aria-hidden="true" />
            <span className="policy-pill-text mono">
              {policyLabel ? `Policy ${policyLabel}` : "Policy —"}
            </span>
          </button>
        </div>
      </aside>
      <div className="main">
        <header className="topbar">
          <h1 className="topbar-title">{VIEW_TITLES[view]}</h1>
          <span
            className={classNames("demo-pill", isLive && "is-live")}
            title={
              isLive
                ? "Live data from the local Toolgate API (127.0.0.1:8787)."
                : "All numbers come from local fixture data."
            }
          >
            <span className="demo-dot" aria-hidden="true" />
            {isLive ? "Live" : "Demo data"}
          </span>
        </header>
        <main className="content">
          {view === "overview" && <OverviewView {...viewProps} />}
          {view === "map" && <MapView {...viewProps} />}
          {view === "agents" && <AgentsView {...viewProps} initialAgentId={agentTarget} />}
          {view === "policies" && <PoliciesView {...viewProps} />}
          {view === "approvals" && <ApprovalsView {...viewProps} />}
          {view === "audit" && <AuditView {...viewProps} />}
          {view === "settings" && <SettingsView {...viewProps} />}
          {view === "guide" && <GuideView {...viewProps} />}
        </main>
      </div>
    </div>
  );
}
