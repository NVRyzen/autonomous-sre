"""Measure retrieval quality on labelled incident queries.

Recall@k here = fraction of a query's relevant documents found in the top-k results,
averaged over queries. Also reports Hit@k (any relevant doc in top-k) and MRR.

    python evals/run_retrieval_eval.py [--k 5]
"""

import argparse
import json
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "src"))

from sre.rag.retriever import get_retriever  # noqa: E402


def evaluate(k: int = 5) -> dict:
    queries = json.loads((Path(__file__).parent / "retrieval_queries.json").read_text())
    retriever = get_retriever()
    recall = hit = mrr = 0.0
    misses = []
    for q in queries:
        hits = retriever.search(q["query"], k=k, services=q["services"] or None)
        got = [h.chunk.doc_id for h in hits]
        rel = set(q["relevant"])
        found = rel & set(got)
        recall += len(found) / len(rel)
        hit += bool(found)
        rank = next((i for i, d in enumerate(got, 1) if d in rel), None)
        mrr += 1 / rank if rank else 0
        if found != rel:
            misses.append({"query": q["query"], "missing": sorted(rel - found), "got": got})
    n = len(queries)
    return {"queries": n, f"recall@{k}": round(recall / n, 3), f"hit@{k}": round(hit / n, 3),
            "mrr": round(mrr / n, 3), "misses": misses}


if __name__ == "__main__":
    ap = argparse.ArgumentParser()
    ap.add_argument("--k", type=int, default=5)
    res = evaluate(ap.parse_args().k)
    misses = res.pop("misses")
    print(json.dumps(res, indent=2))
    for m in misses:
        print(f"  MISS {m['missing']} for '{m['query']}' -> {m['got']}")
