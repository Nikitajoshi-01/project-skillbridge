"""Roadmap (dependency-ordered phases) and a day-by-day schedule."""
from __future__ import annotations

import heapq
import math
from datetime import date, datetime, timedelta
from typing import Any, Optional

from ..knowledge.taxonomy import get_taxonomy
from .requirements import IMPORTANCE_ORDER

PHASES = [
    ("Foundation", "Fill the core gaps that everything else builds on."),
    ("Build depth", "Strengthen role-specific skills and apply them in projects."),
    ("Interview & polish", "Finish remaining gaps, then practise under real interview conditions."),
]


def _hours_needed(skill_id: str, need: int, have: int) -> int:
    tax = get_taxonomy()
    full = tax.get(skill_id).hours
    return max(4, round(full * max(need - have, 1) / 3))


def build_roadmap(gap: dict[str, Any], profile: dict[str, Any], role_projects: list[str], mock_hours: int = 6) -> dict[str, Any]:
    tax = get_taxonomy()
    have = {s["id"]: s["level"] for s in profile.get("skills", [])}

    targets: dict[str, dict[str, Any]] = {}
    for it in gap["items"]:
        if it["status"] == "strong":
            continue
        targets[it["skill_id"]] = {"skill_id": it["skill_id"], "need": it["need"], "have": it["have"], "importance": it["importance"],
                                   "why": f"{it['importance'].capitalize()}-have for this role; you are at '{it['have_label']}', target is '{it['need_label']}'.",
                                   "prerequisite_of": []}
    # pull in unmet prerequisites (level < 2) even when not required themselves
    changed = True
    while changed:
        changed = False
        for sid in list(targets):
            for pre in tax.get(sid).prereqs:
                if have.get(pre, 0) < 2 and pre not in targets:
                    targets[pre] = {"skill_id": pre, "need": 2, "have": have.get(pre, 0), "importance": targets[sid]["importance"],
                                    "why": f"Prerequisite for {tax.name(sid)}.", "prerequisite_of": [sid]}
                    changed = True
                elif pre in targets and sid not in targets[pre]["prerequisite_of"]:
                    targets[pre]["prerequisite_of"].append(sid)
                    if IMPORTANCE_ORDER[targets[sid]["importance"]] > IMPORTANCE_ORDER[targets[pre]["importance"]]:
                        targets[pre]["importance"] = targets[sid]["importance"]

    # topological order, ties broken by importance then by cheaper skill first
    indeg = {sid: sum(1 for p in tax.get(sid).prereqs if p in targets) for sid in targets}
    heap: list[tuple] = []

    def key(sid: str) -> tuple:
        t = targets[sid]
        soft = 1 if tax.category(sid) == "Soft Skills & Interviewing" else 0  # interview prep comes after the technical core
        return (-IMPORTANCE_ORDER[t["importance"]], soft, tax.get(sid).hours, sid)

    for sid, d in indeg.items():
        if d == 0:
            heapq.heappush(heap, (key(sid), sid))
    order: list[str] = []
    while heap:
        _, sid = heapq.heappop(heap)
        order.append(sid)
        for other in targets:
            if sid in tax.get(other).prereqs:
                indeg[other] -= 1
                if indeg[other] == 0:
                    heapq.heappush(heap, (key(other), other))
    order += [s for s in targets if s not in order]  # safety (cycles are not expected)

    entries = []
    for sid in order:
        t = targets[sid]
        sk = tax.get(sid)
        entries.append({
            "skill_id": sid, "name": sk.name, "category": sk.category, "importance": t["importance"],
            "current_level": t["have"], "target_level": t["need"], "hours": _hours_needed(sid, t["need"], t["have"]),
            "why": t["why"], "prerequisites": [{"id": p, "name": tax.name(p)} for p in sk.prereqs],
            "practice": sk.practice, "milestone": sk.milestone, "resources": sk.resources,
        })

    total = sum(e["hours"] for e in entries)
    # three phases split by cumulative hours, but keep 'must' items before 'nice' within the global order
    phases: list[dict[str, Any]] = [{"name": n, "goal": g, "skills": [], "hours": 0} for n, g in PHASES]
    acc = 0
    for e in entries:
        idx = min(2, int(3 * acc / total)) if total else 0
        e["phase"] = idx
        phases[idx]["skills"].append(e)
        phases[idx]["hours"] += e["hours"]
        acc += e["hours"]
    phases[2]["hours"] += mock_hours
    phases[2]["capstone"] = {
        "title": "Mock interviews & portfolio polish", "hours": mock_hours,
        "tasks": ["Do 2 timed mock interviews with a friend or an online platform", "Polish your resume: quantify impact in every project bullet",
                  *(f"Project idea: {p}" for p in role_projects[:2])],
    }
    for i, p in enumerate(phases):
        p["index"] = i
    return {"phases": [p for p in phases if p["skills"] or p.get("capstone")], "total_hours": total + mock_hours, "skill_count": len(entries), "ordered_skills": order}


