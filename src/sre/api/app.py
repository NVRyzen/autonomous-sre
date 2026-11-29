from __future__ import annotations

from pathlib import Path
from typing import Any

from fastapi import BackgroundTasks, FastAPI, HTTPException
from fastapi.middleware.cors import CORSMiddleware
from fastapi.responses import PlainTextResponse
from fastapi.staticfiles import StaticFiles
from pydantic import BaseModel

from sre.agents.report import render_markdown
from sre.models import Alert, RemediationAction
from sre.remediation.executor import PolicyViolation
from sre.service import IncidentService
from sre.tools.simulated import list_scenarios, load_scenario

app = FastAPI(title="Autonomous SRE", version="0.1.0")
app.add_middleware(  # Vite dev server; the production build is served from this app
    CORSMiddleware, allow_origins=["http://localhost:5173"], allow_methods=["*"], allow_headers=["*"]
)
service = IncidentService()
UI_DIST = Path(__file__).resolve().parents[3] / "ui" / "dist"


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
async def scenarios() -> list[dict[str, Any]]:
    out = []
    for name in list_scenarios():
        sc = load_scenario(name)
        out.append({"name": name, "description": sc.get("description", ""), "alert": sc["alert"]})
    return out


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
    rows = []
    for r in sorted(service.incidents.values(), key=lambda r: r.created_at, reverse=True):
        rc = r.report.root_cause if r.report else None
        rows.append({
            "incident_id": r.incident_id, "service": r.alert.service, "title": r.alert.title,
            "severity": r.alert.severity.value, "status": r.status,
            "created_at": r.created_at.isoformat(),
            "root_cause": f"{rc.service} · {rc.category}" if rc else None,
            "confidence": rc.confidence if rc else None,
            "pending_actions": sum(a.status == "pending_approval" for a in r.actions.values()),
        })
    return rows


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


if UI_DIST.exists():  # mounted last so API routes take precedence
    app.mount("/", StaticFiles(directory=UI_DIST, html=True), name="ui")


def run() -> None:
    import uvicorn

    uvicorn.run("sre.api.app:app", host="0.0.0.0", port=8000)
