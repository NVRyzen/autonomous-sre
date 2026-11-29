import { useState } from "react";
import { api } from "../api";
import type { RemediationAction } from "../types";
import { label } from "../hooks";
import { ActionStatusBadge } from "./Badges";

const ROLES = ["oncall", "sre", "viewer"];

function loadIdentity(): { name: string; role: string } {
  try {
    const raw = localStorage.getItem("sre.identity");
    if (raw) return JSON.parse(raw);
  } catch {
    /* storage unavailable */
  }
  return { name: "", role: "oncall" };
}

function saveIdentity(v: { name: string; role: string }) {
  try {
    localStorage.setItem("sre.identity", JSON.stringify(v));
  } catch {
    /* storage unavailable */
  }
}

interface Props {
  incidentId: string;
  action: RemediationAction;
  onChanged: () => void;
}

export function ActionCard({ incidentId, action, onChanged }: Props) {
  const [mode, setMode] = useState<"idle" | "approve" | "reject">("idle");
  const [identity, setIdentity] = useState(loadIdentity);
  const [reason, setReason] = useState("");
  const [busy, setBusy] = useState(false);
  const [error, setError] = useState<string | null>(null);

  const pending = action.status === "pending_approval";
  const params = Object.entries(action.params).filter(([, v]) => v != null);

  async function submit() {
    if (!identity.name.trim()) {
      setError("Enter your name for the audit log.");
      return;
    }
    setBusy(true);
    setError(null);
    saveIdentity(identity);
    try {
      if (mode === "approve") await api.approve(incidentId, action.id, identity.name, identity.role);
      else await api.reject(incidentId, action.id, identity.name, reason);
      setMode("idle");
      onChanged();
    } catch (e) {
      setError(e instanceof Error ? e.message : String(e));
    } finally {
      setBusy(false);
    }
  }

  return (
    <div className={`action-card ${pending ? "is-pending" : ""}`}>
      <div className="action-head">
        <div>
          <div className="action-kind">
            {label(action.kind)} <span className="mono muted">→ {action.target}</span>
          </div>
          <div className="muted small">{action.rationale}</div>
        </div>
        <ActionStatusBadge status={action.status} />
      </div>
      {params.length > 0 && (
        <div className="kv">
          {params.map(([k, v]) => (
            <span key={k} className="kv-item">
              <span className="muted">{label(k)}</span> <span className="mono">{String(v)}</span>
            </span>
          ))}
        </div>
      )}

      {pending && mode === "idle" && (
        <div className="action-buttons">
          <button className="btn btn-primary" onClick={() => setMode("approve")}>
            Approve & run
          </button>
          <button className="btn" onClick={() => setMode("reject")}>
            Reject
          </button>
        </div>
      )}

      {pending && mode !== "idle" && (
        <div className="action-form">
          <label>
            <span>Your name</span>
            <input
              value={identity.name}
              autoFocus
              placeholder="e.g. alice"
              onChange={(e) => setIdentity({ ...identity, name: e.target.value })}
            />
          </label>
          {mode === "approve" ? (
            <label>
              <span>Role</span>
              <select
                value={identity.role}
                onChange={(e) => setIdentity({ ...identity, role: e.target.value })}
              >
                {ROLES.map((r) => (
                  <option key={r}>{r}</option>
                ))}
              </select>
            </label>
          ) : (
            <label className="grow">
              <span>Reason</span>
              <input value={reason} onChange={(e) => setReason(e.target.value)} placeholder="optional" />
            </label>
          )}
          <div className="action-buttons">
            <button
              className={`btn ${mode === "approve" ? "btn-primary" : "btn-danger"}`}
              disabled={busy}
              onClick={submit}
            >
              {busy ? "Working…" : mode === "approve" ? "Confirm approval" : "Confirm rejection"}
            </button>
            <button className="btn btn-ghost" disabled={busy} onClick={() => setMode("idle")}>
              Cancel
            </button>
          </div>
          {mode === "approve" && (
            <p className="muted small">
              Runs with a timeout and health check, and rolls back automatically if the check fails.
              Every step is written to the audit log.
            </p>
          )}
        </div>
      )}
      {error && <p className="error small">{error}</p>}
    </div>
  );
}
