from __future__ import annotations

import os
from dataclasses import dataclass
from functools import lru_cache
from pathlib import Path

from dotenv import load_dotenv

load_dotenv()

ROOT = Path(__file__).resolve().parent.parent
KNOWLEDGE_DATA_DIR = Path(__file__).resolve().parent / "knowledge" / "data"


def _bool(name: str, default: bool) -> bool:
    raw = os.getenv(name)
    if raw is None:
        return default
    return raw.strip().lower() in {"1", "true", "yes", "on"}


@dataclass(frozen=True)
class Settings:
    ollama_base_url: str
    chat_model: str
    embed_model: str
    num_ctx: int
    llm_timeout: int
    data_dir: Path
    fetch_k: int
    k: int
    mmr_lambda: float
    multi_query_n: int
    allow_web_ingest: bool
    web_max_pages: int
    workers: int
    fake_models: bool
    relevance_threshold: float

    @property
    def chroma_dir(self) -> Path:
        return self.data_dir / "chroma"

    @property
    def state_dir(self) -> Path:
        return self.data_dir / "state"


@lru_cache(maxsize=1)
def get_settings() -> Settings:
    data_dir = Path(os.getenv("RAG_DATA_DIR", str(ROOT / "data"))).resolve()
    fake = _bool("SKILLBRIDGE_FAKE_MODELS", False)
    settings = Settings(
        ollama_base_url=os.getenv("OLLAMA_BASE_URL", "http://localhost:11434"),
        chat_model=os.getenv("OLLAMA_CHAT_MODEL", "llama3.2:3b"),
        embed_model=os.getenv("OLLAMA_EMBED_MODEL", "nomic-embed-text"),
        num_ctx=int(os.getenv("OLLAMA_NUM_CTX", "4096")),
        llm_timeout=int(os.getenv("OLLAMA_TIMEOUT", "300")),
        data_dir=data_dir,
        fetch_k=int(os.getenv("RETRIEVAL_FETCH_K", "24")),
        k=int(os.getenv("RETRIEVAL_K", "6")),
        mmr_lambda=float(os.getenv("MMR_LAMBDA", "0.6")),
        multi_query_n=int(os.getenv("MULTI_QUERY_N", "3")),
        allow_web_ingest=_bool("ALLOW_WEB_INGEST", True),
        web_max_pages=int(os.getenv("WEB_MAX_PAGES", "5")),
        workers=max(1, int(os.getenv("RAG_WORKERS", "1"))),
        fake_models=fake,
        # hash embeddings have a very different cosine scale than real embeddings
        relevance_threshold=0.05 if fake else 0.30,
    )
    settings.chroma_dir.mkdir(parents=True, exist_ok=True)
    settings.state_dir.mkdir(parents=True, exist_ok=True)
    return settings
