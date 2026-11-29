import type {
  AuditEntry,
  IncidentDetail,
  IncidentSummary,
  RemediationAction,
  Scenario,
  Severity,
} from "./types";

export class ApiError extends Error {
  constructor(
    public status: number,
    message: string,
  ) {
    super(message);
  }
}

async function request<T>(path: string, init?: RequestInit): Promise<T> {
  const res = await fetch(path, {
    ...init,
    headers: { "content-type": "application/json", ...init?.headers },
  });
  if (!res.ok) {
    let detail = res.statusText;
    try {
      const body = await res.json();
      detail = typeof body.detail === "string" ? body.detail : JSON.stringify(body.detail);
    } catch {
      /* non-JSON error body */
    }
    throw new ApiError(res.status, detail);
  }
  const type = res.headers.get("content-type") ?? "";
  return (type.includes("application/json") ? res.json() : res.text()) as Promise<T>;
}

export interface NewAlert {
  service: string;
  title: string;
  severity: Severity;
  scenario?: string;
}

export const api = {
  scenarios: () => request<Scenario[]>("/scenarios"),
  incidents: () => request<IncidentSummary[]>("/incidents"),
  incident: (id: string) => request<IncidentDetail>(`/incidents/${id}`),
  reportMarkdown: (id: string) => request<string>(`/incidents/${id}/report.md`),
  createIncident: (alert: NewAlert) =>
    request<{ incident_id: string; status: string }>("/incidents", {
      method: "POST",
      body: JSON.stringify(alert),
    }),
  approve: (incidentId: string, actionId: string, approver: string, role: string) =>
    request<RemediationAction>(`/incidents/${incidentId}/actions/${actionId}/approve`, {
      method: "POST",
      body: JSON.stringify({ approver, role }),
    }),
  reject: (incidentId: string, actionId: string, approver: string, reason: string) =>
    request<RemediationAction>(`/incidents/${incidentId}/actions/${actionId}/reject`, {
      method: "POST",
      body: JSON.stringify({ approver, reason }),
    }),
  audit: (limit = 200) =>
    request<{ chain_valid: boolean; entries: AuditEntry[] }>(`/audit?limit=${limit}`),
};
