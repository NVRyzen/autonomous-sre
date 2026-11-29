import type { IncidentSummary } from "../types";
import { pct, timeAgo } from "../hooks";
import { SeverityBadge, StatusBadge } from "./Badges";

interface Props {
  incidents: IncidentSummary[] | null;
  error: string | null;
  selected?: string;
  onSelect: (id: string) => void;
  onNew: () => void;
}

export function IncidentList({ incidents, error, selected, onSelect, onNew }: Props) {
  if (error && !incidents) {
    return (
      <div className="empty">
        <p className="empty-title">Can't reach the API</p>
        <p className="muted">{error}</p>
        <p className="muted small">
          Start it with <code>make api</code> (port 8000).
        </p>
      </div>
    );
  }
  if (!incidents) return <div className="empty muted">Loading…</div>;
  if (incidents.length === 0) {
    return (
      <div className="empty">
        <p className="empty-title">No incidents yet</p>
        <p className="muted">Trigger a simulated incident to watch the agents investigate it.</p>
        <button className="btn btn-primary" onClick={onNew}>
          New incident
        </button>
      </div>
    );
  }
  return (
    <ul className="inc-list">
      {incidents.map((i) => (
        <li key={i.incident_id}>
          <button
            className={`inc-row ${selected === i.incident_id ? "active" : ""}`}
            onClick={() => onSelect(i.incident_id)}
          >
            <div className="inc-row-top">
              <SeverityBadge severity={i.severity} />
              <span className="inc-title">{i.title}</span>
            </div>
            <div className="inc-row-meta">
              <span className="mono">{i.service}</span>
              <span>·</span>
              <span>{timeAgo(i.created_at)}</span>
              <span className="spacer" />
              <StatusBadge status={i.status} />
            </div>
            {i.root_cause && (
              <div className="inc-row-rc">
                <span className="muted">Cause</span> <span className="mono">{i.root_cause}</span>
                {i.confidence != null && <span className="muted"> · {pct(i.confidence)}</span>}
                {i.pending_actions > 0 && (
                  <span className="pending-dot" title="Actions awaiting approval">
                    {i.pending_actions} awaiting approval
                  </span>
                )}
              </div>
            )}
          </button>
        </li>
      ))}
    </ul>
  );
}
