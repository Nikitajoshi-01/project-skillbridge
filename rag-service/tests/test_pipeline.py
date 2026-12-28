import time

from fastapi.testclient import TestClient

from app.main import app

client = TestClient(app)


def wait(job_id, timeout=60):
    t0 = time.time()
    while time.time() - t0 < timeout:
        j = client.get(f"/jobs/{job_id}").json()
        if j["status"] in {"done", "error"}:
            return j
        time.sleep(0.2)
    raise AssertionError("job timed out")


def test_health_and_catalog():
    h = client.get("/health").json()
    assert h["skills"] >= 60 and h["roles"] >= 8
    c = client.get("/catalog").json()
    assert any(r["id"] == "sde-intern" for r in c["roles"]) and any(x["id"] == "amazon" for x in c["companies"])


def test_resume_to_roadmap_end_to_end(resume_pdf):
    r = client.post("/resume/parse", files={"file": ("resume.pdf", resume_pdf, "application/pdf")}, data={"resume_id": "r1", "user_id": "u1"})
    assert r.status_code == 200, r.text
    job = wait(r.json()["job_id"])
    assert job["status"] == "done", job
    assert job["steps"] == ["parse", "chunk_and_index", "retrieve_sections", "extract", "ground_and_score"]
    prof = job["result"]
    ids = {s["id"]: s for s in prof["skills"]}
    assert {"java", "python", "react", "nodejs-express", "nosql", "git", "docker"} <= set(ids)
    assert ids["react"]["level"] >= 3                       # used in 2 projects + internship
    assert ids["nodejs-express"]["level"] >= 3
    assert "Totally Hallucinated Skill" not in prof["other_skills"]  # grounding removed a fabricated skill
    assert any("Skipped" in w for w in prof["warnings"])
    assert "dynamic-programming" not in ids

    a = client.post("/analyze", json={"resume_id": "r1", "company": "Amazon", "role": "SDE Intern", "hours_per_week": 12, "weeks": 8,
                                      "start_date": "2026-11-02"})
    assert a.status_code == 200, a.text
    done = wait(a.json()["job_id"])
    assert done["status"] == "done", done
    res = done["result"]
    assert res["target"]["company_id"] == "amazon" and res["target"]["role_id"] == "sde-intern"
    names = {i["skill_id"]: i for i in res["gap"]["items"]}
    assert names["dynamic-programming"]["status"] == "missing"
    assert 0 < res["gap"]["score"] < 100
    assert res["roadmap"]["phases"] and res["schedule"]["sessions"]
    assert res["mentor"]["priorities"] and res["mentor"]["sources"]
    assert any(s["type"] in {"interview", "tips", "culture", "skills", "summary", "projects"} for s in res["mentor"]["sources"])
    assert res["resources"] and all("url" in r for x in res["resources"] for r in x["resources"])

    q = client.post("/mentor/ask", json={"question": "How should I prepare for the Amazon leadership principles round?", "company": "Amazon",
                                         "role": "SDE Intern", "resume_id": "r1"})
    assert q.status_code == 200, q.text
    body = q.json()
    assert body["answer"] and body["sources"] and any("retrieve" in t for t in body["trace"])
    assert any("leadership" in s["text"].lower() for s in body["sources"])


def test_bad_inputs():
    assert client.post("/resume/parse", files={"file": ("x.exe", b"MZ" + b"0" * 200, "application/octet-stream")}, data={"resume_id": "z"}).status_code == 422
    assert client.post("/analyze", json={"resume_id": "missing", "role": "SDE Intern"}).status_code == 404
    assert client.get("/jobs/nope").status_code == 404
    assert client.post("/mentor/ask", json={"question": "  "}).status_code == 400


def test_unknown_company_falls_back_to_generic_when_web_disabled(resume_pdf):
    r = client.post("/resume/parse", files={"file": ("resume.pdf", resume_pdf, "application/pdf")}, data={"resume_id": "r2"})
    wait(r.json()["job_id"])
    a = client.post("/analyze", json={"resume_id": "r2", "company": "Initech", "role": "Backend Developer"})
    res = wait(a.json()["job_id"])["result"]
    assert res["target"]["company_id"] is None
    assert any("Initech" in w for w in res["warnings"])
