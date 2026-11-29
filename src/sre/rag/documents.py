"""Load and chunk the knowledge base (runbooks, postmortems, architecture docs).

Each markdown file starts with a metadata header:

    ---
    id: pm-2024-031
    type: postmortem
    services: checkout, postgres-orders
    signals: db_pool_exhausted, latency_spike
    ---
"""

from __future__ import annotations

import re
from dataclasses import dataclass, field
from pathlib import Path

KNOWLEDGE_DIR = Path(__file__).resolve().parents[3] / "knowledge"


@dataclass
class Chunk:
    id: str
    doc_id: str
    doc_type: str
    title: str
    text: str
    services: list[str] = field(default_factory=list)
    signals: list[str] = field(default_factory=list)

    def payload(self) -> dict:
        return {"doc_id": self.doc_id, "doc_type": self.doc_type, "title": self.title,
                "text": self.text, "services": self.services, "signals": self.signals}


def _parse_header(raw: str) -> tuple[dict[str, str], str]:
    m = re.match(r"^---\n(.*?)\n---\n", raw, re.S)
    if not m:
        return {}, raw
    meta = {}
    for line in m.group(1).splitlines():
        if ":" in line:
            k, v = line.split(":", 1)
            meta[k.strip()] = v.strip()
    return meta, raw[m.end():]


def _split(v: str) -> list[str]:
    return [x.strip() for x in v.split(",") if x.strip()]


def load_chunks(root: Path = KNOWLEDGE_DIR) -> list[Chunk]:
    chunks: list[Chunk] = []
    for path in sorted(root.rglob("*.md")):
        meta, body = _parse_header(path.read_text())
        doc_id = meta.get("id", path.stem)
        title_m = re.search(r"^# (.+)$", body, re.M)
        title = title_m.group(1).strip() if title_m else path.stem
        # Section-level chunks keep runbook steps and postmortem causes retrievable on their own,
        # prefixed by the doc title so each chunk carries its context.
        sections = re.split(r"\n(?=## )", body)
        for i, sec in enumerate(s for s in sections if s.strip()):
            chunks.append(Chunk(
                id=f"{doc_id}#{i}",
                doc_id=doc_id,
                doc_type=meta.get("type", path.parent.name.rstrip("s")),
                title=title,
                text=f"{title}\n{sec.strip()}",
                services=_split(meta.get("services", "")),
                signals=_split(meta.get("signals", "")),
            ))
    return chunks
