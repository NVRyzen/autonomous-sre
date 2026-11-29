import { useMemo, useState } from "react";
import { api } from "../api";
import { label, pct, usePolling } from "../hooks";
import type { Evidence, Hypothesis } from "../types";
import { ActionCard } from "./ActionCard";
import { ConfidenceBar, SeverityBadge, SourceTag, StatusBadge } from "./Badges";

const SOURCES = ["all", "metrics", "logs", "traces", "deployments"] as const;

export function IncidentDetail({ id, onBack }: { id: string; onBack: () => void }) {
  const [investigating, setInvestigating] = useState(true);
  const { data, error, reload } = usePolling(
    async () => {
      const d = await api.incident(id);
      setInvestigating(d.status === "investigating");
      return d;
    },
    1000,
    investigating,
  );

  if (error && !data) return <div className="empty error">{error}</div>;
  if (!data) return <div className="empty muted">Loading…</div>;

  const r = data.report;
  return (
    <div className="detail">
      <button className="btn btn-ghost back" onClick={onBack}>
        ← Incidents
      </button>

      <header className="detail-head">
        <div className="detail-badges">
          {r && <SeverityBadge severity={r.alert.severity} />}
          <StatusBadge status={data.status} />
          <span className="mono muted small">{data.incident_id}</span>
        </div>
        <h1>{r?.alert.title ?? "Investigating…"}</h1>
        {r && (
          <p className="muted">
            <span className="mono">{r.alert.service}</span> · investigated in{" "}
            {r.investigation_seconds.toFixed(2)}s · {r.evidence.length} pieces of evidence
          </p>
        )}
      </header>

      {data.status === "investigating" && (
        <div className="card investigating">
          <span className="pulse" aria-hidden /> Agents are collecting metrics, logs, traces and
          deployment history…
        </div>
      )}
      {data.status === "failed" && <div className="card error">Investigation failed: {data.error}</div>}

      {r && (
        <>
          <RootCause h={r.root_cause} summary={r.summary} />

          <div className="grid-2">
            <section className="card">
              <h2>Remediation</h2>
              {data.actions.length === 0 ? (
                <p className="muted">No actions proposed.</p>
              ) : (
                <div className="stack">
                  {data.actions.map((a) => (
                    <ActionCard key={a.id} incidentId={id} action={a} onChanged={reload} />
                  ))}
                </div>
              )}
            </section>
            <Hypotheses list={r.ranked_hypotheses} />
          </div>

          <EvidenceTable evidence={r.evidence} />

          <div className="grid-2">
            <section className="card">
              <h2>Related incidents & runbooks</h2>
              {r.related_knowledge.length === 0 && <p className="muted">No matches.</p>}
              <ul className="knowledge">
                {r.related_knowledge.map((k) => (
                  <li key={k.doc_id}>
                    <details>
                      <summary>
                        <span className={`tag doc-${k.doc_type}`}>{k.doc_type}</span>
                        <span className="k-title">{k.title}</span>
                        <span className="mono muted small">{k.score.toFixed(2)}</span>
                      </summary>
                      <pre className="excerpt">{k.excerpt}</pre>
                    </details>
                  </li>
                ))}
              </ul>
            </section>
            <section className="card">
              <h2>Investigation timeline</h2>
              <ol className="timeline">
                {r.timeline.map((line, i) => {
                  const m = line.match(/^\+\s*([\d.]+)s\s+(\w+)(\[[^\]]*\])?:\s*(.*)$/);
                  return m ? (
                    <li key={i}>
                      <span className="mono muted t-time">{m[1]}s</span>
                      <span className="t-stage">
                        {m[2]}
                        {m[3] && <span className="muted small"> {m[3]}</span>}
                      </span>
                      <span className="t-msg">{m[4]}</span>
                    </li>
                  ) : (
                    <li key={i}>{line}</li>
                  );
                })}
              </ol>
            </section>
          </div>

          <div className="footer-actions">
            <button className="btn" onClick={() => downloadReport(id)}>
              Download report (.md)
            </button>
          </div>
        </>
      )}
    </div>
  );
}

