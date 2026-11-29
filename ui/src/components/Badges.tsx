import type { ActionStatus, IncidentStatus, Severity } from "../types";
import { label } from "../hooks";

export function SeverityBadge({ severity }: { severity: Severity }) {
  return <span className={`badge sev sev-${severity}`}>{severity.toUpperCase()}</span>;
}

export function StatusBadge({ status }: { status: IncidentStatus }) {
  return (
    <span className={`badge status status-${status}`}>
      {status === "investigating" && <span className="pulse" aria-hidden />}
      {status}
    </span>
  );
}

export function ActionStatusBadge({ status }: { status: ActionStatus }) {
  return <span className={`badge action-status as-${status}`}>{label(status)}</span>;
}

export function SourceTag({ source }: { source: string }) {
  return <span className={`tag src-${source}`}>{source}</span>;
}

export function ConfidenceBar({ value, strong = false }: { value: number; strong?: boolean }) {
  const level = value >= 0.7 ? "high" : value >= 0.4 ? "mid" : "low";
  return (
    <div
      className={`conf ${strong ? "conf-strong" : ""}`}
      role="meter"
      aria-valuemin={0}
      aria-valuemax={100}
      aria-valuenow={Math.round(value * 100)}
    >
      <div className={`conf-fill conf-${level}`} style={{ width: `${Math.max(2, value * 100)}%` }} />
    </div>
  );
}
