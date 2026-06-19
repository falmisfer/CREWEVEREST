"""Tests for iteration 2 features: Subscriptions, Interview Videos, Recruiter Dashboard"""
import os
import io
import uuid
import requests
import pytest

BASE_URL = os.environ.get("REACT_APP_BACKEND_URL", "https://skill-advisory.preview.emergentagent.com").rstrip("/")
API = f"{BASE_URL}/api"

ADMIN_EMAIL = "admin@creweverest.com"
ADMIN_PASSWORD = "Admin@2026"
EXISTING_CANDIDATE_EMAIL = "candidate@test.com"
EXISTING_CANDIDATE_PASSWORD = "Test@1234"
EXISTING_RECRUITER_EMAIL = "recruiter1@test.com"
EXISTING_RECRUITER_PASSWORD = "Test@1234"


def _auth(token):
    return {"Authorization": f"Bearer {token}"}


def _login(email, pwd):
    r = requests.post(f"{API}/auth/login", json={"email": email, "password": pwd})
    if r.status_code != 200:
        return None
    return r.json()["token"]


def _register(email, pwd, name, role="candidate"):
    r = requests.post(f"{API}/auth/register", json={
        "email": email, "password": pwd, "name": name, "role": role,
    })
    if r.status_code != 200:
        return None
    return r.json()["token"]


# ---------------- Fixtures ----------------
@pytest.fixture(scope="module")
def admin_token():
    t = _login(ADMIN_EMAIL, ADMIN_PASSWORD)
    assert t, "Admin login failed"
    return t


@pytest.fixture(scope="module")
def existing_candidate_token():
    t = _login(EXISTING_CANDIDATE_EMAIL, EXISTING_CANDIDATE_PASSWORD)
    if not t:
        # register if missing
        t = _register(EXISTING_CANDIDATE_EMAIL, EXISTING_CANDIDATE_PASSWORD, "Candidate Test", "candidate")
    assert t, "Existing candidate auth failed"
    return t


@pytest.fixture(scope="module")
def existing_recruiter_token():
    t = _login(EXISTING_RECRUITER_EMAIL, EXISTING_RECRUITER_PASSWORD)
    assert t, "Existing recruiter login failed"
    return t


@pytest.fixture(scope="module")
def fresh_recruiter_token():
    """A brand-new recruiter who has NO subscription."""
    email = f"test_recruiter_{uuid.uuid4().hex[:8]}@example.com"
    t = _register(email, "Test@1234", "Fresh Recruiter", "recruiter")
    assert t, "Fresh recruiter register failed"
    return t


# ---------------- Subscriptions ----------------
class TestSubscriptionPlans:
    def test_list_plans_public(self):
        r = requests.get(f"{API}/subscriptions/plans")
        assert r.status_code == 200
        data = r.json()
        assert isinstance(data, list)
        assert len(data) == 3
        ids = [p["id"] for p in data]
        assert set(ids) == {"starter", "pro", "enterprise"}
        for p in data:
            assert "name_ar" in p
            assert "price_sar" in p
            assert isinstance(p["features"], list) and len(p["features"]) > 0
        prices = {p["id"]: p["price_sar"] for p in data}
        assert prices["starter"] == 999
        assert prices["pro"] == 2499
        assert prices["enterprise"] == 4999


class TestSubscriptionMe:
    def test_fresh_recruiter_no_sub(self, fresh_recruiter_token):
        r = requests.get(f"{API}/subscriptions/me", headers=_auth(fresh_recruiter_token))
        assert r.status_code == 200
        data = r.json()
        assert data.get("active") is False

    def test_subscribed_recruiter_returns_active(self, existing_recruiter_token):
        r = requests.get(f"{API}/subscriptions/me", headers=_auth(existing_recruiter_token))
        assert r.status_code == 200
        data = r.json()
        assert data.get("active") is True
        assert data.get("mock") is True
        assert data.get("plan_id") in ("starter", "pro", "enterprise")


class TestSubscribe:
    def test_candidate_cannot_subscribe(self, existing_candidate_token):
        r = requests.post(f"{API}/subscriptions/subscribe", headers=_auth(existing_candidate_token), json={"plan_id": "pro"})
        assert r.status_code == 403

    def test_recruiter_subscribe_activates(self, fresh_recruiter_token):
        # subscribe to starter
        r = requests.post(f"{API}/subscriptions/subscribe", headers=_auth(fresh_recruiter_token), json={"plan_id": "starter"})
        assert r.status_code == 200, r.text
        data = r.json()
        assert data["active"] is True
        assert data["mock"] is True
        assert data["plan_id"] == "starter"
        assert "expires_at" in data
        # verify GET /me reflects
        r2 = requests.get(f"{API}/subscriptions/me", headers=_auth(fresh_recruiter_token))
        assert r2.status_code == 200
        assert r2.json()["active"] is True

    def test_invalid_plan(self, fresh_recruiter_token):
        r = requests.post(f"{API}/subscriptions/subscribe", headers=_auth(fresh_recruiter_token), json={"plan_id": "bogus"})
        assert r.status_code == 400


