"""Append-only, hash-chained JSONL audit log. Each record commits to the previous record's hash,
so any later edit or deletion breaks the chain and is detectable with `verify_chain`."""

from __future__ import annotations

import hashlib
import json
import threading
from datetime import UTC, datetime
from pathlib import Path
from typing import Any


class AuditLog:
    def __init__(self, path: str | Path):
        self.path = Path(path)
        self.path.parent.mkdir(parents=True, exist_ok=True)
        self._lock = threading.Lock()
        self._last = self._tail_hash()

    def _tail_hash(self) -> str:
        if not self.path.exists():
            return "genesis"
        last = "genesis"
        with self.path.open() as f:
            for line in f:
                if line.strip():
                    last = json.loads(line)["hash"]
        return last

    def record(self, event: str, actor: str, **fields: Any) -> dict[str, Any]:
        with self._lock:
            rec = {"ts": datetime.now(UTC).isoformat(), "event": event, "actor": actor,
                   **fields, "prev": self._last}
            rec["hash"] = hashlib.sha256(json.dumps(rec, sort_keys=True, default=str).encode()).hexdigest()
            with self.path.open("a") as f:
                f.write(json.dumps(rec, default=str) + "\n")
            self._last = rec["hash"]
            return rec

    def entries(self) -> list[dict[str, Any]]:
        if not self.path.exists():
            return []
        return [json.loads(line) for line in self.path.read_text().splitlines() if line.strip()]

    def verify_chain(self) -> bool:
        prev = "genesis"
        for rec in self.entries():
            body = {k: v for k, v in rec.items() if k != "hash"}
            if rec["prev"] != prev:
                return False
            digest = hashlib.sha256(json.dumps(body, sort_keys=True, default=str).encode()).hexdigest()
            if digest != rec["hash"]:
                return False
            prev = rec["hash"]
        return True
