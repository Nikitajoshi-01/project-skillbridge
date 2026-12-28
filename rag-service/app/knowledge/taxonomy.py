"""Skill taxonomy: canonical skills, alias matching in free text, normalisation of labels."""
from __future__ import annotations

import json
import re
from dataclasses import dataclass, field
from difflib import get_close_matches
from functools import lru_cache
from typing import Any, Iterable

from ..config import KNOWLEDGE_DATA_DIR

_BOUNDARY_L = r"(?<![A-Za-z0-9+#])"
_BOUNDARY_R = r"(?![A-Za-z0-9+#])"


def squash(label: str) -> str:
    return re.sub(r"[^a-z0-9+#]", "", label.lower())


@dataclass
class Skill:
    id: str
    name: str
    category: str
    aliases: list[str]
    prereqs: list[str]
    hours: int
    description: str
    practice: list[str] = field(default_factory=list)
    milestone: str = ""
    resources: list[dict[str, Any]] = field(default_factory=list)

    def public(self) -> dict[str, Any]:
        return {"id": self.id, "name": self.name, "category": self.category}


class Taxonomy:
    def __init__(self, raw: dict[str, dict[str, Any]]):
        self.skills: dict[str, Skill] = {}
        for sid, v in raw.items():
            self.skills[sid] = Skill(
                id=sid, name=v["name"], category=v["category"], aliases=list(v.get("aliases", [])),
                prereqs=list(v.get("prereqs", [])), hours=int(v.get("hours", 20)), description=v.get("description", ""),
                practice=list(v.get("practice", [])), milestone=v.get("milestone", ""), resources=list(v.get("resources", [])),
            )
        self._alias_to_ids: dict[str, list[str]] = {}
        self._squash_to_ids: dict[str, list[str]] = {}
        for sid, sk in self.skills.items():
            for alias in {a.lower() for a in sk.aliases} | {sk.name.lower()}:
                self._alias_to_ids.setdefault(alias, [])
                if sid not in self._alias_to_ids[alias]:
                    self._alias_to_ids[alias].append(sid)
                sq = squash(alias)
                if len(sq) >= 3:
                    self._squash_to_ids.setdefault(sq, [])
                    if sid not in self._squash_to_ids[sq]:
                        self._squash_to_ids[sq].append(sid)
        aliases = sorted(self._alias_to_ids, key=len, reverse=True)
        self._pattern = re.compile(_BOUNDARY_L + "(" + "|".join(re.escape(a) for a in aliases) + ")" + _BOUNDARY_R, re.IGNORECASE)

    # ------------------------------------------------------------ lookups
    def __contains__(self, sid: str) -> bool:
        return sid in self.skills

    def get(self, sid: str) -> Skill:
        return self.skills[sid]

    def name(self, sid: str) -> str:
        sk = self.skills.get(sid)
        return sk.name if sk else sid.replace("-", " ").title()

    def category(self, sid: str) -> str:
        sk = self.skills.get(sid)
        return sk.category if sk else "Other"

    # ------------------------------------------------------------ matching
    def find(self, text: str) -> dict[str, int]:
        """Return {skill_id: mention_count} for every taxonomy skill mentioned in the text."""
        counts: dict[str, int] = {}
        for m in self._pattern.finditer(text or ""):
            for sid in self._alias_to_ids.get(m.group(1).lower(), []):
                counts[sid] = counts.get(sid, 0) + 1
        return counts

    def normalize(self, label: str) -> list[str]:
        """Map a free-text label (e.g. from an LLM) to taxonomy skill ids. Empty list if unknown."""
        if not label:
            return []
        low = label.strip().lower()
        if low in self._alias_to_ids:
            return list(self._alias_to_ids[low])
        sq = squash(low)
        if sq in self._squash_to_ids:
            return list(self._squash_to_ids[sq])
        # the label may mention a skill inside a longer phrase ("Proficient in React.js")
        found = list(self.find(label))
        if found:
            return found
        if len(sq) >= 5:
            close = get_close_matches(sq, list(self._squash_to_ids), n=1, cutoff=0.88)
            if close:
                return list(self._squash_to_ids[close[0]])
        return []

    def categories(self) -> list[str]:
        return sorted({s.category for s in self.skills.values()})

    def ids(self) -> Iterable[str]:
        return self.skills.keys()


@lru_cache(maxsize=1)
def get_taxonomy() -> Taxonomy:
    with open(KNOWLEDGE_DATA_DIR / "skills.json", encoding="utf-8") as f:
        return Taxonomy(json.load(f))