# ---------------- Interview Prompts ----------------
class TestInterviewPrompts:
    def test_prompts_require_auth(self):
        r = requests.get(f"{API}/interviews/prompts")
        assert r.status_code == 401

    def test_default_prompts_for_user_without_cv(self, fresh_recruiter_token):
        # Recruiter has no CV → only the 5 defaults
        r = requests.get(f"{API}/interviews/prompts", headers=_auth(fresh_recruiter_token))
        assert r.status_code == 200
        data = r.json()
        assert isinstance(data, list)
        assert len(data) == 5
        for p in data:
            assert "id" in p and "title" in p and "prompt" in p
            assert not p.get("personalized", False)

    def test_personalized_prompts_for_candidate_with_cv(self, existing_candidate_token):
        r = requests.get(f"{API}/interviews/prompts", headers=_auth(existing_candidate_token))
        assert r.status_code == 200
        data = r.json()
        # 5 default + up to 2 personalized
        assert len(data) >= 5
        personalized = [p for p in data if p.get("personalized")]
        # the existing candidate has CV+skill_gaps per problem statement
        assert len(personalized) >= 1
        assert len(personalized) <= 2


# ---------------- Interview Upload + Mine + Stream + Delete ----------------
def _fake_webm_bytes(size=2048):
    # Minimal webm header magic + filler
    return b"\x1a\x45\xdf\xa3" + b"\x00" * (size - 4)


class TestInterviewUpload:
    @classmethod
    def setup_class(cls):
        cls.uploaded_id = None
        cls.uploaded_s3_key = None

    def test_reject_small_file(self, existing_candidate_token):
        files = {"file": ("tiny.webm", io.BytesIO(b"\x00" * 100), "video/webm")}
        r = requests.post(
            f"{API}/interviews/upload",
            headers=_auth(existing_candidate_token),
            files=files,
            params={"prompt_id": "intro", "prompt_title": "Intro", "prompt_text": "test", "duration_sec": 5},
            timeout=30,
        )
        assert r.status_code == 400

    def test_upload_valid_video(self, existing_candidate_token):
        files = {"file": ("test.webm", io.BytesIO(_fake_webm_bytes(4096)), "video/webm")}
        r = requests.post(
            f"{API}/interviews/upload",
            headers=_auth(existing_candidate_token),
            files=files,
            params={"prompt_id": "intro", "prompt_title": "Intro Test", "prompt_text": "Test prompt", "duration_sec": 10},
            timeout=60,
        )
        assert r.status_code == 200, f"Upload failed: {r.status_code} {r.text}"
        data = r.json()
        assert "id" in data
        assert "s3_key" in data and data["s3_key"].startswith("interviews/")
        assert data["prompt_id"] == "intro"
        assert data["status"] == "published"
        assert data["size_bytes"] == 4096
        TestInterviewUpload.uploaded_id = data["id"]
        TestInterviewUpload.uploaded_s3_key = data["s3_key"]

    def test_list_my_videos(self, existing_candidate_token):
        r = requests.get(f"{API}/interviews/mine", headers=_auth(existing_candidate_token))
        assert r.status_code == 200
        data = r.json()
        assert isinstance(data, list)
        assert len(data) >= 1
        # sorted desc — first item created_at should be >= others
        if len(data) > 1:
            assert data[0]["created_at"] >= data[-1]["created_at"]

    def test_stream_owner_ok(self, existing_candidate_token):
        if not TestInterviewUpload.uploaded_id:
            pytest.skip("no uploaded id")
        r = requests.get(f"{API}/interviews/{TestInterviewUpload.uploaded_id}/stream", headers=_auth(existing_candidate_token))
        assert r.status_code == 200, r.text
        data = r.json()
        assert "video_url" in data and data["video_url"].startswith("http")
        assert data["expires_in"] == 3600
        assert "Signature" in data["video_url"] or "X-Amz" in data["video_url"]

    def test_stream_admin_ok(self, admin_token):
        if not TestInterviewUpload.uploaded_id:
            pytest.skip("no uploaded id")
        r = requests.get(f"{API}/interviews/{TestInterviewUpload.uploaded_id}/stream", headers=_auth(admin_token))
        assert r.status_code == 200

    def test_stream_subscribed_recruiter_ok(self, existing_recruiter_token):
        if not TestInterviewUpload.uploaded_id:
            pytest.skip("no uploaded id")
        r = requests.get(f"{API}/interviews/{TestInterviewUpload.uploaded_id}/stream", headers=_auth(existing_recruiter_token))
        assert r.status_code == 200, r.text

    def test_stream_unsubscribed_recruiter_402(self, fresh_recruiter_token):
        # NOTE: TestSubscribe above subscribes this token; so create a fresh one inline
        email = f"test_rec_unsub_{uuid.uuid4().hex[:8]}@example.com"
        t = _register(email, "Test@1234", "Unsub Rec", "recruiter")
        if not TestInterviewUpload.uploaded_id:
            pytest.skip("no uploaded id")
        r = requests.get(f"{API}/interviews/{TestInterviewUpload.uploaded_id}/stream", headers=_auth(t))
        assert r.status_code == 402, f"Expected 402, got {r.status_code}: {r.text}"

    def test_stream_other_candidate_403(self):
        # register another candidate
        email = f"test_other_cand_{uuid.uuid4().hex[:8]}@example.com"
        t = _register(email, "Test@1234", "Other Cand", "candidate")
        if not TestInterviewUpload.uploaded_id:
            pytest.skip("no uploaded id")
        r = requests.get(f"{API}/interviews/{TestInterviewUpload.uploaded_id}/stream", headers=_auth(t))
        assert r.status_code == 403

    def test_delete_other_candidate_403(self):
        email = f"test_del_cand_{uuid.uuid4().hex[:8]}@example.com"
        t = _register(email, "Test@1234", "Del Other", "candidate")
        if not TestInterviewUpload.uploaded_id:
            pytest.skip("no uploaded id")
        r = requests.delete(f"{API}/interviews/{TestInterviewUpload.uploaded_id}", headers=_auth(t))
        assert r.status_code == 403

    def test_delete_owner_ok(self, existing_candidate_token):
        if not TestInterviewUpload.uploaded_id:
            pytest.skip("no uploaded id")
        r = requests.delete(f"{API}/interviews/{TestInterviewUpload.uploaded_id}", headers=_auth(existing_candidate_token))
        assert r.status_code == 200
        # verify gone via stream returns 404
        r2 = requests.get(f"{API}/interviews/{TestInterviewUpload.uploaded_id}/stream", headers=_auth(existing_candidate_token))
        assert r2.status_code == 404


