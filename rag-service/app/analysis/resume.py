"""Resume understanding as a LangGraph RAG pipeline.

parse -> chunk_and_index -> retrieve_sections (multi-query hybrid+MMR, filtered to this resume)
      -> extract (LLM JSON, grounded in the retrieved chunks) -> ground_and_score (deterministic verification + levels)
"""
from __future__ import annotations

import logging
import re
from typing import Any, Optional, TypedDict

from langgraph.graph import END, START, StateGraph

from ..config import get_settings
from ..ingest.resume_parser import chunk_resume, extract_text, split_sections
from ..knowledge.taxonomy import get_taxonomy, squash
from ..llm import llm_json
from ..models import ResumeExtraction
from ..retrieval import HybridMMRRetriever, MultiQueryFusionRetriever, build_where
from ..stores import get_resume_store

log = logging.getLogger("skillbridge.resume")

SECTION_QUERIES = {
    "skills": "technical skills programming languages frameworks tools technologies databases",
    "projects": "projects built developed implemented application system using technologies",
    "experience": "work experience internship company role responsibilities achievements",
    "education": "education degree university college cgpa grade graduation year",
    "certs": "certifications courses awards achievements rankings competitive programming rating hackathon",
}

_EXTRACT_SYSTEM = (
    "[task:resume_extract] You extract structured data from resume excerpts. Use ONLY information that appears in the "
    "excerpts; never invent skills, employers or dates. Return JSON with keys: name (string), headline (string), "
    "skills (array of strings: technologies, tools, languages, concepts explicitly mentioned), "
    "projects (array of {{name, tech (array), summary}}), experience (array of {{company, role, duration, tech (array), summary}}), "
    "education (array of {{degree, institution, year, score}}), certifications (array of strings), achievements (array of strings). "
    "Use empty arrays or strings when something is missing."
)


class ResumeState(TypedDict, total=False):
    resume_id: str
    user_id: str
    filename: str
    raw_bytes: bytes
    text: str
    chunks: int
    context: dict[str, list[dict[str, Any]]]
    extraction: dict[str, Any]
    profile: dict[str, Any]
    warnings: list[str]


# ------------------------------------------------------------------ nodes
def parse_node(state: ResumeState) -> dict:
    text = state.get("text") or extract_text(state.get("filename", ""), state["raw_bytes"])
    return {"text": text, "raw_bytes": b""}  # drop bytes from state once parsed


def index_node(state: ResumeState) -> dict:
    store = get_resume_store()
    store.delete({"resume_id": state["resume_id"]}) if store.count({"resume_id": state["resume_id"]}) else None
    docs = chunk_resume(state["resume_id"], state["text"], state.get("user_id", ""))
    store.add(docs)
    return {"chunks": len(docs)}


def retrieve_node(state: ResumeState) -> dict:
    s = get_settings()
    store = get_resume_store()
    where = build_where(resume_id=state["resume_id"])
    base = HybridMMRRetriever(store=store, where=where, k=4, fetch_k=s.fetch_k, lambda_mult=s.mmr_lambda)
    retriever = MultiQueryFusionRetriever(retriever=base, n_queries=2, k=5, use_llm=False)  # heuristic variants: fast, deterministic
    context: dict[str, list[dict[str, Any]]] = {}
    for name, q in SECTION_QUERIES.items():
        hits = retriever.invoke(q)
        context[name] = [{"doc_id": d.metadata["doc_id"], "section": d.metadata.get("section"), "text": d.page_content} for d in hits]
    return {"context": context}


def extract_node(state: ResumeState) -> dict:
    warnings = list(state.get("warnings", []))
    seen: set[str] = set()
    parts: list[str] = []
    for hits in state["context"].values():
        for h in hits:
            if h["doc_id"] not in seen:
                seen.add(h["doc_id"])
                parts.append(h["text"])
    excerpt = "\n---\n".join(parts)[:7000]
    res = llm_json(_EXTRACT_SYSTEM, "Resume excerpts:\n{excerpt}", {"excerpt": excerpt}, ResumeExtraction, retries=1)
    if res is None:
        warnings.append("The local LLM could not structure the resume; used keyword extraction only.")
        return {"extraction": ResumeExtraction().model_dump(), "warnings": warnings}
    return {"extraction": res.model_dump(), "warnings": warnings}


def _section_texts(text: str) -> dict[str, str]:
    out: dict[str, list[str]] = {}
    for name, body in split_sections(text):
        out.setdefault(name, []).append(body)
    return {k: "\n".join(v) for k, v in out.items()}


def _grounded(label: str, haystack_squashed: str) -> bool:
    sq = squash(label)
    return len(sq) >= 2 and sq in haystack_squashed


