import { useEffect, useState } from "react";
import { api } from "../api";
import { label } from "../hooks";
import type { Scenario, Severity } from "../types";
import { SeverityBadge } from "./Badges";

export function NewIncident({ onCreated }: { onCreated: (id: string) => void }) {
  const [scenarios, setScenarios] = useState<Scenario[] | null>(null);
  const [error, setError] = useState<string | null>(null);
  const [busy, setBusy] = useState<string | null>(null);
  const [custom, setCustom] = useState({ service: "", title: "", severity: "sev2" as Severity });

  useEffect(() => {
    api.scenarios().then(setScenarios, (e) => setError(String(e.message ?? e)));
  }, []);

  async function trigger(key: string, alert: Parameters<typeof api.createIncident>[0]) {
    setBusy(key);
    setError(null);
    try {
      const { incident_id } = await api.createIncident(alert);
      onCreated(incident_id);
    } catch (e) {
      setError(e instanceof Error ? e.message : String(e));
      setBusy(null);
    }
  }

  return (
    <div className="page">
      <header className="page-head">
        <h1>New incident</h1>
        <p className="muted">
          Replay a recorded incident scenario. The agents investigate it exactly as they would live
          telemetry.
        </p>
      </header>
      {error && <p className="error">{error}</p>}

      <div className="scenario-grid">
        {!scenarios && !error && <p className="muted">Loading scenarios…</p>}
        {scenarios?.map((s) => (
          <button
            key={s.name}
            className="scenario"
            disabled={busy !== null}
            onClick={() => trigger(s.name, { ...s.alert, scenario: s.name })}
          >
            <div className="scenario-top">
              <SeverityBadge severity={s.alert.severity} />
              <span className="mono muted small">{s.alert.service}</span>
            </div>
            <div className="scenario-title">{s.alert.title}</div>
            <div className="muted small">{s.description}</div>
            <div className="scenario-foot mono small">
              {busy === s.name ? "Starting…" : label(s.name)}
            </div>
          </button>
        ))}
      </div>

      <section className="card custom">
        <h2>Custom alert</h2>
        <p className="muted small">
          Sends an alert without a scenario. In <code>SRE_BACKEND=live</code> mode the agents query
          Prometheus, Elasticsearch and Jaeger; in simulated mode they use the default scenario.
        </p>
        <form
          className="form-row"
          onSubmit={(e) => {
            e.preventDefault();
            if (custom.service && custom.title) trigger("custom", custom);
          }}
        >
          <label>
            <span>Service</span>
            <input
              required
              value={custom.service}
              placeholder="checkout"
              onChange={(e) => setCustom({ ...custom, service: e.target.value })}
            />
          </label>
          <label className="grow">
            <span>Alert title</span>
            <input
              required
              value={custom.title}
              placeholder="Checkout p99 latency > 5s"
              onChange={(e) => setCustom({ ...custom, title: e.target.value })}
            />
          </label>
          <label>
            <span>Severity</span>
            <select
              value={custom.severity}
              onChange={(e) => setCustom({ ...custom, severity: e.target.value as Severity })}
            >
              <option value="sev1">SEV1</option>
              <option value="sev2">SEV2</option>
              <option value="sev3">SEV3</option>
            </select>
          </label>
          <button className="btn btn-primary" disabled={busy !== null}>
            {busy === "custom" ? "Starting…" : "Investigate"}
          </button>
        </form>
      </section>
    </div>
  );
}
