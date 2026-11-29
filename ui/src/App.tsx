import { api } from "./api";
import { usePolling, useRoute } from "./hooks";
import { AuditLog } from "./components/AuditLog";
import { IncidentDetail } from "./components/IncidentDetail";
import { IncidentList } from "./components/IncidentList";
import { NewIncident } from "./components/NewIncident";

export function App() {
  const [route, go] = useRoute();
  const incidents = usePolling(api.incidents, 2000);
  const open = incidents.data?.filter((i) => i.status !== "diagnosed" || i.pending_actions > 0).length;

  return (
    <div className="app">
      <header className="topbar">
        <a className="brand" href="#/incidents">
          <span className="brand-dot" aria-hidden />
          Autonomous SRE
        </a>
        <nav>
          <a className={route.page === "incidents" ? "on" : ""} href="#/incidents">
            Incidents
            {open ? <span className="count">{open}</span> : null}
          </a>
          <a className={route.page === "audit" ? "on" : ""} href="#/audit">
            Audit log
          </a>
        </nav>
        <span className="spacer" />
        <a className="btn btn-primary" href="#/new">
          New incident
        </a>
      </header>

      {route.page === "new" && (
        <main className="main">
          <NewIncident
            onCreated={(id) => {
              incidents.reload();
              go(`#/incidents/${id}`);
            }}
          />
        </main>
      )}

      {route.page === "audit" && (
        <main className="main">
          <AuditLog onOpenIncident={(id) => go(`#/incidents/${id}`)} />
        </main>
      )}

      {route.page === "incidents" && (
        <div className={`split ${route.id ? "has-detail" : ""}`}>
          <aside className="sidebar">
            <IncidentList
              incidents={incidents.data}
              error={incidents.error}
              selected={route.id}
              onSelect={(id) => go(`#/incidents/${id}`)}
              onNew={() => go("#/new")}
            />
          </aside>
          <main className="main">
            {route.id ? (
              <IncidentDetail key={route.id} id={route.id} onBack={() => go("#/incidents")} />
            ) : (
              <div className="empty hero">
                <p className="empty-title">Select an incident</p>
                <p className="muted">
                  Each investigation runs triage, then log, trace and deployment agents in parallel,
                  retrieves similar past incidents, then ranks and verifies root-cause hypotheses.
                </p>
              </div>
            )}
          </main>
        </div>
      )}
    </div>
  );
}
