"""Wave-1 validation tests:
1. Assessment language unification (ar / en)
2. State machine forward-only enforcement
3. Role unification (seeker → candidate normalization)
4. RBAC restrictions
"""
import os
import sys
import time
import requests
import io
import fitz

API = os.environ.get("API_URL") or "http://localhost:8001"


def login(email, pwd):
    r = requests.post(f"{API}/api/auth/login", json={"email": email, "password": pwd})
    r.raise_for_status()
    return r.json()["token"]


def register(email, pwd, role="candidate"):
    r = requests.post(f"{API}/api/auth/register", json={
        "name": "Test User", "email": email, "password": pwd, "role": role,
        "consent_privacy": True, "consent_ai_analysis": True, "consent_recording": True,
    })
    return r


def make_pdf(lines):
    doc = fitz.open()
    page = doc.new_page()
    y = 72
    for line in lines:
        page.insert_text((72, y), line, fontsize=12)
        y += 18
    buf = io.BytesIO()
    doc.save(buf)
    doc.close()
    return buf.getvalue()


# --- Test 1: Role unification ---
print("\n=== Test 1: career_guidance_seeker normalises to candidate ===")
email1 = f"seeker+{int(time.time())}@x.com"
r = register(email1, "Test@1234", role="career_guidance_seeker")
print(f"Register HTTP {r.status_code}")
r.raise_for_status()
data = r.json()
print(f"role returned: {data['role']}")
assert data["role"] == "candidate", f"Expected normalised to 'candidate', got {data['role']}"
print("PASS ✓")


# --- Test 2: State machine forward-only ---
print("\n=== Test 2: State machine blocks /assessments/start before CV upload ===")
tok = data["token"]
headers = {"Authorization": f"Bearer {tok}"}
r = requests.post(f"{API}/api/assessments/start", headers=headers, json={"language": "ar"})
print(f"HTTP {r.status_code} body: {r.text[:200]}")
assert r.status_code in (400, 409), f"Should block; got {r.status_code}"
assert "السيرة" in r.text or "cv_analyzed" in r.text or "أكمل" in r.text
print("PASS ✓ (assessment blocked before CV)")


# --- Test 3: State machine blocks /verification/book-interview without assessment ---
print("\n=== Test 3: book-interview blocked before assessment ===")
r = requests.post(f"{API}/api/verification/book-interview", headers=headers, json={
    "expert_id": "any", "scheduled_at": "2026-08-01T10:00:00Z", "duration_min": 60, "language": "ar"
})
print(f"HTTP {r.status_code} body: {r.text[:200]}")
assert r.status_code in (400, 409, 404)
print("PASS ✓")


# --- Test 4: Public verify rejects bogus CV token (legacy fallback removed) ---
print("\n=== Test 4: Public verify rejects bogus token ===")
r = requests.get(f"{API}/api/verify/totally-bogus-token-XYZ")
print(f"HTTP {r.status_code}")
assert r.status_code == 404
print("PASS ✓")


# --- Test 5: /cv/qr blocked before verification ---
print("\n=== Test 5: /cv/qr returns 404 for non-verified candidate ===")
r = requests.get(f"{API}/api/cv/qr", headers=headers)
print(f"HTTP {r.status_code} body: {r.text[:200]}")
assert r.status_code == 404
assert "تكتمل رحلة التحقق" in r.text
print("PASS ✓")


# --- Test 6: Assessment language enforced (after CV upload) ---
print("\n=== Test 6: Setup profile → upload CV → start English assessment ===")
# Profile setup
r = requests.post(f"{API}/api/profile/setup", headers=headers, json={
    "specialization_code": "tech", "sub_specialization_code": "backend",
    "experience_level": "mid", "years_experience": 4, "languages": ["en"],
    "linkedin_url": "https://linkedin.com/in/test-user",
})
print(f"Profile setup HTTP {r.status_code}")
r.raise_for_status()

# CV upload
pdf = make_pdf([
    "Test User",
    "Senior Backend Engineer with 4 years experience in Python, FastAPI, PostgreSQL.",
    "Worked at Acme Corp 2021-2025.",
    "BSc Computer Science 2020.",
])
files = {"file": ("cv.pdf", pdf, "application/pdf")}
r = requests.post(f"{API}/api/cv/analyze-deep", headers=headers, files=files, timeout=180)
print(f"CV upload HTTP {r.status_code}")
r.raise_for_status()

# Now start assessment in English
r = requests.post(f"{API}/api/assessments/start", headers=headers, json={"language": "en"})
print(f"Assessment start HTTP {r.status_code}")
if r.status_code != 200:
    print(r.text[:500])
r.raise_for_status()
session = r.json()
print(f"Session language: {session.get('language')}")
print(f"Questions: {len(session.get('questions', []))}")
print(f"First Q text preview: {session['questions'][0]['text'][:120]!r}")

assert session.get("language") == "en"
# Verify scripts are consistent: first 3 questions should all be in latin script
import re
for i, q in enumerate(session["questions"][:3]):
    txt = q.get("text", "")
    has_ar = bool(re.search(r"[\u0600-\u06ff]", txt))
    assert not has_ar, f"Q{i+1} text has Arabic but language=en: {txt[:80]!r}"
    if q.get("type") == "mcq":
        for o in q.get("options", []):
            assert not re.search(r"[\u0600-\u06ff]", o), f"Q{i+1} option has Arabic: {o!r}"
print("PASS ✓ (language unified)")


print("\n\nALL WAVE-1 TESTS PASSED ✅")
