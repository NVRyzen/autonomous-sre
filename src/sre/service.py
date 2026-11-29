"""Incident service: the single entrypoint used by both the API and the Kafka worker."""

from __future__ import annotations

import asyncio
import uuid
from dataclasses import dataclass, field
from datetime import UTC, datetime

import structlog

from sre.agents.graph import investigate
from sre.models import Alert, IncidentReport, RemediationAction
from sre.remediation.executor import RemediationExecutor

log = structlog.get_logger()


@dataclass
class IncidentRecord:
    incident_id: str
    alert: Alert
    status: str = "investigating"  # investigating | diagnosed | failed
    report: IncidentReport | None = None
    error: str | None = None
    actions: dict[str, RemediationAction] = field(default_factory=dict)
    created_at: datetime = field(default_factory=lambda: datetime.now(UTC))


class IncidentService:
    def __init__(self, executor: RemediationExecutor | None = None, max_concurrent: int = 8):
        self.executor = executor or RemediationExecutor.from_settings()
        self.incidents: dict[str, IncidentRecord] = {}
        self._dedup: dict[str, str] = {}  # alert id -> incident id
        self._sem = asyncio.Semaphore(max_concurrent)

    def open(self, alert: Alert) -> IncidentRecord:
        if alert.id in self._dedup:  # same alert re-delivered (Kafka at-least-once)
            return self.incidents[self._dedup[alert.id]]
        rec = IncidentRecord(incident_id=f"inc-{uuid.uuid4().hex[:8]}", alert=alert)
        self.incidents[rec.incident_id] = rec
        self._dedup[alert.id] = rec.incident_id
        return rec

    async def run(self, rec: IncidentRecord) -> IncidentRecord:
        async with self._sem:
            try:
                report = await investigate(rec.alert, incident_id=rec.incident_id)
                rec.report = report
                for a in report.proposed_actions:
                    rec.actions[a.id] = self.executor.propose(a, rec.incident_id)
                    if a.status == "approved":  # auto-approved (e.g. paging)
                        await self.executor.execute(a, rec.incident_id, actor="system")
                rec.status = "diagnosed"
            except Exception as exc:
                log.exception("investigation.failed", incident_id=rec.incident_id)
                rec.status, rec.error = "failed", str(exc)
        return rec

    async def handle_alert(self, alert: Alert) -> IncidentRecord:
        rec = self.open(alert)
        if rec.status == "investigating" and rec.report is None:
            await self.run(rec)
        return rec

    def action(self, incident_id: str, action_id: str) -> tuple[IncidentRecord, RemediationAction]:
        rec = self.incidents[incident_id]
        return rec, rec.actions[action_id]

    async def approve_and_execute(self, incident_id: str, action_id: str, approver: str,
                                  role: str) -> RemediationAction:
        rec, a = self.action(incident_id, action_id)
        self.executor.approve(a, approver, role, rec.incident_id)
        return await self.executor.execute(a, rec.incident_id, actor=approver)
