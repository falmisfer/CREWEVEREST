"""Backend API tests for CrewEverest"""
import os
import uuid
import requests
import pytest

BASE_URL = os.environ.get("REACT_APP_BACKEND_URL", "https://skill-advisory.preview.emergentagent.com").rstrip("/")
API = f"{BASE_URL}/api"

# Pre-existing credentials from test_credentials.md
ADMIN_EMAIL = "admin@creweverest.com"
ADMIN_PASSWORD = "Admin@2026"
EXISTING_CANDIDATE_EMAIL = "candidate@test.com"
EXISTING_CANDIDATE_PASSWORD = "Test@1234"

# Unique candidate for this test run (fresh registration)
UNIQUE_SUFFIX = uuid.uuid4().hex[:8]
NEW_CANDIDATE_EMAIL = f"test_cand_{UNIQUE_SUFFIX}@example.com"
NEW_CANDIDATE_PASSWORD = "Test@1234"
NEW_CANDIDATE_NAME = "Test Candidate"

SAMPLE_CV_PATH = "/tmp/sample_cv.txt"


# -------------------- Fixtures --------------------
@pytest.fixture(scope="session")
def session():
    s = requests.Session()
    return s


@pytest.fixture(scope="session")
def new_candidate_token(session):
    """Register a fresh candidate and return token."""
    r = session.post(f"{API}/auth/register", json={
        "email": NEW_CANDIDATE_EMAIL,
        "password": NEW_CANDIDATE_PASSWORD,
        "name": NEW_CANDIDATE_NAME,
        "role": "candidate",
    })
    assert r.status_code == 200, f"Register failed: {r.status_code} {r.text}"
    data = r.json()
    assert "token" in data and len(data["token"]) > 0
    return data["token"]


@pytest.fixture(scope="session")
def admin_token(session):
    r = session.post(f"{API}/auth/login", json={
        "email": ADMIN_EMAIL,
        "password": ADMIN_PASSWORD,
    })
    assert r.status_code == 200, f"Admin login failed: {r.status_code} {r.text}"
    data = r.json()
    assert data["role"] == "admin"
    return data["token"]


def _auth_headers(token):
    return {"Authorization": f"Bearer {token}"}


# -------------------- Health --------------------
class TestHealth:
    def test_root(self, session):
        r = session.get(f"{API}/")
        assert r.status_code == 200
        data = r.json()
        assert data.get("status") == "ok"


# -------------------- Auth --------------------
class TestAuth:
    def test_register_returns_token_and_sets_cookie(self, session):
        email = f"TEST_reg_{uuid.uuid4().hex[:8]}@example.com"
        r = session.post(f"{API}/auth/register", json={
            "email": email,
            "password": "Test@1234",
            "name": "Reg User",
            "role": "candidate",
        })
        assert r.status_code == 200, r.text
        data = r.json()
        assert data["email"] == email.lower()
        assert data["role"] == "candidate"
        assert "token" in data and len(data["token"]) > 20
        # cookie set
        assert "access_token" in r.cookies or any(c.name == "access_token" for c in session.cookies)

    def test_register_duplicate_email_fails(self, session, new_candidate_token):
        # new_candidate_token fixture already registered NEW_CANDIDATE_EMAIL
        r = session.post(f"{API}/auth/register", json={
            "email": NEW_CANDIDATE_EMAIL,
            "password": "Whatever@1234",
            "name": "Dup",
            "role": "candidate",
        })
        assert r.status_code == 400

    def test_login_success(self, session, new_candidate_token):
        r = session.post(f"{API}/auth/login", json={
            "email": NEW_CANDIDATE_EMAIL,
            "password": NEW_CANDIDATE_PASSWORD,
        })
        assert r.status_code == 200, r.text
        data = r.json()
        assert data["email"] == NEW_CANDIDATE_EMAIL
        assert "token" in data and len(data["token"]) > 20

    def test_login_wrong_password_401(self, session, new_candidate_token):
        r = session.post(f"{API}/auth/login", json={
            "email": NEW_CANDIDATE_EMAIL,
            "password": "WrongPassword!",
        })
        assert r.status_code == 401

    def test_me_with_token(self, session, new_candidate_token):
        r = requests.get(f"{API}/auth/me", headers=_auth_headers(new_candidate_token))
        assert r.status_code == 200, r.text
        data = r.json()
        assert data["email"] == NEW_CANDIDATE_EMAIL
        assert "password_hash" not in data
        assert "_id" not in data

    def test_me_without_token_401(self):
        r = requests.get(f"{API}/auth/me")
        assert r.status_code == 401

    def test_admin_login(self, admin_token):
        # admin_token fixture already validated role=admin
        assert isinstance(admin_token, str) and len(admin_token) > 20