# ------------------------------------------------------------------ schedule
def _steps_for(entry: dict[str, Any]) -> list[dict[str, Any]]:
    """Split one skill into learn / practice / milestone steps that sum to its hours."""
    h = entry["hours"]
    learn = max(1.0, round(h * 0.4 * 2) / 2)
    prac = max(1.0, round(h * 0.4 * 2) / 2)
    mile = max(1.0, h - learn - prac)
    res = entry["resources"][0] if entry["resources"] else None
    res2 = entry["resources"][1] if len(entry["resources"]) > 1 else res
    steps = [{"kind": "learn", "title": f"Learn {entry['name']}" + (f": {res['title']}" if res else ""), "hours": learn,
              "url": res["url"] if res else None}]
    p = entry["practice"]
    steps.append({"kind": "practice", "title": f"Practice: {p[0]}" if p else f"Practice {entry['name']}", "hours": prac, "url": res2["url"] if res2 else None})
    if len(p) > 1 and mile >= 2:
        half = round(mile / 2 * 2) / 2
        steps.append({"kind": "practice", "title": f"Practice: {p[1]}", "hours": half, "url": None})
        mile = max(0.5, mile - half)
    steps.append({"kind": "milestone", "title": f"Milestone: {entry['milestone']}" if entry["milestone"] else f"Review {entry['name']}", "hours": mile, "url": None})
    return steps


def build_schedule(roadmap: dict[str, Any], hours_per_week: float, weeks: int, start: Optional[str], study_days: list[int]) -> dict[str, Any]:
    start_d = date.fromisoformat(start) if start else date.today()
    study_days = sorted({d for d in study_days if 0 <= d <= 6}) or [0, 1, 2, 3, 4, 5]
    n_days = len(study_days)
    base = max(0.5, math.floor(hours_per_week / n_days * 2) / 2)
    extra_halves = max(0, round((hours_per_week - base * n_days) * 2))  # spread leftover half-hours over the first study days

    def quota(weekday: int) -> float:
        idx = study_days.index(weekday)
        return base + (0.5 if idx < extra_halves else 0.0)

    weekly_capacity = sum(quota(d) for d in study_days)
    capacity_total = weekly_capacity * weeks

    queue: list[dict[str, Any]] = []
    for pi, phase in enumerate(roadmap["phases"]):
        for e in phase["skills"]:
            for st in _steps_for(e):
                queue.append({**st, "skill_id": e["skill_id"], "skill_name": e["name"], "phase": phase["name"], "phase_index": pi, "remaining": st["hours"]})
        if phase.get("capstone"):
            cap = phase["capstone"]
            queue.append({"kind": "capstone", "title": cap["title"] + ": " + "; ".join(cap["tasks"][:2]), "hours": cap["hours"],
                          "url": None, "skill_id": "capstone", "skill_name": "Interview readiness", "phase": phase["name"], "phase_index": pi, "remaining": cap["hours"]})

    sessions: list[dict[str, Any]] = []
    qi = 0
    n = 0
    planned = 0.0
    day = start_d
    last_day = start_d + timedelta(days=7 * weeks - 1)
    while day <= last_day and qi < len(queue):
        if day.weekday() in study_days:
            room = quota(day.weekday())
            week_no = (day - start_d).days // 7 + 1
            while room > 1e-9 and qi < len(queue):
                item = queue[qi]
                take = min(room, item["remaining"])
                n += 1
                sessions.append({
                    "id": f"s{n:04d}", "date": day.isoformat(), "weekday": day.strftime("%a"), "week": week_no, "skill_id": item["skill_id"],
                    "skill_name": item["skill_name"], "title": item["title"], "kind": item["kind"], "hours": round(take, 2), "url": item["url"],
                    "phase": item["phase"], "part": None, "_q": qi,
                })
                item["remaining"] -= take
                room -= take
                planned += take
                if item["remaining"] <= 1e-9:
                    qi += 1
        day += timedelta(days=1)

    # label sessions of a step that spans several days as "1/3", "2/3", ...
    by_step: dict[int, list[dict[str, Any]]] = {}
    for s in sessions:
        by_step.setdefault(s["_q"], []).append(s)
    for group in by_step.values():
        for k, s in enumerate(group, start=1):
            s["part"] = f"{k}/{len(group)}" if len(group) > 1 else None
            s.pop("_q", None)

    overflow = []
    for item in queue[qi:]:
        if item["skill_id"] != "capstone":
            if item["skill_name"] not in [o["skill_name"] for o in overflow]:
                overflow.append({"skill_id": item["skill_id"], "skill_name": item["skill_name"]})
    total_needed = sum(q["hours"] for q in queue)
    return {
        "start_date": start_d.isoformat(), "end_date": last_day.isoformat(), "weeks": weeks, "hours_per_week": hours_per_week,
        "effective_hours_per_week": weekly_capacity, "study_days": study_days, "sessions": sessions,
        "planned_hours": round(planned, 1), "required_hours": round(total_needed, 1), "capacity_hours": round(capacity_total, 1),
        "fits": qi >= len(queue), "overflow": overflow,
        "weeks_needed": math.ceil(total_needed / weekly_capacity) if weekly_capacity else None,
        "coverage_percent": round(100 * planned / total_needed) if total_needed else 100,
    }
