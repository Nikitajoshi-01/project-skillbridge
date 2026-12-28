"""Query-based retrieval: an LLM rewrites the question into several search queries; results are fused with RRF."""
from __future__ import annotations

import logging
import re
from functools import lru_cache
from typing import Any, Optional

from langchain_core.callbacks import CallbackManagerForRetrieverRun
from langchain_core.documents import Document
from langchain_core.retrievers import BaseRetriever
from pydantic import ConfigDict

from ..llm import llm_json
from ..models import QueryVariants
from .fusion import rrf_fuse

log = logging.getLogger("skillbridge.multiquery")

_SYSTEM = (
    "[task:query_variants] You help a career-guidance search engine. Rewrite the user's question into {n} different, "
    "short search queries (max 14 words each) that would retrieve relevant documents about job requirements, interview "
    "process, preparation tips, projects or learning resources. Vary the wording and angle. Do NOT answer the question. "
    'Return JSON: {{"queries": ["...", "..."]}}'
)


def heuristic_variants(question: str, n: int) -> list[str]:
    """LLM-free fallback so retrieval still works when the model is slow or unavailable."""
    words = [w for w in re.findall(r"[A-Za-z0-9+#.]+", question) if len(w) > 2]
    core = " ".join(words[:10])
    candidates = [f"{core} requirements", f"how to prepare {core}", f"{core} interview tips and skills"]
    return candidates[:n]


@lru_cache(maxsize=256)
def _cached_variants(question: str, n: int, use_llm: bool) -> tuple[str, ...]:
    variants: list[str] = []
    if use_llm:
        res = llm_json(_SYSTEM, "Question: {question}", {"n": n, "question": question}, QueryVariants, retries=0)
        if res:
            variants = [q for q in res.queries if q.strip()][:n]
    if not variants:
        variants = heuristic_variants(question, n)
    return tuple(variants)


def generate_query_variants(question: str, n: int = 3, use_llm: bool = True) -> list[str]:
    return list(_cached_variants(question.strip(), n, use_llm))


class MultiQueryFusionRetriever(BaseRetriever):
    """Runs the wrapped retriever for the original question plus LLM-generated variants, then fuses with RRF."""

    retriever: Any
    n_queries: int = 3
    k: int = 8
    use_llm: bool = True
    include_original: bool = True

    model_config = ConfigDict(arbitrary_types_allowed=True)

    def _get_relevant_documents(self, query: str, *, run_manager: Optional[CallbackManagerForRetrieverRun] = None) -> list[Document]:
        queries = generate_query_variants(query, self.n_queries, self.use_llm)
        if self.include_original:
            queries = [query] + [q for q in queries if q.lower() != query.lower()]
        rankings: list[list[str]] = []
        docs: dict[str, Document] = {}
        hit_queries: dict[str, list[int]] = {}
        for qi, q in enumerate(queries):
            try:
                results = self.retriever.invoke(q)
            except Exception as exc:  # one failing query must not sink the rest
                log.warning("sub-query failed (%s): %s", q, exc)
                continue
            ids = []
            for d in results:
                did = d.metadata["doc_id"]
                docs.setdefault(did, d)
                hit_queries.setdefault(did, []).append(qi)
                ids.append(did)
            rankings.append(ids)
        if not rankings:
            return []
        fused = rrf_fuse(rankings)
        top = sorted(fused, key=fused.get, reverse=True)[: self.k]
        out = []
        for did in top:
            d = docs[did]
            meta = dict(d.metadata)
            meta["multi_query"] = {"queries_hit": len(hit_queries[did]), "of": len(queries), "fused": round(fused[did], 5)}
            out.append(Document(page_content=d.page_content, metadata=meta, id=did))
        return out