# -------------------- Experts --------------------
class TestExperts:
    def test_list_all_experts(self, session):
        r = session.get(f"{API}/experts")
        assert r.status_code == 200
        data = r.json()
        assert isinstance(data, list)
        assert len(data) >= 6, f"Expected at least 6 experts, got {len(data)}"
        # No _id leakage
        for e in data:
            assert "_id" not in e
            assert "id" in e and "name" in e and "category" in e and "price_sar" in e

    def test_filter_tech(self, session):
        r = session.get(f"{API}/experts", params={"category": "tech"})
        assert r.status_code == 200
        data = r.json()
        assert len(data) > 0
        assert all(e["category"] == "tech" for e in data)

    def test_filter_leadership(self, session):
        r = session.get(f"{API}/experts", params={"category": "leadership"})
        assert r.status_code == 200
        data = r.json()
        assert all(e["category"] == "leadership" for e in data)

    def test_filter_career(self, session):
        r = session.get(f"{API}/experts", params={"category": "career"})
        assert r.status_code == 200
        data = r.json()
        assert all(e["category"] == "career" for e in data)


# -------------------- CV Analysis --------------------
class TestCVAnalysis:
    def test_analyze_cv_flow(self, new_candidate_token):
        with open(SAMPLE_CV_PATH, "rb") as f:
            files = {"file": ("sample_cv.txt", f, "text/plain")}
            r = requests.post(
                f"{API}/cv/analyze",
                headers=_auth_headers(new_candidate_token),
                files=files,
                timeout=120,
            )
        assert r.status_code == 200, f"Analyze failed: {r.status_code} {r.text}"
        body = r.json()
        analysis = body["analysis"]
        # required fields
        for key in ["overall_score", "technical_score", "experience_score", "soft_skills_score", "skills", "skill_gaps", "summary"]:
            assert key in analysis, f"Missing key {key} in analysis"
        assert 0 <= analysis["overall_score"] <= 100
        assert 0 <= analysis["technical_score"] <= 100
        assert isinstance(analysis["skills"], list) and len(analysis["skills"]) > 0
        assert isinstance(analysis["skill_gaps"], list)
        assert isinstance(analysis["summary"], str) and len(analysis["summary"]) > 0
        assert "verification_token" in body and len(body["verification_token"]) > 10

    def test_get_cv_profile_after_analyze(self, new_candidate_token):
        r = requests.get(f"{API}/cv/profile", headers=_auth_headers(new_candidate_token))
        assert r.status_code == 200
        data = r.json()
        assert data.get("analysis") is not None
        assert "verification_token" in data
        assert "_id" not in data

    def test_get_qr(self, new_candidate_token):
        r = requests.get(f"{API}/cv/qr", headers=_auth_headers(new_candidate_token))
        assert r.status_code == 200, r.text
        data = r.json()
        assert "qr_data_url" in data
        assert data["qr_data_url"].startswith("data:image/png;base64,")
        assert "verify_url" in data
        assert "/verify/" in data["verify_url"]

    def test_verify_public(self, new_candidate_token):
        # Get verify URL via profile
        r = requests.get(f"{API}/cv/profile", headers=_auth_headers(new_candidate_token))
        token = r.json()["verification_token"]
        # public endpoint - no auth
        r2 = requests.get(f"{API}/verify/{token}")
        assert r2.status_code == 200, r2.text
        data = r2.json()
        assert "profile" in data and "user" in data
        assert data["user"]["email"] == NEW_CANDIDATE_EMAIL
        assert "password_hash" not in str(data)

    def test_verify_invalid_token_404(self):
        r = requests.get(f"{API}/verify/nonexistent_token_xyz")
        assert r.status_code == 404


# -------------------- Payments / Booking --------------------
class TestPayments:
    @pytest.fixture(scope="class")
    def expert_id(self):
        r = requests.get(f"{API}/experts")
        assert r.status_code == 200
        return r.json()[0]["id"]

    def test_checkout_creates_stripe_session(self, new_candidate_token, expert_id):
        r = requests.post(
            f"{API}/bookings/checkout",
            headers=_auth_headers(new_candidate_token),
            json={
                "expert_id": expert_id,
                "origin_url": "https://skill-advisory.preview.emergentagent.com",
            },
            timeout=30,
        )
        assert r.status_code == 200, f"Checkout failed: {r.status_code} {r.text}"
        data = r.json()
        assert "url" in data and "session_id" in data
        assert "stripe.com" in data["url"]
        # store for next test
        TestPayments._session_id = data["session_id"]

    def test_checkout_unauth(self, expert_id):
        r = requests.post(
            f"{API}/bookings/checkout",
            json={"expert_id": expert_id, "origin_url": "https://skill-advisory.preview.emergentagent.com"},
        )
        assert r.status_code == 401

    def test_checkout_invalid_expert(self, new_candidate_token):
        r = requests.post(
            f"{API}/bookings/checkout",
            headers=_auth_headers(new_candidate_token),
            json={"expert_id": "nonexistent-id", "origin_url": "https://skill-advisory.preview.emergentagent.com"},
        )
        assert r.status_code == 404

    def test_payment_status(self, new_candidate_token, expert_id):
        sid = getattr(TestPayments, "_session_id", None)
        if not sid:
            pytest.skip("No session_id from checkout")
        r = requests.get(f"{API}/payments/status/{sid}")
        assert r.status_code == 200, r.text
        data = r.json()
        assert "payment_status" in data
        # Should be one of these (no real payment occurred)
        assert data["payment_status"] in ["initiated", "unpaid", "no_payment_required", "open"]

    def test_payment_status_unknown(self):
        r = requests.get(f"{API}/payments/status/cs_unknown_session_xyz")
        assert r.status_code == 404
