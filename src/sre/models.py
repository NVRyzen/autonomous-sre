"""Domain models shared across agents, API, and event pipeline."""

from __future__ import annotations

import uuid
from datetime import UTC, datetime
from enum import StrEnum
from typing import Any

from pydantic import BaseModel, Field


def _now() -> datetime:
    return datetime.now(UTC)


class Severity(StrEnum):
    SEV1 = "sev1"
    SEV2 = "sev2"
    SEV3 = "sev3"


class Alert(BaseModel):
    """An incoming alert (from Alertmanager, Kafka, or the API)."""

    id: str = Field(default_factory=lambda: f"alert-{uuid.uuid4().hex[:8]}")
    service: str
    title: str
    severity: Severity = Severity.SEV2
    fired_at: datetime = Field(default_factory=_now)
    labels: dict[str, str] = Field(default_factory=dict)
    scenario: str | None = None  # simulated backend only: which fixture to replay


class Evidence(BaseModel):
    """One observation produced by a specialist agent."""

    source: str  # "metrics" | "logs" | "traces" | "deployments" | "knowledge"
    service: str
    summary: str
    signal: str  # normalized category, e.g. "error_rate_spike", "db_pool_exhausted"
    weight: float = 1.0  # how strongly this points at a cause (0..1+)
    data: dict[str, Any] = Field(default_factory=dict)


class Hypothesis(BaseModel):
    service: str
    cause: str
    category: str
    confidence: float = Field(ge=0.0, le=1.0)
    supporting_evidence: list[str] = Field(default_factory=list)
    contradicting_evidence: list[str] = Field(default_factory=list)


class RemediationAction(BaseModel):
    id: str = Field(default_factory=lambda: f"act-{uuid.uuid4().hex[:8]}")
    kind: str  # "rollback_deployment" | "restart_service" | "scale_service" | ...
    target: str
    params: dict[str, Any] = Field(default_factory=dict)
    rationale: str = ""
    status: str = "pending_approval"  # pending_approval|approved|rejected|executed|failed|rolled_back


class IncidentReport(BaseModel):
    incident_id: str
    alert: Alert
    summary: str
    root_cause: Hypothesis | None
    ranked_hypotheses: list[Hypothesis]
    evidence: list[Evidence]
    related_knowledge: list[dict[str, Any]]
    proposed_actions: list[RemediationAction]
    timeline: list[str]
    investigation_seconds: float
    created_at: datetime = Field(default_factory=_now)
