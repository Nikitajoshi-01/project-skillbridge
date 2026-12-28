"""Conversational AI mentor as a corrective-RAG LangGraph.

rewrite (history -> standalone question)
  -> retrieve (multi-level knowledge retrieval + hybrid/MMR over the user's resume)
  -> grade (relevance check)  --irrelevant & attempts<2--> broaden (drop profile pin, global search) -> retrieve
  -> generate (grounded answer with sources)  | decline-gracefully when nothing relevant exists
"""
from __future__ import annotations

import logging
from typing import Any, Optional, TypedDict

from langgraph.graph import END, START, StateGraph

from ..analysis.mentor import doc_to_source
from ..config import get_settings
from ..knowledge import catalog
from ..knowledge.builder import sync_static_knowledge
from ..llm import llm_text
from ..retrieval import HybridMMRRetriever, MultiLevelRetriever, build_where
from ..stores import get_knowledge_store, get_resume_store

log = logging.getLogger("skillbridge.chat")

_REWRITE = (
    "[task:rewrite_query] Rewrite the user's latest question as one standalone search question, using the chat history to resolve "
    "pronouns and references. Output only the question, nothing else."
)
_ANSWER = (
    "[task:mentor_answer] You are SkillBridge, a friendly, practical career mentor. Answer using ONLY the context. If the context does not "
    "contain the answer, say what you do know from it and say clearly that you are unsure instead of guessing. Use short paragraphs or "
    "bullets, give concrete next steps, and mention resource names when helpful. Candidate background: {background}\n"
    "Target: {target}"
)


class ChatState(TypedDict, total=False):
    question: str
    standalone: str
    history: list[dict[str, str]]
    company_id: Optional[str]
    role_id: Optional[str]
    resume_id: Optional[str]
    gap_summary: str
    docs: list[Any]
    resume_docs: list[Any]
    relevant: bool
    attempts: int
    answer: str
    sources: list[dict[str, Any]]
    trace: list[str]


def rewrite_node(state: ChatState) -> dict:
    q = state["question"].strip()
    hist = state.get("history") or []
    if not hist:
        return {"standalone": q, "attempts": 0, "trace": ["rewrite: no history, kept question"]}
    convo = "\n".join(f"{m.get('role', 'user')}: {m.get('content', '')[:300]}" for m in hist[-6:])
    try:
        out = llm_text(_REWRITE, "Chat history:\n{convo}\n\nQuestion: {q}", {"convo": convo, "q": q})
        out = out.strip().strip('"')
        return {"standalone": out if 3 < len(out) < 300 else q, "attempts": 0, "trace": ["rewrite: used history"]}
    except Exception as exc:
        log.warning("rewrite failed: %s", exc)
        return {"standalone": q, "attempts": 0, "trace": ["rewrite: failed, kept question"]}


def retrieve_node(state: ChatState) -> dict:
    s = get_settings()
    store = get_knowledge_store()
    attempts = state.get("attempts", 0)
    pins: Optional[list[str]] = None
    if attempts == 0 and state.get("role_id"):
        cid, rid = state.get("company_id"), state["role_id"]
        pins = [f"{cid}::{rid}"] if cid and store.count({"profile_id": f"{cid}::{rid}"}) else [f"generic::{rid}"]
    retr = MultiLevelRetriever(store=store, profile_ids=pins, k_chunks=s.k, return_profiles=False, use_llm_queries=(attempts == 0))
    docs = retr.invoke(state["standalone"])
    resume_docs = []
    if state.get("resume_id"):
        resume_docs = HybridMMRRetriever(store=get_resume_store(), where=build_where(resume_id=state["resume_id"]), k=3, fetch_k=s.fetch_k,
                                         lambda_mult=s.mmr_lambda).invoke(state["standalone"])
    trace = list(state.get("trace", [])) + [f"retrieve#{attempts + 1}: pinned={pins or 'none'} -> {len(docs)} chunks, {len(resume_docs)} resume excerpts"]
    return {"docs": docs, "resume_docs": resume_docs, "trace": trace}


