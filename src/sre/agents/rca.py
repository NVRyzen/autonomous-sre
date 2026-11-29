"""Root-cause agent: turns evidence into ranked hypotheses.

A deterministic evidence-scoring pass always runs (fast, explainable, works offline). When an
Anthropic API key is configured, Claude reasons over the evidence, the retrieved incident
history, and the statistical ranking to produce the final hypotheses.
"""

from __future__ import annotations

import json
from collections import defaultdict
from typing import Literal

import structlog
from langchain_core.runnables import RunnableConfig
from pydantic import BaseModel, Field

from sre import llm
from sre.agents.common import stamp
from sre.agents.signals import CAUSES, SYMPTOMS
from sre.agents.state import InvestigationState
from sre.config import get_settings
from sre.models import Evidence, Hypothesis

log = structlog.get_logger()

CauseCategory = Literal[tuple(CAUSES)]  # type: ignore[valid-type]


def score_hypotheses(evidence: list[Evidence], knowledge: list[dict]) -> list[Hypothesis]:
    score: dict[tuple[str, str], float] = defaultdict(float)
    support: dict[tuple[str, str], list[str]] = defaultdict(list)
    sources: dict[tuple[str, str], set[str]] = defaultdict(set)
    symptom: dict[str, float] = defaultdict(float)
    deploys: dict[str, list[Evidence]] = defaultdict(list)
    errors: dict[str, float] = defaultdict(float)

    for e in evidence:
        if e.signal in CAUSES:
            key = (e.service, e.signal)
            score[key] += e.weight
            support[key].append(f"[{e.source}] {e.summary}")
            sources[key].add(e.source)
        if e.signal in SYMPTOMS - {"recent_deployment"}:
            symptom[e.service] += e.weight
        if e.signal == "recent_deployment":
            deploys[e.service].append(e)
        if e.signal in ("code_bug", "unclassified_error", "error_rate_spike"):
            errors[e.service] += e.weight

    # A fresh deploy + new application errors on the same service => regression from the deploy.
    for svc, ds in deploys.items():
        if errors.get(svc, 0) > 0:
            key = (svc, "bad_deployment")
            best = max(ds, key=lambda d: d.weight)
            score[key] += best.weight + errors[svc] * 0.5 + score.pop((svc, "code_bug"), 0.0)
            support[key] += [f"[deployments] {best.summary}"] + support.pop((svc, "code_bug"), [])
            sources[key] |= {"deployments"} | sources.pop((svc, "code_bug"), set())

    for key in list(score):
        svc, sig = key
        score[key] += 0.3 * min(1.0, symptom.get(svc, 0.0))  # service is visibly unhealthy
        score[key] += 0.15 * (len(sources[key]) - 1)  # corroborated by independent sources
        for k in knowledge:  # a past incident with the same failure mode on this service
            if sig in k.get("signals", []) and svc in k.get("services", []):
                score[key] += 0.2 * min(1.0, k["score"])
                support[key].append(f"[history] matches {k['doc_id']}: {k['title']}")
                break

    total = sum(score.values()) + 0.5
    ranked = sorted(score.items(), key=lambda kv: kv[1], reverse=True)
    return [
        Hypothesis(service=svc, category=sig, cause=f"{CAUSES[sig]} in {svc}",
                   confidence=round(min(0.99, s / total), 3), supporting_evidence=support[(svc, sig)][:6])
        for (svc, sig), s in ranked[:5]
    ]


class _LLMHypothesis(BaseModel):
    service: str
    category: CauseCategory  # type: ignore[valid-type]
    cause: str = Field(description="One-sentence specific root cause statement")
    confidence: float = Field(description="0.0-1.0")
    supporting_evidence: list[str]
    contradicting_evidence: list[str]


class _RCAOutput(BaseModel):
    reasoning_summary: str
    hypotheses: list[_LLMHypothesis] = Field(description="Ranked most likely first, at most 5")


SYSTEM = """You are a senior Site Reliability Engineer performing root cause analysis on a \
production incident in a microservices system. You are given evidence collected by specialist \
agents (metrics, logs, distributed traces, deployments), similar historical incidents and \
runbooks, and a statistical ranking of candidate causes.

Distinguish root causes from symptoms: an upstream service erroring because a dependency \
fails is a symptom; the failing dependency is the root cause. A trace's deepest errored span \
is the most reliable localization signal. Only claim causes the evidence supports; list any \
evidence that contradicts each hypothesis. Use only service names present in the evidence."""


async def llm_hypotheses(state: InvestigationState, prior: list[Hypothesis]) -> list[Hypothesis]:
    payload = {
        "alert": state["alert"],
        "evidence": [e.model_dump(exclude={"data"}) for e in state["evidence"]],
        "similar_incidents_and_runbooks": [
            {k: v for k, v in kn.items() if k != "score"} for kn in state.get("knowledge", [])
        ],
        "statistical_ranking": [h.model_dump() for h in prior],
    }
    out = await llm.structured(SYSTEM, json.dumps(payload, default=str, indent=1), _RCAOutput)
    known = {e.service for e in state["evidence"]}
    return [
        Hypothesis(service=h.service, category=h.category, cause=h.cause,
                   confidence=max(0.0, min(1.0, h.confidence)),
                   supporting_evidence=h.supporting_evidence,
                   contradicting_evidence=h.contradicting_evidence)
        for h in out.hypotheses[:5] if h.service in known
    ]


async def rca_node(state: InvestigationState, config: RunnableConfig) -> dict:
    prior = score_hypotheses(state["evidence"], state.get("knowledge", []))
    hyps, how = prior, "evidence-scoring"
    if get_settings().llm_enabled:
        try:
            hyps = await llm_hypotheses(state, prior) or prior
            how = "llm"
        except Exception as exc:  # fall back rather than fail the investigation
            log.warning("rca.llm_failed", error=str(exc))
            how = f"evidence-scoring (llm failed: {type(exc).__name__})"
    top = f"{hyps[0].service}/{hyps[0].category}@{hyps[0].confidence:.2f}" if hyps else "none"
    return {"hypotheses": hyps, "timeline": [stamp(state, f"rca[{how}]: top={top}")]}
