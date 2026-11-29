from __future__ import annotations

from typing import Any

from fastapi import BackgroundTasks, FastAPI, HTTPException
from fastapi.responses import PlainTextResponse
from pydantic import BaseModel

from sre.agents.report import render_markdown
from sre.models import Alert, RemediationAction
from sre.remediation.executor import PolicyViolation
from sre.service import IncidentService
from sre.tools.simulated import list_scenarios

app = FastAPI(title="Autonomous SRE", version="0.1.0")
service = IncidentService()


class Approval(BaseModel):
    approver: str
    role: str


class Rejection(BaseModel):
    approver: str
    reason: str = ""


def _get(incident_id: str):
    rec = service.incidents.get(incident_id)
    if rec is None:
        raise HTTPException(404, "incident not found")
    return rec


@app.get("/healthz")
async def healthz() -> dict[str, str]:
    return {"status": "ok"}


@app.get("/scenarios")
async def scenarios() -> list[str]:
    return list_scenarios()


@app.post("/incidents", status_code=202)
async def create_incident(alert: Alert, bg: BackgroundTasks) -> dict[str, str]:
    """Open an incident and investigate it asynchronously."""
    rec = service.open(alert)
    if rec.report is None:
        bg.add_task(service.run, rec)
    return {"incident_id": rec.incident_id, "status": rec.status}


@app.post("/incidents/sync")
async def create_incident_sync(alert: Alert) -> dict[str, Any]:
    """Investigate and wait for the report (handy for demos and evals)."""
    rec = await service.handle_alert(alert)
    return await get_incident(rec.incident_id)


@app.get("/incidents")
async def list_incidents() -> list[dict[str, Any]]:
    return [{"incident_id": r.incident_id, "service": r.alert.service, "title": r.alert.title,
             "status": r.status} for r in service.incidents.values()]


@app.get("/incidents/{incident_id}")
async def get_incident(incident_id: str) -> dict[str, Any]:
    rec = _get(incident_id)
    return {"incident_id": rec.incident_id, "status": rec.status, "error": rec.error,
            "report": rec.report.model_dump(mode="json") if rec.report else None,
            "actions": [a.model_dump() for a in rec.actions.values()]}


@app.get("/incidents/{incident_id}/report.md", response_class=PlainTextResponse)
async def get_report_md(incident_id: str) -> str:
    rec = _get(incident_id)
    if rec.report is None:
        raise HTTPException(409, f"incident is {rec.status}")
    return render_markdown(rec.report)


@app.post("/incidents/{incident_id}/actions/{action_id}/approve")
async def approve_action(incident_id: str, action_id: str, body: Approval) -> RemediationAction:
    _get(incident_id)
    try:
        return await service.approve_and_execute(incident_id, action_id, body.approver, body.role)
    except KeyError as e:
        raise HTTPException(404, "action not found") from e
    except PolicyViolation as e:
        raise HTTPException(403, str(e)) from e
    except ValueError as e:
        raise HTTPException(409, str(e)) from e


@app.post("/incidents/{incident_id}/actions/{action_id}/reject")
async def reject_action(incident_id: str, action_id: str, body: Rejection) -> RemediationAction:
    rec = _get(incident_id)
    if action_id not in rec.actions:
        raise HTTPException(404, "action not found")
    return service.executor.reject(rec.actions[action_id], body.approver, incident_id, body.reason)


@app.get("/audit")
async def audit(limit: int = 100) -> dict[str, Any]:
    log = service.executor.audit
    return {"chain_valid": log.verify_chain(), "entries": log.entries()[-limit:]}


def run() -> None:
    import uvicorn

    uvicorn.run("sre.api.app:app", host="0.0.0.0", port=8000)
