"""Replay a recorded/synthetic incident scenario as if it were live telemetry."""

from __future__ import annotations

import json
from pathlib import Path
from typing import Any

SCENARIO_DIR = Path(__file__).resolve().parents[3] / "evals" / "scenarios"


def load_scenario(name: str) -> dict[str, Any]:
    path = SCENARIO_DIR / f"{name}.json"
    if not path.exists():
        raise FileNotFoundError(f"Unknown scenario '{name}' (looked in {SCENARIO_DIR})")
    return json.loads(path.read_text())


def list_scenarios() -> list[str]:
    return sorted(p.stem for p in SCENARIO_DIR.glob("*.json"))


class SimulatedTools:
    def __init__(self, scenario: dict[str, Any]):
        self.s = scenario

    @classmethod
    def load(cls, name: str) -> SimulatedTools:
        return cls(load_scenario(name))

    async def metric_anomalies(self, service: str) -> list[dict[str, Any]]:
        out = []
        for metric, v in self.s.get("metrics", {}).get(service, {}).items():
            baseline, current = v["baseline"], v["current"]
            ratio = current / baseline if baseline else float("inf")
            if ratio >= 1.5 or ratio <= 0.5:
                out.append({"service": service, "metric": metric, "baseline": baseline,
                            "current": current, "ratio": round(ratio, 2)})
        return out

    async def search_logs(self, service: str, level: str = "ERROR", query: str = "",
                          limit: int = 50) -> list[dict[str, Any]]:
        q = query.lower()
        rows = [
            r for r in self.s.get("logs", [])
            if r["service"] == service and r["level"] == level and q in r["message"].lower()
        ]
        return rows[:limit]

    async def error_traces(self, service: str, limit: int = 20) -> list[dict[str, Any]]:
        rows = [
            t for t in self.s.get("traces", [])
            if any(sp["service"] == service for sp in t["spans"])
            and any(sp.get("error") for sp in t["spans"])
        ]
        return rows[:limit]

    async def recent_deployments(self, service: str, window_min: int = 120) -> list[dict[str, Any]]:
        return [
            d for d in self.s.get("deployments", [])
            if d["service"] == service and d["minutes_ago"] <= window_min
        ]

    async def dependencies(self, service: str) -> list[str]:
        return list(self.s.get("topology", {}).get(service, []))
