"""Pydantic schemas for LLM outputs and API payloads."""
from __future__ import annotations

from typing import Annotated, Any, Optional

from pydantic import BaseModel, BeforeValidator, Field


def _strlist(v: Any) -> list[str]:
    if v is None:
        return []
    if isinstance(v, str):
        return [v] if v.strip() else []
    out: list[str] = []
    for item in v:
        if isinstance(item, str):
            if item.strip():
                out.append(item.strip())
        elif isinstance(item, dict):
            # models sometimes return {"name": "..."}
            val = item.get("name") or item.get("skill") or item.get("title") or next(iter(item.values()), "")
            if str(val).strip():
                out.append(str(val).strip())
    return out


StrList = Annotated[list[str], BeforeValidator(_strlist)]


def _dicts(v: Any) -> list[dict]:
    """Keep only dict items; small models sometimes return bare strings in object lists."""
    if v is None:
        return []
    if isinstance(v, dict):
        return [v]
    return [x for x in v if isinstance(x, dict)]


DictList = Annotated[list, BeforeValidator(_dicts)]


class ProjectItem(BaseModel):
    name: str = ""
    tech: StrList = Field(default_factory=list)
    summary: str = ""


class ExperienceItem(BaseModel):
    company: str = ""
    role: str = ""
    duration: str = ""
    tech: StrList = Field(default_factory=list)
    summary: str = ""


class EducationItem(BaseModel):
    degree: str = ""
    institution: str = ""
    year: str = ""
    score: str = ""


class ResumeExtraction(BaseModel):
    """What the LLM extracts from retrieved resume chunks."""

    name: str = ""
    headline: str = ""
    skills: StrList = Field(default_factory=list)
    projects: DictList = Field(default_factory=list)
    experience: DictList = Field(default_factory=list)
    education: DictList = Field(default_factory=list)
    certifications: StrList = Field(default_factory=list)
    achievements: StrList = Field(default_factory=list)


class QueryVariants(BaseModel):
    queries: StrList = Field(default_factory=list)


class RequirementExtraction(BaseModel):
    """LLM extraction of required skills from web text."""

    summary: str = ""
    required: StrList = Field(default_factory=list)
    preferred: StrList = Field(default_factory=list)
    interview: StrList = Field(default_factory=list)
    tips: StrList = Field(default_factory=list)


class MentorRecommendations(BaseModel):
    headline: str = ""
    strengths: StrList = Field(default_factory=list)
    improvement_scopes: StrList = Field(default_factory=list)
    priorities: StrList = Field(default_factory=list)
    interview_tips: StrList = Field(default_factory=list)
    project_ideas: StrList = Field(default_factory=list)
    resume_tips: StrList = Field(default_factory=list)
    phase_guidance: StrList = Field(default_factory=list)


# ------------------------------------------------------------------ API payloads
class AnalyzeParams(BaseModel):
    resume_id: str
    company: str = "Generic"
    role: str
    hours_per_week: float = Field(10, ge=1, le=60)
    weeks: int = Field(8, ge=1, le=52)
    start_date: Optional[str] = None  # ISO yyyy-mm-dd
    study_days: list[int] = Field(default_factory=lambda: [0, 1, 2, 3, 4, 5])  # Monday=0
    profile: Optional[dict] = None  # resume profile as stored by the API; falls back to the on-disk cache


class MentorQuestion(BaseModel):
    question: str
    resume_id: Optional[str] = None
    company: str = "Generic"
    role: Optional[str] = None
    gap_summary: Optional[str] = None
    history: list[dict[str, str]] = Field(default_factory=list)


class WebIngestRequest(BaseModel):
    company: str
    role: str
    urls: list[str] = Field(default_factory=list)
