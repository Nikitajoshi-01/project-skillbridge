"""Deterministic stand-ins for Ollama so the whole pipeline can be exercised offline in CI.

Enabled only with SKILLBRIDGE_FAKE_MODELS=true. Never used for real analyses.
"""
from __future__ import annotations

import hashlib
import json
import re
from typing import Any, List, Optional

import numpy as np
from langchain_core.callbacks import CallbackManagerForLLMRun
from langchain_core.embeddings import Embeddings
from langchain_core.language_models import BaseChatModel
from langchain_core.messages import AIMessage, BaseMessage
from langchain_core.outputs import ChatGeneration, ChatResult

_TOKEN = re.compile(r"[a-z0-9+#.]+")
DIM = 384


def _tokens(text: str) -> list[str]:
    toks = _TOKEN.findall(text.lower())
    return toks + [f"{a}_{b}" for a, b in zip(toks, toks[1:])]


class HashingEmbeddings(Embeddings):
    """Bag-of-words (+bigram) hashing embeddings, L2 normalised. Good enough to give meaningful cosine scores in tests."""

    def _embed(self, text: str) -> list[float]:
        v = np.zeros(DIM, dtype=np.float64)
        for tok in _tokens(text):
            h = int(hashlib.md5(tok.encode()).hexdigest(), 16)
            v[h % DIM] += 1.0
        n = np.linalg.norm(v)
        return (v / n if n else v).tolist()

    def embed_documents(self, texts: List[str]) -> List[List[float]]:
        return [self._embed(t) for t in texts]

    def embed_query(self, text: str) -> List[float]:
        return self._embed(text)


class ScriptedChat(BaseChatModel):
    """Returns canned-but-plausible outputs keyed by a [task:name] tag in the system prompt."""

    json_mode: bool = False

    @property
    def _llm_type(self) -> str:
        return "scripted-fake"

    def _generate(self, messages: List[BaseMessage], stop: Optional[List[str]] = None,
                  run_manager: Optional[CallbackManagerForLLMRun] = None, **kwargs: Any) -> ChatResult:
        system = str(messages[0].content) if messages else ""
        human = str(messages[-1].content) if messages else ""
        m = re.search(r"\[task:([a-z_]+)\]", system)
        task = m.group(1) if m else ""
        out = self._respond(task, human)
        return ChatResult(generations=[ChatGeneration(message=AIMessage(content=out))])

    def _respond(self, task: str, human: str) -> str:
        if task == "resume_extract":
            return json.dumps({
                "name": "Test Candidate", "headline": "CS undergraduate",
                "skills": ["Figma", "Totally Hallucinated Skill"],
                "projects": [{"name": "Demo Project", "tech": ["React", "Node.js"], "summary": "built it"}, "bad-entry"],
                "experience": [], "education": [{"degree": "B.Tech", "institution": "Test University", "year": "2026"}],
                "certifications": [], "achievements": [],
            })
        if task == "query_variants":
            q = re.search(r"Question:\s*(.+)", human)
            base = (q.group(1) if q else "skills").strip()
            return json.dumps({"queries": [f"{base} requirements", f"how to prepare: {base}", f"{base} interview tips"]})
        if task == "mentor_recs":
            return json.dumps({
                "headline": "Solid base; close the DSA gap first.",
                "strengths": ["Relevant projects"], "improvement_scopes": ["Strengthen data structures and algorithms"],
                "priorities": ["Practice 2 problems daily"], "interview_tips": ["Think aloud"],
                "project_ideas": ["Build a URL shortener"], "resume_tips": ["Quantify project impact"],
                "phase_guidance": ["Start with fundamentals.", "Then deepen role-specific skills.", "Finish with polish and mocks."],
            })
        if task == "mentor_answer":
            ctx = re.search(r"Context:\s*(.+)", human, re.S)
            snippet = (ctx.group(1).strip().splitlines() or [""])[0][:160] if ctx else ""
            return f"(fake answer) Based on your context: {snippet}"
        if task == "rewrite_query":
            q = re.search(r"Question:\s*(.+)", human)
            return (q.group(1) if q else human).strip()
        if task == "web_extract":
            return json.dumps({"summary": "Fake summary", "required": ["Python", "Data Structures"], "preferred": ["Docker"],
                               "interview": ["Coding round"], "tips": ["Practice"]})
        return "{}" if self.json_mode else "OK"