def grade_node(state: ChatState) -> dict:
    thr = get_settings().relevance_threshold
    cos = [(d.metadata.get("retrieval") or {}).get("cosine") for d in state.get("docs", [])]
    cos = [c for c in cos if c is not None]
    # lexical evidence also counts: a chunk found by both retrievers is relevant even if its cosine is modest
    both = any((d.metadata.get("retrieval") or {}).get("sparse_rank") and (d.metadata.get("retrieval") or {}).get("dense_rank") for d in state.get("docs", []))
    relevant = bool(cos) and (max(cos) >= thr or both)
    return {"relevant": relevant, "trace": list(state.get("trace", [])) + [f"grade: max_cosine={max(cos):.2f} relevant={relevant}" if cos else "grade: nothing retrieved"]}


def route_after_grade(state: ChatState) -> str:
    if state.get("relevant") or state.get("attempts", 0) >= 1:
        return "generate"
    return "broaden"


def broaden_node(state: ChatState) -> dict:
    return {"attempts": state.get("attempts", 0) + 1, "trace": list(state.get("trace", [])) + ["broaden: searching the whole knowledge base"]}


def generate_node(state: ChatState) -> dict:
    docs = state.get("docs", [])
    resume_docs = state.get("resume_docs", [])
    if not docs and not resume_docs:
        return {"answer": "I could not find anything relevant in my knowledge base for that. Try naming a skill, role or company (for example 'How do I prepare for the Amazon SDE intern OA?').", "sources": []}
    context = "\n".join(f"[{i + 1}] {d.page_content[:520]}" for i, d in enumerate(docs[:8]))
    if resume_docs:
        context += "\nFrom the candidate's resume:\n" + "\n".join(f"- {d.page_content[:300]}" for d in resume_docs)
    role = catalog.roles().get(state.get("role_id") or "", {}).get("title", "not specified")
    target = f"{catalog.company_name(state.get('company_id'))} {role}"
    answer = llm_text(_ANSWER, "Context:\n{context}\n\nQuestion: {q}", {
        "context": context[:6500], "q": state["standalone"], "background": state.get("gap_summary") or "not provided", "target": target})
    if not state.get("relevant"):
        answer += "\n\n(Note: my knowledge base had little directly relevant material, so treat this as general guidance.)"
    return {"answer": answer, "sources": [doc_to_source(d) for d in docs[:6]], "trace": list(state.get("trace", [])) + ["generate: done"]}


def build_chat_graph():
    g = StateGraph(ChatState)
    g.add_node("rewrite", rewrite_node)
    g.add_node("retrieve", retrieve_node)
    g.add_node("grade", grade_node)
    g.add_node("broaden", broaden_node)
    g.add_node("generate", generate_node)
    g.add_edge(START, "rewrite")
    g.add_edge("rewrite", "retrieve")
    g.add_edge("retrieve", "grade")
    g.add_conditional_edges("grade", route_after_grade, {"generate": "generate", "broaden": "broaden"})
    g.add_edge("broaden", "retrieve")
    g.add_edge("generate", END)
    return g.compile()


_graph = None


def ask_mentor(question: str, company: str = "Generic", role: Optional[str] = None, resume_id: Optional[str] = None,
               gap_summary: Optional[str] = None, history: Optional[list[dict[str, str]]] = None) -> dict[str, Any]:
    global _graph
    if _graph is None:
        _graph = build_chat_graph()
    sync_static_knowledge(get_knowledge_store())
    state: ChatState = {
        "question": question, "history": history or [], "company_id": catalog.resolve_company(company),
        "role_id": catalog.resolve_role(role) if role else None, "resume_id": resume_id, "gap_summary": gap_summary or "", "trace": [],
    }
    out = _graph.invoke(state)
    return {"answer": out["answer"], "sources": out.get("sources", []), "standalone_question": out.get("standalone"), "trace": out.get("trace", [])}
