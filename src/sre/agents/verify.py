"""Evidence-based verification of hypotheses.

Each hypothesis is re-checked against raw evidence independent of how it was produced (LLM or
scoring): is it corroborated by multiple telemetry sources, is the service actually unhealthy,
is the timing plausible? Confidence is recalibrated and hypotheses are re-ranked. If nothing
reaches the confidence bar, the graph loops back and widens the search to deeper dependencies.
"""

from __future__ import annotations

from langchain_core.runnables import RunnableConfig

from sre.agents.common import stamp, tools_from
from sre.agents.state import InvestigationState
from sre.models import Evidence, Hypothesis

CONFIDENCE_BAR = 0.35
MAX_ITERATIONS = 2

_RELATED = {"bad_deployment": {"recent_deployment", "code_bug", "error_rate_spike"},
            "memory_leak": {"memory_growth", "pod_restarts"},
            "traffic_surge": {"cpu_saturation", "latency_spike"}}


def verify(h: Hypothesis, evidence: list[Evidence]) -> Hypothesis:
    on_svc = [e for e in evidence if e.service == h.service]
    related = {h.category} | _RELATED.get(h.category, set())
    corroborating = {e.source for e in on_svc if e.signal in related}
    unhealthy = any(e.source in ("metrics", "traces") for e in on_svc)

    contra = list(h.contradicting_evidence)
    if not unhealthy:
        contra.append(f"no metric anomalies or failing-trace origins observed on {h.service}")
    if h.category == "bad_deployment":
        deploys = [e for e in on_svc if e.source == "deployments"]
        if not deploys:
            contra.append(f"no recent deployment found for {h.service}")
        elif min(e.data.get("minutes_ago", 999) for e in deploys) > 90:
            contra.append("most recent deployment predates the incident by >90 minutes")

    factor = 0.6 + 0.2 * min(len(corroborating), 2)  # 0.6 (single source) .. 1.0 (3+ sources)
    conf = max(0.0, min(0.99, h.confidence * factor + 0.1 * (len(corroborating) >= 2)
                        - 0.15 * (len(contra) - len(h.contradicting_evidence))))
    return h.model_copy(update={"confidence": round(conf, 3), "contradicting_evidence": contra})


async def verify_node(state: InvestigationState, config: RunnableConfig) -> dict:
    hyps = sorted((verify(h, state["evidence"]) for h in state["hypotheses"]),
                  key=lambda h: h.confidence, reverse=True)
    top = hyps[0].confidence if hyps else 0.0
    return {"hypotheses": hyps,
            "timeline": [stamp(state, f"verify: top confidence {top:.2f} "
                                      f"({'accepted' if top >= CONFIDENCE_BAR else 'below bar'})")]}


def should_deepen(state: InvestigationState) -> str:
    hyps = state.get("hypotheses", [])
    if (not hyps or hyps[0].confidence < CONFIDENCE_BAR) and state.get("iteration", 0) < MAX_ITERATIONS:
        return "deepen"
    return "report"


async def deepen_node(state: InvestigationState, config: RunnableConfig) -> dict:
    """Widen the search one hop further down the dependency graph."""
    tools = tools_from(config)
    nxt: list[str] = []
    for s in state["suspects"]:
        for d in await tools.dependencies(s):
            if d not in state["suspects"] and d not in nxt:
                nxt.append(d)
    from sre.agents.anomaly import inspect_metrics

    evidence = await inspect_metrics(tools, nxt) if nxt else []
    return {"frontier": nxt, "suspects": nxt, "evidence": evidence,
            "iteration": state.get("iteration", 0) + 1,
            "timeline": [stamp(state, f"deepen: expanding to {nxt or 'nothing new'}")]}
