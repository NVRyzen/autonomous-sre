import pytest

from sre.agents.graph import investigate
from sre.agents.report import render_markdown
from sre.agents.signals import classify_message
from sre.agents.traces import origin_span
from sre.models import Alert
from sre.rag.retriever import MemoryRetriever
from sre.tools.simulated import SimulatedTools, list_scenarios, load_scenario


@pytest.mark.parametrize("name", list_scenarios())
async def test_scenario_root_cause(name):
    sc = load_scenario(name)
    report = await investigate(Alert(**sc["alert"], scenario=name), tools=SimulatedTools(sc))
    gt = sc["ground_truth"]
    assert report.root_cause is not None
    assert (report.root_cause.service, report.root_cause.category) == (gt["service"], gt["category"])
    assert report.proposed_actions, "every diagnosis should propose at least one action"
    assert {e.source for e in report.evidence} >= {"metrics", "logs", "traces"}
    assert "Ranked hypotheses" in render_markdown(report)


async def test_specialists_run_in_parallel_and_are_recorded():
    sc = load_scenario("payments_bad_deploy")
    report = await investigate(Alert(**sc["alert"]), tools=SimulatedTools(sc))
    stages = [line.split("s  ", 1)[1].split()[0] for line in report.timeline]
    assert stages[0] == "triage:"
    assert set(stages[1:4]) == {"logs:", "traces:", "deployments:"}
    assert stages[-1] == "report:"


def test_signal_classification():
    assert classify_message("HikariPool-1 - timeout acquiring connection") == "db_pool_exhausted"
    assert classify_message("x509: certificate has expired") == "cert_expired"
    assert classify_message("upstream responded 429 Too Many Requests") == "rate_limited"
    assert classify_message("something odd") == "unclassified_error"


def test_trace_origin_is_deepest_errored_span():
    t = {"spans": [{"service": "a", "error": True}, {"service": "b", "error": True},
                   {"service": "c", "error": False}]}
    assert origin_span(t)["service"] == "b"


def test_retriever_prefers_matching_service_and_signal():
    hits = MemoryRetriever().search("errors after deploy", k=3, services=["payments"],
                                    signals=["bad_deployment"])
    assert hits[0].chunk.doc_id in {"pm-2024-047", "rb-rollback"}
    assert len({h.chunk.doc_id for h in hits}) == len(hits)  # deduplicated per document
