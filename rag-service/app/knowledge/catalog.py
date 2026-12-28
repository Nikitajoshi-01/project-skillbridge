"""Catalog of roles and companies (static JSON + web-ingested overlays) with fuzzy resolution."""
from __future__ import annotations

import json
import re
from difflib import get_close_matches
from functools import lru_cache
from typing import Any, Optional

from ..config import KNOWLEDGE_DATA_DIR, get_settings


def slug(text: str) -> str:
    return re.sub(r"[^a-z0-9]+", "-", (text or "").lower()).strip("-")


@lru_cache(maxsize=1)
def _static() -> tuple[dict[str, Any], dict[str, Any]]:
    with open(KNOWLEDGE_DATA_DIR / "roles.json", encoding="utf-8") as f:
        roles = json.load(f)
    with open(KNOWLEDGE_DATA_DIR / "companies.json", encoding="utf-8") as f:
        companies = json.load(f)
    return roles, companies


def roles() -> dict[str, Any]:
    return _static()[0]


def companies() -> dict[str, Any]:
    return _static()[1]


# --------------------------------------------------------------------- web overlays
def _web_dir():
    d = get_settings().state_dir / "web"
    d.mkdir(parents=True, exist_ok=True)
    return d


def overlay_path(company_id: str, role_id: str):
    return _web_dir() / f"{company_id}__{role_id}.json"


def load_overlay(company_id: str, role_id: str) -> Optional[dict[str, Any]]:
    p = overlay_path(company_id, role_id)
    if not p.exists():
        return None
    try:
        return json.loads(p.read_text(encoding="utf-8"))
    except (OSError, json.JSONDecodeError):
        return None


def save_overlay(data: dict[str, Any]) -> None:
    overlay_path(data["company_id"], data["role_id"]).write_text(json.dumps(data, indent=2), encoding="utf-8")


def list_overlays() -> list[dict[str, Any]]:
    out = []
    for p in sorted(_web_dir().glob("*__*.json")):
        try:
            out.append(json.loads(p.read_text(encoding="utf-8")))
        except (OSError, json.JSONDecodeError):
            continue
    return out


# --------------------------------------------------------------------- resolution
def _match(text: str, table: dict[str, Any], title_key: str) -> Optional[str]:
    t = re.sub(r"\s+", " ", (text or "").strip().lower())
    if not t:
        return None
    s = slug(t)
    if s in table:
        return s
    alias_index: dict[str, str] = {}
    for key, v in table.items():
        for a in set([x.lower() for x in v.get("aliases", [])] + [v[title_key].lower(), key]):
            alias_index.setdefault(a, key)
    if t in alias_index:
        return alias_index[t]
    # longest alias contained in the text on word boundaries ("sde intern at amazon" -> sde-intern)
    best: Optional[tuple[int, str]] = None
    for a, key in alias_index.items():
        if len(a) >= 3 and re.search(r"(?<![a-z0-9])" + re.escape(a) + r"(?![a-z0-9])", t):
            if best is None or len(a) > best[0]:
                best = (len(a), key)
    if best:
        return best[1]
    close = get_close_matches(t, list(alias_index), n=1, cutoff=0.85)
    return alias_index[close[0]] if close else None


def resolve_role(text: str) -> Optional[str]:
    return _match(text, roles(), "title")


def resolve_company(text: str) -> Optional[str]:
    t = (text or "").strip().lower()
    if t in {"", "generic", "any", "none", "no company", "general", "n/a"}:
        return None
    cid = _match(text, companies(), "name")
    if cid:
        return cid
    # web-ingested companies
    for ov in list_overlays():
        if ov["company_id"] == slug(text) or ov.get("company_name", "").lower() == t:
            return ov["company_id"]
    return None


def company_name(company_id: Optional[str]) -> str:
    if not company_id:
        return "Generic"
    if company_id in companies():
        return companies()[company_id]["name"]
    for ov in list_overlays():
        if ov["company_id"] == company_id:
            return ov.get("company_name") or company_id.title()
    return company_id.replace("-", " ").title()


def catalog_summary() -> dict[str, Any]:
    r = roles()
    comp_list: dict[str, dict[str, Any]] = {}
    for cid, c in companies().items():
        comp_list[cid] = {"id": cid, "name": c["name"], "roles": sorted(c["roles"].keys()), "source": "curated"}
    for ov in list_overlays():
        e = comp_list.setdefault(ov["company_id"], {"id": ov["company_id"], "name": ov.get("company_name", ov["company_id"]), "roles": [], "source": "web"})
        if ov["role_id"] not in e["roles"]:
            e["roles"].append(ov["role_id"])
    return {
        "roles": [{"id": k, "title": v["title"], "summary": v["summary"]} for k, v in r.items()],
        "companies": sorted(comp_list.values(), key=lambda c: c["name"]),
    }
