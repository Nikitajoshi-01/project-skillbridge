"""Singleton vector stores. Collection names include the embedding model so switching models never mixes dimensions."""
from __future__ import annotations

import re
from functools import lru_cache

from .config import get_settings
from .llm import get_embeddings
from .retrieval.store import KnowledgeStore


def _slug(s: str) -> str:
    return re.sub(r"[^a-zA-Z0-9]+", "_", s).strip("_").lower()[:40] or "default"


def _model_tag() -> str:
    s = get_settings()
    return "fake" if s.fake_models else _slug(s.embed_model)


@lru_cache(maxsize=1)
def get_knowledge_store() -> KnowledgeStore:
    return KnowledgeStore(f"sb_knowledge_{_model_tag()}", get_settings().chroma_dir, get_embeddings())


@lru_cache(maxsize=1)
def get_resume_store() -> KnowledgeStore:
    return KnowledgeStore(f"sb_resumes_{_model_tag()}", get_settings().chroma_dir, get_embeddings())
