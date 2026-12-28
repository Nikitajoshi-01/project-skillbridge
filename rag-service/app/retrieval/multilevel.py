"""Multi-level (hierarchical) retrieval.

Level 1  coarse   find the relevant company/role *profiles*          (metadata level = "profile")
Level 2  fine     retrieve detail chunks, restricted to those profiles (+ their generic role profile + global docs)

Narrowing the search space first keeps retrieval precise as the knowledge base grows to many companies and roles.
"""
from __future__ import annotations

from typing import Any, Optional

from langchain_core.callbacks import CallbackManagerForRetrieverRun
from langchain_core.documents import Document
from langchain_core.retrievers import BaseRetriever
from pydantic import ConfigDict

from ..config import get_settings
from .hybrid import HybridMMRRetriever
from .multi_query import MultiQueryFusionRetriever
from .store import build_where


class MultiLevelRetriever(BaseRetriever):
    store: Any
    profile_ids: Optional[list[str]] = None  # pin the target profile(s) to skip level 1
    k_profiles: int = 2
    k_chunks: int = 8
    include_global: bool = True
    chunk_types: Optional[list[str]] = None  # restrict level-2 to e.g. ["interview", "tips"]
    use_multi_query: bool = True
    use_llm_queries: bool = True
    return_profiles: bool = True

    model_config = ConfigDict(arbitrary_types_allowed=True)

    def _get_relevant_documents(self, query: str, *, run_manager: Optional[CallbackManagerForRetrieverRun] = None) -> list[Document]:
        s = get_settings()
        profile_docs: list[Document] = []
        if self.profile_ids:
            pids = list(self.profile_ids)
        else:
            level1 = HybridMMRRetriever(
                store=self.store, where=build_where(level="profile"), k=self.k_profiles, fetch_k=s.fetch_k,
                lambda_mult=s.mmr_lambda,
            )
            profile_docs = level1.invoke(query)
            pids = [d.metadata["profile_id"] for d in profile_docs]

        # inheritance: company profiles also inherit the generic profile of the same role
        for pid in list(pids):
            if "::" in pid:
                pids.append("generic::" + pid.split("::", 1)[1])
        if self.include_global:
            pids.append("global")
        pids = list(dict.fromkeys(pids))

        level2 = HybridMMRRetriever(
            store=self.store, where=build_where(level="chunk", profile_id=pids, type=self.chunk_types),
            k=self.k_chunks, fetch_k=s.fetch_k, lambda_mult=s.mmr_lambda,
        )
        retriever: BaseRetriever = (
            MultiQueryFusionRetriever(retriever=level2, n_queries=s.multi_query_n, k=self.k_chunks, use_llm=self.use_llm_queries)
            if self.use_multi_query else level2
        )
        chunks = retriever.invoke(query)

        out: list[Document] = []
        if self.return_profiles:
            for d in profile_docs:
                meta = dict(d.metadata)
                meta["hop"] = 1
                out.append(Document(page_content=d.page_content, metadata=meta, id=d.id))
        for d in chunks:
            meta = dict(d.metadata)
            meta["hop"] = 2
            out.append(Document(page_content=d.page_content, metadata=meta, id=d.id))
        return out
