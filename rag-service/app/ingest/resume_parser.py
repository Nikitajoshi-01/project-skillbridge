"""Resume text extraction (PDF / DOCX / TXT / MD) and section-aware chunking."""
from __future__ import annotations

import io
import re
from pathlib import Path
from typing import Optional

from langchain_core.documents import Document
from langchain_text_splitters import RecursiveCharacterTextSplitter

SECTION_PATTERNS: dict[str, re.Pattern] = {
    "skills": re.compile(r"^(technical\s+)?skills?|technologies|tech\s+stack|core\s+competenc|tools", re.I),
    "projects": re.compile(r"^(academic\s+|personal\s+|key\s+)?projects?", re.I),
    "experience": re.compile(r"^(work\s+|professional\s+|industrial\s+)?(experience|internships?|employment)|^work\s+history", re.I),
    "education": re.compile(r"^education|^academic\s+(background|qualification)", re.I),
    "certifications": re.compile(r"^certifications?|^licen[cs]es|^courses?", re.I),
    "achievements": re.compile(r"^(achievements?|awards?|honou?rs?|accomplishments?|positions?\s+of\s+responsibility|extra[\s-]?curricular|competitive\s+programming)", re.I),
    "summary": re.compile(r"^(professional\s+)?(summary|objective|profile|about)", re.I),
}

MAX_BYTES = 8 * 1024 * 1024


class ResumeParseError(ValueError):
    pass


def extract_text(filename: str, data: bytes) -> str:
    if len(data) > MAX_BYTES:
        raise ResumeParseError("File is larger than 8 MB.")
    ext = Path(filename or "").suffix.lower()
    if ext == ".pdf" or data[:5] == b"%PDF-":
        from pypdf import PdfReader

        try:
            reader = PdfReader(io.BytesIO(data))
            if reader.is_encrypted:
                reader.decrypt("")
            text = "\n".join((p.extract_text() or "") for p in reader.pages)
        except Exception as exc:
            raise ResumeParseError(f"Could not read the PDF: {exc}") from exc
    elif ext == ".docx":
        import docx

        try:
            d = docx.Document(io.BytesIO(data))
            parts = [p.text for p in d.paragraphs]
            for table in d.tables:
                for row in table.rows:
                    parts.append(" | ".join(c.text for c in row.cells))
            text = "\n".join(parts)
        except Exception as exc:
            raise ResumeParseError(f"Could not read the DOCX: {exc}") from exc
    elif ext in {".txt", ".md", ".text", ""}:
        text = data.decode("utf-8", errors="ignore")
    else:
        raise ResumeParseError(f"Unsupported file type '{ext}'. Upload a PDF, DOCX or TXT resume.")
    text = clean_text(text)
    if len(text) < 80:
        raise ResumeParseError("Almost no text could be extracted. If this is a scanned image PDF, upload a text-based PDF or DOCX.")
    return text


def clean_text(text: str) -> str:
    text = text.replace("\r", "\n").replace(" ", " ").replace("•", "- ").replace("●", "- ").replace("", "- ")
    text = re.sub(r"[ \t]+", " ", text)
    text = re.sub(r"\n{3,}", "\n\n", text)
    return text.strip()


def _heading_of(line: str) -> Optional[str]:
    s = line.strip().strip(":|-_* ").strip()
    if not s or len(s) > 45 or len(s.split()) > 5:
        return None
    for name, pat in SECTION_PATTERNS.items():
        if pat.match(s):
            return name
    return None


def split_sections(text: str) -> list[tuple[str, str]]:
    """Return [(section, text)] in document order; text before any heading is 'header'."""
    sections: list[tuple[str, list[str]]] = [("header", [])]
    for line in text.split("\n"):
        h = _heading_of(line)
        if h:
            sections.append((h, []))
        else:
            sections[-1][1].append(line)
    return [(name, "\n".join(lines).strip()) for name, lines in sections if "\n".join(lines).strip()]


def chunk_resume(resume_id: str, text: str, user_id: str = "") -> list[Document]:
    splitter = RecursiveCharacterTextSplitter(chunk_size=550, chunk_overlap=90, separators=["\n\n", "\n", ". ", " "])
    docs: list[Document] = []
    n = 0
    for section, body in split_sections(text):
        for piece in splitter.split_text(body):
            did = f"resume::{resume_id}::{n}"
            docs.append(Document(
                page_content=f"[{section}] {piece}",
                metadata={"level": "chunk", "source": "resume", "resume_id": resume_id, "user_id": user_id, "section": section, "doc_id": did},
                id=did,
            ))
            n += 1
    return docs
