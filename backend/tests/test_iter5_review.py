"""Iter5 review tests: linkedin-policy endpoint, profile/setup enforcement,
10MB upload limit, candidate_profiles auto-population via GET /api/profile/me.
"""
import io
import os
import time
import pytest
import requests

BASE_URL = (os.environ.get("REACT_APP_BACKEND_URL") or "http://localhost:8001").rstrip("/")
PWD = "Test@1234"


def _register():
    email = f"iter5+{int(time.time()*1000)}@example.com"
    s = requests.Session()
    r = s.post(f"{BASE_URL}/api/auth/register", json={
        "name": "Iter5 Test", "email": email, "password": PWD, "role": "candidate",
        "consent_privacy": True, "consent_ai_analysis": True, "consent_recording": True,
    })
    assert r.status_code == 200, r.text
    s.headers.update({"Authorization": f"Bearer {r.json()['token']}"})
    return s, email


# ---- LinkedIn policy threshold ----
class TestLinkedInPolicyEndpoint:
    def test_high_experience_required(self):
        s, _ = _register()
        # Spec asks POST but server exposes GET — both tested
        r = s.get(f"{BASE_URL}/api/profile/linkedin-policy",
                  params={"years_experience": 10, "role": "candidate"})
        assert r.status_code == 200, r.text
        j = r.json()
        assert j.get("required") is True, j

    def test_low_experience_not_required(self):
        s, _ = _register()
        r = s.get(f"{BASE_URL}/api/profile/linkedin-policy",
                  params={"years_experience": 2, "role": "candidate"})
        assert r.status_code == 200, r.text
        j = r.json()
        assert j.get("required") is False, j

    def test_post_method_returns_405_spec_deviation(self):
        """Review spec says POST /api/profile/linkedin-policy but server only exposes GET."""
        s, _ = _register()
        r = s.post(f"{BASE_URL}/api/profile/linkedin-policy",
                   params={"years_experience": 10, "role": "candidate"})
        # Documenting actual behaviour — flag as minor deviation
        assert r.status_code == 405


# ---- Profile setup enforcement ----
class TestProfileSetupEnforcement:
    def test_setup_blocks_without_linkedin_when_senior(self):
        s, _ = _register()
        payload = {
            "specialization_code": "tech",
            "sub_specialization_code": "backend",
            "specialization_name_ar": "التقنية",
            "sub_specialization_ar": "هندسة Backend",
            "experience_level": "senior",
            "years_experience": 10,
            "languages": ["العربية"],
            "phone": "+966500000000",
        }
        r = s.post(f"{BASE_URL}/api/profile/setup", json=payload)
        assert r.status_code == 200, r.text
        j = r.json()
        assert j.get("ok") is False
        assert j.get("linkedin_required") is True
        assert j.get("can_request_exception") is True

    def test_setup_succeeds_with_linkedin(self):
        s, _ = _register()
        payload = {
            "specialization_code": "tech",
            "sub_specialization_code": "backend",
            "specialization_name_ar": "التقنية",
            "sub_specialization_ar": "هندسة Backend",
            "experience_level": "senior",
            "years_experience": 10,
            "languages": ["العربية"],
            "phone": "+966500000000",
            "linkedin_url": "https://www.linkedin.com/in/test-user",
        }
        r = s.post(f"{BASE_URL}/api/profile/setup", json=payload)
        assert r.status_code == 200, r.text
        j = r.json()
        assert j.get("ok") is True, j
        assert "profile" in j


# ---- Upload size ----
class TestUploadSize:
    def test_rejects_above_10mb(self):
        s, _ = _register()
        # 11 MB random bytes wrapped as a "pdf"
        big = b"%PDF-1.4\n" + (b"x" * (11 * 1024 * 1024))
        files = {"file": ("big.pdf", io.BytesIO(big), "application/pdf")}
        r = s.post(f"{BASE_URL}/api/cv/analyze-deep", files=files, timeout=60)
        # The spec says larger should be rejected with 400 (could also be 413)
        assert r.status_code in (400, 413), f"Got {r.status_code}: {r.text[:200]}"


# ---- Returning user pre-population sanity ----
class TestPreSeededUser:
    def test_pdftest_user_profile_autopopulated(self):
        s = requests.Session()
        r = s.post(f"{BASE_URL}/api/auth/login",
                   json={"email": "pdftest+1781914300@example.com", "password": PWD})
        if r.status_code != 200:
            pytest.skip(f"Seed user not present ({r.status_code})")
        s.headers.update({"Authorization": f"Bearer {r.json()['token']}"})
        prof = s.get(f"{BASE_URL}/api/profile/me").json()
        inner = prof.get("profile") or prof
        assert inner.get("years_experience") == 7
        assert "Backend" in (inner.get("sub_specialization_ar") or "") or \
               "Backend" in (inner.get("specialization_name_ar") or "")
        assert inner.get("auto_populated_from_cv") is True
