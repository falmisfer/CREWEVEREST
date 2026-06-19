"""
CV text extraction with multi-engine fallback (PDF + DOCX + TXT).

Order for PDFs:
1. PyMuPDF (fitz) — best for general PDFs, Arabic/RTL, embedded fonts
2. pdfplumber — best for structured/tabular PDFs
3. pypdf — last resort

Each engine is wrapped in its own try/except so a failure in one
does not block the others. We return whichever engine produced the
longest (most complete) text — useful when one engine returns garbage
and another returns the real content.
"""
from __future__ import annotations
import io
import logging
from typing import Tuple

logger = logging.getLogger(__name__)


def _normalize(text: str) -> str:
    if not text:
        return ""
    # Strip null bytes & collapse excessive whitespace while preserving
    # paragraph breaks
    out_lines = []
    for raw in text.replace("\x00", "").splitlines():
        line = " ".join(raw.split())
        if line:
            out_lines.append(line)
    return "\n".join(out_lines)


def _extract_pdf_pymupdf(content: bytes) -> str:
    try:
        import fitz  # PyMuPDF
        text_parts = []
        with fitz.open(stream=content, filetype="pdf") as doc:
            for page in doc:
                # "text" mode preserves reading order; works well for Arabic too
                t = page.get_text("text") or ""
                if t.strip():
                    text_parts.append(t)
        return "\n".join(text_parts)
    except Exception as e:
        logger.warning("PyMuPDF extraction failed: %s", e)
        return ""


def _extract_pdf_pdfplumber(content: bytes) -> str:
    try:
        import pdfplumber
        text_parts = []
        with pdfplumber.open(io.BytesIO(content)) as pdf:
            for page in pdf.pages:
                t = page.extract_text() or ""
                if t.strip():
                    text_parts.append(t)
        return "\n".join(text_parts)
    except Exception as e:
        logger.warning("pdfplumber extraction failed: %s", e)
        return ""


def _extract_pdf_pypdf(content: bytes) -> str:
    try:
        from pypdf import PdfReader
        reader = PdfReader(io.BytesIO(content))
        return "\n".join((p.extract_text() or "") for p in reader.pages)
    except Exception as e:
        logger.warning("pypdf extraction failed: %s", e)
        return ""


def extract_pdf_text(content: bytes) -> Tuple[str, str]:
    """Returns (best_text, engine_name). Picks whichever engine produced
    the largest output (largest text usually = most complete extraction)."""
    candidates = [
        ("pymupdf", _extract_pdf_pymupdf(content)),
        ("pdfplumber", _extract_pdf_pdfplumber(content)),
        ("pypdf", _extract_pdf_pypdf(content)),
    ]
    # Pick the longest non-empty result
    best_engine, best_text = "", ""
    for name, t in candidates:
        norm = _normalize(t)
        if len(norm) > len(best_text):
            best_text, best_engine = norm, name
    return best_text, best_engine


def extract_docx_text(content: bytes) -> str:
    try:
        from docx import Document as DocxDocument
        doc = DocxDocument(io.BytesIO(content))
        paragraphs = [p.text for p in doc.paragraphs if p.text and p.text.strip()]
        # Also extract table cells (common in CV templates)
        for table in doc.tables:
            for row in table.rows:
                for cell in row.cells:
                    if cell.text and cell.text.strip():
                        paragraphs.append(cell.text.strip())
        return _normalize("\n".join(paragraphs))
    except Exception as e:
        logger.warning("docx extraction failed: %s", e)
        return ""


def extract_cv_text(filename: str, content: bytes) -> Tuple[str, str]:
    """High-level entry point.
    Returns (text, engine_name). engine_name e.g. 'pymupdf', 'pdfplumber',
    'pypdf', 'docx', 'txt', 'unsupported'."""
    name = (filename or "").lower()
    if name.endswith(".pdf") or content[:4] == b"%PDF":
        return extract_pdf_text(content)
    if name.endswith(".docx") or content[:2] == b"PK":
        text = extract_docx_text(content)
        return text, "docx" if text else "docx-empty"
    if name.endswith(".txt"):
        try:
            return _normalize(content.decode("utf-8", errors="ignore")), "txt"
        except Exception:
            return "", "txt-error"
    # Best-effort: try treating as PDF, then as text
    text, eng = extract_pdf_text(content)
    if text:
        return text, eng
    try:
        return _normalize(content.decode("utf-8", errors="ignore")), "fallback-txt"
    except Exception:
        return "", "unsupported"
