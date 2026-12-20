import { useState } from "react";
import type { ReactNode } from "react";
import { Card, DecisionBadge } from "../components/ui";
import type { ViewProps } from "../lib/types";

interface Step {
  n: string;
  title: string;
  text: string;
  code?: string;
}

const STEPS: Step[] = [
  {
    n: "01 / intercept",
    title: "Hold the call",
    text: "A CLI wrapper, a Claude Code hook or the MCP proxy catches the tool call before it executes.",
  },
  {
    n: "02 / evaluate",
    title: "Check the policy",
    text: "Deny list, then ask list, then allow list, then the default. This call matches:",
    code: "ask:bash(git push *)",
  },
  {
    n: "03 / decide",
    title: "Pause for a human",
    text: "The call is held and appears in Approvals. Someone clicks Allow once, Allow 1h or Deny — then the agent retries that exact call and it passes. No answer in 15 minutes means deny.",
  },
  {
    n: "04 / record",
    title: "Keep the receipt",
    text: "An event lands in the audit log with the decision, the rule and the approver. Prompt text is never stored.",
  },
];

interface Note {
  color: string;
  title: string;
  text: ReactNode;
}

const NOTES: Note[] = [
  {
    color: "var(--tg-deny)",
    title: "Deny wins over everything.",
    text: "If a call matches any deny rule it is blocked — even when an allow rule would also match.",
  },
  {
    color: "var(--tg-ask)",
    title: "Ask is the safety valve.",
    text: "Risky-but-legitimate moves (force push, migration files) pause for a human instead of being hard-blocked.",
  },
  {
    color: "var(--tg-allow)",
    title: "Rules are plain globs.",
    text: (
      <>
        <code>bash(npm *)</code> matches <code>npm test</code>; <code>write_file(.env*)</code> matches{" "}
        <code>.env.production</code>; <code>mcp(stripe:*)</code> blocks every Stripe tool.
      </>
    ),
  },
  {
    color: "var(--tg-accent)",
    title: "Unknown agent or no match?",
    text: (
      <>
        Falls back to <code>defaults.outcome</code> — deny in this policy.
      </>
    ),
  },
  {
    color: "var(--tg-accent)",
    title: "Each save is a version.",
    text: (
      <>
        The hash <code>cf28c41d9a5e</code> is stamped on every event, so an audit always knows which policy was in force.
      </>
    ),
  },
];

interface StatusCard {
  pill: "ok" | "wip";
  pillLabel: string;
  title: string;
  lede: string;
  items: string[];
}

const STATUS: StatusCard[] = [
  {
    pill: "ok",
    pillLabel: "✓ built · 73 tests pass",
    title: "1 · Core engine",
    lede: "Python 3.11, stdlib + PyYAML. The toolgate CLI.",
    items: [
      "init · policy validate · test · check · wrap · log · approve",
      "Deny → ask → allow → default evaluator; fail-closed on missing/broken policy",
      "Limits enforced first: paused · calls/day · spend (token estimate)",
      "JSONL audit log + event builder + token usage",
      "Exit codes: 0 allow · 10 ask · 13 deny",
    ],
  },
  {
    pill: "ok",
    pillLabel: "✓ built · demo passes 11/11",
    title: "2 · Local API",
    lede: "Stdlib HTTP + SQLite on 127.0.0.1:8787.",
    items: [
      "Events, ingest, agents, pause (kill switch)",
      "Policy get / put / versions / dry-run · impact numbers",
      "Approvals queue + decide → grants the exact call (approvals/check)",
      "Audit + CSV export · optional bearer-token auth (team mode)",
      "Seeded: 120 events, 20 approvals",
    ],
  },
  {
    pill: "ok",
    pillLabel: "✓ built · live on :8787",
    title: "3 · Dashboard",
    lede: "React + TypeScript — the views you are looking at.",
    items: [
      "Overview, Clear map, Agents, Policies, Approvals, Audit, Settings, How it works",
      "Reads and writes the live local API",
      "Falls back to demo fixtures when the API is off",
    ],
  },
];

function fallbackCopy(text: string): boolean {
  try {
    const area = document.createElement("textarea");
    area.value = text;
    area.style.position = "fixed";
    area.style.opacity = "0";
    document.body.appendChild(area);
    area.select();
    const ok = document.execCommand("copy");
    area.remove();
    return ok;
  } catch {
    return false;
  }
}

