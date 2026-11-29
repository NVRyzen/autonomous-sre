"""Run every simulated incident scenario end to end and score root-cause identification.

A scenario counts as correct when the top-ranked hypothesis names both the ground-truth
service and the ground-truth cause category.

    python evals/run_rca_eval.py                  # offline evidence-scoring RCA
    ANTHROPIC_API_KEY=... python evals/run_rca_eval.py   # Claude-driven RCA (makes API calls)
"""

import asyncio
import json
import sys
import time
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "src"))

from sre.agents.graph import investigate  # noqa: E402
from sre.models import Alert  # noqa: E402
from sre.tools.simulated import SimulatedTools, list_scenarios, load_scenario  # noqa: E402


async def run_one(name: str) -> dict:
    sc = load_scenario(name)
    alert = Alert(**sc["alert"], scenario=name)
    t0 = time.perf_counter()
    report = await investigate(alert, tools=SimulatedTools(sc))
    gt = sc["ground_truth"]
    ranked = [(h.service, h.category) for h in report.ranked_hypotheses]
    truth = (gt["service"], gt["category"])
    return {
        "scenario": name,
        "expected": f"{truth[0]}/{truth[1]}",
        "predicted": f"{ranked[0][0]}/{ranked[0][1]}" if ranked else "none",
        "confidence": report.root_cause.confidence if report.root_cause else 0.0,
        "top1": bool(ranked) and ranked[0] == truth,
        "top3": truth in ranked[:3],
        "seconds": round(time.perf_counter() - t0, 3),
    }


async def main() -> None:
    names = list_scenarios()
    results = await asyncio.gather(*(run_one(n) for n in names))
    for r in results:
        mark = "PASS" if r["top1"] else "FAIL"
        print(f"{mark}  {r['scenario']:<30} expected={r['expected']:<36} "
              f"predicted={r['predicted']:<36} conf={r['confidence']:.2f}")
    n = len(results)
    print(json.dumps({
        "scenarios": n,
        "top1_accuracy": round(sum(r["top1"] for r in results) / n, 3),
        "top3_accuracy": round(sum(r["top3"] for r in results) / n, 3),
        "mean_seconds": round(sum(r["seconds"] for r in results) / n, 3),
    }, indent=2))


if __name__ == "__main__":
    asyncio.run(main())
