import { api } from "../api";
import { usePolling } from "../hooks";

export function AuditLog({ onOpenIncident }: { onOpenIncident: (id: string) => void }) {
  const { data, error } = usePolling(() => api.audit(500), 3000);

  return (
    <div className="page">
      <header className="page-head">
        <h1>Audit log</h1>
        <p className="muted">
          Every remediation proposal, approval, execution and rollback. Each record includes the
          SHA-256 hash of the previous one, so any edit or deletion breaks the chain.
        </p>
      </header>
      {error && <p className="error">{error}</p>}
      {data && (
        <>
          <div className={`chain ${data.chain_valid ? "chain-ok" : "chain-bad"}`}>
            {data.chain_valid
              ? `Hash chain intact · ${data.entries.length} records`
              : "Hash chain broken: the log has been modified"}
          </div>
          {data.entries.length === 0 ? (
            <div className="empty muted">No audit records yet.</div>
          ) : (
            <div className="card table-wrap">
              <table className="audit">
                <thead>
                  <tr>
                    <th>Time</th>
                    <th>Event</th>
                    <th>Actor</th>
                    <th>Incident</th>
                    <th>Details</th>
                    <th>Hash</th>
                  </tr>
                </thead>
                <tbody>
                  {[...data.entries].reverse().map((e) => {
                    const { ts, event, actor, incident_id, hash, prev, action_id, ...rest } = e;
                    void prev;
                    const details = Object.entries(rest)
                      .map(([k, v]) => `${k}=${typeof v === "object" ? JSON.stringify(v) : v}`)
                      .join("  ");
                    return (
                      <tr key={hash}>
                        <td className="mono small nowrap">{new Date(ts).toLocaleTimeString()}</td>
                        <td>
                          <span className={`tag ev-${event.split(".")[1]}`}>{event}</span>
                        </td>
                        <td className="mono small">{actor}</td>
                        <td>
                          {incident_id && (
                            <button className="link mono small" onClick={() => onOpenIncident(incident_id)}>
                              {incident_id}
                            </button>
                          )}
                        </td>
                        <td className="mono small details">
                          {action_id && <span>{action_id} </span>}
                          <span className="muted">{details}</span>
                        </td>
                        <td className="mono small muted" title={hash}>
                          {hash.slice(0, 10)}
                        </td>
                      </tr>
                    );
                  })}
                </tbody>
              </table>
            </div>
          )}
        </>
      )}
    </div>
  );
}
