"""Skill-gap analysis: compare a resume profile with resolved requirements."""
from __future__ import annotations

from typing import Any

from ..knowledge.taxonomy import get_taxonomy
from .requirements import WEIGHT

LEVEL_LABELS = {0: "none", 1: "familiar", 2: "working", 3: "proficient", 4: "expert"}


def compute_gap(profile: dict[str, Any], requirements: list[dict[str, Any]]) -> dict[str, Any]:
    tax = get_taxonomy()
    have = {s["id"]: s for s in profile.get("skills", [])}
    items: list[dict[str, Any]] = []
    total_w = 0.0
    got_w = 0.0
    covered_ids: set[str] = set()

    for r in requirements:
        alts = r["alternatives"]
        best_id = max(alts, key=lambda a: (have.get(a, {}).get("level", 0), -tax.get(a).hours))
        user_level = have.get(best_id, {}).get("level", 0)
        # when the user has none of the alternatives pick the cheapest to learn
        target_id = best_id if user_level > 0 else min(alts, key=lambda a: tax.get(a).hours)
        need = r["level"]
        coverage = min(user_level / need, 1.0) if need else 1.0
        w = WEIGHT[r["importance"]]
        total_w += w
        got_w += w * coverage
        if user_level >= need:
            status = "strong"
        elif user_level > 0:
            status = "partial"
        else:
            status = "missing"
        covered_ids.update(alts)
        items.append({
            "req_id": r["req_id"], "skill_id": target_id, "name": r["name"] if len(alts) > 1 else tax.name(target_id),
            "category": r["category"], "importance": r["importance"], "need": need, "have": user_level,
            "need_label": LEVEL_LABELS[need], "have_label": LEVEL_LABELS[user_level],
            "status": status, "gap": max(0, need - user_level), "coverage": round(coverage, 2),
            "alternatives": alts, "origin": r.get("origin", "role"),
            "evidence": have.get(best_id, {}).get("evidence", []),
        })

    score = round(100 * got_w / total_w) if total_w else 0
    must = [i for i in items if i["importance"] == "must"]
    must_ok = sum(1 for i in must if i["status"] == "strong")
    extras = [s for s in profile.get("skills", []) if s["id"] not in covered_ids and s.get("source") != "implied"]
    counts = {k: sum(1 for i in items if i["status"] == k) for k in ("strong", "partial", "missing")}
    by_cat: dict[str, dict[str, float]] = {}
    for i in items:
        c = by_cat.setdefault(i["category"], {"weight": 0.0, "got": 0.0})
        c["weight"] += WEIGHT[i["importance"]]
        c["got"] += WEIGHT[i["importance"]] * i["coverage"]
    categories = [{"category": k, "score": round(100 * v["got"] / v["weight"]) if v["weight"] else 0} for k, v in sorted(by_cat.items())]
    verdict = (
        "Interview-ready" if score >= 85 and must_ok == len(must) else
        "Strong foundation, polish the gaps" if score >= 65 else
        "Solid start, focused preparation needed" if score >= 40 else
        "Early stage, build fundamentals first"
    )
    return {
        "score": score, "verdict": verdict, "counts": counts,
        "must_have": {"met": must_ok, "total": len(must)},
        "items": items, "categories": categories,
        "strengths": [i for i in items if i["status"] == "strong"],
        "extras": [{"id": s["id"], "name": tax.name(s["id"]), "level": s["level"], "category": tax.category(s["id"])} for s in extras][:20],
    }