# ---------------- Recruiter Dashboard ----------------
class TestRecruiterDashboard:
    def test_candidates_requires_role(self, existing_candidate_token):
        r = requests.get(f"{API}/recruiter/candidates", headers=_auth(existing_candidate_token))
        assert r.status_code == 403

    def test_candidates_unsubscribed_402(self):
        email = f"test_rec_nosub_{uuid.uuid4().hex[:8]}@example.com"
        t = _register(email, "Test@1234", "NoSub Rec", "recruiter")
        r = requests.get(f"{API}/recruiter/candidates", headers=_auth(t))
        assert r.status_code == 402

    def test_candidates_subscribed_returns_list(self, existing_recruiter_token):
        r = requests.get(f"{API}/recruiter/candidates", headers=_auth(existing_recruiter_token))
        assert r.status_code == 200, r.text
        data = r.json()
        assert isinstance(data, list)
        # At least one candidate (the seed candidate) should be there
        if len(data) > 0:
            c = data[0]
            for k in ("id", "name", "email", "overall_score", "skills", "videos_count", "summary"):
                assert k in c, f"Missing field {k} in candidate row"
            assert isinstance(c["skills"], list)
            # ensure sorted desc by score
            scores = [r.get("overall_score") or 0 for r in data]
            assert scores == sorted(scores, reverse=True)

    def test_candidates_admin_ok(self, admin_token):
        r = requests.get(f"{API}/recruiter/candidates", headers=_auth(admin_token))
        assert r.status_code == 200
        assert isinstance(r.json(), list)

    def test_candidates_query_filter(self, existing_recruiter_token):
        r = requests.get(f"{API}/recruiter/candidates", headers=_auth(existing_recruiter_token), params={"q": "Python"})
        assert r.status_code == 200
        data = r.json()
        assert isinstance(data, list)

    def test_candidate_detail_subscribed(self, existing_recruiter_token):
        # get list first
        r = requests.get(f"{API}/recruiter/candidates", headers=_auth(existing_recruiter_token))
        if r.status_code != 200 or not r.json():
            pytest.skip("no candidates available")
        cid = r.json()[0]["id"]
        r2 = requests.get(f"{API}/recruiter/candidates/{cid}", headers=_auth(existing_recruiter_token))
        assert r2.status_code == 200, r2.text
        data = r2.json()
        assert "candidate" in data and "profile" in data and "videos" in data
        assert data["candidate"]["id"] == cid
        assert isinstance(data["videos"], list)

    def test_candidate_detail_unsubscribed_402(self):
        email = f"test_rec_detnosub_{uuid.uuid4().hex[:8]}@example.com"
        t = _register(email, "Test@1234", "NoSub Det", "recruiter")
        r = requests.get(f"{API}/recruiter/candidates/anyid", headers=_auth(t))
        assert r.status_code == 402
