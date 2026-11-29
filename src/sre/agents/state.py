from __future__ import annotations

import operator
from typing import Annotated, Any, TypedDict

from sre.models import Evidence, Hypothesis, IncidentReport, RemediationAction


def _merge_unique(a: list[str], b: list[str]) -> list[str]:
    return a + [x for x in b if x not in a]


class InvestigationState(TypedDict, total=False):
    incident_id: str
    alert: dict[str, Any]
    started_at: float
    iteration: int

    # services under investigation (alerted service + implicated dependencies)
    suspects: Annotated[list[str], _merge_unique]
    # services the specialists should inspect in the current round
    frontier: list[str]
    # parallel agents append into these concurrently; reducers merge their writes
    evidence: Annotated[list[Evidence], operator.add]
    timeline: Annotated[list[str], operator.add]

    knowledge: list[dict[str, Any]]
    hypotheses: list[Hypothesis]
    proposed_actions: list[RemediationAction]
    report: IncidentReport
