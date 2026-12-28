"""LangGraph orchestration of the full analysis.

START -> ensure_knowledge -> resolve_target -> [conditional: web ingest unknown company] -> requirements
      -> gap_analysis -> roadmap -> schedule -> mentor -> assemble -> END
"""
from __future__ import annotations

import logging
import time
from typing import Any, Optional, TypedDict

from langgraph.graph import END, START, StateGraph

from ..analysis.gap import compute_gap
from ..analysis.mentor import generate_recommendations
from ..analysis.requirements import resolve_requirements
from ..analysis.roadmap import build_roadmap, build_schedule
from ..config import get_settings
from ..knowledge import catalog
from ..knowledge.builder import sync_static_knowledge
from ..stores import get_knowledge_store

log = logging.getLogger("skillbridge.analysis")


class AnalysisState(TypedDict, total=False):
    params: dict[str, Any]
    profile: dict[str, Any]
    company_id: Optional[str]
    company_label: str
    role_id: str
    needs_web: bool
    requirements: dict[str, Any]
    gap: dict[str, Any]
    roadmap: dict[str, Any]
    schedule: dict[str, Any]
    mentor: dict[str, Any]
    warnings: list[str]
    result: dict[str, Any]
    t0: float


def ensure_knowledge(state: AnalysisState) -> dict:
    sync_static_knowledge(get_knowledge_store())
    return {"warnings": list(state.get("warnings", [])), "t0": time.time()}


def resolve_target(state: AnalysisState) -> dict:
    p = state["params"]
    role_id = catalog.resolve_role(p["role"])
    if not role_id:
        raise ValueError(f"Unknown role '{p['role']}'. Available: " + ", ".join(r["title"] for r in catalog.roles().values()))
    cid = catalog.resolve_company(p.get("company", ""))
    label = (p.get("company") or "").strip()
    generic = label.lower() in {"", "generic", "any", "none", "general"}
    needs_web = bool(not cid and not generic)
    return {"role_id": role_id, "company_id": cid, "company_label": "Generic" if generic else (catalog.company_name(cid) if cid else label), "needs_web": needs_web}


def route_after_resolve(state: AnalysisState) -> str:
    return "web_ingest" if state.get("needs_web") else "requirements"


def web_ingest(state: AnalysisState) -> dict:
    """Unknown company: try to learn its requirements from the web; otherwise fall back to the generic role profile."""
    from ..ingest.web import ingest_company_role

    warnings = list(state.get("warnings", []))
    label = state["company_label"]
    try:
        ingest_company_role(label, state["role_id"])
        return {"company_id": catalog.slug(label), "warnings": warnings}
    except Exception as exc:
        warnings.append(f"Could not fetch live requirements for '{label}' ({exc}). Using the generic {catalog.roles()[state['role_id']]['title']} profile.")
        return {"company_id": None, "warnings": warnings}


def requirements_node(state: AnalysisState) -> dict:
    return {"requirements": resolve_requirements(state.get("company_id"), state["role_id"])}


def gap_node(state: AnalysisState) -> dict:
    return {"gap": compute_gap(state["profile"], state["requirements"]["requirements"])}


def roadmap_node(state: AnalysisState) -> dict:
    return {"roadmap": build_roadmap(state["gap"], state["profile"], state["requirements"]["projects"])}


def schedule_node(state: AnalysisState) -> dict:
    p = state["params"]
    return {"schedule": build_schedule(state["roadmap"], float(p.get("hours_per_week", 10)), int(p.get("weeks", 8)),
                                       p.get("start_date"), p.get("study_days") or [0, 1, 2, 3, 4, 5])}


def mentor_node(state: AnalysisState) -> dict:
    role = catalog.roles()[state["role_id"]]
    req = state["requirements"]
    target = {"company": state["company_label"], "title": role["title"], "tips": req["tips"], "projects": req["projects"]}
    rec = generate_recommendations(state["profile"], target, state["gap"], state["roadmap"]["phases"], state.get("company_id"), state["role_id"])
    return {"mentor": rec}


def assemble(state: AnalysisState) -> dict:
    s = get_settings()
    role = catalog.roles()[state["role_id"]]
    req = state["requirements"]
    flat_resources = []
    for ph in state["roadmap"]["phases"]:
        for sk in ph["skills"]:
            flat_resources.append({"skill_id": sk["skill_id"], "skill_name": sk["name"], "phase": ph["name"], "hours": sk["hours"], "resources": sk["resources"],
                                   "practice": sk["practice"], "milestone": sk["milestone"]})
    warnings = list(state.get("warnings", [])) + list(state["profile"].get("warnings", []))
    sched = state["schedule"]
    if not sched["fits"]:
        warnings.append(f"Your plan covers {sched['coverage_percent']}% of the needed {sched['required_hours']}h. Reaching 100% needs about {sched['weeks_needed']} weeks at this pace.")
    profile_slim = {k: v for k, v in state["profile"].items() if k not in {"text_preview"}}
    result = {
        "target": {
            "company": state["company_label"], "company_id": state.get("company_id"), "role_id": state["role_id"], "title": role["title"],
            "summary": req["summary"], "interview": req["interview"], "interview_style": req["interview_style"], "culture": req["culture"],
            "tips": req["tips"], "projects": req["projects"], "layers": req["layers"], "web_sources": req["web_sources"],
        },
        "profile": profile_slim,
        "requirements": req["requirements"],
        "gap": state["gap"], "roadmap": state["roadmap"], "schedule": sched, "resources": flat_resources, "mentor": state["mentor"],
        "meta": {"chat_model": "fake" if s.fake_models else s.chat_model, "embed_model": "fake" if s.fake_models else s.embed_model,
                 "retrieval": {"fetch_k": s.fetch_k, "k": s.k, "mmr_lambda": s.mmr_lambda, "multi_query": s.multi_query_n},
                 "seconds": round(time.time() - state.get("t0", time.time()), 1)},
        "warnings": list(dict.fromkeys(warnings)),
    }
    return {"result": result}


def build_analysis_graph():
    g = StateGraph(AnalysisState)
    for name, fn in [("ensure_knowledge", ensure_knowledge), ("resolve_target", resolve_target), ("web_ingest", web_ingest),
                     ("requirements", requirements_node), ("gap_analysis", gap_node), ("roadmap", roadmap_node),
                     ("schedule", schedule_node), ("mentor", mentor_node), ("assemble", assemble)]:
        g.add_node(name, fn)
    g.add_edge(START, "ensure_knowledge")
    g.add_edge("ensure_knowledge", "resolve_target")
    g.add_conditional_edges("resolve_target", route_after_resolve, {"web_ingest": "web_ingest", "requirements": "requirements"})
    g.add_edge("web_ingest", "requirements")
    g.add_edge("requirements", "gap_analysis")
    g.add_edge("gap_analysis", "roadmap")
    g.add_edge("roadmap", "schedule")
    g.add_edge("schedule", "mentor")
    g.add_edge("mentor", "assemble")
    g.add_edge("assemble", END)
    return g.compile()


_graph = None


def run_analysis(params: dict[str, Any], profile: dict[str, Any], on_step=None) -> dict[str, Any]:
    global _graph
    if _graph is None:
        _graph = build_analysis_graph()
    state: AnalysisState = {"params": params, "profile": profile, "warnings": []}
    final: dict[str, Any] = {}
    for update in _graph.stream(state, stream_mode="updates"):
        for node, out in update.items():
            final.update(out)
            if on_step:
                on_step(node)
    return final["result"]
