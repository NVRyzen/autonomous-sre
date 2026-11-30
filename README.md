# Autonomous SRE — Multi-Agent Incident Detection & Root Cause Analysis

An AI incident-response platform for distributed microservices. When an alert fires, a team of
specialist agents investigates in parallel across metrics, logs, distributed traces and
deployment history. They retrieve similar past incidents and runbooks, rank and verify
root-cause hypotheses against the evidence, and produce an incident report with remediation
actions. Those actions run only through an approval-gated, audited executor.

```
               ┌──────────── Kafka (sre.alerts) / FastAPI POST /incidents ────────────┐
               ▼                                                                       │
          ┌─────────┐   ┌── log agent ────────┐                                        │
alert ──► │ triage  │──►├── trace agent ──────┼──► knowledge (RAG) ──► RCA ──► verify ──┤
          │(anomaly)│   └── deployment agent ─┘          ▲                     │        │
          └─────────┘            ▲                       │       low conf.     ▼        │
                                 └──────── deepen ◄──────┴─────────────────  report ───► Kafka (sre.investigations)
                                                                               │
                                                     approval-gated remediation executor
                                                     (least privilege · idempotent · timeout
                                                      · verify/rollback · hash-chained audit)
```

## Components

| Area | Where | What it does |
|---|---|---|
| Orchestration | `src/sre/agents/graph.py` | LangGraph state machine. Specialists fan out in parallel; reducers merge their evidence. A conditional loop widens the search when confidence is low. Checkpointed per incident. |
| Anomaly agent | `agents/anomaly.py` | Compares current metrics against baseline for the alerted service and its dependencies to localize suspects. |
| Log agent | `agents/logs.py` | Clusters ERROR logs and classifies them into cause signals. Connectivity errors are attributed to the dependency they name. |
| Trace agent | `agents/traces.py` | Finds the *deepest errored span* per failing trace (the origin, not the propagation) and counts origins across traces. |
| Deployment agent | `agents/deployments.py` | Correlates recent deploys and config changes, weighted by how recently they happened. |
| Knowledge agent | `agents/knowledge.py`, `rag/` | Incident-aware RAG over postmortems, runbooks and architecture docs. |
| RCA agent | `agents/rca.py` | Deterministic evidence scoring always runs. With an API key, Claude reasons over the evidence, history and that scoring to produce ranked hypotheses (structured output). |
| Verification | `agents/verify.py` | Re-checks each hypothesis against raw evidence (cross-source corroboration, service health, deploy timing), recalibrates confidence and re-ranks. |
| Report | `agents/report.py` | Incident report (JSON and Markdown) plus proposed remediation actions. |
| MCP servers | `mcp_servers/servers.py` | Prometheus, logs (Elasticsearch), traces (Jaeger/OpenTelemetry) and deployments, each exposed as an MCP server. |
| Remediation | `remediation/` | Policy-checked, approval-gated execution with idempotency keys, timeouts, health verification, automatic rollback and a tamper-evident audit log. |
| Events | `events/worker.py` | Kafka consumer that investigates alerts in parallel batches and commits offsets only after results are published (at-least-once, deduplicated by alert id). |
| API | `api/app.py` | FastAPI: open incidents, fetch reports, approve or reject actions, read the audit log. |

### Retrieval
* `SRE_RETRIEVER=memory`: in-process BM25 with no dependencies.
* `SRE_RETRIEVER=qdrant`: hybrid search in Qdrant. Dense (`bge-small-en-v1.5`) and sparse
  (BM25) named vectors are queried with prefetch and fused with Reciprocal Rank Fusion.
* Both apply incident-aware re-ranking: chunks tagged with the affected service or with
  observed failure signals are boosted, and results are de-duplicated per source document.

### Tool access
* `SRE_TOOL_TRANSPORT=direct`: agents call backends in-process.
* `SRE_TOOL_TRANSPORT=mcp`: agents call the same tools through the MCP servers over stdio.

The same servers can be registered with any MCP client as stdio servers, for example:
`.venv/bin/python -m sre.mcp_servers.servers traces`

### Backends
* `SRE_BACKEND=simulated`: replays the incident fixtures in `evals/scenarios/`.
* `SRE_BACKEND=live`: Prometheus (PromQL vs. 1-day-offset baseline), Elasticsearch
  (aggregated error messages), Jaeger (OpenTelemetry traces) and a deploy API.

## Quick start

```bash
make install            # creates .venv, installs package + dev deps
cp .env.example .env    # optional: add ANTHROPIC_API_KEY for Claude-driven RCA
make test               # hermetic: simulated backends, no network
make eval               # RCA accuracy + retrieval Recall@5
make api                # http://localhost:8000/docs
```

