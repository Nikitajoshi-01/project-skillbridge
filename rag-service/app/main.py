"""SkillBridge RAG service (FastAPI)."""
from __future__ import annotations

import json
import logging
from contextlib import asynccontextmanager
from typing import Any, Optional

from fastapi import FastAPI, File, Form, HTTPException, UploadFile
from fastapi.middleware.cors import CORSMiddleware

from . import jobs
from .config import get_settings
from .graphs.analysis_graph import run_analysis
from .graphs.mentor_graph import ask_mentor
from .ingest.resume_parser import ResumeParseError, extract_text
from .knowledge import catalog
from .knowledge.builder import sync_static_knowledge
from .knowledge.taxonomy import get_taxonomy
from .llm import ollama_health, require_ollama
from .models import AnalyzeParams, MentorQuestion, WebIngestRequest
from .stores import get_knowledge_store, get_resume_store

logging.basicConfig(level=logging.INFO, format="%(asctime)s %(levelname)s %(name)s: %(message)s")
log = logging.getLogger("skillbridge")


@asynccontextmanager
async def lifespan(_: FastAPI):
    s = get_settings()
    log.info("chat=%s embed=%s data=%s fake=%s", s.chat_model, s.embed_model, s.data_dir, s.fake_models)
    yield


app = FastAPI(title="SkillBridge RAG Service", version="1.0.0", lifespan=lifespan)
app.add_middleware(CORSMiddleware, allow_origins=["http://localhost:5000", "http://127.0.0.1:5000"], allow_methods=["*"], allow_headers=["*"])


def _profile_path(resume_id: str):
    safe = "".join(c for c in resume_id if c.isalnum() or c in "-_")
    return get_settings().state_dir / "profiles" / f"{safe}.json"


@app.get("/health")
def health() -> dict[str, Any]:
    h = ollama_health()
    ks = get_knowledge_store()
    return {"status": "ok" if h["reachable"] else "degraded", "ollama": h, "knowledge_documents": ks.count(), "roles": len(catalog.roles()),
            "companies": len(catalog.catalog_summary()["companies"]), "skills": len(get_taxonomy().skills)}


@app.get("/catalog")
def get_catalog() -> dict[str, Any]:
    data = catalog.catalog_summary()
    tax = get_taxonomy()
    data["skills"] = [{"id": s.id, "name": s.name, "category": s.category} for s in tax.skills.values()]
    return data


@app.post("/knowledge/sync")
def knowledge_sync(force: bool = False) -> dict[str, Any]:
    require_ollama()
    return sync_static_knowledge(get_knowledge_store(), force=force)


@app.post("/knowledge/ingest-web")
def knowledge_ingest_web(req: WebIngestRequest) -> dict[str, Any]:
    from .ingest.web import ingest_company_role

    role_id = catalog.resolve_role(req.role)
    if not role_id:
        raise HTTPException(400, f"Unknown role '{req.role}'")
    require_ollama()
    job_id = jobs.submit("web-ingest", lambda step: ingest_company_role(req.company, role_id, req.urls or None, step))
    return {"job_id": job_id}


@app.post("/resume/parse")
async def resume_parse(file: UploadFile = File(...), resume_id: str = Form(...), user_id: str = Form("")) -> dict[str, Any]:
    data = await file.read()
    try:
        extract_text(file.filename or "", data)  # fail fast on bad files before queueing
    except ResumeParseError as exc:
        raise HTTPException(422, str(exc))
    require_ollama()
    filename = file.filename or "resume"

    def work(step):
        from .analysis.resume import process_resume

        profile = process_resume(resume_id, filename, data, user_id, on_step=step)
        p = _profile_path(resume_id)
        p.parent.mkdir(parents=True, exist_ok=True)
        p.write_text(json.dumps(profile), encoding="utf-8")
        return profile

    return {"job_id": jobs.submit("resume", work)}


@app.post("/analyze")
def analyze(params: AnalyzeParams) -> dict[str, Any]:
    profile = params.profile
    if profile is None:
        p = _profile_path(params.resume_id)
        if not p.exists():
            raise HTTPException(404, "Resume profile not found. Upload the resume again.")
        profile = json.loads(p.read_text(encoding="utf-8"))
    if not catalog.resolve_role(params.role):
        raise HTTPException(400, f"Unknown role '{params.role}'.")
    require_ollama()
    data = params.model_dump(exclude={"profile"})
    return {"job_id": jobs.submit("analysis", lambda step: run_analysis(data, profile, on_step=step))}


@app.post("/mentor/ask")
def mentor_ask(q: MentorQuestion) -> dict[str, Any]:
    if not q.question.strip():
        raise HTTPException(400, "Question is empty.")
    require_ollama()
    return ask_mentor(q.question[:1000], q.company, q.role, q.resume_id, q.gap_summary, q.history[-8:])


@app.get("/jobs/{job_id}")
def job_status(job_id: str) -> dict[str, Any]:
    j = jobs.get(job_id)
    if not j:
        raise HTTPException(404, "Job not found (the RAG service may have restarted).")
    return {"id": j["id"], "kind": j["kind"], "status": j["status"], "steps": j["steps"], "error": j["error"],
            "result": j["result"] if j["status"] == "done" else None}


@app.delete("/resume/{resume_id}")
def delete_resume(resume_id: str) -> dict[str, Any]:
    store = get_resume_store()
    store.delete({"resume_id": resume_id}) if store.count({"resume_id": resume_id}) else None
    p = _profile_path(resume_id)
    if p.exists():
        p.unlink()
    return {"deleted": True}
