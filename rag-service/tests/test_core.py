import numpy as np

from app.retrieval.fusion import mmr_select, rrf_fuse
from app.retrieval.store import build_where
from app.knowledge.taxonomy import get_taxonomy
from app.knowledge import catalog
from app.analysis.requirements import resolve_requirements
from app.analysis.gap import compute_gap
from app.analysis.roadmap import build_roadmap, build_schedule


def test_rrf_prefers_docs_ranked_high_in_both_lists():
    scores = rrf_fuse([["a", "b", "c"], ["b", "a", "d"]])
    assert set(scores) == {"a", "b", "c", "d"}
    assert max(scores, key=scores.get) in {"a", "b"}
    assert scores["c"] < scores["a"] and scores["d"] < scores["b"]


def test_mmr_diversifies_near_duplicates():
    q = np.array([1.0, 0.0])
    docs = np.array([[1.0, 0.0], [0.99, 0.01], [0.6, 0.8]])
    assert mmr_select(q, docs, 2, lambda_mult=1.0) == [0, 1]       # pure relevance picks the near-duplicate
    assert mmr_select(q, docs, 2, lambda_mult=0.3) == [0, 2]       # diversity picks the different doc


def test_build_where():
    assert build_where(a=None) is None
    assert build_where(a="x") == {"a": "x"}
    assert build_where(a=["x", "y"], b=1) == {"$and": [{"a": {"$in": ["x", "y"]}}, {"b": 1}]}


def test_taxonomy_aliases_and_boundaries():
    t = get_taxonomy()
    found = t.find("I know Java and JavaScript, plus C++ and Node.js. Used ReactJS.")
    assert {"java", "javascript", "cpp", "nodejs-express", "react"} <= set(found)
    assert "java" not in t.find("only javascript here")   # no substring false-positive
    assert t.normalize("Mongo DB") == ["nosql"]


def test_catalog_resolution():
    assert catalog.resolve_role("SDE Intern at Amazon") == "sde-intern"
    assert catalog.resolve_company("Amazon") == "amazon"
    assert catalog.resolve_company("Generic") is None


def test_company_overrides_raise_requirements():
    generic = {r["req_id"]: r for r in resolve_requirements(None, "sde-intern")["requirements"]}
    amazon = {r["req_id"]: r for r in resolve_requirements("amazon", "sde-intern")["requirements"]}
    assert "leadership-principles" in amazon and "leadership-principles" not in generic
    assert amazon["dynamic-programming"]["importance"] == "must" and generic["dynamic-programming"]["importance"] == "should"


def _profile(levels):
    return {"skills": [{"id": k, "name": k, "level": v} for k, v in levels.items()]}


def test_gap_score_and_alternatives():
    rq = resolve_requirements("amazon", "sde-intern")["requirements"]
    weak = compute_gap(_profile({"git": 2}), rq)
    strong = compute_gap(_profile({k: 4 for k in get_taxonomy().ids()}), rq)
    assert weak["score"] < 30 and strong["score"] == 100
    lang = next(i for i in weak["items"] if i["req_id"].startswith("any:"))
    assert lang["skill_id"] == "python"   # cheapest alternative when the user has none
    lang2 = next(i for i in compute_gap(_profile({"cpp": 3}), rq)["items"] if i["req_id"].startswith("any:"))
    assert lang2["skill_id"] == "cpp" and lang2["status"] == "strong"


def test_roadmap_respects_prerequisites_and_schedule_limits():
    rq = resolve_requirements(None, "frontend-developer")
    gap = compute_gap(_profile({}), rq["requirements"])
    rm = build_roadmap(gap, _profile({}), rq["projects"])
    order = rm["phases"][0]["skills"] + rm["phases"][1]["skills"] + rm["phases"][2]["skills"]
    pos = {s["skill_id"]: i for i, s in enumerate(order)}
    tax = get_taxonomy()
    for sid, i in pos.items():
        for pre in tax.get(sid).prereqs:
            if pre in pos:
                assert pos[pre] < i, f"{pre} must come before {sid}"
    sc = build_schedule(rm, 10, 6, "2026-11-02", [0, 1, 2, 3, 4])
    assert sc["planned_hours"] <= sc["capacity_hours"] + 1e-6
    per_day = {}
    for s in sc["sessions"]:
        per_day[s["date"]] = per_day.get(s["date"], 0) + s["hours"]
    assert max(per_day.values()) <= 2.5 + 1e-6
    assert all(s["weekday"] in {"Mon", "Tue", "Wed", "Thu", "Fri"} for s in sc["sessions"])
    big = build_schedule(rm, 60, 20, "2026-11-02", [0, 1, 2, 3, 4, 5, 6])
    assert big["fits"] and big["coverage_percent"] == 100
