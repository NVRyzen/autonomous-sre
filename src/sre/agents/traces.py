"""Distributed trace correlation agent.

For each errored trace, the *deepest* errored span is where the failure originated; parent
spans erroring above it are propagation. Counting origins across traces localizes the fault.
"""

from __future__ import annotations

import asyncio
from collections import Counter

from langchain_core.runnables import RunnableConfig

from sre.agents.common import stamp, tools_from
from sre.agents.signals import classify_message
from sre.agents.state import InvestigationState
from sre.models import Evidence


def origin_span(trace: dict) -> dict | None:
    errored = [sp for sp in trace["spans"] if sp.get("error")]
    # spans are listed root-first; the last errored span is the deepest in the call chain
    return errored[-1] if errored else None


async def trace_agent_node(state: InvestigationState, config: RunnableConfig) -> dict:
    tools = tools_from(config)
    services = state["frontier"]
    results = await asyncio.gather(*(tools.error_traces(s) for s in services))
    seen: set[str] = set()
    origins: Counter[tuple[str, str]] = Counter()
    examples: dict[tuple[str, str], str] = {}
    total = 0
    for traces in results:
        for t in traces:
            if t["trace_id"] in seen:
                continue
            seen.add(t["trace_id"])
            total += 1
            sp = origin_span(t)
            if sp:
                key = (sp["service"], classify_message(sp.get("error_message", "")))
                origins[key] += 1
                examples[key] = f"{sp['operation']}: {sp.get('error_message', '')}"[:200]

    evidence = [
        Evidence(
            source="traces",
            service=svc,
            summary=f"error originates in {svc} in {n}/{total} failing traces ({examples[(svc, sig)]})",
            signal=sig,
            weight=min(1.0, 0.4 + 0.6 * n / max(total, 1)),
            data={"origin_count": n, "total_error_traces": total},
        )
        for (svc, sig), n in origins.most_common()
    ]
    new_suspects = [svc for (svc, _), _ in origins.most_common() if svc not in state["suspects"]]
    return {
        "evidence": evidence,
        "suspects": new_suspects,
        "timeline": [stamp(state, f"traces: {total} failing traces; origins="
                                  f"{[f'{s}:{g}' for (s, g) in origins]}")],
    }
