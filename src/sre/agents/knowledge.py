"""Incident-memory agent: retrieves similar past incidents, runbooks and architecture docs."""

from __future__ import annotations

from collections import Counter

from langchain_core.runnables import RunnableConfig

from sre.agents.common import stamp
from sre.agents.signals import CAUSES
from sre.agents.state import InvestigationState
from sre.rag.retriever import get_retriever


def build_query(state: InvestigationState) -> tuple[str, list[str]]:
    ev = sorted(state.get("evidence", []), key=lambda e: e.weight, reverse=True)
    signals = [s for s, _ in Counter(e.signal for e in ev if e.signal in CAUSES).most_common(4)]
    top_lines = " ".join(e.summary for e in ev[:6])
    return f"{state['alert']['title']} {state['alert']['service']} {top_lines}", signals


async def knowledge_node(state: InvestigationState, config: RunnableConfig) -> dict:
    query, signals = build_query(state)
    hits = get_retriever().search(query, k=5, services=state["suspects"], signals=signals)
    return {
        "knowledge": [h.as_dict() | {"signals": h.chunk.signals, "services": h.chunk.services}
                      for h in hits],
        "timeline": [stamp(state, f"knowledge: retrieved {[h.chunk.doc_id for h in hits]}")],
    }
