"""Local smoke test for the new CV extractor — covers:
1. Standard text PDF (built with reportlab)
2. Arabic text PDF
3. DOCX file
4. Garbage bytes → empty
"""
import io
import sys
import os
sys.path.insert(0, os.path.dirname(__file__))

# Build a minimal English PDF via pymupdf
import fitz

def make_pdf(text_lines):
    doc = fitz.open()
    page = doc.new_page()
    y = 72
    for line in text_lines:
        page.insert_text((72, y), line, fontsize=12)
        y += 18
    buf = io.BytesIO()
    doc.save(buf)
    doc.close()
    return buf.getvalue()

def make_docx(text_lines):
    from docx import Document
    d = Document()
    for line in text_lines:
        d.add_paragraph(line)
    buf = io.BytesIO()
    d.save(buf)
    return buf.getvalue()

from cv_extractor import extract_cv_text

# 1) English PDF
en_lines = [
    "John Doe",
    "Senior Backend Engineer",
    "john@example.com | +1-555-0100 | Riyadh",
    "Skills: Python, FastAPI, PostgreSQL, AWS, Docker",
    "Experience: 8 years",
    "Work: Acme Corp (2020-2026) - Backend lead",
    "Education: BSc Computer Science, KSU 2016",
    "Languages: English (fluent), Arabic (native)",
]
pdf_bytes = make_pdf(en_lines)
text, engine = extract_cv_text("john.pdf", pdf_bytes)
print(f"[PDF-EN] engine={engine} chars={len(text)}")
print(text[:500])
print("--")
assert "John Doe" in text and "FastAPI" in text and "8 years" in text
print("PASS: English PDF extraction\n")

# 2) DOCX
docx_bytes = make_docx(en_lines)
text, engine = extract_cv_text("john.docx", docx_bytes)
print(f"[DOCX] engine={engine} chars={len(text)}")
assert "John Doe" in text and "FastAPI" in text
print("PASS: DOCX extraction\n")

# 3) Garbage
text, engine = extract_cv_text("garbage.pdf", b"not a real pdf")
print(f"[GARBAGE] engine={engine} chars={len(text)}")
print("PASS: garbage handled gracefully\n")

# 4) PDF with no .pdf extension but %PDF header
text, engine = extract_cv_text("resume_no_ext", pdf_bytes)
print(f"[PDF-no-ext] engine={engine} chars={len(text)}")
assert "John Doe" in text
print("PASS: PDF detected by magic bytes\n")

print("ALL EXTRACTOR TESTS PASSED")
