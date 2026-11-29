"""Anomaly investigation agent: localizes which services are misbehaving."""

from __future__ import annotations

import asyncio

from langchain_core.runnables import RunnableConfig

from sre.agents.common import stamp, tools_from
from sre.agents.signals import METRIC_SIGNALS
from sre.agents.state import InvestigationState
from sre.models import Evidence


async def inspect_metrics(tools, services: list[str]) -> list[Evidence]:
    results = await asyncio.gather(*(tools.metric_anomalies(s) for s in services))
    evidence = []
    for rows in results:
        for a in rows:
            ratio = a["ratio"]
            evidence.append(Evidence(
                source="metrics",
                service=a["service"],
                summary=f"{a['metric']} is {ratio}x baseline ({a['baseline']} -> {a['current']})",
                signal=METRIC_SIGNALS.get(a["metric"], "unclassified_error"),
                # log-scaled so a 50x spike doesn't drown out every other signal
                weight=min(1.0, 0.3 + 0.2 * abs(ratio if ratio >= 1 else 1 / max(ratio, 1e-6)) ** 0.5),
                data=a,
            ))
    return evidence


async def triage_node(state: InvestigationState, config: RunnableConfig) -> dict:
    tools = tools_from(config)
    root = state["alert"]["service"]
    deps = await tools.dependencies(root)
    candidates = [root, *deps]
    evidence = await inspect_metrics(tools, candidates)
    anomalous = {e.service for e in evidence}
    # Always keep the alerted service; add dependencies that show anomalies themselves.
    frontier = [root] + [d for d in deps if d in anomalous]
    if len(frontier) == 1:
        frontier = candidates  # nothing obvious downstream: look at every direct dependency
    return {
        "suspects": frontier,
        "frontier": frontier,
        "evidence": evidence,
        "iteration": 0,
        "timeline": [stamp(state, f"triage: {len(evidence)} metric anomalies; "
                                  f"suspects={frontier}")],
    }
