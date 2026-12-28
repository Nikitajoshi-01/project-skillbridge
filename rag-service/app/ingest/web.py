"""Scalable company knowledge: search the web, fetch pages, extract requirements with the local LLM, index into RAG.

Needs internet only while ingesting. Results are cached as an overlay JSON and as vectors, so analysis runs offline.
"""
from __future__ import annotations

import ipaddress
import logging
import re
import socket
from datetime import datetime, timezone
from typing import Any, Optional
from urllib.parse import urlparse

import httpx
from bs4 import BeautifulSoup
from langchain_text_splitters import RecursiveCharacterTextSplitter

from ..config import get_settings
from ..knowledge import catalog
from ..knowledge.builder import web_docs
from ..knowledge.taxonomy import get_taxonomy
from ..llm import llm_json
from ..models import RequirementExtraction
from ..stores import get_knowledge_store

log = logging.getLogger("skillbridge.web")
UA = "Mozilla/5.0 (compatible; SkillBridgeBot/1.0; +local-research)"
BLOCKED_HOSTS = {"localhost"}

_SYSTEM = (
    "[task:web_extract] You read a web page about hiring for a company and role. Extract ONLY what the page states. "
    'Return JSON: {{"summary": "<=2 sentences about what this company looks for in this role", '
    '"required": ["skill names explicitly required or strongly emphasised"], "preferred": ["nice-to-have skills"], '
    '"interview": ["facts about the interview process/rounds"], "tips": ["preparation advice stated on the page"]}}. '
    "Use empty arrays if the page has nothing relevant. Do not guess."
)


def _is_public_url(url: str) -> bool:
    """SSRF guard: only http(s) to public hosts."""
    try:
        u = urlparse(url)
        if u.scheme not in {"http", "https"} or not u.hostname or u.hostname in BLOCKED_HOSTS:
            return False
        for info in socket.getaddrinfo(u.hostname, None):
            ip = ipaddress.ip_address(info[4][0])
            if ip.is_private or ip.is_loopback or ip.is_link_local or ip.is_reserved or ip.is_multicast:
                return False
        return True
    except Exception:
        return False


def search_urls(query: str, n: int) -> list[str]:
    try:
        from ddgs import DDGS

        results = DDGS().text(query, max_results=n * 2)
        urls = [r.get("href") or r.get("url") for r in results or []]
        return [u for u in urls if u][: n * 2]
    except Exception as exc:
        log.warning("web search failed: %s", exc)
        return []


def fetch_page(url: str) -> Optional[dict[str, str]]:
    if not _is_public_url(url):
        return None
    try:
        with httpx.Client(timeout=12, follow_redirects=True, headers={"User-Agent": UA}) as c:
            r = c.get(url)
        if r.status_code != 200 or "html" not in r.headers.get("content-type", "") and "text" not in r.headers.get("content-type", ""):
            return None
        soup = BeautifulSoup(r.text, "html.parser")
        for t in soup(["script", "style", "nav", "footer", "header", "aside", "form", "noscript", "svg"]):
            t.decompose()
        title = (soup.title.string or "").strip() if soup.title and soup.title.string else url
        main = soup.find("main") or soup.find("article") or soup.body or soup
        text = re.sub(r"\n{2,}", "\n", re.sub(r"[ \t]+", " ", main.get_text("\n"))).strip()
        return {"url": url, "title": title[:160], "text": text[:12000]} if len(text) > 300 else None
    except Exception as exc:
        log.info("fetch failed %s: %s", url, exc)
        return None


def ingest_company_role(company: str, role_id: str, urls: Optional[list[str]] = None, on_step=None) -> dict[str, Any]:
    s = get_settings()
    if not s.allow_web_ingest:
        raise RuntimeError("Web ingestion is disabled (ALLOW_WEB_INGEST=false).")
    if role_id not in catalog.roles():
        raise ValueError(f"Unknown role '{role_id}'.")
    tax = get_taxonomy()
    cid = catalog.slug(company)
    role_title = catalog.roles()[role_id]["title"]
    step = on_step or (lambda *_: None)

    step("search")
    candidates = list(urls or []) or search_urls(f"{company} {role_title} internship hiring skills required interview process", s.web_max_pages)
    pages: list[dict[str, str]] = []
    for u in candidates:
        if len(pages) >= s.web_max_pages:
            break
        step(f"fetch {u}")
        p = fetch_page(u)
        if p:
            pages.append(p)
    if not pages:
        raise RuntimeError("No usable web pages were found (offline, blocked, or no results). Provide URLs or try again with internet access.")

    splitter = RecursiveCharacterTextSplitter(chunk_size=700, chunk_overlap=100)
    required: dict[str, int] = {}
    preferred: dict[str, int] = {}
    interview: list[str] = []
    tips: list[str] = []
    summaries: list[str] = []
    chunk_pages: list[dict[str, Any]] = []
    for idx, p in enumerate(pages):
        step(f"extract {p['url']}")
        chunk_pages.append({"idx": idx, "url": p["url"], "title": p["title"], "chunks": splitter.split_text(p["text"])[:10]})
        res = llm_json(_SYSTEM, "Company: {company}\nRole: {role}\nPage text:\n{text}",
                       {"company": company, "role": role_title, "text": p["text"][:5500]}, RequirementExtraction, retries=0)
        # deterministic keyword evidence always runs; the LLM only adds structure
        for sid, n in tax.find(p["text"]).items():
            if n >= 2:
                preferred[sid] = preferred.get(sid, 0) + n
        if res:
            if res.summary:
                summaries.append(res.summary)
            for lab in res.required:
                for sid in tax.normalize(lab):
                    required[sid] = required.get(sid, 0) + 1
            for lab in res.preferred:
                for sid in tax.normalize(lab):
                    preferred[sid] = preferred.get(sid, 0) + 1
            interview += res.interview[:4]
            tips += res.tips[:4]

    # skills named by the model on 2+ pages are 'required'; everything else mentioned stays 'preferred'
    req_ids = [sid for sid, n in required.items() if n >= (2 if len(pages) > 2 else 1)]
    pref_ids = [sid for sid in {**preferred, **required} if sid not in req_ids]
    pref_ids = sorted(pref_ids, key=lambda i: -(preferred.get(i, 0) + required.get(i, 0)))[:10]
    overlay = {
        "company_id": cid, "company_name": company.strip(), "role_id": role_id,
        "fetched_at": datetime.now(timezone.utc).isoformat(timespec="seconds"),
        "summary": summaries[0] if summaries else f"Requirements for {company} {role_title} gathered from {len(pages)} web pages.",
        "required": req_ids, "preferred": pref_ids,
        "interview": list(dict.fromkeys(interview))[:8], "tips": list(dict.fromkeys(tips))[:8],
        "sources": [{"url": p["url"], "title": p["title"]} for p in pages],
    }
    step("index")
    store = get_knowledge_store()
    pid = f"{cid}::{role_id}"
    if store.count({"$and": [{"source": "web"}, {"profile_id": pid}]}):
        store.delete({"$and": [{"source": "web"}, {"profile_id": pid}]})
    store.add(web_docs(overlay, chunk_pages))
    catalog.save_overlay(overlay)
    return {"company_id": cid, "role_id": role_id, "pages": len(pages), "required": [tax.name(i) for i in req_ids],
            "preferred": [tax.name(i) for i in pref_ids], "sources": overlay["sources"]}
