"""KnowledgeStore: a Chroma collection (dense) + cached BM25 indexes (sparse) behind one interface."""
from __future__ import annotations

import json
import logging
import re
import threading
from pathlib import Path
from typing import Any, Optional

import numpy as np
from chromadb.config import Settings as ChromaSettings
from langchain_chroma import Chroma
from langchain_core.documents import Document
from langchain_core.embeddings import Embeddings
from rank_bm25 import BM25Okapi

log = logging.getLogger("skillbridge.store")
_TOKEN = re.compile(r"[a-z0-9+#.]+")


def tokenize(text: str) -> list[str]:
    # keep c++, c#, node.js intact; strip trailing dots
    return [t.strip(".") for t in _TOKEN.findall(text.lower()) if t.strip(".")]


def build_where(**filters: Any) -> Optional[dict]:
    """Build a Chroma metadata filter. A list value means $in; several keys are AND-ed. None values are ignored."""
    clauses = []
    for key, value in filters.items():
        if value is None:
            continue
        if isinstance(value, (list, tuple, set)):
            vals = list(value)
            if not vals:
                continue
            clauses.append({key: {"$in": vals}} if len(vals) > 1 else {key: vals[0]})
        else:
            clauses.append({key: value})
    if not clauses:
        return None
    return clauses[0] if len(clauses) == 1 else {"$and": clauses}


def _doc(id_: str, text: str, meta: dict) -> Document:
    meta = dict(meta or {})
    meta.setdefault("doc_id", id_)
    return Document(page_content=text, metadata=meta, id=id_)


class KnowledgeStore:
    """Persistent vector store with a lazily built, version-invalidated BM25 index per metadata filter."""

    def __init__(self, name: str, persist_dir: Path, embeddings: Embeddings):
        self.name = name
        self.embeddings = embeddings
        persist = str(persist_dir)
        self.vectorstore = Chroma(
            collection_name=name,
            embedding_function=embeddings,
            persist_directory=persist,
            client_settings=ChromaSettings(anonymized_telemetry=False, is_persistent=True, persist_directory=persist),
            collection_metadata={"hnsw:space": "cosine"},
        )
        self._lock = threading.RLock()
        self._version = 0
        self._bm25: dict[str, tuple[int, BM25Okapi, list[Document], list[set]]] = {}

    # ------------------------------------------------------------------ writes
    def add(self, docs: list[Document], batch_size: int = 48) -> int:
        """Upsert documents (ids come from metadata['doc_id'])."""
        if not docs:
            return 0
        with self._lock:
            for i in range(0, len(docs), batch_size):
                batch = docs[i : i + batch_size]
                self.vectorstore.add_documents(batch, ids=[d.metadata["doc_id"] for d in batch])
            self._version += 1
        return len(docs)

    def delete(self, where: dict) -> None:
        with self._lock:
            self.vectorstore.delete(where=where)
            self._version += 1

    # ------------------------------------------------------------------ reads
    def count(self, where: Optional[dict] = None) -> int:
        res = self.vectorstore.get(where=where, include=[])
        return len(res.get("ids", []))

    def get_docs(self, where: Optional[dict] = None) -> list[Document]:
        res = self.vectorstore.get(where=where, include=["documents", "metadatas"])
        ids = res.get("ids") or []
        texts = res.get("documents") or []
        metas = res.get("metadatas") or []
        return [_doc(i, t, m) for i, t, m in zip(ids, texts, metas)]

    def dense(self, query_vec: list[float], k: int, where: Optional[dict] = None) -> list[tuple[Document, float]]:
        """Dense top-k. Returns (doc, cosine_similarity)."""
        n = self.count(where)
        if n == 0:
            return []
        pairs = self.vectorstore.similarity_search_by_vector_with_relevance_scores(query_vec, k=min(k, n), filter=where)
        out = []
        for doc, dist in pairs:
            doc.metadata.setdefault("doc_id", doc.id or "")
            out.append((doc, 1.0 - float(dist)))  # collection uses cosine distance
        return out

    def bm25(self, query: str, k: int, where: Optional[dict] = None) -> list[tuple[Document, float]]:
        key = json.dumps(where, sort_keys=True, default=str)
        with self._lock:
            cached = self._bm25.get(key)
            if cached is None or cached[0] != self._version:
                docs = self.get_docs(where)
                if not docs:
                    return []
                toks = [tokenize(d.page_content) or ["_"] for d in docs]
                index = BM25Okapi(toks)
                cached = (self._version, index, docs, [set(t) for t in toks])
                self._bm25[key] = cached
                if len(self._bm25) > 64:  # bound memory: drop oldest entries
                    for old in list(self._bm25)[:16]:
                        self._bm25.pop(old, None)
            _, index, docs, tokset = cached
        q = tokenize(query)
        if not q:
            return []
        scores = index.get_scores(q)
        qset = set(q)
        order = np.argsort(-scores, kind="stable")
        # BM25 idf is 0 for terms present in ~half the corpus (tiny corpora), so gate on lexical overlap, not score > 0
        hits = [i for i in order if qset & tokset[i]][:k]
        return [(docs[i], float(scores[i])) for i in hits]

    def embeddings_for(self, ids: list[str]) -> dict[str, np.ndarray]:
        if not ids:
            return {}
        res = self.vectorstore.get(ids=ids, include=["embeddings"])
        got_ids = res.get("ids") or []
        vecs = res.get("embeddings")
        if vecs is None:
            return {}
        return {i: np.asarray(v, dtype=np.float64) for i, v in zip(got_ids, vecs)}