function RootCause({ h, summary }: { h: Hypothesis | null; summary: string }) {
  if (!h) {
    return (
      <section className="card rc">
        <h2>Root cause</h2>
        <p>{summary}</p>
      </section>
    );
  }
  return (
    <section className="card rc">
      <div className="rc-head">
        <div>
          <div className="eyebrow">Most likely root cause</div>
          <div className="rc-title">
            <span className="mono">{h.service}</span> · {label(h.category)}
          </div>
          <p className="muted">{h.cause}</p>
        </div>
        <div className="rc-conf">
          <div className="rc-num">{pct(h.confidence)}</div>
          <div className="muted small">confidence</div>
        </div>
      </div>
      <ConfidenceBar value={h.confidence} strong />
      <div className="grid-2 tight">
        <div>
          <h3>Supporting evidence</h3>
          <ul className="bullets ok">
            {h.supporting_evidence.map((s, i) => (
              <li key={i}>{s}</li>
            ))}
          </ul>
        </div>
        <div>
          <h3>Contradicting evidence</h3>
          {h.contradicting_evidence.length === 0 ? (
            <p className="muted small">None found during verification.</p>
          ) : (
            <ul className="bullets bad">
              {h.contradicting_evidence.map((s, i) => (
                <li key={i}>{s}</li>
              ))}
            </ul>
          )}
        </div>
      </div>
    </section>
  );
}

function Hypotheses({ list }: { list: Hypothesis[] }) {
  return (
    <section className="card">
      <h2>Ranked hypotheses</h2>
      <ol className="hyps">
        {list.map((h, i) => (
          <li key={`${h.service}-${h.category}`} className={i === 0 ? "top" : ""}>
            <div className="hyp-line">
              <span className="hyp-rank">{i + 1}</span>
              <span className="hyp-name">
                <span className="mono">{h.service}</span>{" "}
                <span className="muted">{label(h.category)}</span>
              </span>
              <span className="mono small">{pct(h.confidence)}</span>
            </div>
            <ConfidenceBar value={h.confidence} />
          </li>
        ))}
      </ol>
    </section>
  );
}

function EvidenceTable({ evidence }: { evidence: Evidence[] }) {
  const [filter, setFilter] = useState<(typeof SOURCES)[number]>("all");
  const counts = useMemo(() => {
    const c: Record<string, number> = { all: evidence.length };
    for (const e of evidence) c[e.source] = (c[e.source] ?? 0) + 1;
    return c;
  }, [evidence]);
  const rows = [...evidence]
    .filter((e) => filter === "all" || e.source === filter)
    .sort((a, b) => b.weight - a.weight);

  return (
    <section className="card">
      <div className="card-head">
        <h2>Evidence</h2>
        <div className="chips" role="tablist">
          {SOURCES.map((s) => (
            <button
              key={s}
              role="tab"
              aria-selected={filter === s}
              className={`chip ${filter === s ? "on" : ""}`}
              onClick={() => setFilter(s)}
            >
              {s} <span className="muted">{counts[s] ?? 0}</span>
            </button>
          ))}
        </div>
      </div>
      <div className="table-wrap">
        <table className="evidence">
          <thead>
            <tr>
              <th>Source</th>
              <th>Service</th>
              <th>Signal</th>
              <th>Observation</th>
              <th className="num">Weight</th>
            </tr>
          </thead>
          <tbody>
            {rows.map((e, i) => (
              <tr key={i}>
                <td>
                  <SourceTag source={e.source} />
                </td>
                <td className="mono">{e.service}</td>
                <td className="mono small">{e.signal}</td>
                <td>{e.summary}</td>
                <td className="num mono">{e.weight.toFixed(2)}</td>
              </tr>
            ))}
          </tbody>
        </table>
      </div>
    </section>
  );
}

async function downloadReport(id: string) {
  const md = await api.reportMarkdown(id);
  const url = URL.createObjectURL(new Blob([md], { type: "text/markdown" }));
  const a = document.createElement("a");
  a.href = url;
  a.download = `${id}.md`;
  a.click();
  URL.revokeObjectURL(url);
}
