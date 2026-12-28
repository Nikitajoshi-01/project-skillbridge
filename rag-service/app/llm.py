"""Model factory: Ollama chat + embeddings (local/offline), plus tolerant JSON helpers."""
from __future__ import annotations

import json
import logging
import re
from functools import lru_cache
from typing import Any, Optional, Type, TypeVar

import httpx
from langchain_core.embeddings import Embeddings
from langchain_core.language_models import BaseChatModel
from langchain_core.output_parsers import StrOutputParser
from langchain_core.prompts import ChatPromptTemplate
from pydantic import BaseModel, ValidationError

from .config import get_settings

log = logging.getLogger("skillbridge.llm")
T = TypeVar("T", bound=BaseModel)


@lru_cache(maxsize=1)
def get_embeddings() -> Embeddings:
    s = get_settings()
    if s.fake_models:
        from .testing import HashingEmbeddings

        return HashingEmbeddings()
    from langchain_ollama import OllamaEmbeddings

    return OllamaEmbeddings(model=s.embed_model, base_url=s.ollama_base_url)


@lru_cache(maxsize=4)
def get_llm(json_mode: bool = False, temperature: float = 0.1):
    """Chat model. json_mode forces Ollama's JSON-constrained decoding."""
    s = get_settings()
    if s.fake_models:
        from .testing import ScriptedChat

        return ScriptedChat(json_mode=json_mode)
    from langchain_ollama import ChatOllama

    kwargs: dict[str, Any] = dict(
        model=s.chat_model,
        base_url=s.ollama_base_url,
        temperature=temperature,
        num_ctx=s.num_ctx,
        client_kwargs={"timeout": s.llm_timeout},
    )
    if json_mode:
        kwargs["format"] = "json"
    return ChatOllama(**kwargs)


# ---------------------------------------------------------------- JSON helpers
_FENCE = re.compile(r"^```(?:json)?\s*|\s*```$", re.IGNORECASE)


def parse_json_loose(text: str) -> Any:
    """Parse JSON from model output that may include code fences or surrounding prose."""
    if text is None:
        raise ValueError("empty model output")
    cleaned = _FENCE.sub("", text.strip())
    try:
        return json.loads(cleaned)
    except json.JSONDecodeError:
        pass
    start_candidates = [i for i in (cleaned.find("{"), cleaned.find("[")) if i != -1]
    if not start_candidates:
        raise ValueError("no JSON found in model output")
    start = min(start_candidates)
    end = max(cleaned.rfind("}"), cleaned.rfind("]"))
    if end <= start:
        raise ValueError("unterminated JSON in model output")
    return json.loads(cleaned[start : end + 1])


def llm_json(system: str, human: str, variables: dict[str, Any], model: Type[T], retries: int = 1) -> Optional[T]:
    """Run a JSON-mode chain and validate with pydantic. Returns None on failure so callers can fall back."""
    prompt = ChatPromptTemplate.from_messages([("system", system), ("human", human)])
    chain = prompt | get_llm(json_mode=True) | StrOutputParser()
    for attempt in range(retries + 1):
        try:
            raw = chain.invoke(variables)
            data = parse_json_loose(raw)
            if isinstance(data, list):
                data = {"items": data}
            return model.model_validate(data)
        except (ValueError, ValidationError, json.JSONDecodeError) as exc:
            log.warning("llm_json validation failed (attempt %d): %s", attempt + 1, exc)
        except Exception as exc:  # connection errors, timeouts
            log.warning("llm_json call failed (attempt %d): %s", attempt + 1, exc)
            break
    return None


def llm_text(system: str, human: str, variables: dict[str, Any]) -> str:
    prompt = ChatPromptTemplate.from_messages([("system", system), ("human", human)])
    chain = prompt | get_llm(json_mode=False) | StrOutputParser()
    return chain.invoke(variables).strip()


# ---------------------------------------------------------------- health
def ollama_health() -> dict[str, Any]:
    s = get_settings()
    if s.fake_models:
        return {"reachable": True, "fake_models": True, "chat_model": s.chat_model, "embed_model": s.embed_model,
                "chat_model_available": True, "embed_model_available": True}
    info: dict[str, Any] = {
        "reachable": False, "fake_models": False, "chat_model": s.chat_model, "embed_model": s.embed_model,
        "chat_model_available": False, "embed_model_available": False,
    }
    try:
        r = httpx.get(f"{s.ollama_base_url}/api/tags", timeout=3)
        r.raise_for_status()
        names = {m.get("name", "") for m in r.json().get("models", [])}
        base = {n.split(":")[0] for n in names}

        def has(model: str) -> bool:
            return model in names or (":" not in model and model in base) or f"{model}:latest" in names

        info.update(reachable=True, chat_model_available=has(s.chat_model), embed_model_available=has(s.embed_model))
        info["installed_models"] = sorted(names)
    except Exception as exc:
        info["error"] = str(exc)
    return info


def require_ollama() -> None:
    """Raise a helpful error before a long job starts if Ollama or the models are missing."""
    h = ollama_health()
    s = get_settings()
    if not h["reachable"]:
        raise RuntimeError(f"Ollama is not reachable at {s.ollama_base_url}. Start it with `ollama serve`.")
    missing = [m for m, ok in ((s.chat_model, h["chat_model_available"]), (s.embed_model, h["embed_model_available"])) if not ok]
    if missing:
        raise RuntimeError("Missing Ollama model(s): " + ", ".join(missing) + ". Run: " + " && ".join(f"ollama pull {m}" for m in missing))
