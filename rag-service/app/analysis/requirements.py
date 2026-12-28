"""Resolve the skill requirements for (company, role): generic role -> company overrides -> web overlay."""
from __future__ import annotations

import copy
from typing import Any, Optional

from ..knowledge import catalog
from ..knowledge.taxonomy import get_taxonomy

IMPORTANCE_ORDER = {"nice": 0, "should": 1, "must": 2}
WEIGHT = {"must": 3.0, "should": 2.0, "nice": 1.0}


def _key(entry: dict[str, Any]) -> str:
    return "any:" + "|".join(entry["any_of"]) if entry.get("any_of") else entry["skill"]


def _upgrade(entry: dict[str, Any], importance: Optional[str], level: Optional[int]) -> None:
    if importance and IMPORTANCE_ORDER.get(importance, 0) > IMPORTANCE_ORDER.get(entry["importance"], 0):
        entry["importance"] = importance
    if level and level > entry["level"]:
        entry["level"] = int(level)


def resolve_requirements(company_id: Optional[str], role_id: str) -> dict[str, Any]:
    tax = get_taxonomy()
    role = catalog.roles()[role_id]
    reqs: dict[str, dict[str, Any]] = {}
    layers: list[str] = [f"generic::{role_id}"]
    for e in role["skills"]:
        entry = copy.deepcopy(e)
        entry["origin"] = "role"
        reqs[_key(entry)] = entry

    summary = role["summary"]
    interview = list(role.get("interview", []))
    tips = list(role.get("tips", []))
    projects = list(role.get("projects", []))
    culture = ""
    interview_style = ""
    sources: list[dict[str, str]] = []

    comp = catalog.companies().get(company_id) if company_id else None
    if comp:
        culture = comp.get("culture", "")
        interview_style = comp.get("interview_style", "")
        for e in comp.get("global", {}).get("add", []):
            k = _key(e)
            if k in reqs:
                _upgrade(reqs[k], e.get("importance"), e.get("level"))
            else:
                reqs[k] = {**copy.deepcopy(e), "origin": "company"}
        ov = comp["roles"].get(role_id)
        if ov:
            layers.append(f"{company_id}::{role_id}")
            summary = ov.get("summary", summary)
            interview = list(ov.get("interview", [])) + interview
            tips = list(ov.get("tips", [])) + tips
            for sid, b in ov.get("boost", {}).items():
                # boost a requirement that lists this skill directly or via an any_of group
                placed = False
                for k, e in reqs.items():
                    if e.get("skill") == sid:
                        _upgrade(e, b.get("importance"), b.get("level"))
                        e["origin"] = "company" if e["origin"] == "role" else e["origin"]
                        placed = True
                if not placed:
                    reqs[sid] = {"skill": sid, "importance": b.get("importance", "should"), "level": int(b.get("level", 3)), "origin": "company"}

    web = catalog.load_overlay(company_id, role_id) if company_id else None
    if web:
        layers.append(f"web::{company_id}::{role_id}")
        if web.get("summary"):
            summary = web["summary"] if not comp else summary
        interview = list(web.get("interview", [])) + interview
        tips = list(web.get("tips", [])) + tips
        sources = list(web.get("sources", []))
        for sid in web.get("required", []):
            if sid in tax:
                if sid in reqs:
                    _upgrade(reqs[sid], "must", None)
                else:
                    reqs[sid] = {"skill": sid, "importance": "must", "level": 3, "origin": "web"}
        for sid in web.get("preferred", []):
            if sid in tax and sid not in reqs:
                reqs[sid] = {"skill": sid, "importance": "should", "level": 2, "origin": "web"}

    items: list[dict[str, Any]] = []
    for k, e in reqs.items():
        alts = e["any_of"] if e.get("any_of") else [e["skill"]]
        alts = [a for a in alts if a in tax]
        if not alts:
            continue
        name = e.get("label") or (" or ".join(tax.name(a) for a in alts) if len(alts) > 1 else tax.name(alts[0]))
        items.append({
            "req_id": k, "name": name, "alternatives": alts, "category": tax.category(alts[0]),
            "importance": e["importance"], "level": int(e["level"]), "origin": e.get("origin", "role"),
        })
    items.sort(key=lambda r: (-IMPORTANCE_ORDER[r["importance"]], -r["level"], r["name"]))
    return {
        "requirements": items, "summary": summary, "interview": _dedupe(interview), "tips": _dedupe(tips),
        "projects": _dedupe(projects), "culture": culture, "interview_style": interview_style,
        "layers": layers, "web_sources": sources,
    }


def _dedupe(lines: list[str]) -> list[str]:
    seen, out = set(), []
    for l in lines:
        k = l.strip().lower()
        if k and k not in seen:
            seen.add(k)
            out.append(l.strip())
    return out
