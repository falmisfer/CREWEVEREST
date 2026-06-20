"""OCR path test — create an image-only PDF (text rendered as image),
upload it and verify Tesseract recovers the text."""
import io
import os
import sys
import time
import requests
import fitz

API = os.environ.get("API_URL") or "http://localhost:8001"
EMAIL = f"ocrtest+{int(time.time())}@example.com"
PWD = "Test@1234"

def make_image_only_pdf(lines):
    """Render text on a page, then rasterise the page back into a brand-new
    PDF (so the text layer is GONE — only the image of the text remains)."""
    src = fitz.open()
    p = src.new_page()
    y = 72
    for line in lines:
        p.insert_text((72, y), line, fontsize=14)
        y += 24
    # Render to medium-DPI pixmap (130 dpi) — good enough for OCR
    pix = p.get_pixmap(dpi=130, alpha=False)
    img_bytes = pix.tobytes("png")
    src.close()

    out = fitz.open()
    op = out.new_page(width=pix.width, height=pix.height)
    op.insert_image(op.rect, stream=img_bytes)
    buf = io.BytesIO()
    out.save(buf)
    out.close()
    return buf.getvalue()


LINES = [
    "Ahmed Al-Mansoori",
    "Senior Full-Stack Engineer",
    "ahmed@example.com  |  +971-50-123-4567  |  Dubai, UAE",
    "",
    "EXPERIENCE",
    "Tech Innovations LLC  (2014 - Present)",
    "Senior Engineer leading a team of 8.",
    "More than 12 years of experience in backend and frontend development.",
    "",
    "SKILLS",
    "Python, JavaScript, React, Node.js, AWS, Docker, Kubernetes",
    "Team Leadership, Architecture, DevOps",
    "",
    "EDUCATION",
    "MSc Computer Science, AUS, 2014",
    "",
    "LANGUAGES",
    "Arabic (native), English (fluent)",
]

s = requests.Session()
r = s.post(f"{API}/api/auth/register", json={
    "name": "Ahmed OCR", "email": EMAIL, "password": PWD, "role": "candidate",
    "consent_privacy": True, "consent_ai_analysis": True, "consent_recording": True,
})
r.raise_for_status()
tok = r.json()["token"]
s.headers.update({"Authorization": f"Bearer {tok}"})

pdf_bytes = make_image_only_pdf(LINES)
print(f"PDF size: {len(pdf_bytes)} bytes (image-only)")

# Sanity: confirm native engines see ~nothing on this PDF
sys.path.insert(0, "/app/backend")
from cv_extractor import _extract_pdf_pymupdf, _extract_pdf_ocr
native = _extract_pdf_pymupdf(pdf_bytes)
print(f"PyMuPDF native chars: {len(native)}")
ocr = _extract_pdf_ocr(pdf_bytes)
print(f"OCR chars (direct): {len(ocr)}")
print(f"OCR preview: {ocr[:300]!r}")

files = {"file": ("scanned.pdf", pdf_bytes, "application/pdf")}
r = s.post(f"{API}/api/cv/analyze-deep", files=files, timeout=240)
print(f"HTTP {r.status_code}")
print(r.text[:600] if r.status_code != 200 else "")
r.raise_for_status()
j = r.json()
print(f"engine: {j['extractor_engine']}")
print(f"chars: {j['extracted_chars']}")
a = j["analysis"]
print(f"name: {a.get('personal_info', {}).get('full_name')}")
print(f"years: {a.get('years_experience')}")
print(f"specialization: {a.get('specialization_guess')}")
print(f"linkedin_enforcement: {j.get('linkedin_enforcement')}")

assert j["extractor_engine"] == "ocr", f"Should use OCR, got {j['extractor_engine']}"
assert j["extracted_chars"] > 100, "OCR should produce >100 chars"
assert a.get("years_experience") and a["years_experience"] >= 10, "Should extract 12+ years from OCR"
enforce = j.get("linkedin_enforcement") or {}
assert enforce.get("required") is True, "LinkedIn must be REQUIRED for 12yrs"
assert enforce.get("blocked") is True, "Must be BLOCKED because no LinkedIn provided yet"
print("\nPASS: OCR path works AND LinkedIn enforcement triggered correctly ✓")
