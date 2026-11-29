"""Index the knowledge base into Qdrant with dense + sparse (BM25) named vectors.

    python -m sre.rag.ingest
"""

from __future__ import annotations

import uuid

from sre.config import get_settings
from sre.rag.documents import load_chunks
from sre.rag.retriever import QdrantRetriever


def main() -> None:
    from fastembed import SparseTextEmbedding, TextEmbedding
    from qdrant_client import QdrantClient, models

    s = get_settings()
    chunks = load_chunks()
    dense = TextEmbedding(QdrantRetriever.DENSE_MODEL)
    sparse = SparseTextEmbedding(QdrantRetriever.SPARSE_MODEL)
    texts = [f"{c.text}\nsignals: {' '.join(c.signals)}" for c in chunks]
    dense_vecs = list(dense.embed(texts))
    sparse_vecs = list(sparse.embed(texts))

    client = QdrantClient(url=s.qdrant_url)
    if client.collection_exists(s.qdrant_collection):
        client.delete_collection(s.qdrant_collection)
    client.create_collection(
        s.qdrant_collection,
        vectors_config={"dense": models.VectorParams(size=len(dense_vecs[0]),
                                                     distance=models.Distance.COSINE)},
        sparse_vectors_config={"sparse": models.SparseVectorParams(modifier=models.Modifier.IDF)},
    )
    client.upsert(
        s.qdrant_collection,
        points=[
            models.PointStruct(
                id=str(uuid.uuid5(uuid.NAMESPACE_URL, c.id)),
                vector={
                    "dense": dv.tolist(),
                    "sparse": models.SparseVector(indices=sv.indices.tolist(), values=sv.values.tolist()),
                },
                payload=c.payload(),
            )
            for c, dv, sv in zip(chunks, dense_vecs, sparse_vecs, strict=True)
        ],
    )
    print(f"Indexed {len(chunks)} chunks into '{s.qdrant_collection}'")


if __name__ == "__main__":
    main()
