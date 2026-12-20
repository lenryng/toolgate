import { DecisionBadge } from "../components/ui";
import { getImpact } from "../lib/data";
import { useAsync } from "../lib/hooks";
import type { ViewProps } from "../lib/types";

function ImpactBand() {
  const impact = useAsync(() => getImpact(), []);
  if (impact.loading && !impact.data) {
    return (
      <section className="impact-band" aria-label="Before and after Toolgate">
        <div className="impact-sub">Loading before/after numbers…</div>
      </section>
    );
  }
  if (!impact.data) return null;
  const { claims, mode } = impact.data;
  return (
    <section className="impact-band" aria-label="Before and after Toolgate">
      <div>
        <div className="impact-kicker">Before → after</div>
        <div className="impact-sub">
          What changes when the gate is in the path · GET /api/impact ·{" "}
          {mode === "live" ? "measured on this workspace" : "demo fixtures"}
        </div>
      </div>
      <div className="impact-grid">
        {claims.map(claim => (
          <div key={claim.id} className="impact-item">
            <div className="impact-label">{claim.label}</div>
            <div className="impact-pair">
              <span className="impact-before">{claim.before}</span>
              <span className="impact-arrow" aria-hidden="true">→</span>
              <span className="impact-after">{claim.after}</span>
            </div>
            <div className="impact-note">{claim.note}</div>
          </div>
        ))}
      </div>
    </section>
  );
}

export function MapView({ onNavigate }: ViewProps) {
  return (
    <div className="map-page">
      <section className="map-card" aria-label="Toolgate clear map">
        <div className="map-head">
          <div className="map-kicker">Clear map</div>
          <h2 className="map-title">What Toolgate is, in one picture.</h2>
          <p className="map-sub">
            One gate between your agents and the tools they use. It decides before a tool runs —
            allow, ask a human, or deny — and every call leaves a metadata-only receipt.
          </p>
        </div>

        <div className="map-tree">
          <div className="map-node is-team">
            <div className="map-node-title">You / your team</div>
            <div className="map-node-sub">Write toolgate.policy.yaml · approve risky calls · read the audit</div>
          </div>

          <div className="map-link" />

          <div className="map-branch is-merge">
            <div className="map-node is-agent">claude-code</div>
            <div className="map-node is-agent">opencode</div>
            <div className="map-node is-agent">mcp agents</div>
          </div>

          <div className="map-link is-short" />
          <div className="map-flowlabel">
            wants to use a tool · bash · write_file · mcp:stripe
          </div>
          <div className="map-link is-short" />

          <div className="map-node is-gate">
            <div className="map-node-kicker">The gate</div>
            <div className="map-node-title">Toolgate</div>
            <div className="map-node-sub">
              toolgate.policy.yaml → allow · ask · deny — per agent, in milliseconds
            </div>
          </div>

          <div className="map-link" />

          <div className="map-branch is-merge">
            <div className="map-node map-outcome is-allow">
              <span className="map-outcome-decision">ALLOW</span>
              <span className="map-node-sub">runs immediately</span>
            </div>
            <div className="map-node map-outcome is-ask">
              <span className="map-outcome-decision">ASK</span>
              <span className="map-node-sub">waits for a human</span>
            </div>
            <div className="map-node map-outcome is-deny">
              <span className="map-outcome-decision">DENY</span>
              <span className="map-node-sub">blocked · rule returned</span>
            </div>
          </div>

          <div className="map-link is-short" />
          <div className="map-flowlabel">only allowed calls reach the tool</div>
          <div className="map-link is-short" />

          <div className="map-branch is-merge">
            <div className="map-node is-tool">Shell</div>
            <div className="map-node is-tool">Files</div>
            <div className="map-node is-tool">MCP servers &amp; APIs</div>
          </div>

          <div className="map-link" />

          <div className="map-node is-audit">
            <div className="map-node-title">Audit log → dashboard</div>
            <div className="map-node-sub">
              metadata-only receipt: agent · tool · decision · rule · policy version · approver
            </div>
          </div>
        </div>

        <p className="map-caption">Independent agents · one policy · every decision has a receipt</p>
      </section>

      <ImpactBand />

      <div className="map-legend">
        <span>
          <DecisionBadge decision="allow" />
          <em>the call runs, and is recorded</em>
        </span>
        <span>
          <DecisionBadge decision="ask" />
          <em>paused until a person clicks Allow or Deny</em>
        </span>
        <span>
          <DecisionBadge decision="deny" />
          <em>blocked before it executes, rule name returned</em>
        </span>
      </div>

      <div className="map-cta">
        <button type="button" className="btn btn-primary" onClick={() => onNavigate("approvals")}>
          Review pending approvals
        </button>
        <button type="button" className="btn btn-ghost" onClick={() => onNavigate("policies")}>
          Open the policy editor
        </button>
        <button type="button" className="btn btn-ghost" onClick={() => onNavigate("audit")}>
          Open the audit log
        </button>
        <button type="button" className="btn btn-ghost" onClick={() => onNavigate("guide")}>
          Read the longer walkthrough
        </button>
      </div>
    </div>
  );
}
