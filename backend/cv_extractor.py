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


def _extract_pdf_ocr(content: bytes, dpi: int = 220) -> str:
    """OCR fallback using Tesseract (Arabic + English).

    Renders each PDF page to a high-DPI image via PyMuPDF then runs
    Tesseract. Required for scanned/photographed PDFs where no native
    text layer exists.
    """
    try:
        import fitz
        import pytesseract
        from PIL import Image
        text_parts = []
        with fitz.open(stream=content, filetype="pdf") as doc:
            # Cap pages to keep latency reasonable
            for i, page in enumerate(doc):
                if i >= 15:
                    break
                # Render page → image at high DPI for OCR accuracy
                zoom = dpi / 72.0
                mat = fitz.Matrix(zoom, zoom)
                pix = page.get_pixmap(matrix=mat, alpha=False)
                img = Image.frombytes("RGB", (pix.width, pix.height), pix.samples)
                # Arabic + English (Tesseract handles RTL automatically)
                t = pytesseract.image_to_string(img, lang="ara+eng")
                if t and t.strip():
                    text_parts.append(t)
        return "\n".join(text_parts)
    except Exception as e:
        logger.warning("OCR extraction failed: %s", e)
        return ""


def extract_pdf_text(content: bytes) -> Tuple[str, str]:
    """Returns (best_text, engine_name). Picks whichever engine produced
    the largest output (largest text usually = most complete extraction).

    Order: native text extractors first (cheap), OCR last (expensive but
    necessary for scanned/image-only PDFs).
    """
    # First try the 3 native engines
    candidates = [
        ("pymupdf", _extract_pdf_pymupdf(content)),
        ("pdfplumber", _extract_pdf_pdfplumber(content)),
        ("pypdf", _extract_pdf_pypdf(content)),
    ]
    best_engine, best_text = "", ""
    for name, t in candidates:
        norm = _normalize(t)
        if len(norm) > len(best_text):
            best_text, best_engine = norm, name

    # If native extraction produced almost nothing (e.g. scanned PDF),
    # fall back to OCR. Threshold = 40 chars (catches blank pages too).
    if len(best_text) < 40:
        ocr_text = _normalize(_extract_pdf_ocr(content))
        if len(ocr_text) > len(best_text):
            best_text, best_engine = ocr_text, "ocr"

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
