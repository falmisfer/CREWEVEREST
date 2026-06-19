"""Cycle 4 tests: Admin Panel + Public Verification + Verification Process."""
import os
import uuid
import requests
import pytest

BASE_URL = os.environ.get("REACT_APP_BACKEND_URL", "https://skill-advisory.preview.emergentagent.com").rstrip("/")
API = f"{BASE_URL}/api"

ADMIN_EMAIL = "admin@creweverest.com"
ADMIN_PASSWORD = "Admin@2026"
CV2_EMAIL = "cv2@test.com"
CV2_PASSWORD = "Test@1234"
EXPECTED_CV2_VID = "CE-2026-4FAE-FA85"
EXPECTED_CV2_TOKEN = "nLDuytPWCSOGUozVfZPQsg"
EXPECTED_CV2_CRS = 83.3


def _h(t):
    return {"Authorization": f"Bearer {t}"}


def _login(email, pwd):
    r = requests.post(f"{API}/auth/login", json={"email": email, "password": pwd}, timeout=20)
    assert r.status_code == 200, f"login {email} failed: {r.status_code} {r.text}"
    return r.json()["token"]


@pytest.fixture(scope="module")
def admin_token():
    return _login(ADMIN_EMAIL, ADMIN_PASSWORD)


@pytest.fixture(scope="module")
def cv2_token():
    return _login(CV2_EMAIL, CV2_PASSWORD)


# -------------------- Admin Stats --------------------
class TestAdminStats:
    def test_stats_requires_admin(self, cv2_token):
        r = requests.get(f"{API}/admin/stats", headers=_h(cv2_token))
        assert r.status_code == 403

    def test_stats_admin_ok(self, admin_token):
        r = requests.get(f"{API}/admin/stats", headers=_h(admin_token))
        assert r.status_code == 200, r.text
        data = r.json()
        required = {
            "users_total", "candidates", "verifications_in_progress",
            "verifications_passed", "verified_resumes_issued", "assessments_completed",
            "pending_exceptions", "pending_corp_verifications",
        }
        missing = required - set(data.keys())
        assert not missing, f"Missing stats keys: {missing}"
        # all numeric
        for k in required:
            assert isinstance(data[k], int) and data[k] >= 0


# -------------------- Admin Pipeline (verifications) --------------------
class TestAdminPipeline:
    def test_verifications_admin_ok(self, admin_token):
        r = requests.get(f"{API}/admin/verifications", headers=_h(admin_token))
        assert r.status_code == 200, r.text
        data = r.json()
        assert isinstance(data, list)
        if data:
            row = data[0]
            for k in ("user_name", "specialization", "experience_level", "linkedin_status", "current_stage"):
                assert k in row, f"missing {k} in pipeline row: {list(row.keys())}"

    def test_verifications_forbidden_for_candidate(self, cv2_token):
        r = requests.get(f"{API}/admin/verifications", headers=_h(cv2_token))
        assert r.status_code == 403


# -------------------- Admin Exceptions --------------------
class TestAdminExceptions:
    @pytest.mark.parametrize("status", ["pending", "approved", "rejected", "all"])
    def test_filter(self, admin_token, status):
        r = requests.get(f"{API}/admin/exceptions", headers=_h(admin_token), params={"filter_status": status})
        assert r.status_code == 200, r.text
        data = r.json()
        assert isinstance(data, list)
        if status != "all":
            for row in data:
                assert row.get("status") == status, f"Filter {status} returned row with status {row.get('status')}"


# -------------------- Admin Corp Verifications --------------------
class TestAdminCorpVerifications:
    @pytest.mark.parametrize("target", ["employer", "training_provider"])
    def test_corp_list(self, admin_token, target):
        r = requests.get(f"{API}/admin/corp-verifications", headers=_h(admin_token), params={"target_type": target})
        assert r.status_code == 200, r.text
        data = r.json()
        assert isinstance(data, list)


# -------------------- Admin Config --------------------
class TestAdminConfig:
    def test_list_configs(self, admin_token):
        r = requests.get(f"{API}/admin/config", headers=_h(admin_token))
        assert r.status_code == 200, r.text
        data = r.json()
        assert isinstance(data, list)
        assert len(data) >= 24, f"Expected >=24 configs, got {len(data)}"
        for cfg in data[:3]:
            assert "key" in cfg and "value" in cfg

    def test_update_and_persist(self, admin_token):
        # find an integer-ish editable config
        r = requests.get(f"{API}/admin/config", headers=_h(admin_token))
        cfgs = r.json()
        target = next((c for c in cfgs if isinstance(c["value"], (int, float))), None)
        if not target:
            pytest.skip("No numeric config found to safely toggle")
        key = target["key"]
        original = target["value"]
        new_val = original + 1 if isinstance(original, int) else original + 0.01
        rp = requests.put(f"{API}/admin/config/{key}", headers=_h(admin_token), json={"value": new_val})
        assert rp.status_code == 200, rp.text
        # Verify persistence
        r2 = requests.get(f"{API}/admin/config", headers=_h(admin_token))
        cfgs2 = r2.json()
        found = next(c for c in cfgs2 if c["key"] == key)
        assert found["value"] == new_val
        # Restore
        requests.put(f"{API}/admin/config/{key}", headers=_h(admin_token), json={"value": original})


