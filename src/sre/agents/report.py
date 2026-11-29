"""Report agent: assembles the incident report and proposes (never executes) remediations."""

from __future__ import annotations

import time

from langchain_core.runnables import RunnableConfig

from sre.agents.common import stamp
from sre.agents.state import InvestigationState
from sre.models import Alert, Evidence, Hypothesis, IncidentReport, RemediationAction


def plan_remediation(h: Hypothesis, evidence: list[Evidence]) -> list[RemediationAction]:
    deploy = next((e.data for e in evidence
                   if e.service == h.service and e.source == "deployments"), None)
    acts: list[RemediationAction] = []
    if h.category in ("bad_deployment", "memory_leak") and deploy:
        acts.append(RemediationAction(
            kind="rollback_deployment", target=h.service,
            params={"to_version": deploy.get("previous_version"), "from_version": deploy.get("version")},
            rationale=f"Roll back {h.service} to last known-good version"))
    if h.category == "bad_config" and deploy:
        acts.append(RemediationAction(
            kind="rollback_config", target=h.service,
            params={"to_version": deploy.get("previous_version")},
            rationale="Revert the configuration change"))
    if h.category in ("db_pool_exhausted", "traffic_surge", "rate_limited"):
        acts.append(RemediationAction(kind="scale_service", target=h.service,
                                      params={"replicas_delta": 2},
                                      rationale="Add capacity to relieve saturation while fixing the cause"))
    if h.category in ("memory_leak", "dependency_unavailable", "cache_failure", "db_pool_exhausted"):
        acts.append(RemediationAction(kind="restart_service", target=h.service,
                                      rationale="Rolling restart to clear bad state"))
    if not acts:
        acts.append(RemediationAction(kind="page_oncall", target=h.service,
                                      rationale=f"No safe automated action for '{h.category}'"))
    return acts


async def report_node(state: InvestigationState, config: RunnableConfig) -> dict:
    hyps = state.get("hypotheses", [])
    root = hyps[0] if hyps else None
    actions = plan_remediation(root, state["evidence"]) if root else []
    alert = Alert.model_validate(state["alert"])
    summary = (
        f"{alert.title} on {alert.service}. Most likely root cause "
        f"({root.confidence:.0%} confidence): {root.cause}." if root
        else f"{alert.title} on {alert.service}. Root cause could not be determined."
    )
    timeline = state.get("timeline", []) + [stamp(state, "report: generated")]
    report = IncidentReport(
        incident_id=state["incident_id"], alert=alert, summary=summary, root_cause=root,
        ranked_hypotheses=hyps, evidence=state["evidence"],
        related_knowledge=state.get("knowledge", []), proposed_actions=actions,
        timeline=timeline, investigation_seconds=round(time.monotonic() - state["started_at"], 3),
    )
    return {"report": report, "proposed_actions": actions}


def render_markdown(r: IncidentReport) -> str:
    lines = [f"# Incident {r.incident_id}: {r.alert.title}", "",
             f"**Service:** {r.alert.service}  **Severity:** {r.alert.severity.value}  "
             f"**Investigation time:** {r.investigation_seconds}s", "", "## Summary", r.summary, ""]
    lines += ["## Ranked hypotheses", "| # | Service | Category | Confidence |", "|---|---|---|---|"]
    lines += [f"| {i} | {h.service} | {h.category} | {h.confidence:.0%} |"
              for i, h in enumerate(r.ranked_hypotheses, 1)]
    if r.root_cause:
        lines += ["", "### Supporting evidence", *[f"- {s}" for s in r.root_cause.supporting_evidence]]
        if r.root_cause.contradicting_evidence:
            lines += ["", "### Contradicting evidence",
                      *[f"- {s}" for s in r.root_cause.contradicting_evidence]]
    lines += ["", "## Related incidents & runbooks",
              *[f"- `{k['doc_id']}` ({k['doc_type']}) {k['title']}" for k in r.related_knowledge]]
    lines += ["", "## Proposed remediation (requires approval)",
              *[f"- `{a.id}` **{a.kind}** {a.target} {a.params or ''} — {a.rationale}"
                for a in r.proposed_actions]]
    lines += ["", "## Investigation timeline", "```", *r.timeline, "```"]
    return "\n".join(lines)
