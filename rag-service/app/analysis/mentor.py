"""AI-mentor recommendations: retrieval over knowledge (multi-level) and the user's resume, then LLM synthesis."""
from __future__ import annotations

import logging
from typing import Any, Optional

from ..config import get_settings
from ..knowledge.taxonomy import get_taxonomy
from ..llm import llm_json
from ..models import MentorRecommendations
from ..retrieval import HybridMMRRetriever, MultiLevelRetriever, build_where
from ..stores import get_knowledge_store, get_resume_store

log = logging.getLogger("skillbridge.mentor")

_SYSTEM = (
    "[task:mentor_recs] You are a pragmatic career mentor for students applying to {company} {role}. "
    "Use ONLY the knowledge-base context and the candidate summary below; do not invent company facts. "
    "Be specific and short (each item <= 25 words). Reference the candidate's actual gaps and strengths. "
    'Return JSON: {{"headline": "one-sentence verdict", "strengths": [], "improvement_scopes": [], "priorities": [3-5 ordered actions for the next 2 weeks], '
    '"interview_tips": [], "project_ideas": [], "resume_tips": [], "phase_guidance": ["one sentence per roadmap phase, in order"]}}'
)
_HUMAN = "Candidate summary:\n{summary}\n\nKnowledge-base context:\n{context}"


def doc_to_source(d) -> dict[str, Any]:
    m = d.metadata
    return {
        "id": m.get("doc_id"), "type": m.get("type"), "profile": m.get("profile_id"), "source": m.get("source"), "url": m.get("url"),
        "text": d.page_content[:400], "hop": m.get("hop"), "score": (m.get("retrieval") or {}).get("cosine"),
    }


def retrieve_role_context(company_id: Optional[str], role_id: str, queries: list[str], k: int = 8) -> list[Any]:
    """Multi-level retrieval, pinned to the target profile when it exists in the index."""
    store = get_knowledge_store()
    pid = f"{company_id}::{role_id}" if company_id and store.count({"profile_id": f"{company_id}::{role_id}"}) else f"generic::{role_id}"
    seen: dict[str, Any] = {}
    for q in queries:
        retr = MultiLevelRetriever(store=store, profile_ids=[pid], k_chunks=k, return_profiles=False, use_llm_queries=False)
        for d in retr.invoke(q):
            seen.setdefault(d.metadata["doc_id"], d)
    return list(seen.values())[: k * 2]


def deterministic_recommendations(target: dict[str, Any], gap: dict[str, Any], phases: list[dict[str, Any]]) -> dict[str, Any]:
    """Grounded fallback built from curated data when the LLM is unavailable or returns invalid output."""
    missing = [i for i in gap["items"] if i["status"] == "missing"][:3]
    partial = [i for i in gap["items"] if i["status"] == "partial"][:2]
    strengths = [i["name"] for i in gap["strengths"][:4]]
    return {
        "headline": f"{gap['verdict']} - match score {gap['score']}% for {target['title']}.",
        "strengths": [f"Meets the target level for {n}." for n in strengths] or ["Your resume gives a base to build on."],
        "improvement_scopes": [f"{i['name']}: not on your resume yet but a {i['importance']}-have." for i in missing] +
                              [f"{i['name']}: raise from {i['have_label']} to {i['need_label']}." for i in partial],
        "priorities": [f"Start {p['skills'][0]['name']} ({p['skills'][0]['hours']}h): {p['skills'][0]['practice'][0] if p['skills'][0]['practice'] else 'practice daily'}"
                       for p in phases if p["skills"]][:3],
        "interview_tips": target.get("tips", [])[:4],
        "project_ideas": target.get("projects", [])[:3],
        "resume_tips": ["Quantify the impact of each project (users, latency, accuracy, scale).", "List technologies per project and keep the skills section scannable."],
        "phase_guidance": [p["goal"] for p in phases],
    }


def generate_recommendations(profile: dict[str, Any], target: dict[str, Any], gap: dict[str, Any], phases: list[dict[str, Any]],
                             company_id: Optional[str], role_id: str) -> dict[str, Any]:
    tax = get_taxonomy()
    missing = [i["name"] for i in gap["items"] if i["status"] == "missing"][:6]
    partial = [f"{i['name']} ({i['have_label']}->{i['need_label']})" for i in gap["items"] if i["status"] == "partial"][:5]
    summary = (
        f"Match score {gap['score']}% ({gap['verdict']}). Strengths: {', '.join(i['name'] for i in gap['strengths'][:6]) or 'none yet'}. "
        f"Missing: {', '.join(missing) or 'none'}. Partial: {', '.join(partial) or 'none'}. "
        f"Projects: {', '.join(p.get('name', '') for p in profile.get('projects', [])[:4] if isinstance(p, dict)) or 'none listed'}. "
        f"Roadmap phases: {' | '.join(p['name'] + ': ' + ', '.join(s['name'] for s in p['skills'][:4]) for p in phases)}."
    )
    queries = [
        f"{target['title']} interview process and what interviewers look for",
        f"how to prepare for {target['title']} interview tips",
        f"project ideas that impress recruiters for {target['title']}",
    ] + [f"how to learn {m} for {target['title']}" for m in missing[:2]]
    docs = retrieve_role_context(company_id, role_id, queries, k=6)

    # resume-side retrieval (same hybrid+MMR retriever, other collection) to ground resume feedback
    resume_docs = HybridMMRRetriever(store=get_resume_store(), where=build_where(resume_id=profile["resume_id"]), k=3,
                                     fetch_k=get_settings().fetch_k).invoke("projects impact results measurable outcomes")
    ctx = "\n".join(f"- ({d.metadata.get('type')}) {d.page_content[:420]}" for d in docs[:10])
    if resume_docs:
        ctx += "\nResume excerpts:\n" + "\n".join(f"- {d.page_content[:300]}" for d in resume_docs)
    res = llm_json(_SYSTEM, _HUMAN, {"company": target["company"], "role": target["title"], "summary": summary, "context": ctx[:6500]},
                   MentorRecommendations, retries=1)
    fallback = deterministic_recommendations(target, gap, phases)
    used_llm = bool(res and (res.priorities or res.improvement_scopes))
    out = res.model_dump() if used_llm else fallback
    for k, v in fallback.items():  # never return an empty section
        if not out.get(k):
            out[k] = v
    out["generated_by"] = "llm+rag" if used_llm else "rules+rag"
    out["sources"] = [doc_to_source(d) for d in docs[:8]]
    return out
