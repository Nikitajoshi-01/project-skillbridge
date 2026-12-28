"""Builds hierarchical knowledge documents (profiles -> chunks) and keeps the vector store in sync.

Hierarchy:  level=profile  one summary doc per company::role / generic::role   (coarse retrieval)
            level=chunk    detail docs (summary, skills, interview, tips, projects, culture, skill lessons, web)
Chunks carry profile_id so level-2 retrieval can be restricted to the profiles chosen at level 1.
"""
from __future__ import annotations

import hashlib
import json
import logging
from typing import Any, Optional

from langchain_core.documents import Document

from ..config import get_settings
from ..retrieval.store import KnowledgeStore
from . import catalog
from .taxonomy import get_taxonomy

log = logging.getLogger("skillbridge.builder")


def _skill_line(tax, entry: dict[str, Any]) -> str:
    if entry.get("any_of"):
        label = entry.get("label") or " or ".join(tax.name(s) for s in entry["any_of"])
    else:
        label = tax.name(entry["skill"])
    return f"{label} ({entry['importance']}, target level {entry['level']}/4)"


def _chunk(profile_id: str, ctype: str, n: int, text: str, extra: Optional[dict] = None) -> Document:
    company, _, role = profile_id.partition("::")
    meta = {
        "level": "chunk", "profile_id": profile_id, "type": ctype, "source": "static",
        "company": company if role else "", "role": role or "", "doc_id": f"static::{profile_id}::{ctype}::{n}",
    }
    meta.update(extra or {})
    return Document(page_content=text, metadata=meta, id=meta["doc_id"])


def _profile(profile_id: str, text: str) -> Document:
    company, _, role = profile_id.partition("::")
    meta = {"level": "profile", "profile_id": profile_id, "type": "profile", "source": "static",
            "company": company, "role": role, "doc_id": f"static::{profile_id}::profile"}
    return Document(page_content=text, metadata=meta, id=meta["doc_id"])


def build_static_docs() -> list[Document]:
    tax = get_taxonomy()
    docs: list[Document] = []

    # ---- skill lessons (global knowledge: what it is, how to practise, resources)
    for sid, sk in tax.skills.items():
        res = "; ".join(f"{r['title']} ({r['type']}, {'free' if r.get('free') else 'paid'}) {r['url']}" for r in sk.resources)
        text = (
            f"Skill: {sk.name} ({sk.category}). {sk.description} Estimated effort to reach working proficiency: {sk.hours} hours. "
            f"Practice: {' | '.join(sk.practice)}. Milestone: {sk.milestone}. Learning resources: {res}."
        )
        docs.append(_chunk("global", "skill", 0, text, {"skill_id": sid, "doc_id": f"static::global::skill::{sid}"}))

    # ---- generic role profiles
    for rid, role in catalog.roles().items():
        pid = f"generic::{rid}"
        skills_txt = "; ".join(_skill_line(tax, e) for e in role["skills"])
        docs.append(_profile(pid, f"{role['title']} (generic, any company). {role['summary']} Key skills: {skills_txt}."))
        docs.append(_chunk(pid, "summary", 0, f"{role['title']} overview: {role['summary']}"))
        docs.append(_chunk(pid, "skills", 0, f"Skills required for {role['title']}: {skills_txt}."))
        for i, line in enumerate(role.get("interview", [])):
            docs.append(_chunk(pid, "interview", i, f"{role['title']} interview process: {line}"))
        for i, line in enumerate(role.get("tips", [])):
            docs.append(_chunk(pid, "tips", i, f"{role['title']} preparation tip: {line}"))
        for i, line in enumerate(role.get("projects", [])):
            docs.append(_chunk(pid, "projects", i, f"{role['title']} project idea that impresses recruiters: {line}"))

    # ---- company specific profiles
    for cid, comp in catalog.companies().items():
        for rid, ov in comp["roles"].items():
            role = catalog.roles()[rid]
            pid = f"{cid}::{rid}"
            boost = "; ".join(
                f"{tax.name(s)} ({b.get('importance', 'should')}, level {b.get('level', 3)}/4)" for s, b in ov.get("boost", {}).items()
            )
            extras = "; ".join(_skill_line(tax, e) for e in comp.get("global", {}).get("add", []))
            docs.append(_profile(
                pid,
                f"{comp['name']} {role['title']}. {ov.get('summary', '')} Emphasis: {boost}. {extras} {comp.get('culture', '')}".strip(),
            ))
            docs.append(_chunk(pid, "summary", 0, f"{comp['name']} {role['title']} overview: {ov.get('summary', role['summary'])}"))
            docs.append(_chunk(pid, "skills", 0, f"{comp['name']} {role['title']} emphasises these skills beyond the generic role: {boost}. {extras}"))
            docs.append(_chunk(pid, "culture", 0, f"{comp['name']} culture and hiring values: {comp.get('culture', '')}"))
            docs.append(_chunk(pid, "interview", 0, f"{comp['name']} interview style: {comp.get('interview_style', '')}"))
            for i, line in enumerate(ov.get("interview", [])):
                docs.append(_chunk(pid, "interview", i + 1, f"{comp['name']} {role['title']} interview: {line}"))
            for i, line in enumerate(ov.get("tips", [])):
                docs.append(_chunk(pid, "tips", i, f"{comp['name']} {role['title']} preparation tip: {line}"))
    return docs