function Snippet({ code }: { code: string }) {
  const [copied, setCopied] = useState(false);
  const copy = () => {
    const done = () => {
      setCopied(true);
      window.setTimeout(() => setCopied(false), 1400);
    };
    const fallback = () => {
      if (fallbackCopy(code)) done();
    };
    if (navigator.clipboard && navigator.clipboard.writeText) {
      navigator.clipboard.writeText(code).then(done, fallback);
    } else {
      fallback();
    }
  };
  return (
    <div className="guide-snippet">
      <button type="button" className="guide-snippet-copy" onClick={copy}>
        {copied ? "Copied" : "Copy"}
      </button>
      <pre className="code-block guide-code">{code}</pre>
    </div>
  );
}

export function GuideView({ onNavigate }: ViewProps) {
  return (
    <div className="guide">
      <section className="guide-hero" aria-label="What Toolgate is">
        <div className="guide-kicker">How Toolgate works</div>
        <h2 className="guide-title">A gate for every tool your agents touch.</h2>
        <p className="guide-lede">
          Agents like Claude Code and OpenCode can run shell commands, edit your files and call MCP servers.
          Toolgate sits in front of those tools: it checks a small <strong>YAML policy</strong> before a call
          runs, pauses risky ones for a <strong>human OK</strong>, blocks the rest — and keeps a{" "}
          <strong>metadata-only receipt</strong> for every single call.
        </p>
        <div className="guide-chips">
          <span className="guide-chip">
            <i style={{ background: "var(--tg-allow)" }} />
            allow
          </span>
          <span className="guide-chip">
            <i style={{ background: "var(--tg-ask)" }} />
            ask a human
          </span>
          <span className="guide-chip">
            <i style={{ background: "var(--tg-deny)" }} />
            deny
          </span>
          <span className="guide-chip">
            <i style={{ background: "var(--tg-accent)" }} />
            prompts are never stored — metadata only
          </span>
          <span className="guide-chip">
            <i style={{ background: "var(--tg-accent)" }} />
            Claude Code · OpenCode · any MCP server
          </span>
        </div>
      </section>

      <div className="guide-flow" aria-label="How a tool call flows through Toolgate">
        <div className="guide-node">
          <div className="guide-node-label">1 · agent</div>
          <div className="guide-node-title">Wants to use a tool</div>
          <div className="guide-agents">
            <div className="guide-agent">
              claude-code <span>bash</span>
            </div>
            <div className="guide-agent">
              opencode <span>write_file</span>
            </div>
            <div className="guide-agent">
              support-agent <span>mcp:stripe</span>
            </div>
          </div>
          <p>Shell, file edits, searches, MCP servers — anything that could do damage.</p>
        </div>
        <div className="guide-arrow" aria-hidden="true">
          →
        </div>
        <div className="guide-node">
          <div className="guide-node-label">2 · the gate</div>
          <div className="guide-node-title">toolgate.policy.yaml</div>
          <pre className="code-block guide-code">
            <span className="g-c"># toolgate.policy.yaml</span>
            {"\n"}
            <span className="g-k">claude-code</span>
            {":\n  "}
            <span className="g-allow">allow</span>: [bash(npm *)]
            {"\n  "}
            <span className="g-ask">ask</span>:   [bash(git push *)]
            {"\n  "}
            <span className="g-deny">deny</span>:  [bash(rm -rf *)]
          </pre>
          <p>Checked locally, in milliseconds, before the tool executes.</p>
        </div>
        <div className="guide-arrow" aria-hidden="true">
          →
        </div>
        <div className="guide-node">
          <div className="guide-node-label">3 · decision</div>
          <div className="guide-node-title">Three ways out</div>
          <div className="guide-outcomes">
            <div className="guide-outcome">
              <DecisionBadge decision="allow" />
              <small>Runs immediately.</small>
            </div>
            <div className="guide-outcome">
              <DecisionBadge decision="ask" />
              <small>A person clicks Allow once, Allow 1h or Deny. No answer = deny.</small>
              <code>ask:bash(git push *)</code>
            </div>
            <div className="guide-outcome">
              <DecisionBadge decision="deny" />
              <small>Blocked on the spot. The agent gets the rule name back.</small>
            </div>
          </div>
        </div>
        <div className="guide-arrow" aria-hidden="true">
          →
        </div>
        <div className="guide-node">
          <div className="guide-node-label">4 · receipt</div>
          <div className="guide-node-title">Append-only audit log</div>
          <pre className="code-block guide-code">
            {"{\n  "}
            <span className="g-k">"agent"</span>: <span className="g-v">"claude-code"</span>,{"\n  "}
            <span className="g-k">"tool"</span>: <span className="g-v">"bash"</span>,{"\n  "}
            <span className="g-k">"decision"</span>: <span className="g-ask">"ask"</span>,{"\n  "}
            <span className="g-k">"rule"</span>: <span className="g-v">"ask:bash(git push *)"</span>,{"\n  "}
            <span className="g-k">"approver"</span>: <span className="g-v">"alice@acme.test"</span>
            {"\n}"}
          </pre>
          <p>Metadata only — no prompt text. Shipped to the dashboard for the audit trail.</p>
        </div>
      </div>

      <div className="guide-cols3">
        <Card className="guide-why">
          <div className="guide-num">01 — THE ACCESS</div>
          <h3>Agents act with real permissions</h3>
          <p>
            They run <code>bash</code>, rewrite files, push branches and call MCP tools with your credentials.
            One bad command or one poisoned instruction is all it takes.
          </p>
        </Card>
        <Card className="guide-why">
          <div className="guide-num">02 — THE BLIND SPOT</div>
          <h3>Logs tell you after</h3>
          <p>
            Observability tools record what happened. They don't stop <code>rm -rf</code>, block a push, or
            wait for a human before an agent touches production.
          </p>
        </Card>
        <Card className="guide-why">
          <div className="guide-num">03 — THE PROOF</div>
          <h3>Auditors want evidence</h3>
          <p>
            "We have traces" doesn't answer who approved what, under which policy version. Toolgate exports
            exactly that, as a CSV.
          </p>
        </Card>
      </div>

      <Card
        title="One call, step by step"
        subtitle="Claude Code asks to run git push --force origin main"
        icon="bolt"
      >
        <ol className="guide-steps">
          {STEPS.map(step => (
            <li key={step.n} className="guide-step">
              <div className="n">{step.n}</div>
              <h4>{step.title}</h4>
              <p>
                {step.text} {step.code && <code>{step.code}</code>}
              </p>
            </li>
          ))}
        </ol>
        <div className="guide-example">
          <div className="guide-example-head">
            <DecisionBadge decision="ask" />
            <span className="guide-cmd">claude-code › bash › git push --force origin main</span>
            <span>waiting on a human · expires in 14:32</span>
          </div>
          <pre className="code-block guide-code">
            {"{\n  "}
            <span className="g-k">"id"</span>: <span className="g-v">"evt_9f3a2c1b7d10"</span>,{"  "}
            <span className="g-k">"agent"</span>: <span className="g-v">"claude-code"</span>,{"  "}
            <span className="g-k">"tool"</span>: <span className="g-v">"bash"</span>,{"\n  "}
            <span className="g-k">"args_preview"</span>: <span className="g-v">"git push --force origin main"</span>,{"\n  "}
            <span className="g-k">"decision"</span>: <span className="g-ask">"ask"</span>,{"  "}
            <span className="g-k">"rule"</span>: <span className="g-v">"ask:bash(git push *)"</span>,{"  "}
            <span className="g-k">"policy_version"</span>: <span className="g-v">"cf28c41d9a5e"</span>,{"\n  "}
            <span className="g-k">"approval_status"</span>: <span className="g-allow">"approved"</span>,{"  "}
            <span className="g-k">"approver"</span>: <span className="g-v">"alice@acme.test"</span>
            {"\n}"}
          </pre>
        </div>
      </Card>

      <div className="guide-split">
        <Card
          title="Your policy is one readable file"
          subtitle="toolgate.policy.yaml — lives in your repo, versioned like code"
          icon="policies"
        >
          <pre className="code-block guide-code guide-policy-code">
            <span className="g-c"># toolgate.policy.yaml</span>
            {"\n"}
            <span className="g-k">schema_version</span>: <span className="g-v">1</span>
            {"\n"}
            <span className="g-k">workspace</span>: <span className="g-v">acme</span>
            {"\n"}
            <span className="g-k">defaults</span>:{"\n  "}
            <span className="g-k">outcome</span>: <span className="g-deny">deny</span>
            {"            "}
            <span className="g-c"># nothing listed = blocked</span>
            {"\n  "}
            <span className="g-k">outage</span>: <span className="g-v">fail_closed</span>
            {"      "}
            <span className="g-c"># gate unreachable = block</span>
            {"\n  "}
            <span className="g-k">approval_timeout_minutes</span>: <span className="g-v">15</span>
            {"\n\n"}
            <span className="g-k">agents</span>:{"\n  "}
            <span className="g-k">claude-code</span>:{"\n    "}
            <span className="g-allow">allow</span>: [read_file, search, bash(git status), bash(npm *)]{"\n    "}
            <span className="g-ask">ask</span>:   [bash(git push *), write_file(migrations/*)]{"\n    "}
            <span className="g-deny">deny</span>:  [bash(rm -rf *), bash(curl *), write_file(.env*)]{"\n    "}
            <span className="g-k">limits</span>: {"{max_calls_per_day: 5000, max_spend_usd: 50}"}
            {"\n  "}
            <span className="g-k">support-agent</span>:{"\n    "}
            <span className="g-allow">allow</span>: [mcp(zendesk:ticket.read), mcp(zendesk:ticket.update)]
            {"\n    "}
            <span className="g-deny">deny</span>:  [mcp(stripe:*), mcp(postgres:*)]
          </pre>
        </Card>

        <Card title="What the rules mean" icon="info">
          <div className="guide-notes">
            {NOTES.map(note => (
              <div key={note.title} className="guide-note">
                <span className="dot" style={{ background: note.color }} />
                <div>
                  <b>{note.title}</b>
                  <span>{note.text}</span>
                </div>
              </div>
            ))}
          </div>
        </Card>
      </div>

      <Card title="What's real today" subtitle="Three layers — and how far each one is" icon="shield">
        <div className="guide-cols3 guide-status">
          {STATUS.map(card => (
            <div key={card.title} className="guide-status-card">
              <span className={`guide-pill ${card.pill}`}>{card.pillLabel}</span>
              <h3>{card.title}</h3>
              <p>{card.lede}</p>
              <ul>
                {card.items.map(item => (
                  <li key={item}>{item}</li>
                ))}
              </ul>
            </div>
          ))}
        </div>
      </Card>

      <Card
        title="Install & connect"
        subtitle="Three commands on a laptop — the full guide ships as CLIENT-INSTALL.md"
        icon="download"
      >
        <div className="guide-install-grid">
          <div className="guide-install-step">
            <div className="n">01 / unpack &amp; start</div>
            <h4>Run it locally</h4>
            <Snippet
              code={`shasum -a 256 -c toolgate-0.2.0.tar.gz.sha256
tar -xzf toolgate-0.2.0.tar.gz -C ~/Applications
cd ~/Applications/toolgate && ./start.sh`}
            />
            <p>Opens http://127.0.0.1:8787. First run seeds demo data.</p>
          </div>
          <div className="guide-install-step">
            <div className="n">02 / connect claude code</div>
            <h4>Gate every tool call</h4>
            <Snippet
              code={`cp server/seed_policy.yaml ./toolgate.policy.yaml
./toolgate hook install --scope project \\
  --file ./toolgate.policy.yaml
./toolgate hook status`}
            />
            <p>Merges into .claude/settings.json with a backup. Restart Claude Code.</p>
          </div>
          <div className="guide-install-step">
            <div className="n">03 / clean or demo</div>
            <h4>Pick your mode</h4>
            <Snippet
              code={`TOOLGATE_DEMO=0 ./start.sh   # empty DB
python3 server/seed.py       # reset demo data`}
            />
            <p>Clean mode for real work; demo mode for a first look.</p>
          </div>
        </div>
        <p className="guide-install-meta">
          Needs macOS or Linux · Python 3.10+ with PyYAML · localhost:8787 only · full guide: CLIENT-INSTALL.md
        </p>
      </Card>

      <div className="guide-cta">
        <button type="button" className="btn btn-primary" onClick={() => onNavigate("approvals")}>
          Review pending approvals
        </button>
        <button type="button" className="btn btn-ghost" onClick={() => onNavigate("policies")}>
          Open the policy editor
        </button>
        <button type="button" className="btn btn-ghost" onClick={() => onNavigate("audit")}>
          Open the audit log
        </button>
        <button type="button" className="btn btn-ghost" onClick={() => onNavigate("map")}>
          See the before/after numbers
        </button>
      </div>
    </div>
  );
}