## Web UI

A React + TypeScript console in `ui/` for running and reviewing investigations:

* **Incidents:** a live list of incidents with severity, status, root cause, confidence and
  pending approvals.
* **Incident detail:** the root cause with confidence and the supporting and contradicting
  evidence, ranked hypotheses, evidence filterable by source, related postmortems and
  runbooks, and the agent timeline. Proposed remediation actions can be approved or rejected
  here (with approver name and role), and the report can be downloaded as Markdown.
* **New incident:** replay any of the simulated scenarios with one click, or send a custom alert.
* **Audit log:** every remediation event, with a hash-chain integrity check.

```bash
make ui-install
make api        # terminal 1: API on :8000
make ui-dev     # terminal 2: http://localhost:5173 (hot reload, proxies to the API)

make ui-build   # or build once: the API then serves the UI at http://localhost:8000
```

In VS Code, the **API + UI** launch configuration starts both servers.

Investigate a simulated incident from the command line:

```bash
curl -s localhost:8000/incidents/sync -H 'content-type: application/json' \
  -d '{"service":"checkout","title":"Checkout 5xx error rate > 5%","scenario":"payments_bad_deploy"}' | jq .report.root_cause
curl -s localhost:8000/incidents/<id>/report.md
curl -s -X POST localhost:8000/incidents/<id>/actions/<action_id>/approve \
  -H 'content-type: application/json' -d '{"approver":"alice","role":"oncall"}'
```

Run the app in Docker (the API serves the UI at http://localhost:8000):

```bash
docker compose --profile app up --build sre-api
```

### Deploy to Render (free)

`render.yaml` defines a free Docker web service using simulated backends and dry-run
remediation. In Render, choose **New → Blueprint**, select this repository and apply.
On the free plan the service sleeps when idle, and in-memory incidents reset on restart.

Full stack (Kafka, Qdrant, Prometheus, Elasticsearch, Jaeger, OTel collector):

```bash
make dev && make infra
make ingest                                   # index knowledge/ into Qdrant
SRE_RETRIEVER=qdrant make worker              # consume sre.alerts
.venv/bin/python -m sre.events.worker --publish-demo redis_cart_down
```

## Evaluation

| Eval | Command | Current result (offline evidence-scoring mode) |
|---|---|---|
| RCA top-1 accuracy (service **and** cause must match) | `python evals/run_rca_eval.py` | 10 / 10 scenarios |
| Retrieval Recall@5 | `python evals/run_retrieval_eval.py` | 1.00 (MRR 0.95) on 22 labelled queries |

**Caveat:** both eval sets are small and were written together with the system. They are
regression checks, not benchmarks. Each scenario includes distractors (unrelated deploys,
propagated upstream errors, noise logs), but real incidents are messier. To get meaningful
numbers, add scenarios built from your own postmortems and re-run with and without
`ANTHROPIC_API_KEY` to compare LLM-driven RCA with the deterministic baseline.

## LLM configuration
`SRE_LLM_MODEL` defaults to `claude-opus-5-5` with adaptive thinking. Responses are
constrained to a JSON schema via structured outputs. Server-side refusal fallback is enabled.
If the LLM call fails, RCA falls back to evidence scoring rather than failing the
investigation.

## Safety model for remediation
1. **Least privilege:** each action kind has a policy: approver roles, allowed targets and
   parameter bounds. Unknown actions are rejected.
2. **Approval gate:** only `page_oncall` is auto-approved. Everything else waits for a human.
3. **Idempotency:** `(kind, target, params)` hashes to a key, and each key executes at most once.
4. **Timeouts:** every execute, verify and rollback call is bounded.
5. **Verify → rollback:** a failed post-action health check or a timeout triggers the
   handler's undo operation.
6. **Audit:** every transition is appended to a SHA-256 hash-chained JSONL log. `GET /audit`
   reports whether the chain is intact.
7. **Dry run by default:** `SRE_REMEDIATION_DRY_RUN=true`.

## Layout
```
src/sre/
  agents/        graph, state, specialist agents, RCA, verification, report
  tools/         ObservabilityTools protocol: simulated, live HTTP, MCP client
  mcp_servers/   MCP servers for prometheus / logs / traces / deployments
  rag/           knowledge loading/chunking, BM25 + Qdrant hybrid retrievers, ingest
  remediation/   policy-gated executor, action handlers, hash-chained audit log
  events/        Kafka worker
  api/           FastAPI app
knowledge/       postmortems, runbooks, architecture docs (RAG corpus)
evals/           incident scenarios, RCA + retrieval eval harnesses
tests/           pytest suite
ui/              React + TypeScript web console (Vite)
```