def ground_node(state: ResumeState) -> dict:
    """Verify LLM output against the resume text, add deterministic taxonomy matches and estimate proficiency."""
    tax = get_taxonomy()
    text = state["text"]
    ex = ResumeExtraction.model_validate(state.get("extraction") or {})
    warnings = list(state.get("warnings", []))
    hay = squash(text)
    sections = _section_texts(text)

    # --- evidence by section (deterministic, from the resume itself)
    evidence: dict[str, dict[str, Any]] = {}

    def add(sid: str, section: str, weight: float, note: str = "") -> None:
        e = evidence.setdefault(sid, {"score": 0.0, "sections": {}, "notes": []})
        e["score"] += weight
        e["sections"][section] = e["sections"].get(section, 0) + 1
        if note and note not in e["notes"] and len(e["notes"]) < 3:
            e["notes"].append(note)

    # skills section (declared) -> 1.0 each
    for sid in tax.find(sections.get("skills", "")):
        add(sid, "skills", 1.0)

    # per-project and per-experience evidence: prefer LLM segmentation, fall back to section text
    projects = [p for p in ex.projects if isinstance(p, dict)]
    experience = [e for e in ex.experience if isinstance(e, dict)]
    if projects:
        for p in projects:
            blob = " ".join([str(p.get("name", "")), str(p.get("summary", "")), " ".join(map(str, p.get("tech", []) if isinstance(p.get("tech"), list) else [p.get("tech", "")]))])
            for sid in tax.find(blob):
                add(sid, "projects", 2.0, f"Project: {p.get('name') or 'unnamed'}")
    else:
        for sid, n in tax.find(sections.get("projects", "")).items():
            add(sid, "projects", 2.0 * min(n, 2))
    if experience:
        for e in experience:
            blob = " ".join([str(e.get("company", "")), str(e.get("role", "")), str(e.get("summary", "")), " ".join(map(str, e.get("tech", []) if isinstance(e.get("tech"), list) else [e.get("tech", "")]))])
            for sid in tax.find(blob):
                add(sid, "experience", 3.0, f"{e.get('role') or 'Role'} @ {e.get('company') or 'company'}")
    else:
        for sid, n in tax.find(sections.get("experience", "")).items():
            add(sid, "experience", 3.0 * min(n, 2))
    for sec in ("certifications", "achievements"):
        for sid in tax.find(sections.get(sec, "")):
            add(sid, sec, 1.5)
    for sid in tax.find(sections.get("summary", "") + "\n" + sections.get("header", "")):
        if sid not in evidence:
            add(sid, "summary", 0.5)

    # whole-document fallback so skills mentioned in odd layouts are not lost
    for sid, n in tax.find(text).items():
        if sid not in evidence:
            add(sid, "document", 0.75 if n == 1 else 1.0)

    # --- LLM-declared skills: keep only those grounded in the text
    other_skills: list[str] = []
    dropped = 0
    for label in ex.skills:
        ids = tax.normalize(label)
        if not _grounded(label, hay) and not any(i in evidence for i in ids):
            dropped += 1
            continue
        if ids:
            for sid in ids:
                if sid not in evidence:
                    add(sid, "skills", 1.0)
        elif label not in other_skills:
            other_skills.append(label)
    if dropped:
        warnings.append(f"Skipped {dropped} skill(s) the AI listed that do not appear in your resume text.")

    # --- proficiency levels 1..4
    skills: dict[str, dict[str, Any]] = {}
    for sid, e in evidence.items():
        sc = e["score"]
        n_proj = e["sections"].get("projects", 0)
        in_exp = e["sections"].get("experience", 0)
        if in_exp and (sc >= 7 or in_exp >= 2):
            level = 4 if sc >= 7 else 3
        elif in_exp or n_proj >= 2 or sc >= 4:
            level = 3
        elif n_proj >= 1 or sc >= 2:
            level = 2
        else:
            level = 1
        skills[sid] = {"id": sid, "name": tax.name(sid), "category": tax.category(sid), "level": level, "score": round(sc, 2),
                       "sections": e["sections"], "evidence": e["notes"], "source": "resume"}

    # --- implied foundations: React implies JS/HTML at a lower confidence, never over an explicit mention
    for sid in list(skills):
        for pre in tax.get(sid).prereqs:
            if pre not in skills and pre in tax:
                lvl = max(1, min(2, skills[sid]["level"] - 1))
                skills[pre] = {"id": pre, "name": tax.name(pre), "category": tax.category(pre), "level": lvl, "score": 0.0,
                               "sections": {}, "evidence": [f"Implied by {tax.name(sid)}"], "source": "implied"}

    profile = {
        "resume_id": state["resume_id"], "name": ex.name, "headline": ex.headline,
        "skills": sorted(skills.values(), key=lambda s: (-s["level"], s["name"])),
        "other_skills": other_skills[:30],
        "projects": projects, "experience": experience,
        "education": [e for e in ex.education if isinstance(e, dict)],
        "certifications": ex.certifications, "achievements": ex.achievements,
        "stats": {"characters": len(text), "chunks": state.get("chunks", 0), "projects": len(projects), "experience": len(experience)},
        "warnings": warnings,
    }
    if not skills:
        profile["warnings"].append("No known skills were detected. Check that the resume has a skills section in text form.")
    return {"profile": profile, "warnings": warnings}


# ------------------------------------------------------------------ graph
def build_resume_graph():
    g = StateGraph(ResumeState)
    g.add_node("parse", parse_node)
    g.add_node("chunk_and_index", index_node)
    g.add_node("retrieve_sections", retrieve_node)
    g.add_node("extract", extract_node)
    g.add_node("ground_and_score", ground_node)
    g.add_edge(START, "parse")
    g.add_edge("parse", "chunk_and_index")
    g.add_edge("chunk_and_index", "retrieve_sections")
    g.add_edge("retrieve_sections", "extract")
    g.add_edge("extract", "ground_and_score")
    g.add_edge("ground_and_score", END)
    return g.compile()


_graph = None


def get_resume_graph():
    global _graph
    if _graph is None:
        _graph = build_resume_graph()
    return _graph


def process_resume(resume_id: str, filename: str, data: bytes, user_id: str = "", on_step=None) -> dict[str, Any]:
    state: ResumeState = {"resume_id": resume_id, "user_id": user_id, "filename": filename, "raw_bytes": data, "warnings": []}
    final: dict[str, Any] = {}
    for update in get_resume_graph().stream(state, stream_mode="updates"):
        for node, out in update.items():
            final.update(out)
            if on_step:
                on_step(node)
    profile = final["profile"]
    profile["text_preview"] = final.get("text", "")[:1500]
    return profile
