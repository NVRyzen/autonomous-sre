"""LangGraph orchestration of the investigation.

    triage ──┬── logs ────┐
             ├── traces ──┼── knowledge ── rca ── verify ──┬── report ── END
             └── deploys ─┘        ▲                       │
                                   └──── deepen ◄──────────┘ (low confidence)

The three specialists run in parallel; reducers on the state merge their evidence.
"""

from __future__ import annotations

import time
import uuid

from langgraph.checkpoint.memory import MemorySaver
from langgraph.graph import END, START, StateGraph

from sre.agents.anomaly import triage_node
from sre.agents.deployments import deploy_agent_node
from sre.agents.knowledge import knowledge_node
from sre.agents.logs import log_agent_node
from sre.agents.rca import rca_node
from sre.agents.report import report_node
from sre.agents.state import InvestigationState
from sre.agents.traces import trace_agent_node
from sre.agents.verify import deepen_node, should_deepen, verify_node
from sre.models import Alert, IncidentReport
from sre.tools.base import ObservabilityTools, get_tools

SPECIALISTS = ("logs", "traces", "deployments")


def build_graph(checkpointer=None):
    g = StateGraph(InvestigationState)
    g.add_node("triage", triage_node)
    g.add_node("logs", log_agent_node)
    g.add_node("traces", trace_agent_node)
    g.add_node("deployments", deploy_agent_node)
    g.add_node("knowledge", knowledge_node)
    g.add_node("rca", rca_node)
    g.add_node("verify", verify_node)
    g.add_node("deepen", deepen_node)
    g.add_node("report", report_node)

    g.add_edge(START, "triage")
    for s in SPECIALISTS:
        g.add_edge("triage", s)
        g.add_edge("deepen", s)
    g.add_edge(list(SPECIALISTS), "knowledge")  # fan-in: wait for all specialists
    g.add_edge("knowledge", "rca")
    g.add_edge("rca", "verify")
    g.add_conditional_edges("verify", should_deepen, {"deepen": "deepen", "report": "report"})
    g.add_edge("report", END)
    return g.compile(checkpointer=checkpointer or MemorySaver())


_graph = None


async def investigate(alert: Alert, tools: ObservabilityTools | None = None,
                      incident_id: str | None = None) -> IncidentReport:
    global _graph
    if _graph is None:
        _graph = build_graph()
    incident_id = incident_id or f"inc-{uuid.uuid4().hex[:8]}"
    if tools is None:
        tools = get_tools(alert.scenario)
        if hasattr(tools, "__aenter__"):  # MCP transport owns subprocesses: scope them to this run
            async with tools as t:
                return await investigate(alert, tools=t, incident_id=incident_id)
    final = await _graph.ainvoke(
        {"incident_id": incident_id, "alert": alert.model_dump(mode="json"),
         "started_at": time.monotonic(), "evidence": [], "timeline": [], "suspects": []},
        config={"configurable": {"thread_id": incident_id, "tools": tools}},
    )
    return final["report"]
