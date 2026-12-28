"""Hybrid retrieval: dense (Chroma) + sparse (BM25) -> Reciprocal Rank Fusion -> MMR diversification."""
from __future__ import annotations

from typing import Any, Optional

import numpy as np
from langchain_core.callbacks import CallbackManagerForRetrieverRun
from langchain_core.documents import Document
from langchain_core.retrievers import BaseRetriever
from pydantic import ConfigDict

from .fusion import mmr_select, rrf_fuse


class HybridMMRRetriever(BaseRetriever):
    """A LangChain retriever that

    1. runs dense vector search and BM25 keyword search over the same (metadata-filtered) corpus,
    2. fuses both rankings with weighted Reciprocal Rank Fusion,
    3. re-ranks the fused pool with Maximal Marginal Relevance so results are relevant *and* diverse.
    """

    store: Any
    where: Optional[dict] = None
    k: int = 6
    fetch_k: int = 24
    lambda_mult: float = 0.6
    dense_weight: float = 1.0
    sparse_weight: float = 1.0
    use_mmr: bool = True

    model_config = ConfigDict(arbitrary_types_allowed=True)

    def _get_relevant_documents(self, query: str, *, run_manager: Optional[CallbackManagerForRetrieverRun] = None) -> list[Document]:
        return self.search(query)

    def search(self, query: str) -> list[Document]:
        qvec = self.store.embeddings.embed_query(query)
        dense = self.store.dense(qvec, self.fetch_k, self.where)
        sparse = self.store.bm25(query, self.fetch_k, self.where)

        by_id: dict[str, Document] = {}
        dense_rank: list[str] = []
        sparse_rank: list[str] = []
        for d, _ in dense:
            by_id[d.metadata["doc_id"]] = d
            dense_rank.append(d.metadata["doc_id"])
        for d, _ in sparse:
            by_id.setdefault(d.metadata["doc_id"], d)
            sparse_rank.append(d.metadata["doc_id"])
        if not by_id:
            return []

        fused = rrf_fuse([dense_rank, sparse_rank], [self.dense_weight, self.sparse_weight])
        pool = sorted(fused, key=fused.get, reverse=True)[: self.fetch_k]

        vecs = self.store.embeddings_for(pool)
        q = np.asarray(qvec, dtype=np.float64)
        qn = np.linalg.norm(q) or 1.0

        def cosine(i: str) -> Optional[float]:
            v = vecs.get(i)
            if v is None:
                return None
            vn = np.linalg.norm(v) or 1.0
            return float(v @ q / (vn * qn))

        final_ids: list[str]
        if self.use_mmr and len(pool) > 1:
            with_vec = [i for i in pool if i in vecs]
            if len(with_vec) > 1:
                picked = mmr_select(
                    q, np.stack([vecs[i] for i in with_vec]), self.k, self.lambda_mult,
                    prior=np.array([fused[i] for i in with_vec]),
                )
                final_ids = [with_vec[j] for j in picked]
            else:
                final_ids = pool[: self.k]
        else:
            final_ids = pool[: self.k]

        out: list[Document] = []
        for rank, doc_id in enumerate(final_ids, start=1):
            d = by_id[doc_id]
            meta = dict(d.metadata)
            meta["retrieval"] = {
                "rank": rank,
                "rrf": round(fused[doc_id], 5),
                "dense_rank": dense_rank.index(doc_id) + 1 if doc_id in dense_rank else None,
                "sparse_rank": sparse_rank.index(doc_id) + 1 if doc_id in sparse_rank else None,
                "cosine": cosine(doc_id),
            }
            out.append(Document(page_content=d.page_content, metadata=meta, id=doc_id))
        return out
