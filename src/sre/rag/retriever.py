"""Incident-aware retrieval.

Two implementations behind one interface:
  * MemoryRetriever  - BM25 over chunks, zero dependencies (tests, offline mode)
  * QdrantRetriever  - hybrid dense + sparse (BM25) search fused with Reciprocal Rank Fusion

Both apply the same incident-aware re-ranking: chunks tagged with the affected service or
with signals observed during investigation are boosted, and results are de-duplicated to
one chunk per source document so top-k covers k distinct runbooks/postmortems.
"""

from __future__ import annotations

import math
import re
from collections import Counter
from dataclasses import dataclass
from typing import Protocol

from sre.rag.documents import Chunk, load_chunks

_TOKEN = re.compile(r"[a-z0-9_]+")
SERVICE_BOOST = 0.15
SIGNAL_BOOST = 0.25


def tokenize(text: str) -> list[str]:
    return _TOKEN.findall(text.lower().replace("-", "_"))


@dataclass
class Hit:
    chunk: Chunk
    score: float

    def as_dict(self) -> dict:
        return {"doc_id": self.chunk.doc_id, "doc_type": self.chunk.doc_type,
                "title": self.chunk.title, "score": round(self.score, 4),
                "excerpt": self.chunk.text[:600]}


class Retriever(Protocol):
    def search(self, query: str, k: int = 5, services: list[str] | None = None,
               signals: list[str] | None = None) -> list[Hit]: ...


def _rerank(hits: list[Hit], k: int, services: list[str] | None,
            signals: list[str] | None) -> list[Hit]:
    if not hits:
        return []
    top = max(h.score for h in hits) or 1.0
    svc, sig = set(services or []), set(signals or [])
    for h in hits:
        h.score = h.score / top
        if svc & set(h.chunk.services):
            h.score += SERVICE_BOOST
        h.score += SIGNAL_BOOST * len(sig & set(h.chunk.signals)) / max(len(sig), 1)
    hits.sort(key=lambda h: h.score, reverse=True)
    seen, out = set(), []
    for h in hits:
        if h.chunk.doc_id not in seen:
            seen.add(h.chunk.doc_id)
            out.append(h)
        if len(out) == k:
            break
    return out


class MemoryRetriever:
    def __init__(self, chunks: list[Chunk] | None = None, k1: float = 1.5, b: float = 0.75):
        self.chunks = chunks if chunks is not None else load_chunks()
        self.k1, self.b = k1, b
        # Index signal/service tags as text too, so "db_pool_exhausted" matches lexically.
        self.docs = [tokenize(f"{c.text} {' '.join(c.signals)} {' '.join(c.services)}")
                     for c in self.chunks]
        self.tf = [Counter(d) for d in self.docs]
        self.avgdl = sum(map(len, self.docs)) / max(len(self.docs), 1)
        df: Counter[str] = Counter()
        for d in self.docs:
            df.update(set(d))
        n = len(self.docs)
        self.idf = {t: math.log(1 + (n - f + 0.5) / (f + 0.5)) for t, f in df.items()}

    def _bm25(self, q: list[str], i: int) -> float:
        tf, dl = self.tf[i], len(self.docs[i])
        s = 0.0
        for t in q:
            if t in tf:
                f = tf[t]
                s += self.idf[t] * f * (self.k1 + 1) / (f + self.k1 * (1 - self.b + self.b * dl / self.avgdl))
        return s

    def search(self, query: str, k: int = 5, services: list[str] | None = None,
               signals: list[str] | None = None) -> list[Hit]:
        q = tokenize(query + " " + " ".join(signals or []))
        hits = [Hit(c, self._bm25(q, i)) for i, c in enumerate(self.chunks)]
        hits = [h for h in hits if h.score > 0]
        return _rerank(hits, k, services, signals)


class QdrantRetriever:
    DENSE_MODEL = "BAAI/bge-small-en-v1.5"
    SPARSE_MODEL = "Qdrant/bm25"

    def __init__(self):
        from fastembed import SparseTextEmbedding, TextEmbedding
        from qdrant_client import QdrantClient

        from sre.config import get_settings

        s = get_settings()
        self.client = QdrantClient(url=s.qdrant_url)
        self.collection = s.qdrant_collection
        self.dense = TextEmbedding(self.DENSE_MODEL)
        self.sparse = SparseTextEmbedding(self.SPARSE_MODEL)

    def search(self, query: str, k: int = 5, services: list[str] | None = None,
               signals: list[str] | None = None) -> list[Hit]:
        from qdrant_client import models

        q = query + " " + " ".join(signals or [])
        dense_vec = next(iter(self.dense.query_embed(q))).tolist()
        sp = next(iter(self.sparse.query_embed(q)))
        res = self.client.query_points(
            self.collection,
            prefetch=[
                models.Prefetch(query=dense_vec, using="dense", limit=k * 6),
                models.Prefetch(query=models.SparseVector(indices=sp.indices.tolist(),
                                                          values=sp.values.tolist()),
                                using="sparse", limit=k * 6),
            ],
            query=models.FusionQuery(fusion=models.Fusion.RRF),
            limit=k * 6,
            with_payload=True,
        )
        hits = []
        for p in res.points:
            pl = p.payload or {}
            hits.append(Hit(Chunk(id=str(p.id), doc_id=pl["doc_id"], doc_type=pl["doc_type"],
                                  title=pl["title"], text=pl["text"],
                                  services=pl.get("services", []), signals=pl.get("signals", [])),
                            p.score))
        return _rerank(hits, k, services, signals)


_retriever: Retriever | None = None


def get_retriever() -> Retriever:
    global _retriever
    if _retriever is None:
        from sre.config import get_settings

        _retriever = QdrantRetriever() if get_settings().sre_retriever == "qdrant" else MemoryRetriever()
    return _retriever