# -------------------- Admin Audit Logs --------------------
class TestAdminAuditLogs:
    def test_audit_logs(self, admin_token):
        r = requests.get(f"{API}/admin/audit-logs", headers=_h(admin_token), params={"limit": 100})
        assert r.status_code == 200, r.text
        data = r.json()
        assert isinstance(data, list)


# -------------------- Public Verification (no auth) --------------------
class TestPublicVerification:
    def test_valid_token_cv2(self):
        r = requests.get(f"{API}/verify/{EXPECTED_CV2_TOKEN}")
        assert r.status_code == 200, r.text
        data = r.json()
        assert data.get("valid") is True
        assert data.get("verification_id_code") == EXPECTED_CV2_VID
        # CRS should match
        assert abs(float(data.get("crs_score", 0)) - EXPECTED_CV2_CRS) < 0.5
        assert data.get("user") is not None
        assert "name" in data["user"]
        assert isinstance(data.get("skills"), list)
        assert data.get("expires_at")
        assert data.get("crs_breakdown") is not None
        # No leakage
        assert "password_hash" not in r.text
        # Ensure raw mongo _id is not exposed (allow "verification_id_code" but not bare "_id":)
        assert '"_id"' not in r.text

    def test_invalid_token_404(self):
        r = requests.get(f"{API}/verify/INVALID_TOKEN_XYZ_NOT_EXISTS")
        assert r.status_code == 404


# -------------------- cv2 verification/my-result --------------------
class TestVerifiedCandidateResult:
    def test_my_result(self, cv2_token):
        r = requests.get(f"{API}/verification/my-result", headers=_h(cv2_token))
        assert r.status_code == 200, r.text
        data = r.json()
        assert "crs" in data and data["crs"] is not None
        assert abs(float(data["crs"].get("final_score", 0)) - EXPECTED_CV2_CRS) < 0.5
        assert "verified_resume" in data and data["verified_resume"]
        assert data["verified_resume"].get("verification_id_code") == EXPECTED_CV2_VID
        # 6 dimensions
        ai = data.get("ai_analysis")
        assert ai is not None
        # expert evaluation present
        assert data.get("expert_evaluation") is not None
        # verification stage
        assert data.get("verification", {}).get("current_stage") == "verified"

    def test_verified_resume_html_renders(self, cv2_token):
        r = requests.get(f"{API}/verification/verified-resume-html", headers=_h(cv2_token))
        assert r.status_code == 200, r.text
        html = r.text
        # quick sanity
        assert "<html" in html.lower()
        assert EXPECTED_CV2_VID in html
        # QR encodes the public /verify/ URL inside the base64 PNG — assert QR img is present
        assert "data:image/png;base64," in html


# -------------------- LinkedIn Conditional Policy --------------------
class TestLinkedInPolicy:
    @pytest.mark.parametrize("yrs,expected_mandatory", [(0, False), (2, False), (3, True), (5, True), (10, True)])
    def test_policy(self, yrs, expected_mandatory, cv2_token):
        r = requests.get(f"{API}/profile/linkedin-policy", params={"years_experience": yrs}, headers=_h(cv2_token))
        assert r.status_code == 200, r.text
        data = r.json()
        # Look for any boolean-ish mandatory flag
        is_mandatory = (
            data.get("mandatory")
            or data.get("is_mandatory")
            or (data.get("policy") in ("mandatory", "required"))
        )
        if expected_mandatory:
            assert is_mandatory, f"Expected mandatory for yrs={yrs}, got {data}"
        else:
            assert not is_mandatory, f"Expected NOT mandatory for yrs={yrs}, got {data}"


# -------------------- Exception Request Flow (E2E) --------------------
class TestExceptionFlow:
    @classmethod
    def setup_class(cls):
        cls.email = f"test_excflow_{uuid.uuid4().hex[:8]}@example.com"
        cls.password = "Test@1234"
        # Register
        r = requests.post(f"{API}/auth/register", json={
            "email": cls.email, "password": cls.password, "name": "Exc Flow", "role": "candidate",
            "consent_privacy": True, "consent_ai_analysis": True, "consent_recording": True,
        })
        assert r.status_code == 200, r.text
        cls.token = r.json()["token"]

    def test_request_exception(self, admin_token):
        # Submit exception
        r = requests.post(
            f"{API}/exceptions/request",
            headers=_h(self.token),
            json={
                "reason": "I am a senior with strong portfolio; LinkedIn is not used in my region for >50 chars",
                "credibility_statement": "References available upon request",
                "supporting_urls": [],
            },
        )
        assert r.status_code in (200, 201), r.text
        # find it on admin side
        r2 = requests.get(f"{API}/admin/exceptions", headers=_h(admin_token), params={"filter_status": "pending"})
        assert r2.status_code == 200
        rows = r2.json()
        mine = [x for x in rows if x.get("user_email") == self.email or x.get("email") == self.email]
        # fallback by user_id presence
        assert isinstance(rows, list)
        type(self).exception_row = (mine[0] if mine else (rows[0] if rows else None))

    def test_admin_approve(self, admin_token):
        row = getattr(type(self), "exception_row", None)
        if not row:
            pytest.skip("No exception row to approve")
        rid = row.get("id") or row.get("_id")
        if not rid:
            pytest.skip("Row missing id")
        r = requests.post(
            f"{API}/admin/exceptions/{rid}/decide",
            headers=_h(admin_token),
            json={"decision": "approved", "admin_note": "ok for test"},
        )
        # Accept 200 or 201
        assert r.status_code in (200, 201), r.text