def _fingerprint(docs: list[Document]) -> str:
    s = get_settings()
    h = hashlib.sha256()
    h.update(("fake" if s.fake_models else s.embed_model).encode())
    for d in sorted(docs, key=lambda d: d.metadata["doc_id"]):
        h.update(d.metadata["doc_id"].encode())
        h.update(d.page_content.encode())
    return h.hexdigest()


def sync_static_knowledge(store: KnowledgeStore, force: bool = False) -> dict[str, Any]:
    """Index the static knowledge if it changed since last run (or embedding model changed)."""
    docs = build_static_docs()
    fp = _fingerprint(docs)
    manifest = get_settings().state_dir / f"static_manifest_{store.name}.json"
    prev = None
    if manifest.exists():
        try:
            prev = json.loads(manifest.read_text()).get("fingerprint")
        except (OSError, json.JSONDecodeError):
            prev = None
    if not force and prev == fp and store.count({"source": "static"}) >= len(docs):
        return {"indexed": False, "documents": len(docs), "reason": "up-to-date"}
    log.info("indexing %d static knowledge documents", len(docs))
    store.delete({"source": "static"})
    store.add(docs)
    manifest.write_text(json.dumps({"fingerprint": fp, "documents": len(docs)}))
    return {"indexed": True, "documents": len(docs)}


def web_docs(overlay: dict[str, Any], pages: list[dict[str, Any]]) -> list[Document]:
    """Documents created from web-ingested content for company::role."""
    pid = f"{overlay['company_id']}::{overlay['role_id']}"
    tax = get_taxonomy()
    role_title = catalog.roles().get(overlay["role_id"], {}).get("title", overlay["role_id"])
    name = overlay.get("company_name", overlay["company_id"])
    docs: list[Document] = []
    req = ", ".join(tax.name(s) for s in overlay.get("required", []))
    pref = ", ".join(tax.name(s) for s in overlay.get("preferred", []))
    docs.append(Document(
        page_content=f"{name} {role_title} (from web sources). {overlay.get('summary', '')} Required skills: {req or 'n/a'}. Preferred: {pref or 'n/a'}.",
        metadata={"level": "profile", "profile_id": pid, "type": "profile", "source": "web", "company": overlay["company_id"],
                  "role": overlay["role_id"], "doc_id": f"web::{pid}::profile"},
        id=f"web::{pid}::profile",
    ))
    n = 0
    for page in pages:
        for j, piece in enumerate(page["chunks"]):
            did = f"web::{pid}::{page['idx']}::{j}"
            docs.append(Document(
                page_content=f"[{name} {role_title}] {piece}",
                metadata={"level": "chunk", "profile_id": pid, "type": "web", "source": "web", "company": overlay["company_id"],
                          "role": overlay["role_id"], "doc_id": did, "url": page["url"], "title": page.get("title", "")},
                id=did,
            ))
            n += 1
    for i, line in enumerate(overlay.get("interview", [])):
        did = f"web::{pid}::interview::{i}"
        docs.append(Document(page_content=f"{name} {role_title} interview: {line}",
                             metadata={"level": "chunk", "profile_id": pid, "type": "interview", "source": "web", "company": overlay["company_id"],
                                       "role": overlay["role_id"], "doc_id": did}, id=did))
    for i, line in enumerate(overlay.get("tips", [])):
        did = f"web::{pid}::tips::{i}"
        docs.append(Document(page_content=f"{name} {role_title} preparation tip: {line}",
                             metadata={"level": "chunk", "profile_id": pid, "type": "tips", "source": "web", "company": overlay["company_id"],
                                       "role": overlay["role_id"], "doc_id": did}, id=did))
    return docs
