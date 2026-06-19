"""E2E test: PDF + DOCX upload through /api/cv/analyze-deep API.
Also validates that the candidate profile is auto-populated and the
returned analysis contains the new fields (personal_info,
specialization_guess, years_experience, languages).
"""
import io
import os
import sys
import json
import time
import requests
import fitz
from docx import Document

API = os.environ.get("API_URL") or "http://localhost:8001"
EMAIL = f"pdftest+{int(time.time())}@example.com"
PWD = "Test@1234"

def make_pdf(lines):
    doc = fitz.open()
    page = doc.new_page()
    y = 72
    for line in lines:
        page.insert_text((72, y), line, fontsize=12)
        y += 18
    buf = io.BytesIO(); doc.save(buf); doc.close()
    return buf.getvalue()

def make_docx(lines):
    d = Document()
    for line in lines:
        d.add_paragraph(line)
    buf = io.BytesIO(); d.save(buf)
    return buf.getvalue()

CV_LINES = [
    "Sara Al-Otaibi",
    "Senior Backend Engineer",
    "sara@example.com | +966-50-123-4567 | Riyadh, Saudi Arabia",
    "",
    "PROFESSIONAL SUMMARY",
    "Backend engineer with 7 years of experience building scalable APIs.",
    "",
    "SKILLS",
    "Python, FastAPI, Django, PostgreSQL, Redis, Docker, Kubernetes, AWS",
    "Team Leadership, Mentoring, Code Review",
    "",
    "EXPERIENCE",
    "Acme Corp — Senior Backend Engineer (2020 - Present)",
    "Led a team of 4 engineers. Designed microservices architecture.",
    "TechStart — Backend Engineer (2018 - 2020)",
    "Built REST APIs in Python/Flask serving 1M+ requests/day.",
    "",
    "EDUCATION",
    "BSc Computer Science, King Saud University, 2018",
    "",
    "CERTIFICATIONS",
    "AWS Certified Solutions Architect — 2022",
    "",
    "LANGUAGES",
    "Arabic (native), English (fluent)",
]

def login_or_register(email, name="Sara TestUser"):
    s = requests.Session()
    r = s.post(f"{API}/api/auth/login", json={"email": email, "password": PWD})
    if r.status_code != 200:
        r = s.post(f"{API}/api/auth/register", json={
            "name": name, "email": email, "password": PWD, "role": "candidate",
            "consent_privacy": True, "consent_ai_analysis": True, "consent_recording": True,
        })
        r.raise_for_status()
    tok = r.json()["token"]
    s.headers.update({"Authorization": f"Bearer {tok}"})
    return s

def upload_cv(s, fname, blob):
    files = {"file": (fname, blob, "application/pdf" if fname.endswith(".pdf") else "application/vnd.openxmlformats-officedocument.wordprocessingml.document")}
    r = s.post(f"{API}/api/cv/analyze-deep", files=files, timeout=180)
    return r

# ---- Test 1: PDF ----
print(f"=== Test 1: PDF upload for {EMAIL} ===")
s = login_or_register(EMAIL)
pdf_bytes = make_pdf(CV_LINES)
print(f"PDF size: {len(pdf_bytes)} bytes")
r = upload_cv(s, "sara_cv.pdf", pdf_bytes)
print(f"HTTP {r.status_code}")
if r.status_code != 200:
    print("BODY:", r.text[:500])
    sys.exit(1)
j = r.json()
print(f"engine={j['extractor_engine']} chars={j['extracted_chars']}")
print(f"profile_auto_populated={j['profile_auto_populated']}")
print(f"profile_patch={json.dumps(j.get('profile_patch'), ensure_ascii=False)}")
a = j["analysis"]
print(f"personal_info={json.dumps(a.get('personal_info'), ensure_ascii=False)}")
print(f"specialization_guess={json.dumps(a.get('specialization_guess'), ensure_ascii=False)}")
print(f"years_experience={a.get('years_experience')}")
print(f"experience_level={a.get('experience_level')}")
print(f"languages={a.get('skills_categorized', {}).get('languages')}")
print(f"skills={a.get('skills')[:8]}")

assert j["extractor_engine"] in {"pymupdf", "pdfplumber", "pypdf"}, "PDF must be extracted by a PDF engine"
assert j["extracted_chars"] > 100, "Should have extracted >100 chars"
assert a.get("personal_info", {}).get("full_name"), "Name must be extracted"
assert a.get("years_experience") and a.get("years_experience") >= 5, "Years should be ~7"
assert a.get("skills_categorized", {}).get("languages"), "Languages must be extracted"
print("PASS: PDF E2E ✓\n")

# ---- Test 2: DOCX ----
print(f"=== Test 2: DOCX upload (same user) ===")
docx_bytes = make_docx(CV_LINES)
r = upload_cv(s, "sara_cv.docx", docx_bytes)
print(f"HTTP {r.status_code}")
if r.status_code != 200:
    print("BODY:", r.text[:500]); sys.exit(1)
j2 = r.json()
print(f"engine={j2['extractor_engine']} chars={j2['extracted_chars']}")
a2 = j2["analysis"]
assert j2["extractor_engine"] == "docx"
assert a2.get("personal_info", {}).get("full_name"), "Name must be extracted from DOCX"
print("PASS: DOCX E2E ✓\n")

# ---- Test 3: Verify candidate_profile was auto-populated ----
print("=== Test 3: Verify candidate_profile auto-populated ===")
prof = s.get(f"{API}/api/profile/me").json()
print(json.dumps(prof, ensure_ascii=False, indent=2)[:1500])
inner = prof.get("profile") or prof  # supports both shapes
assert inner.get("years_experience"), "Profile.years_experience auto-populated"
assert inner.get("specialization_name_ar"), "specialization auto-populated"
assert inner.get("languages"), "languages auto-populated"
print("PASS: profile auto-population ✓\n")

# ---- Test 4: Garbage / scanned PDF (image-only) → 422 with helpful message ----
print("=== Test 4: Empty PDF (no text) ===")
empty_doc = fitz.open(); empty_doc.new_page(); empty_buf = io.BytesIO(); empty_doc.save(empty_buf); empty_doc.close()
r = upload_cv(s, "blank.pdf", empty_buf.getvalue())
print(f"HTTP {r.status_code} body={r.text[:200]}")
assert r.status_code == 422
assert "تعذّر" in r.text or "scanned" in r.text.lower() or "صور" in r.text
print("PASS: blank PDF returns helpful 422 ✓\n")

print("ALL API TESTS PASSED ✅")
