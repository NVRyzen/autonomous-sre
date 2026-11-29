export type Severity = "sev1" | "sev2" | "sev3";
export type IncidentStatus = "investigating" | "diagnosed" | "failed";
export type ActionStatus =
  | "pending_approval"
  | "approved"
  | "rejected"
  | "executed"
  | "failed"
  | "rolled_back";

export interface Alert {
  id: string;
  service: string;
  title: string;
  severity: Severity;
  fired_at: string;
  labels: Record<string, string>;
  scenario: string | null;
}

export interface Evidence {
  source: "metrics" | "logs" | "traces" | "deployments" | "knowledge";
  service: string;
  summary: string;
  signal: string;
  weight: number;
  data: Record<string, unknown>;
}

export interface Hypothesis {
  service: string;
  cause: string;
  category: string;
  confidence: number;
  supporting_evidence: string[];
  contradicting_evidence: string[];
}

export interface RemediationAction {
  id: string;
  kind: string;
  target: string;
  params: Record<string, unknown>;
  rationale: string;
  status: ActionStatus;
}

export interface KnowledgeHit {
  doc_id: string;
  doc_type: string;
  title: string;
  score: number;
  excerpt: string;
}

export interface IncidentReport {
  incident_id: string;
  alert: Alert;
  summary: string;
  root_cause: Hypothesis | null;
  ranked_hypotheses: Hypothesis[];
  evidence: Evidence[];
  related_knowledge: KnowledgeHit[];
  proposed_actions: RemediationAction[];
  timeline: string[];
  investigation_seconds: number;
  created_at: string;
}

export interface IncidentDetail {
  incident_id: string;
  status: IncidentStatus;
  error: string | null;
  report: IncidentReport | null;
  actions: RemediationAction[];
}

export interface IncidentSummary {
  incident_id: string;
  service: string;
  title: string;
  severity: Severity;
  status: IncidentStatus;
  created_at: string;
  root_cause: string | null;
  confidence: number | null;
  pending_actions: number;
}

export interface Scenario {
  name: string;
  description: string;
  alert: { service: string; title: string; severity: Severity };
}

export interface AuditEntry {
  ts: string;
  event: string;
  actor: string;
  incident_id?: string;
  action_id?: string;
  hash: string;
  prev: string;
  [k: string]: unknown;
}
