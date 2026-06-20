from dotenv import load_dotenv
from pathlib import Path
ROOT_DIR = Path(__file__).parent
load_dotenv(ROOT_DIR / '.env')

import os
import io
import uuid
import json
import logging
import secrets
import base64
from datetime import datetime, timezone, timedelta
from typing import Optional, List

import jwt
import bcrypt
import qrcode
from fastapi import FastAPI, APIRouter, HTTPException, Depends, Request, Response, UploadFile, File, status
from fastapi.responses import JSONResponse, HTMLResponse
from starlette.middleware.cors import CORSMiddleware
from motor.motor_asyncio import AsyncIOMotorClient
from pydantic import BaseModel, Field, EmailStr
from pypdf import PdfReader
from docx import Document as DocxDocument

from emergentintegrations.llm.chat import LlmChat, UserMessage
from emergentintegrations.payments.stripe.checkout import (
    StripeCheckout,
    CheckoutSessionRequest,
)
from s3_service import upload_video, presigned_get_url, delete_video
from seeds import SPECIALIZATIONS_SEED, DEFAULT_CONFIGS
from policy_engine import (
    get_config, set_config, invalidate_config_cache,
    evaluate_linkedin_requirement, calculate_crs,
)

# Roles allowed at registration
ROLES_PUBLIC = {"candidate", "career_guidance_seeker", "recruitment_expert", "career_mentor", "employer", "training_provider"}
ROLES_ALL = ROLES_PUBLIC | {"admin"}

# -------------------- Setup --------------------
JWT_ALGORITHM = "HS256"
JWT_SECRET = os.environ["JWT_SECRET"]
EMERGENT_LLM_KEY = os.environ["EMERGENT_LLM_KEY"]
STRIPE_API_KEY = os.environ["STRIPE_API_KEY"]

mongo_url = os.environ["MONGO_URL"]
client = AsyncIOMotorClient(mongo_url)
db = client[os.environ["DB_NAME"]]

app = FastAPI(title="CrewEverest API")
api_router = APIRouter(prefix="/api")

logging.basicConfig(level=logging.INFO, format="%(asctime)s - %(name)s - %(levelname)s - %(message)s")
logger = logging.getLogger("creweverest")


# -------------------- Helpers --------------------
def now_utc() -> datetime:
    return datetime.now(timezone.utc)


def hash_password(password: str) -> str:
    return bcrypt.hashpw(password.encode("utf-8"), bcrypt.gensalt()).decode("utf-8")


def verify_password(plain: str, hashed: str) -> bool:
    try:
        return bcrypt.checkpw(plain.encode("utf-8"), hashed.encode("utf-8"))
    except Exception:
        return False


def create_access_token(user_id: str, email: str, role: str) -> str:
    payload = {
        "sub": user_id,
        "email": email,
        "role": role,
        "exp": now_utc() + timedelta(hours=24),
        "type": "access",
    }
    return jwt.encode(payload, JWT_SECRET, algorithm=JWT_ALGORITHM)


async def get_current_user(request: Request) -> dict:
    token = request.cookies.get("access_token")
    if not token:
        auth_header = request.headers.get("Authorization", "")
        if auth_header.startswith("Bearer "):
            token = auth_header[7:]
    if not token:
        raise HTTPException(status_code=401, detail="غير مصرح")
    try:
        payload = jwt.decode(token, JWT_SECRET, algorithms=[JWT_ALGORITHM])
        if payload.get("type") != "access":
            raise HTTPException(status_code=401, detail="نوع توكن غير صالح")
        user = await db.users.find_one({"id": payload["sub"]})
        if not user:
            raise HTTPException(status_code=401, detail="المستخدم غير موجود")
        user.pop("_id", None)
        user.pop("password_hash", None)
        return user
    except jwt.ExpiredSignatureError:
        raise HTTPException(status_code=401, detail="انتهت صلاحية الجلسة")
    except jwt.InvalidTokenError:
        raise HTTPException(status_code=401, detail="توكن غير صالح")


def require_role(*roles: str):
    async def _checker(user: dict = Depends(get_current_user)):
        if user.get("role") not in roles:
            raise HTTPException(status_code=403, detail="صلاحيات غير كافية")
        return user
    return _checker


# -------------------- Verification State Machine --------------------
# Stage order — index = forward rank. Higher index cannot transition
# backwards (except via admin override).
VERIFICATION_STAGES = [
    "registered",
    "profile_setup_complete",
    "cv_analyzed",
    "assessment_completed",
    "interview_scheduled",
    "interview_completed",
    "under_review",
    "verified",
    "needs_development",
    "failed",
]

# Terminal states (no further transitions except admin override)
TERMINAL_STAGES = {"verified", "needs_development", "failed"}


def stage_rank(stage: str) -> int:
    try:
        return VERIFICATION_STAGES.index(stage)
    except ValueError:
        return -1


async def advance_stage(user_id: str, target: str, by_admin: bool = False) -> bool:
    """Idempotent forward-only stage advancer.
    Returns True if the stage was advanced/persisted, False if no-op.
    Admin override (`by_admin=True`) bypasses the forward-only rule.
    """
    v = await db.verifications.find_one({"user_id": user_id})
    current = (v or {}).get("current_stage", "registered")
    if not by_admin:
        if current in TERMINAL_STAGES and target != current:
            # Once a candidate is in a terminal state, only admin can move them
            return False
        if stage_rank(target) <= stage_rank(current):
            # Forward-only (allow re-emitting same stage as no-op)
            return False
    now = now_utc().isoformat()
    await db.verifications.update_one(
        {"user_id": user_id},
        {
            "$set": {"current_stage": target, "updated_at": now},
            "$push": {"history": {"stage": target, "at": now, "by_admin": by_admin}},
        },
        upsert=True,
    )
    return True


async def require_stage_at_least(user_id: str, min_stage: str, error_msg: str | None = None):
    """Raise 409 if the candidate hasn't reached `min_stage` yet."""
    v = await db.verifications.find_one({"user_id": user_id})
    current = (v or {}).get("current_stage", "registered")
    if stage_rank(current) < stage_rank(min_stage):
        raise HTTPException(
            status_code=409,
            detail=error_msg or f"يجب إكمال المرحلة '{min_stage}' أولاً (المرحلة الحالية: {current})",
        )


# -------------------- Models --------------------
class RegisterRequest(BaseModel):
    email: EmailStr
    password: str = Field(min_length=6)
    name: str
    role: str = "candidate"
    consent_privacy: bool = False
    consent_ai_analysis: bool = False
    consent_recording: bool = False


class LoginRequest(BaseModel):
    email: EmailStr
    password: str


class ProfileSetupRequest(BaseModel):
    specialization_code: str
    sub_specialization_code: Optional[str] = None
    experience_level: str  # entry, mid, senior, executive
    years_experience: int = Field(ge=0, le=60)
    languages: List[str] = []
    phone: Optional[str] = None
    linkedin_url: Optional[str] = None


class ExceptionRequestBody(BaseModel):
    reason: str = Field(min_length=50, max_length=2000)
    supporting_urls: List[str] = []
    credibility_statement: str = Field(min_length=20, max_length=1000)


class ExpertCreate(BaseModel):
    name: str
    title: str
    category: str
    rating: float = 5.0
    sessions: int = 0
    price_sar: float
    avatar_color: str = "from-blue-500 to-cyan-400"
    bio: Optional[str] = ""


class BookingCheckoutRequest(BaseModel):
    expert_id: str
    origin_url: str


# -------------------- Auth Endpoints --------------------
@api_router.post("/auth/register")
async def register(payload: RegisterRequest, request: Request, response: Response):
    email = payload.email.lower().strip()
    if await db.users.find_one({"email": email}):
        raise HTTPException(status_code=400, detail="هذا البريد مسجّل مسبقاً")
    role = payload.role if payload.role in ROLES_PUBLIC else "candidate"
    # Wave-1 unification: career_guidance_seeker is now part of candidate.
    # A single account covers both Verification Journey and Career Advisory.
    if role == "career_guidance_seeker":
        role = "candidate"

    # Require consents for individual roles that go through verification
    if role in ("candidate", "career_guidance_seeker", "recruitment_expert", "career_mentor"):
        if not (payload.consent_privacy and payload.consent_ai_analysis and payload.consent_recording):
            raise HTTPException(status_code=400, detail="يجب الموافقة على بنود الخصوصية وتحليل AI والتسجيل")

    user_id = str(uuid.uuid4())
    user_doc = {
        "id": user_id,
        "email": email,
        "name": payload.name.strip(),
        "role": role,
        "password_hash": hash_password(payload.password),
        "status": "active",
        "email_verified": False,  # MVP: skip email verification flow, can be added later
        "linkedin_status": "not_provided",  # not_provided | connected | exception_pending | exception_approved
        "profile_setup_complete": False,
        "created_at": now_utc().isoformat(),
    }
    await db.users.insert_one(user_doc)

    # Record consents (audit trail)
    consent_records = []
    ip = request.client.host if request.client else "unknown"
    ua = request.headers.get("user-agent", "")
    for ctype, accepted in [
        ("privacy", payload.consent_privacy),
        ("ai_analysis", payload.consent_ai_analysis),
        ("recording", payload.consent_recording),
    ]:
        consent_records.append({
            "id": str(uuid.uuid4()),
            "user_id": user_id,
            "consent_type": ctype,
            "version": "v1",
            "accepted": accepted,
            "ip": ip,
            "user_agent": ua,
            "accepted_at": now_utc().isoformat(),
        })
    if consent_records:
        await db.user_consents.insert_many(consent_records)

    token = create_access_token(user_id, email, role)
    response.set_cookie("access_token", token, httponly=True, samesite="lax", max_age=86400, path="/")
    return {"id": user_id, "email": email, "name": user_doc["name"], "role": role, "token": token, "profile_setup_complete": False}


@api_router.post("/auth/login")
async def login(payload: LoginRequest, response: Response):
    email = payload.email.lower().strip()
    user = await db.users.find_one({"email": email})
    if not user or not verify_password(payload.password, user["password_hash"]):
        raise HTTPException(status_code=401, detail="بيانات الدخول غير صحيحة")
    token = create_access_token(user["id"], user["email"], user["role"])
    response.set_cookie("access_token", token, httponly=True, samesite="lax", max_age=86400, path="/")
    return {
        "id": user["id"],
        "email": user["email"],
        "name": user["name"],
        "role": user["role"],
        "token": token,
        "profile_setup_complete": user.get("profile_setup_complete", False),
        "linkedin_status": user.get("linkedin_status", "not_provided"),
    }


@api_router.post("/auth/logout")
async def logout(response: Response):
    response.delete_cookie("access_token", path="/")
    return {"ok": True}


@api_router.get("/auth/me")
async def auth_me(user: dict = Depends(get_current_user)):
    return user


# -------------------- Specializations (public) --------------------
@api_router.get("/specializations")
async def list_specializations():
    items = await db.specializations.find({}, {"_id": 0}).sort("order", 1).to_list(200)
    return items


# -------------------- Public Config --------------------
PUBLIC_CONFIG_KEYS = {
    "linkedin.experience_threshold_years",
    "linkedin.exception_enabled",
    "assessment.passing_score",
    "assessment.question_count",
    "assessment.time_per_question_sec",
    "crs.weight.expert",
    "crs.weight.ai_video",
    "crs.weight.assessment",
    "crs.threshold.passed",
    "crs.threshold.needs_development",
}


@api_router.get("/config/public")
async def get_public_config():
    out = {}
    for k in PUBLIC_CONFIG_KEYS:
        out[k] = await get_config(db, k)
    return out


# -------------------- Profile Setup (Candidate-like roles) --------------------
def _normalize_linkedin_url(url: Optional[str]) -> Optional[str]:
    if not url:
        return None
    url = url.strip()
    if not url:
        return None
    # Basic validation
    if "linkedin.com/" not in url.lower():
        raise HTTPException(status_code=400, detail="رابط LinkedIn غير صحيح")
    if not url.startswith("http"):
        url = "https://" + url
    return url


async def _log_audit(actor_id: str, actor_role: str, action: str, target_type: str, target_id: str, payload: dict = None):
    await db.audit_logs.insert_one({
        "id": str(uuid.uuid4()),
        "actor_id": actor_id,
        "actor_role": actor_role,
        "action": action,
        "target_type": target_type,
        "target_id": target_id,
        "payload": payload or {},
        "timestamp": now_utc().isoformat(),
    })


@api_router.post("/profile/setup")
async def setup_profile(payload: ProfileSetupRequest, user: dict = Depends(get_current_user)):
    role = user["role"]
    if role not in ("candidate", "career_guidance_seeker", "recruitment_expert", "career_mentor"):
        raise HTTPException(status_code=403, detail="هذا الدور لا يحتاج Profile Setup")

    # Validate specialization
    spec = await db.specializations.find_one({"code": payload.specialization_code})
    if not spec:
        raise HTTPException(status_code=400, detail="تخصص غير صحيح")
    sub_valid = True
    if payload.sub_specialization_code:
        sub_codes = [s["code"] for s in spec.get("sub", [])]
        sub_valid = payload.sub_specialization_code in sub_codes
        if not sub_valid:
            raise HTTPException(status_code=400, detail="تخصص فرعي غير صحيح")

    # Normalize experience_level: accept BOTH ProfileSetup taxonomy
    # (entry/mid/senior/executive) AND CV analyzer taxonomy
    # (junior/mid/senior/expert) for forward compatibility.
    level_norm = {"junior": "entry", "expert": "executive"}.get(
        payload.experience_level, payload.experience_level
    )
    if level_norm not in ("entry", "mid", "senior", "executive"):
        raise HTTPException(status_code=400, detail="مستوى خبرة غير صحيح")
    payload.experience_level = level_norm

    # Evaluate LinkedIn policy
    li_policy = await evaluate_linkedin_requirement(db, role, payload.years_experience)
    linkedin_url = _normalize_linkedin_url(payload.linkedin_url)

    if li_policy["required"] and not linkedin_url:
        # Check if exception approved
        u = await db.users.find_one({"id": user["id"]})
        if u.get("linkedin_status") != "exception_approved":
            return {
                "ok": False,
                "linkedin_required": True,
                "reason": li_policy["reason"],
                "can_request_exception": li_policy["can_request_exception"],
                "message": "LinkedIn إلزامي لمستوى خبرتك. يمكنك ربطه أو طلب استثناء.",
            }

    # Save profile
    profile_doc = {
        "user_id": user["id"],
        "specialization_code": payload.specialization_code,
        "specialization_name_ar": spec["name_ar"],
        "specialization_name_en": spec["name_en"],
        "sub_specialization_code": payload.sub_specialization_code,
        "experience_level": payload.experience_level,
        "years_experience": payload.years_experience,
        "languages": payload.languages,
        "phone": payload.phone,
        "linkedin_url": linkedin_url,
        "linkedin_required": li_policy["required"],
        "linkedin_requirement_reason": li_policy["reason"],
        "updated_at": now_utc().isoformat(),
    }
    await db.candidate_profiles.update_one({"user_id": user["id"]}, {"$set": profile_doc}, upsert=True)

    # Update user doc
    new_li_status = "connected" if linkedin_url else ("exception_approved" if (await db.users.find_one({"id": user["id"]})).get("linkedin_status") == "exception_approved" else "not_provided")
    await db.users.update_one(
        {"id": user["id"]},
        {"$set": {"profile_setup_complete": True, "linkedin_status": new_li_status}},
    )

    # Initialize verification record + advance to profile_setup_complete
    existing_v = await db.verifications.find_one({"user_id": user["id"]})
    if not existing_v:
        await db.verifications.insert_one({
            "id": str(uuid.uuid4()),
            "user_id": user["id"],
            "role": role,
            "current_stage": "registered",
            "started_at": now_utc().isoformat(),
            "updated_at": now_utc().isoformat(),
            "history": [{"stage": "registered", "at": now_utc().isoformat()}],
        })
    await advance_stage(user["id"], "profile_setup_complete")

    await _log_audit(user["id"], role, "profile_setup", "user", user["id"], {
        "specialization": payload.specialization_code,
        "experience_level": payload.experience_level,
        "linkedin_provided": bool(linkedin_url),
    })

    return {"ok": True, "profile": profile_doc}


@api_router.get("/profile/me")
async def get_my_profile(user: dict = Depends(get_current_user)):
    profile = await db.candidate_profiles.find_one({"user_id": user["id"]}, {"_id": 0})
    verification = await db.verifications.find_one({"user_id": user["id"]}, {"_id": 0})
    return {"profile": profile, "verification": verification, "user": user}


@api_router.get("/profile/linkedin-policy")
async def check_linkedin_policy(years_experience: int = 0, role: Optional[str] = None, user: dict = Depends(get_current_user)):
    effective_role = role or user["role"]
    result = await evaluate_linkedin_requirement(db, effective_role, years_experience)
    return result


# -------------------- Exception Requests --------------------
@api_router.post("/exceptions/request")
async def submit_exception_request(payload: ExceptionRequestBody, user: dict = Depends(get_current_user)):
    # Check policy allows exceptions
    enabled = await get_config(db, "linkedin.exception_enabled", True)
    if not enabled:
        raise HTTPException(status_code=403, detail="طلب الاستثناء غير مفعّل حالياً")

    # Reject if already approved or pending
    existing = await db.exception_requests.find_one({"user_id": user["id"], "status": {"$in": ["pending", "approved"]}})
    if existing:
        raise HTTPException(status_code=400, detail="لديك طلب نشط أو مقبول مسبقاً")

    req_doc = {
        "id": str(uuid.uuid4()),
        "user_id": user["id"],
        "user_email": user["email"],
        "user_name": user["name"],
        "role": user["role"],
        "reason": payload.reason,
        "supporting_urls": payload.supporting_urls,
        "credibility_statement": payload.credibility_statement,
        "status": "pending",
        "submitted_at": now_utc().isoformat(),
    }
    await db.exception_requests.insert_one(req_doc)

    # Update user's linkedin_status
    await db.users.update_one({"id": user["id"]}, {"$set": {"linkedin_status": "exception_pending"}})

    await _log_audit(user["id"], user["role"], "exception_requested", "user", user["id"], {"request_id": req_doc["id"]})
    req_doc.pop("_id", None)
    return req_doc


@api_router.get("/exceptions/mine")
async def my_exception_requests(user: dict = Depends(get_current_user)):
    items = await db.exception_requests.find({"user_id": user["id"]}, {"_id": 0}).sort("submitted_at", -1).to_list(20)
    return items


# -------------------- Admin: Exception Approvals --------------------
@api_router.get("/admin/exceptions")
async def admin_list_exceptions(filter_status: Optional[str] = "pending", user: dict = Depends(require_role("admin"))):
    q = {}
    if filter_status and filter_status != "all":
        q["status"] = filter_status
    items = await db.exception_requests.find(q, {"_id": 0}).sort("submitted_at", 1).to_list(200)
    return items


@api_router.post("/admin/exceptions/{req_id}/decide")
async def admin_decide_exception(req_id: str, payload: dict, user: dict = Depends(require_role("admin"))):
    decision = payload.get("decision")  # approve | reject | request_info
    notes = payload.get("notes", "")
    if decision not in ("approve", "reject", "request_info"):
        raise HTTPException(status_code=400, detail="قرار غير صحيح")

    req = await db.exception_requests.find_one({"id": req_id})
    if not req:
        raise HTTPException(status_code=404, detail="الطلب غير موجود")
    if req["status"] != "pending":
        raise HTTPException(status_code=400, detail="الطلب تمت معالجته مسبقاً")

    new_status = {"approve": "approved", "reject": "rejected", "request_info": "info_needed"}[decision]
    await db.exception_requests.update_one(
        {"id": req_id},
        {"$set": {
            "status": new_status,
            "admin_id": user["id"],
            "admin_notes": notes,
            "decided_at": now_utc().isoformat(),
        }},
    )
    # Update user's linkedin_status
    if decision == "approve":
        await db.users.update_one({"id": req["user_id"]}, {"$set": {"linkedin_status": "exception_approved"}})
    elif decision == "reject":
        await db.users.update_one({"id": req["user_id"]}, {"$set": {"linkedin_status": "exception_rejected"}})

    await _log_audit(user["id"], "admin", f"exception_{decision}", "exception_request", req_id, {"notes": notes})
    return {"ok": True, "new_status": new_status}


# -------------------- Admin: Configuration Engine --------------------
@api_router.get("/admin/config")
async def admin_list_config(user: dict = Depends(require_role("admin"))):
    items = await db.configurations.find({}, {"_id": 0}).sort("category", 1).to_list(500)
    return items


@api_router.put("/admin/config/{key:path}")
async def admin_update_config(key: str, payload: dict, user: dict = Depends(require_role("admin"))):
    value = payload.get("value")
    if value is None:
        raise HTTPException(status_code=400, detail="القيمة مطلوبة")
    existing = await db.configurations.find_one({"key": key})
    category = (existing or {}).get("category", "general")
    description = (existing or {}).get("description", "")
    await set_config(db, key, value, category, description)
    await _log_audit(user["id"], "admin", "config_update", "configuration", key, {"new_value": value})
    return {"ok": True, "key": key, "value": value}


# -------------------- Admin: Verification Pipeline --------------------
@api_router.get("/admin/verifications")
async def admin_list_verifications(stage: Optional[str] = None, user: dict = Depends(require_role("admin"))):
    q = {}
    if stage:
        q["current_stage"] = stage
    pipeline = [
        {"$match": q},
        {"$lookup": {"from": "users", "localField": "user_id", "foreignField": "id", "as": "user"}},
        {"$lookup": {"from": "candidate_profiles", "localField": "user_id", "foreignField": "user_id", "as": "profile"}},
        {"$project": {
            "_id": 0, "id": 1, "user_id": 1, "role": 1, "current_stage": 1,
            "started_at": 1, "updated_at": 1,
            "user": {"$arrayElemAt": ["$user", 0]},
            "profile": {"$arrayElemAt": ["$profile", 0]},
        }},
        {"$project": {
            "id": 1, "user_id": 1, "role": 1, "current_stage": 1,
            "started_at": 1, "updated_at": 1,
            "user_name": "$user.name", "user_email": "$user.email",
            "specialization": "$profile.specialization_name_ar",
            "experience_level": "$profile.experience_level",
            "years_experience": "$profile.years_experience",
            "linkedin_status": "$user.linkedin_status",
        }},
    ]
    rows = await db.verifications.aggregate(pipeline).to_list(500)
    return rows


# -------------------- CV Analysis --------------------
def extract_text_from_upload(filename: str, content: bytes) -> str:
    """Legacy single-string interface (used by /cv/analyze).
    Uses multi-engine fallback (PyMuPDF → pdfplumber → pypdf for PDFs)."""
    from cv_extractor import extract_cv_text
    text, _engine = extract_cv_text(filename or "", content)
    return text


CV_SYSTEM_PROMPT = """أنت محلل ذكاء اصطناعي متخصص في تحليل السير الذاتية باللغة العربية والإنجليزية لمنصة CrewEverest.
مهمتك: استخراج المهارات والخبرات وتقييم السيرة الذاتية.

أعد فقط JSON صالحاً بدون أي نص إضافي، بهذا الشكل تماماً:
{
  "overall_score": <رقم 0-100>,
  "technical_score": <رقم 0-100>,
  "experience_score": <رقم 0-100>,
  "soft_skills_score": <رقم 0-100>,
  "skills": ["مهارة1", "مهارة2", ...],
  "skill_gaps": [
    {"skill": "اسم المهارة المفقودة", "demand_percent": <رقم 0-100>, "reason": "سبب موجز بالعربية"}
  ],
  "summary": "ملخص قصير بالعربية عن المرشح (سطرين)"
}
المهارات يجب أن تكون مزيج بالعربية والإنجليزية حسب ما يظهر في السيرة. حلل بدقة."""


async def analyze_cv_with_ai(cv_text: str) -> dict:
    if not cv_text.strip():
        raise HTTPException(
            status_code=422,
            detail=(
                "تعذّر استخراج النص من الملف. قد يكون ملف PDF عبارة عن صور ممسوحة "
                "أو محمياً بكلمة مرور. حاول الرفع بصيغة DOCX أو أعد حفظ PDF "
                "بنص قابل للنسخ."
            ),
        )
    chat = LlmChat(
        api_key=EMERGENT_LLM_KEY,
        session_id=f"cv-{uuid.uuid4()}",
        system_message=CV_SYSTEM_PROMPT,
    ).with_model("openai", "gpt-5.2")
    msg = UserMessage(text=f"حلّل السيرة الذاتية التالية وأعد JSON فقط:\n\n{cv_text[:8000]}")
    reply = await chat.send_message(msg)
    text = reply if isinstance(reply, str) else str(reply)
    # Extract JSON
    start = text.find("{")
    end = text.rfind("}")
    if start == -1 or end == -1:
        raise HTTPException(status_code=500, detail="فشل تحليل الرد من الذكاء الاصطناعي")
    try:
        return json.loads(text[start : end + 1])
    except Exception as e:
        logger.error(f"JSON parse error: {e}\nRaw: {text[:500]}")
        raise HTTPException(status_code=500, detail="استجابة الذكاء الاصطناعي غير صالحة")


@api_router.post("/cv/analyze")
async def analyze_cv(file: UploadFile = File(...), user: dict = Depends(get_current_user)):
    content = await file.read()
    if len(content) > 10 * 1024 * 1024:
        raise HTTPException(status_code=400, detail="حجم الملف أكبر من 10MB")
    text = extract_text_from_upload(file.filename or "cv.pdf", content)
    analysis = await analyze_cv_with_ai(text)
    # Persist as profile
    profile_doc = {
        "user_id": user["id"],
        "filename": file.filename,
        "analysis": analysis,
        "verified": True,
        "verification_token": secrets.token_urlsafe(16),
        "updated_at": now_utc().isoformat(),
    }
    await db.cv_profiles.update_one(
        {"user_id": user["id"]},
        {"$set": profile_doc},
        upsert=True,
    )
    return {"analysis": analysis, "verification_token": profile_doc["verification_token"]}


@api_router.get("/cv/profile")
async def get_cv_profile(user: dict = Depends(get_current_user)):
    profile = await db.cv_profiles.find_one({"user_id": user["id"]}, {"_id": 0})
    if not profile:
        return {"analysis": None, "verification_token": None}
    return profile


@api_router.get("/cv/qr")
async def get_qr_code(user: dict = Depends(get_current_user), request: Request = None):
    """QR is issued ONLY after the candidate is fully verified.
    Returns 404 until a non-revoked verified_resume exists.
    """
    resume = await db.verified_resumes.find_one(
        {"user_id": user["id"], "revoked": False}, sort=[("issued_at", -1)]
    )
    if not resume:
        raise HTTPException(
            status_code=404,
            detail="لم تكتمل رحلة التحقق بعد — لا يوجد رمز QR قابل للإصدار",
        )
    base = str(request.base_url).rstrip("/")
    verify_url = f"{base}/verify/{resume['verification_token']}"
    img = qrcode.make(verify_url)
    buf = io.BytesIO()
    img.save(buf, format="PNG")
    b64 = base64.b64encode(buf.getvalue()).decode("utf-8")
    return {
        "qr_data_url": f"data:image/png;base64,{b64}",
        "verify_url": verify_url,
        "verification_id_code": resume.get("verification_id_code"),
    }


@api_router.get("/verify/{token}")
async def verify_profile(token: str):
    """Public verification endpoint — accepts ONLY tokens issued from
    `verified_resumes`. CV-only tokens are NOT recognised as verified.
    """
    resume = await db.verified_resumes.find_one({"verification_token": token}, {"_id": 0})
    if not resume:
        raise HTTPException(status_code=404, detail="رمز التحقق غير صالح")
    if resume.get("revoked"):
        return {
            "valid": False,
            "reason": "revoked",
            "verification_id_code": resume.get("verification_id_code"),
        }
    user = await db.users.find_one({"id": resume["user_id"]}, {"_id": 0, "password_hash": 0})
    candidate_profile = await db.candidate_profiles.find_one({"user_id": resume["user_id"]}, {"_id": 0})
    cv = await db.cv_profiles.find_one({"user_id": resume["user_id"]}, {"_id": 0})
    crs = await db.career_readiness_scores.find_one(
        {"user_id": resume["user_id"]}, {"_id": 0}, sort=[("computed_at", -1)]
    )
    skills = (cv or {}).get("analysis", {}).get("skills", [])[:12]
    return {
        "valid": True,
        "verification_id_code": resume.get("verification_id_code"),
        "crs_score": resume.get("crs_score"),
        "issued_at": resume.get("issued_at"),
        "expires_at": resume.get("expires_at"),
        "user": {"name": user["name"], "role": user["role"]} if user else None,
        "specialization": (candidate_profile or {}).get("specialization_name_ar"),
        "experience_level": (candidate_profile or {}).get("experience_level"),
        "years_experience": (candidate_profile or {}).get("years_experience"),
        "skills": skills,
        "crs_breakdown": (crs or {}).get("breakdown"),
    }


# -------------------- Experts --------------------
@api_router.get("/experts")
async def list_experts(category: Optional[str] = None):
    query = {}
    if category and category != "all":
        query["category"] = category
    experts = await db.experts.find(query, {"_id": 0}).to_list(100)
    return experts


@api_router.post("/experts/seed")
async def seed_experts(user: dict = Depends(require_role("admin"))):
    sample = [
        {"id": str(uuid.uuid4()), "name": "سارة العتيبي", "title": "قائدة هندسة بيانات · 12 سنة خبرة", "category": "tech", "rating": 5.0, "sessions": 48, "price_sar": 350.0, "avatar_color": "from-blue-500 to-cyan-400", "bio": "خبيرة في تحليل البيانات والتعلم الآلي"},
        {"id": str(uuid.uuid4()), "name": "عبدالله الشهري", "title": "مدير تنفيذي · قيادة وتطوير مسار", "category": "leadership", "rating": 5.0, "sessions": 73, "price_sar": 500.0, "avatar_color": "from-teal-500 to-green-400", "bio": "مدرّب قيادة معتمد دولياً"},
        {"id": str(uuid.uuid4()), "name": "نورة القحطاني", "title": "خبيرة تعلّم آلي · مدرّبة معتمدة", "category": "tech", "rating": 5.0, "sessions": 31, "price_sar": 420.0, "avatar_color": "from-purple-500 to-pink-400", "bio": "متخصصة في Machine Learning وPython"},
        {"id": str(uuid.uuid4()), "name": "فهد المطيري", "title": "مستشار موارد بشرية · توظيف تقني", "category": "career", "rating": 4.5, "sessions": 56, "price_sar": 300.0, "avatar_color": "from-orange-500 to-amber-400", "bio": "خبير في التوظيف التقني والمقابلات"},
        {"id": str(uuid.uuid4()), "name": "ريم الزهراني", "title": "مهندسة برمجيات أولى · تطوير مهني", "category": "career", "rating": 5.0, "sessions": 24, "price_sar": 380.0, "avatar_color": "from-rose-500 to-red-400", "bio": "مرشدة لمسار تطوير البرمجيات"},
        {"id": str(uuid.uuid4()), "name": "خالد الدوسري", "title": "مدير منتج · استراتيجية وقيادة", "category": "leadership", "rating": 5.0, "sessions": 67, "price_sar": 450.0, "avatar_color": "from-indigo-500 to-blue-400", "bio": "خبير إدارة منتجات تقنية"},
    ]
    await db.experts.delete_many({})
    await db.experts.insert_many(sample)
    return {"inserted": len(sample)}


# -------------------- Payments --------------------
@api_router.post("/bookings/checkout")
async def create_booking_checkout(payload: BookingCheckoutRequest, http_request: Request, user: dict = Depends(get_current_user)):
    expert = await db.experts.find_one({"id": payload.expert_id}, {"_id": 0})
    if not expert:
        raise HTTPException(status_code=404, detail="الخبير غير موجود")
    amount = float(expert["price_sar"])  # backend-defined
    host_url = str(http_request.base_url).rstrip("/")
    webhook_url = f"{host_url}/api/webhook/stripe"
    stripe_checkout = StripeCheckout(api_key=STRIPE_API_KEY, webhook_url=webhook_url)

    origin = payload.origin_url.rstrip("/")
    success_url = f"{origin}/booking/success?session_id={{CHECKOUT_SESSION_ID}}"
    cancel_url = f"{origin}/advisory?canceled=1"
    metadata = {
        "user_id": user["id"],
        "user_email": user["email"],
        "expert_id": expert["id"],
        "expert_name": expert["name"],
        "type": "advisory_session",
    }
    req = CheckoutSessionRequest(
        amount=amount,
        currency="sar",
        success_url=success_url,
        cancel_url=cancel_url,
        metadata=metadata,
    )
    session = await stripe_checkout.create_checkout_session(req)
    await db.payment_transactions.insert_one({
        "session_id": session.session_id,
        "user_id": user["id"],
        "user_email": user["email"],
        "expert_id": expert["id"],
        "expert_name": expert["name"],
        "amount": amount,
        "currency": "sar",
        "payment_status": "initiated",
        "status": "open",
        "metadata": metadata,
        "created_at": now_utc().isoformat(),
    })
    return {"url": session.url, "session_id": session.session_id}


@api_router.get("/payments/status/{session_id}")
async def payment_status(session_id: str, http_request: Request):
    tx = await db.payment_transactions.find_one({"session_id": session_id}, {"_id": 0})
    if not tx:
        raise HTTPException(status_code=404, detail="عملية الدفع غير موجودة")
    if tx.get("payment_status") == "paid":
        return tx
    host_url = str(http_request.base_url).rstrip("/")
    webhook_url = f"{host_url}/api/webhook/stripe"
    stripe_checkout = StripeCheckout(api_key=STRIPE_API_KEY, webhook_url=webhook_url)
    status_resp = await stripe_checkout.get_checkout_status(session_id)
    update = {
        "status": status_resp.status,
        "payment_status": status_resp.payment_status,
        "updated_at": now_utc().isoformat(),
    }
    await db.payment_transactions.update_one({"session_id": session_id}, {"$set": update})
    if status_resp.payment_status == "paid" and tx.get("payment_status") != "paid":
        # create booking record
        await db.bookings.insert_one({
            "id": str(uuid.uuid4()),
            "user_id": tx["user_id"],
            "expert_id": tx["expert_id"],
            "expert_name": tx["expert_name"],
            "amount": tx["amount"],
            "session_id": session_id,
            "created_at": now_utc().isoformat(),
        })
    tx.update(update)
    return tx


@api_router.post("/webhook/stripe")
async def stripe_webhook(request: Request):
    body = await request.body()
    host_url = str(request.base_url).rstrip("/")
    webhook_url = f"{host_url}/api/webhook/stripe"
    stripe_checkout = StripeCheckout(api_key=STRIPE_API_KEY, webhook_url=webhook_url)
    try:
        resp = await stripe_checkout.handle_webhook(body, request.headers.get("Stripe-Signature"))
        await db.payment_transactions.update_one(
            {"session_id": resp.session_id},
            {"$set": {"payment_status": resp.payment_status, "updated_at": now_utc().isoformat()}},
        )
    except Exception as e:
        logger.error(f"Webhook error: {e}")
    return {"ok": True}


@api_router.get("/bookings/mine")
async def my_bookings(user: dict = Depends(get_current_user)):
    bookings = await db.bookings.find({"user_id": user["id"]}, {"_id": 0}).to_list(100)
    return bookings


# ==================== CYCLE 2: Assessment + Enhanced CV ====================

# -------------------- Enhanced CV Analysis with Consistency Check --------------------
CV_DEEP_PROMPT = """أنت محلل ذكاء اصطناعي خبير لمنصة CREW EVEREST لتقييم السير الذاتية بدقة.

مهمتك: استخراج بنية معمارية كاملة من السيرة الذاتية (PDF أو DOCX)، وإجراء فحص اتساق مع بيانات LinkedIn المقدمة، وتعبئة الحقول الأساسية للملف الشخصي تلقائيّاً (يستطيع المرشّح مراجعتها وتعديلها).

أعد JSON صالحاً فقط بهذا الشكل تماماً (إذا لم تجد قيمة لحقل اتركه فارغاً أو null — لا تخترع شيئاً):
{
  "personal_info": {
    "full_name": "الاسم الكامل كما يظهر في السيرة",
    "email": "البريد الإلكتروني (إن وُجد)",
    "phone": "رقم الهاتف (إن وُجد)",
    "location": "المدينة/الدولة (إن وُجدت)",
    "linkedin": "رابط LinkedIn (إن وُجد في السيرة)",
    "headline": "المسمى المهني الحالي مثل Senior Backend Engineer"
  },
  "specialization_guess": {
    "main_area_ar": "مجال رئيسي بالعربية مثل التقنية / التسويق / المالية / الصحة / التعليم",
    "sub_area_ar": "تخصص فرعي بالعربية مثل هندسة Backend / تطوير الواجهات / تحليل البيانات",
    "confidence": <0-100>
  },
  "years_experience": <عدد سنوات الخبرة الفعلية كرقم صحيح>,
  "experience_level": "junior|mid|senior|expert  (junior=0-2, mid=3-5, senior=6-10, expert=11+)",
  "overall_score": <0-100>,
  "technical_score": <0-100>,
  "experience_score": <0-100>,
  "soft_skills_score": <0-100>,
  "skills": ["مهارة1", "..."],
  "skills_categorized": {
    "technical": ["..."],
    "soft": ["..."],
    "languages": [
      {"name": "العربية", "proficiency": "native|fluent|intermediate|basic"},
      {"name": "English", "proficiency": "native|fluent|intermediate|basic"}
    ],
    "certifications": [
      {"name": "...", "issuer": "...", "year": "..."}
    ]
  },
  "work_experience": [
    {"title": "...", "company": "...", "start": "YYYY-MM أو YYYY", "end": "YYYY-MM أو YYYY أو 'حتى الآن'", "duration": "...", "description": "..."}
  ],
  "education": [
    {"degree": "...", "institution": "...", "field": "...", "year": "..."}
  ],
  "skill_gaps": [
    {"skill": "...", "demand_percent": <0-100>, "reason": "..."}
  ],
  "summary": "ملخص قصير عن المرشح",
  "consistency_check": {
    "score": <0-100>,
    "matches": ["..."],
    "discrepancies": ["..."],
    "notes": "ملاحظات"
  }
}
كن دقيقاً جداً وحياديًا. لا تخترع معلومات. إذا كانت السيرة قصيرة أو ينقصها قسم، فاجعل الحقل المطابق فارغاً ولا تُكمل من خيالك."""


@api_router.post("/cv/analyze-deep")
async def analyze_cv_deep(file: UploadFile = File(...), user: dict = Depends(get_current_user)):
    """Enhanced CV analysis with LinkedIn consistency check + auto-populate profile.

    Supports PDF (PyMuPDF → pdfplumber → pypdf cascade) and DOCX equally well."""
    from cv_extractor import extract_cv_text

    content = await file.read()
    if len(content) > 10 * 1024 * 1024:
        raise HTTPException(status_code=400, detail="حجم الملف أكبر من 10MB")
    fname = file.filename or "cv.pdf"
    text, engine = extract_cv_text(fname, content)
    if not text.strip():
        raise HTTPException(
            status_code=422,
            detail=(
                "تعذّر استخراج النص من الملف حتى بعد محاولة OCR. "
                "قد يكون الملف فارغاً أو محمياً بكلمة مرور أو غير مدعوم. "
                "الرجاء إعادة تصديره من محرر يدعم النص أو رفعه بصيغة DOCX."
            ),
        )

    # Get LinkedIn URL from profile (if any)
    profile = await db.candidate_profiles.find_one({"user_id": user["id"]})
    linkedin_url = (profile or {}).get("linkedin_url", "غير متوفر")

    prompt = f"""السيرة الذاتية (نوع الملف: {fname.rsplit('.', 1)[-1].upper() if '.' in fname else 'unknown'}، محرك الاستخراج: {engine}):
{text[:12000]}

بيانات LinkedIn (إن وجدت): {linkedin_url}

اسم المستخدم المسجّل: {user["name"]}

حلّل السيرة بعمق وأجرِ فحص اتساق."""

    chat = LlmChat(
        api_key=EMERGENT_LLM_KEY,
        session_id=f"cvdeep-{uuid.uuid4()}",
        system_message=CV_DEEP_PROMPT,
    ).with_model("openai", "gpt-5.2")
    reply = await chat.send_message(UserMessage(text=prompt))
    text_reply = reply if isinstance(reply, str) else str(reply)
    start, end = text_reply.find("{"), text_reply.rfind("}")
    if start == -1 or end == -1:
        raise HTTPException(status_code=500, detail="فشل تحليل الرد")
    try:
        analysis = json.loads(text_reply[start:end + 1])
    except Exception:
        raise HTTPException(status_code=500, detail="استجابة الذكاء الاصطناعي غير صالحة")

    # ----- Auto-populate candidate profile (CV-DRIVEN, overrides manual entries) -----
    # Per approved business logic: extracted facts ARE the source of truth;
    # the user only reviews & corrects them — they do NOT need to be guessed.
    personal = analysis.get("personal_info") or {}
    spec_guess = analysis.get("specialization_guess") or {}
    yrs_raw = analysis.get("years_experience")
    exp_level = analysis.get("experience_level")

    # Map LLM-returned level (junior/mid/senior/expert) to the
    # taxonomy used by ProfileSetup (entry/mid/senior/executive)
    level_map = {"junior": "entry", "mid": "mid", "senior": "senior", "expert": "executive"}
    mapped_level = level_map.get(exp_level)

    profile_patch = {}
    extracted_years = None
    if isinstance(yrs_raw, (int, float)) and yrs_raw >= 0:
        extracted_years = int(yrs_raw)
        profile_patch["years_experience"] = extracted_years
    if mapped_level:
        profile_patch["experience_level"] = mapped_level
    if spec_guess.get("main_area_ar"):
        profile_patch["specialization_name_ar"] = spec_guess.get("main_area_ar")
        profile_patch["specialization_source"] = "cv_extraction"
    if spec_guess.get("sub_area_ar"):
        profile_patch["sub_specialization_ar"] = spec_guess.get("sub_area_ar")
    # Languages
    cats = (analysis.get("skills_categorized") or {})
    langs = cats.get("languages") or []
    if isinstance(langs, list) and langs:
        profile_patch["languages"] = langs
    # Personal info
    if personal.get("headline"):
        profile_patch["headline"] = personal.get("headline")
    if personal.get("location"):
        profile_patch["location"] = personal.get("location")
    if personal.get("phone"):
        profile_patch["phone"] = personal.get("phone")
    if personal.get("email"):
        profile_patch["cv_email"] = personal.get("email")

    if profile_patch:
        profile_patch["updated_at"] = now_utc().isoformat()
        profile_patch["auto_populated_from_cv"] = True
        await db.candidate_profiles.update_one(
            {"user_id": user["id"]},
            {"$set": profile_patch},
            upsert=True,
        )

    # ----- Re-evaluate LinkedIn requirement based on EXTRACTED years -----
    # If extracted_years >= threshold AND the user hasn't provided a
    # LinkedIn URL yet AND no exception is approved, mark profile as
    # blocked — front-end will route them to /setup step 3 to add it.
    linkedin_enforcement = None
    if extracted_years is not None and user["role"] in ("candidate", "career_guidance_seeker"):
        policy = await evaluate_linkedin_requirement(db, user["role"], extracted_years)
        u_doc = await db.users.find_one({"id": user["id"]})
        has_li = bool((profile or {}).get("linkedin_url"))
        has_exception = (u_doc or {}).get("linkedin_status") == "exception_approved"
        linkedin_enforcement = {
            "required": policy["required"],
            "reason": policy["reason"],
            "can_request_exception": policy["can_request_exception"],
            "user_has_linkedin": has_li,
            "exception_approved": has_exception,
            "blocked": policy["required"] and not has_li and not has_exception,
            "extracted_years": extracted_years,
        }
        # Reflect on the profile so /profile/setup can re-check on next save
        await db.candidate_profiles.update_one(
            {"user_id": user["id"]},
            {"$set": {
                "linkedin_required": policy["required"],
                "linkedin_requirement_reason": policy["reason"],
            }},
        )

    # Save as cv_profile (existing collection) + new cv_upload (versioned)
    verification_token = secrets.token_urlsafe(16)
    await db.cv_profiles.update_one(
        {"user_id": user["id"]},
        {"$set": {
            "user_id": user["id"],
            "filename": fname,
            "analysis": analysis,
            "verified": True,
            "verification_token": verification_token,
            "updated_at": now_utc().isoformat(),
            "extractor_engine": engine,
            "extracted_chars": len(text),
        }},
        upsert=True,
    )
    # Also store a versioned upload
    version = (await db.cv_uploads.count_documents({"user_id": user["id"]})) + 1
    await db.cv_uploads.insert_one({
        "id": str(uuid.uuid4()),
        "user_id": user["id"],
        "version": version,
        "filename": fname,
        "size_bytes": len(content),
        "extractor_engine": engine,
        "extracted_chars": len(text),
        "uploaded_at": now_utc().isoformat(),
    })

    # Advance verification stage (state machine: forward-only)
    await advance_stage(user["id"], "cv_analyzed")
    await _log_audit(user["id"], user["role"], "cv_analyzed", "user", user["id"],
                     {"filename": fname, "engine": engine, "chars": len(text)})
    return {
        "analysis": analysis,
        "verification_token": verification_token,
        "version": version,
        "extractor_engine": engine,
        "extracted_chars": len(text),
        "profile_auto_populated": bool(profile_patch),
        "profile_patch": profile_patch,
        "linkedin_enforcement": linkedin_enforcement,
    }


# -------------------- Adaptive Assessment Engine --------------------
ASSESSMENT_GEN_PROMPT = """You are an adaptive assessment generator for the CREW EVEREST platform.

You must generate 15 diverse intelligent questions to assess a candidate in a specific specialization and level.

LANGUAGE RULE (CRITICAL):
- The caller will specify the assessment language: "ar" (Arabic) or "en" (English).
- Every part of every question MUST be in that single language: the question text, ALL option strings, scoring_criteria, expected_keywords, competency name.
- Do NOT mix languages within a single question. Do NOT use English technical terms in Arabic options or vice versa, unless the term is a universal proper noun (e.g. "AWS", "Python") AND it is used identically across both languages of the assessment.
- No transliteration. No bilingual labels like "خيار 1 (Option 1)".

Required diversity (exactly):
- 9 multiple-choice questions (MCQ): 4 options each, exactly one correct answer
- 4 short_answer questions: with scoring criteria
- 2 scenario questions: practical situation + scoring criteria

Return JSON only:
{
  "questions": [
    {
      "id": "q1",
      "type": "mcq",
      "text": "question text in the requested language",
      "options": ["option 1", "option 2", "option 3", "option 4"],
      "correct_answer_index": <0-3>,
      "weight": <0.5-2.0>,
      "competency": "competency name in the requested language"
    },
    {
      "id": "q2",
      "type": "short_answer",
      "text": "question text in the requested language",
      "scoring_criteria": ["criterion 1", "criterion 2"],
      "expected_keywords": ["..."],
      "weight": 1.5,
      "competency": "..."
    },
    {
      "id": "q3",
      "type": "scenario",
      "text": "scenario description and question",
      "scoring_criteria": ["..."],
      "weight": 2.0,
      "competency": "..."
    }
  ]
}

Make questions practical, modern, and exactly suited to the specialization and level. Avoid generic trivia."""


def _detect_script(text: str) -> str:
    """Naive script detector: returns 'ar' if Arabic letters dominate, else 'en'.
    Used to validate that AI didn't mix languages within a question."""
    if not text:
        return "en"
    ar = sum(1 for c in text if "\u0600" <= c <= "\u06ff")
    en = sum(1 for c in text if ("a" <= c.lower() <= "z"))
    if ar == 0 and en == 0:
        return "en"
    return "ar" if ar > en else "en"


def _question_language_consistent(q: dict, expected: str) -> bool:
    """Reject questions where the script of `text` doesn't match the script
    of the options (or of scoring_criteria for short/scenario)."""
    text_lang = _detect_script(q.get("text", ""))
    if text_lang != expected:
        return False
    if q.get("type") == "mcq":
        opts = q.get("options") or []
        for o in opts:
            if _detect_script(o) != expected:
                return False
    else:
        for c in q.get("scoring_criteria") or []:
            if _detect_script(c) != expected:
                return False
    return True


class StartAssessmentRequest(BaseModel):
    language: Optional[str] = None  # "ar" or "en" — defaults to profile preference


@api_router.post("/assessments/start")
async def start_assessment(payload: Optional[StartAssessmentRequest] = None, user: dict = Depends(get_current_user)):
    # State-machine prerequisite: candidate must have completed CV analysis
    await require_stage_at_least(
        user["id"], "cv_analyzed",
        "يجب رفع السيرة الذاتية وتحليلها قبل البدء بالتقييم",
    )
    # Check profile setup
    profile = await db.candidate_profiles.find_one({"user_id": user["id"]})
    if not profile:
        raise HTTPException(status_code=400, detail="أكمل إعداد الملف أولاً")

    # Resolve assessment language (user choice > profile default > Arabic)
    requested_lang = (payload.language if payload else None) or ""
    if requested_lang not in ("ar", "en"):
        # Fall back to first language code from profile (e.g. ["ar","en"] → "ar")
        plangs = profile.get("languages") or []
        requested_lang = plangs[0] if plangs and plangs[0] in ("ar", "en") else "ar"

    # Check existing in-progress
    existing = await db.assessment_sessions.find_one({
        "user_id": user["id"],
        "status": "in_progress",
    })
    if existing:
        existing.pop("_id", None)
        # Strip correct answers from questions
        for q in existing.get("questions", []):
            q.pop("correct_answer_index", None)
            q.pop("scoring_criteria", None)
            q.pop("expected_keywords", None)
        return existing

    # Check cooldown
    last_failed = await db.assessment_sessions.find_one(
        {"user_id": user["id"], "status": "completed", "passed": False},
        sort=[("ended_at", -1)],
    )
    if last_failed:
        cooldown_days = await get_config(db, "assessment.retry_cooldown_days", 30)
        ended = datetime.fromisoformat(last_failed["ended_at"].replace("Z", "+00:00"))
        if now_utc() - ended < timedelta(days=cooldown_days):
            next_at = (ended + timedelta(days=cooldown_days)).isoformat()
            raise HTTPException(status_code=429, detail=f"يمكنك إعادة المحاولة بعد {cooldown_days} يوم. الموعد التالي: {next_at}")

    # Generate questions via LLM
    spec_name = profile.get("specialization_name_ar", "عام")
    sub_spec = profile.get("sub_specialization_code", "")
    exp_level = profile.get("experience_level", "mid")
    years = profile.get("years_experience", 3)

    lang_label = "Arabic (ar)" if requested_lang == "ar" else "English (en)"
    prompt = f"""Generate the assessment.

SPECIALIZATION: {spec_name} ({sub_spec})
LEVEL: {exp_level}
YEARS_OF_EXPERIENCE: {years}
LANGUAGE: {lang_label}

CRITICAL: Every question text, every option, every scoring_criterion and competency MUST be written entirely in {lang_label}. Do NOT mix Arabic and English within the same question."""

    chat = LlmChat(
        api_key=EMERGENT_LLM_KEY,
        session_id=f"assess-{uuid.uuid4()}",
        system_message=ASSESSMENT_GEN_PROMPT,
    ).with_model("openai", "gpt-5.2")
    reply = await chat.send_message(UserMessage(text=prompt))
    text_reply = reply if isinstance(reply, str) else str(reply)
    start, end = text_reply.find("{"), text_reply.rfind("}")
    if start == -1 or end == -1:
        raise HTTPException(status_code=500, detail="فشل توليد الأسئلة")
    try:
        parsed = json.loads(text_reply[start:end + 1])
        questions = parsed.get("questions", [])
    except Exception:
        raise HTTPException(status_code=500, detail="رد AI غير صالح")
    if len(questions) < 5:
        raise HTTPException(status_code=500, detail="لم يتم توليد أسئلة كافية")

    # Language consistency post-validation — drop questions where script of
    # text doesn't match script of options/criteria. If too many drop, the
    # session is rejected so the user can retry.
    consistent = [q for q in questions if _question_language_consistent(q, requested_lang)]
    if len(consistent) < max(5, int(0.7 * len(questions))):
        raise HTTPException(
            status_code=503,
            detail=(
                "تم توليد أسئلة بلغة مختلطة. أعد المحاولة. "
                "Mixed-language questions were generated; please retry."
            ),
        )
    questions = consistent

    # Assign ids if missing
    for i, q in enumerate(questions):
        if "id" not in q:
            q["id"] = f"q{i+1}"
        q["weight"] = float(q.get("weight", 1.0))

    time_per_q = await get_config(db, "assessment.time_per_question_sec", 120)
    session_doc = {
        "id": str(uuid.uuid4()),
        "user_id": user["id"],
        "specialization_code": profile.get("specialization_code"),
        "experience_level": exp_level,
        "language": requested_lang,
        "questions": questions,
        "answers": [],
        "current_index": 0,
        "time_per_question_sec": time_per_q,
        "status": "in_progress",
        "started_at": now_utc().isoformat(),
    }
    await db.assessment_sessions.insert_one(session_doc)

    # Strip sensitive data before returning
    safe_questions = []
    for q in questions:
        sq = {k: v for k, v in q.items() if k not in ("correct_answer_index", "scoring_criteria", "expected_keywords")}
        safe_questions.append(sq)
    session_doc["questions"] = safe_questions
    session_doc.pop("_id", None)
    return session_doc


@api_router.get("/assessments/{session_id}")
async def get_assessment(session_id: str, user: dict = Depends(get_current_user)):
    s = await db.assessment_sessions.find_one({"id": session_id, "user_id": user["id"]}, {"_id": 0})
    if not s:
        raise HTTPException(status_code=404, detail="الجلسة غير موجودة")
    for q in s.get("questions", []):
        q.pop("correct_answer_index", None)
        q.pop("scoring_criteria", None)
        q.pop("expected_keywords", None)
    return s


@api_router.post("/assessments/{session_id}/answer")
async def submit_answer(session_id: str, payload: dict, user: dict = Depends(get_current_user)):
    s = await db.assessment_sessions.find_one({"id": session_id, "user_id": user["id"]})
    if not s:
        raise HTTPException(status_code=404, detail="الجلسة غير موجودة")
    if s["status"] != "in_progress":
        raise HTTPException(status_code=400, detail="الجلسة منتهية")

    qid = payload.get("question_id")
    answer = payload.get("answer", "")
    time_taken = int(payload.get("time_taken_sec", 0))
    anti_cheat = payload.get("anti_cheat_events", [])

    answer_doc = {
        "question_id": qid,
        "answer": answer,
        "time_taken_sec": time_taken,
        "anti_cheat_events": anti_cheat,
        "submitted_at": now_utc().isoformat(),
    }
    await db.assessment_sessions.update_one(
        {"id": session_id},
        {"$push": {"answers": answer_doc},
         "$inc": {"current_index": 1}},
    )
    return {"ok": True}


GRADE_PROMPT = """أنت مُصحّح تقييمات لمنصة CREW EVEREST.

سأعطيك أسئلة المرشّح وإجاباته. صحّح كل سؤال short_answer و scenario بدقة وحيادية (الـ MCQ تم تصحيحه آلياً).

أعد JSON فقط:
{
  "graded_answers": [
    {"question_id": "...", "score_0_100": <رقم>, "feedback": "تعليق قصير", "keywords_matched": <عدد>}
  ]
}

كن دقيقاً وعادلاً. اعتمد على معايير التقييم المرفقة."""


@api_router.post("/assessments/{session_id}/finalize")
async def finalize_assessment(session_id: str, user: dict = Depends(get_current_user)):
    s = await db.assessment_sessions.find_one({"id": session_id, "user_id": user["id"]})
    if not s:
        raise HTTPException(status_code=404, detail="الجلسة غير موجودة")
    if s["status"] != "in_progress":
        raise HTTPException(status_code=400, detail="الجلسة منتهية")

    questions = s["questions"]
    answers_by_qid = {a["question_id"]: a for a in s.get("answers", [])}

    # Grade MCQs automatically
    mcq_results = []
    to_grade_with_ai = []  # short_answer + scenario
    for q in questions:
        ans = answers_by_qid.get(q["id"])
        if not ans:
            # Unanswered = 0
            mcq_results.append({"question_id": q["id"], "type": q["type"], "score": 0, "weight": q.get("weight", 1.0), "competency": q.get("competency", "")})
            continue
        if q["type"] == "mcq":
            user_idx_raw = ans["answer"]
            try:
                user_idx = int(user_idx_raw)
            except Exception:
                user_idx = -1
            correct = q.get("correct_answer_index", -1)
            score = 100 if user_idx == correct else 0
            mcq_results.append({"question_id": q["id"], "type": "mcq", "score": score, "weight": q.get("weight", 1.0), "competency": q.get("competency", "")})
        else:
            to_grade_with_ai.append({
                "question_id": q["id"],
                "type": q["type"],
                "text": q["text"],
                "answer": ans["answer"],
                "criteria": q.get("scoring_criteria", []),
                "keywords": q.get("expected_keywords", []),
                "weight": q.get("weight", 1.0),
                "competency": q.get("competency", ""),
            })

    # Grade short_answer + scenario via LLM
    ai_results = []
    if to_grade_with_ai:
        grade_prompt = json.dumps({"items": to_grade_with_ai}, ensure_ascii=False)[:6000]
        chat = LlmChat(
            api_key=EMERGENT_LLM_KEY,
            session_id=f"grade-{uuid.uuid4()}",
            system_message=GRADE_PROMPT,
        ).with_model("openai", "gpt-5.2")
        reply = await chat.send_message(UserMessage(text=grade_prompt))
        text_reply = reply if isinstance(reply, str) else str(reply)
        gs, ge = text_reply.find("{"), text_reply.rfind("}")
        graded = []
        if gs != -1 and ge != -1:
            try:
                graded = json.loads(text_reply[gs:ge + 1]).get("graded_answers", [])
            except Exception:
                pass
        graded_by_qid = {g["question_id"]: g for g in graded}
        for q_info in to_grade_with_ai:
            g = graded_by_qid.get(q_info["question_id"], {"score_0_100": 50, "feedback": "تعذّر التقييم — درجة افتراضية"})
            ai_results.append({
                "question_id": q_info["question_id"], "type": q_info["type"],
                "score": float(g.get("score_0_100", 0)), "weight": q_info["weight"],
                "competency": q_info["competency"], "feedback": g.get("feedback", ""),
            })

    all_results = mcq_results + ai_results
    # Compute weighted score
    total_weight = sum(r["weight"] for r in all_results) or 1
    weighted_sum = sum(r["score"] * r["weight"] for r in all_results)
    final_score = round(weighted_sum / total_weight, 2)

    # Breakdown by competency
    comp_map: dict = {}
    for r in all_results:
        c = r["competency"] or "عام"
        comp_map.setdefault(c, []).append(r["score"])
    breakdown = {c: round(sum(v) / len(v), 1) for c, v in comp_map.items()}

    passing = await get_config(db, "assessment.passing_score", 70)
    passed = final_score >= passing

    update = {
        "status": "completed",
        "ended_at": now_utc().isoformat(),
        "final_score": final_score,
        "breakdown_by_competency": breakdown,
        "results": all_results,
        "passed": passed,
    }
    await db.assessment_sessions.update_one({"id": session_id}, {"$set": update})

    # Update verification (state machine: forward-only)
    if passed:
        await advance_stage(user["id"], "assessment_completed")
    await _log_audit(user["id"], user["role"], "assessment_completed", "assessment_session", session_id, {"score": final_score, "passed": passed})
    return {"final_score": final_score, "passed": passed, "passing_threshold": passing, "breakdown": breakdown, "results": all_results}


@api_router.get("/assessments/mine")
async def my_assessments(user: dict = Depends(get_current_user)):
    sessions = await db.assessment_sessions.find(
        {"user_id": user["id"]},
        {"_id": 0, "questions": 0, "answers": 0, "results": 0},
    ).sort("started_at", -1).to_list(20)
    return sessions


# -------------------- Employer & Training Provider Verification (Scaffold) --------------------
import re as _re
from urllib.parse import urlparse as _urlparse


def _extract_domain(value: str) -> Optional[str]:
    if not value:
        return None
    value = value.strip().lower()
    if "@" in value:
        return value.split("@", 1)[1]
    try:
        if not value.startswith("http"):
            value = "https://" + value
        host = _urlparse(value).netloc
        return host.replace("www.", "")
    except Exception:
        return None


async def verify_corporate_signals(target_type: str, corporate_email: str, website_url: str) -> dict:
    """Returns verification signals + auto-decision (high/low/needs-review)."""
    blacklist_key = f"{target_type}.email_blacklist"
    require_match_key = f"{target_type}.require_domain_match"
    threshold_key = f"{target_type}.auto_approve_threshold"

    blacklist = await get_config(db, blacklist_key, [])
    require_match = await get_config(db, require_match_key, True)
    threshold = float(await get_config(db, threshold_key, 0.8))

    email_domain = _extract_domain(corporate_email)
    website_domain = _extract_domain(website_url)

    signals = {
        "email_domain": email_domain,
        "website_domain": website_domain,
        "email_in_blacklist": email_domain in (blacklist or []) if email_domain else True,
        "domain_match": bool(email_domain and website_domain and (email_domain == website_domain or email_domain.endswith("." + website_domain) or website_domain.endswith("." + email_domain))),
        "website_valid_url": bool(website_domain and _re.match(r"^[a-z0-9\-]+\.[a-z\.]+$", website_domain)),
    }

    # Compute confidence
    score = 0.0
    if not signals["email_in_blacklist"]:
        score += 0.4
    if signals["domain_match"]:
        score += 0.4
    if signals["website_valid_url"]:
        score += 0.2
    signals["confidence"] = round(score, 2)

    # Decision
    if signals["email_in_blacklist"]:
        decision = "rejected_email_blacklist"
    elif require_match and not signals["domain_match"]:
        decision = "manual_review"
    elif score >= threshold:
        decision = "auto_verified"
    else:
        decision = "manual_review"
    signals["auto_decision"] = decision
    signals["threshold"] = threshold
    return signals


@api_router.post("/employers/register-stub")
async def register_employer_stub(payload: dict, user: dict = Depends(get_current_user)):
    """Scaffolded endpoint — used by admin tools / API tests. Full UI in later sprint."""
    company_name = payload.get("company_name", "").strip()
    corp_email = payload.get("corporate_email", "").strip().lower()
    website = payload.get("company_website", "").strip()
    if not (company_name and corp_email and website):
        raise HTTPException(status_code=400, detail="حقول مطلوبة ناقصة")

    signals = await verify_corporate_signals("employer", corp_email, website)
    auto = signals["auto_decision"]
    status_val = "auto_verified" if auto == "auto_verified" else ("rejected" if auto.startswith("rejected") else "manual_review_pending")

    doc = {
        "id": str(uuid.uuid4()),
        "user_id": user["id"],
        "company_name": company_name,
        "corporate_email": corp_email,
        "company_website": website,
        "verification_status": status_val,
        "verification_signals": signals,
        "created_at": now_utc().isoformat(),
    }
    await db.employer_profiles.insert_one(doc)
    await _log_audit(user["id"], user["role"], "employer_registered", "employer_profile", doc["id"], {"status": status_val})
    doc.pop("_id", None)
    return doc


@api_router.post("/training-providers/register-stub")
async def register_tp_stub(payload: dict, user: dict = Depends(get_current_user)):
    provider_name = payload.get("provider_name", "").strip()
    corp_email = payload.get("corporate_email", "").strip().lower()
    website = payload.get("provider_website", "").strip()
    if not (provider_name and corp_email and website):
        raise HTTPException(status_code=400, detail="حقول مطلوبة ناقصة")

    signals = await verify_corporate_signals("training_provider", corp_email, website)
    auto = signals["auto_decision"]
    status_val = "auto_verified" if auto == "auto_verified" else ("rejected" if auto.startswith("rejected") else "manual_review_pending")

    doc = {
        "id": str(uuid.uuid4()),
        "user_id": user["id"],
        "provider_name": provider_name,
        "corporate_email": corp_email,
        "provider_website": website,
        "verification_status": status_val,
        "verification_signals": signals,
        "created_at": now_utc().isoformat(),
    }
    await db.training_provider_profiles.insert_one(doc)
    doc.pop("_id", None)
    return doc


@api_router.get("/admin/corp-verifications")
async def admin_list_corp_verifications(target_type: str = "employer", verification_status: Optional[str] = None, user: dict = Depends(require_role("admin"))):
    collection = db.employer_profiles if target_type == "employer" else db.training_provider_profiles
    q = {}
    if verification_status:
        q["verification_status"] = verification_status
    items = await collection.find(q, {"_id": 0}).to_list(200)
    return items


@api_router.post("/admin/corp-verifications/{target_type}/{doc_id}/decide")
async def admin_decide_corp_verification(target_type: str, doc_id: str, payload: dict, user: dict = Depends(require_role("admin"))):
    decision = payload.get("decision")  # approve | reject
    notes = payload.get("notes", "")
    if decision not in ("approve", "reject"):
        raise HTTPException(status_code=400, detail="قرار غير صحيح")
    collection = db.employer_profiles if target_type == "employer" else db.training_provider_profiles
    new_status = "manual_approved" if decision == "approve" else "rejected"
    res = await collection.update_one({"id": doc_id}, {"$set": {
        "verification_status": new_status,
        "admin_id": user["id"],
        "admin_notes": notes,
        "decided_at": now_utc().isoformat(),
    }})
    if res.matched_count == 0:
        raise HTTPException(status_code=404, detail="غير موجود")
    await _log_audit(user["id"], "admin", f"corp_verification_{decision}", target_type, doc_id, {"notes": notes})
    return {"ok": True, "new_status": new_status}


# -------------------- CYCLE 3: Interview Booking + AI Analysis + CRS + Verified Resume --------------------

class BookInterviewRequest(BaseModel):
    expert_id: str
    scheduled_at: str  # ISO datetime
    duration_min: int = 60
    language: str = "ar"


@api_router.post("/verification/book-interview")
async def book_verification_interview(payload: BookInterviewRequest, user: dict = Depends(get_current_user)):
    # State-machine prerequisite
    await require_stage_at_least(user["id"], "assessment_completed",
                                 "يجب اجتياز التقييم قبل حجز المقابلة")
    # Ensure assessment passed
    last = await db.assessment_sessions.find_one({"user_id": user["id"], "status": "completed", "passed": True})
    if not last:
        raise HTTPException(status_code=400, detail="يجب اجتياز التقييم أولاً")
    expert = await db.experts.find_one({"id": payload.expert_id}, {"_id": 0})
    if not expert:
        raise HTTPException(status_code=404, detail="الخبير غير موجود")

    booking = {
        "id": str(uuid.uuid4()),
        "candidate_id": user["id"],
        "candidate_name": user["name"],
        "expert_id": expert["id"],
        "expert_name": expert["name"],
        "scheduled_at": payload.scheduled_at,
        "duration_min": payload.duration_min,
        "language": payload.language,
        "status": "scheduled",
        "created_at": now_utc().isoformat(),
    }
    await db.interview_bookings.insert_one(booking)
    await advance_stage(user["id"], "interview_scheduled")
    await _log_audit(user["id"], user["role"], "interview_booked", "booking", booking["id"], {"expert_id": expert["id"]})
    booking.pop("_id", None)
    return booking


@api_router.get("/verification/my-booking")
async def my_booking(user: dict = Depends(get_current_user)):
    b = await db.interview_bookings.find_one({"candidate_id": user["id"]}, {"_id": 0}, sort=[("created_at", -1)])
    return b or {}


@api_router.post("/verification/mark-recording-complete")
async def mark_recording_complete(payload: dict, user: dict = Depends(get_current_user)):
    booking_id = payload.get("booking_id")
    video_id = payload.get("video_id")  # from interview_videos
    if not booking_id:
        raise HTTPException(status_code=400, detail="معرّف الحجز مطلوب")
    # Verify the booking belongs to the user
    booking = await db.interview_bookings.find_one({"id": booking_id, "candidate_id": user["id"]})
    if not booking:
        raise HTTPException(status_code=404, detail="الحجز غير موجود")
    # Require an actual interview video to be uploaded for this user before
    # advancing — prevents "skipping" the interview by sending a fake id.
    video_count = await db.interview_videos.count_documents({"candidate_id": user["id"]})
    if video_count == 0:
        raise HTTPException(
            status_code=400,
            detail="يجب رفع فيديو مقابلة واحد على الأقل قبل الإقرار باكتمال التسجيل",
        )
    await db.interview_bookings.update_one({"id": booking_id, "candidate_id": user["id"]}, {"$set": {
        "status": "recorded",
        "video_id": video_id,
        "recorded_at": now_utc().isoformat(),
    }})
    await advance_stage(user["id"], "interview_completed")
    return {"ok": True}


AI_INTERVIEW_ANALYSIS_PROMPT = """أنت محلل مقابلات AI لمنصة CREW EVEREST.

سأعطيك:
1. ملخص بروفايل المرشح (تخصص + خبرة + مهارات CV)
2. نتيجة تقييم AI الذي اجتازه (score + breakdown)
3. متادتا المقابلة (مدة، عدد فيديوهات الإجابات، عناوينها)

قواعد التقييم:
- إذا كانت بيانات المقابلة مفصّلة (فيديوهات متعددة) قيّم بناءً عليها مباشرة
- إذا كانت بيانات المقابلة محدودة، اعتمد على CV + التقييم الذكي كمؤشرات بديلة
- اجعل التقييم متناسقاً مع نتيجة التقييم الذكي (الفارق لا يتجاوز ±15 نقطة)
- لا تخفض النقاط بقسوة بسبب نقص المتادتا — افترض حسن النية في غياب الدليل المعاكس

أعد JSON فقط:
{
  "content_score": <0-100>,
  "communication_score": <0-100>,
  "technical_score": <0-100>,
  "leadership_score": <0-100>,
  "problem_solving_score": <0-100>,
  "consistency_score": <0-100>,
  "overall_ai_score": <0-100>,
  "strengths": ["...", "..."],
  "red_flags": ["..."],
  "summary": "ملخص قصير عن أداء المرشح"
}"""


@api_router.post("/verification/process")
async def process_full_verification(user: dict = Depends(get_current_user)):
    """One-shot: simulates expert evaluation + AI interview analysis + computes CRS + generates Verified Resume.
    For MVP demo — production would have separate expert UI."""

    # State-machine prerequisite
    await require_stage_at_least(user["id"], "interview_completed",
                                 "يجب إكمال تسجيل المقابلة قبل المعالجة النهائية")

    # Gather context
    profile = await db.candidate_profiles.find_one({"user_id": user["id"]})
    cv_profile = await db.cv_profiles.find_one({"user_id": user["id"]})
    assess = await db.assessment_sessions.find_one(
        {"user_id": user["id"], "status": "completed", "passed": True},
        sort=[("ended_at", -1)],
    )
    booking = await db.interview_bookings.find_one({"candidate_id": user["id"]}, sort=[("created_at", -1)])
    videos = await db.interview_videos.find({"candidate_id": user["id"]}, {"_id": 0}).to_list(20)

    if not (profile and cv_profile and assess and booking):
        raise HTTPException(status_code=400, detail="يجب إكمال CV + التقييم + حجز مقابلة + تسجيل قبل المعالجة")

    # Build context for AI
    cv_a = cv_profile.get("analysis", {})
    ctx = {
        "candidate_name": user["name"],
        "specialization": profile.get("specialization_name_ar"),
        "experience_level": profile.get("experience_level"),
        "years_experience": profile.get("years_experience"),
        "cv_skills": cv_a.get("skills", []),
        "cv_overall": cv_a.get("overall_score"),
        "cv_consistency": cv_a.get("consistency_check", {}).get("score"),
        "assessment_final": assess.get("final_score"),
        "assessment_breakdown": assess.get("breakdown_by_competency", {}),
        "interview_duration_min": booking.get("duration_min", 60),
        "interview_language": booking.get("language", "ar"),
        "video_count": len(videos),
        "video_titles": [v.get("prompt_title", "") for v in videos],
    }

    chat = LlmChat(
        api_key=EMERGENT_LLM_KEY,
        session_id=f"verify-{uuid.uuid4()}",
        system_message=AI_INTERVIEW_ANALYSIS_PROMPT,
    ).with_model("openai", "gpt-5.2")
    reply = await chat.send_message(UserMessage(text=json.dumps(ctx, ensure_ascii=False)))
    text = reply if isinstance(reply, str) else str(reply)
    s, e = text.find("{"), text.rfind("}")
    if s == -1 or e == -1:
        raise HTTPException(status_code=500, detail="فشل تحليل المقابلة")
    try:
        ai_analysis = json.loads(text[s:e + 1])
    except Exception:
        raise HTTPException(status_code=500, detail="رد AI غير صالح")

    ai_score = float(ai_analysis.get("overall_ai_score", 0))
    assessment_score = float(assess.get("final_score", 0))
    # Simulated expert eval = weighted avg of AI + CV + Assessment (for demo)
    expert_score = round((ai_score * 0.4 + assessment_score * 0.3 + float(cv_a.get("overall_score", 0)) * 0.3), 1)

    # Save expert evaluation
    expert_eval = {
        "id": str(uuid.uuid4()),
        "candidate_id": user["id"],
        "booking_id": booking["id"],
        "overall_score": expert_score,
        "decision": "pass" if expert_score >= 70 else "needs_development" if expert_score >= 50 else "fail",
        "scores": {
            "content": ai_analysis.get("content_score"),
            "communication": ai_analysis.get("communication_score"),
            "technical": ai_analysis.get("technical_score"),
            "leadership": ai_analysis.get("leadership_score"),
            "problem_solving": ai_analysis.get("problem_solving_score"),
        },
        "notes": "تم احتساب التقييم بطريقة مختصرة لأغراض النموذج الأولي (Demo Mode).",
        "created_at": now_utc().isoformat(),
        "demo_simulated": True,
    }
    await db.expert_evaluations.insert_one(expert_eval)

    # Save AI analysis
    ai_doc = {
        "id": str(uuid.uuid4()),
        "candidate_id": user["id"],
        "booking_id": booking["id"],
        **ai_analysis,
        "created_at": now_utc().isoformat(),
    }
    await db.interview_ai_analyses.insert_one(ai_doc)

    # Compute CRS
    crs = await calculate_crs(db, expert_score, ai_score, assessment_score)
    crs_doc = {
        "id": str(uuid.uuid4()),
        "user_id": user["id"],
        "booking_id": booking["id"],
        **crs,
        "computed_at": now_utc().isoformat(),
    }
    await db.career_readiness_scores.insert_one(crs_doc)

    # Generate verification ID + Verified Resume record (if passed)
    decision = crs["decision"]
    verification_id_code = None
    if decision == "passed":
        # Format: CE-YYYY-XXXX-YYYY
        suffix = secrets.token_hex(4).upper()
        verification_id_code = f"CE-{now_utc().year}-{suffix[:4]}-{suffix[4:]}"
        # Build a fresh verification token for QR
        verify_token = secrets.token_urlsafe(16)
        validity_months = await get_config(db, "verified_resume.validity_months", 12)
        expires_at = (now_utc() + timedelta(days=validity_months * 30)).isoformat()
        resume_doc = {
            "id": str(uuid.uuid4()),
            "user_id": user["id"],
            "verification_id_code": verification_id_code,
            "verification_token": verify_token,
            "crs_score": crs["final_score"],
            "issued_at": now_utc().isoformat(),
            "expires_at": expires_at,
            "revoked": False,
        }
        await db.verified_resumes.insert_one(resume_doc)
        # Update cv_profiles verification_token to match (for QR endpoint)
        await db.cv_profiles.update_one({"user_id": user["id"]}, {"$set": {"verification_token": verify_token}})

    # Advance verification to terminal state (state machine: forward-only)
    final_stage = "verified" if decision == "passed" else ("needs_development" if decision == "needs_development" else "failed")
    advanced = await advance_stage(user["id"], final_stage)
    if advanced:
        await db.verifications.update_one(
            {"user_id": user["id"]}, {"$set": {"final_decision": decision}}
        )
    await _log_audit(user["id"], user["role"], "verification_processed", "user", user["id"], {"crs": crs["final_score"], "decision": decision, "code": verification_id_code})

    return {
        "decision": decision,
        "career_readiness_score": crs,
        "ai_analysis": ai_analysis,
        "expert_evaluation": {"overall_score": expert_score, "scores": expert_eval["scores"], "demo_simulated": True},
        "verification_id_code": verification_id_code,
        "final_stage": final_stage,
    }


@api_router.get("/verification/my-result")
async def my_verification_result(user: dict = Depends(get_current_user)):
    crs = await db.career_readiness_scores.find_one({"user_id": user["id"]}, {"_id": 0}, sort=[("computed_at", -1)])
    resume = await db.verified_resumes.find_one({"user_id": user["id"]}, {"_id": 0}, sort=[("issued_at", -1)])
    ai = await db.interview_ai_analyses.find_one({"candidate_id": user["id"]}, {"_id": 0}, sort=[("created_at", -1)])
    expert = await db.expert_evaluations.find_one({"candidate_id": user["id"]}, {"_id": 0}, sort=[("created_at", -1)])
    verif = await db.verifications.find_one({"user_id": user["id"]}, {"_id": 0})
    return {
        "crs": crs,
        "verified_resume": resume,
        "ai_analysis": ai,
        "expert_evaluation": expert,
        "verification": verif,
    }


@api_router.get("/verification/verified-resume-html", response_class=HTMLResponse)
async def verified_resume_html(user: dict = Depends(get_current_user), request: Request = None):
    resume = await db.verified_resumes.find_one({"user_id": user["id"], "revoked": False}, sort=[("issued_at", -1)])
    if not resume:
        raise HTTPException(status_code=404, detail="لا يوجد ملف موثّق")
    profile = await db.candidate_profiles.find_one({"user_id": user["id"]})
    cv = await db.cv_profiles.find_one({"user_id": user["id"]})
    crs = await db.career_readiness_scores.find_one({"user_id": user["id"]}, sort=[("computed_at", -1)])
    skills = (cv or {}).get("analysis", {}).get("skills", [])[:12]

    # Generate QR pointing at the public verify page (frontend URL)
    base = os.environ.get("PUBLIC_BASE_URL") or (str(request.base_url).rstrip("/") if request else "")
    verify_url = f"{base}/verify/{resume['verification_token']}"
    img = qrcode.make(verify_url)
    buf = io.BytesIO()
    img.save(buf, format="PNG")
    qr_b64 = base64.b64encode(buf.getvalue()).decode("utf-8")

    skills_html = "".join([f'<span class="skill">{s}</span>' for s in skills])
    html = f"""<!doctype html><html lang="ar" dir="rtl"><head><meta charset="utf-8">
<title>Verified Resume — {user['name']}</title>
<style>
@import url('https://fonts.googleapis.com/css2?family=Tajawal:wght@400;700;900&display=swap');
*{{box-sizing:border-box;font-family:'Tajawal',sans-serif;margin:0;padding:0}}
body{{background:#f8fafc;padding:40px 20px}}
.card{{max-width:780px;margin:0 auto;background:#fff;border-radius:24px;overflow:hidden;box-shadow:0 20px 60px rgba(15,23,42,0.08)}}
.header{{background:linear-gradient(135deg,#0f172a 0%,#1e3a8a 100%);color:#fff;padding:40px 36px;position:relative}}
.brand{{display:flex;align-items:center;gap:12px;margin-bottom:24px}}
.brand-logo{{width:44px;height:44px;border-radius:12px;background:linear-gradient(135deg,#22d3ee,#2563eb);display:flex;align-items:center;justify-content:center;font-weight:900;font-size:20px}}
.brand-text{{font-weight:900;font-size:18px;letter-spacing:2px}}
.brand-tag{{font-size:10px;color:#67e8f9;letter-spacing:3px;font-weight:700}}
.crs{{display:flex;align-items:center;gap:24px}}
.crs-score{{font-size:80px;font-weight:900;background:linear-gradient(135deg,#22d3ee,#3b82f6);-webkit-background-clip:text;-webkit-text-fill-color:transparent;line-height:1}}
.crs-meta{{font-size:12px;color:#67e8f9;letter-spacing:1px;margin-top:8px}}
.name{{font-size:32px;font-weight:900;margin-top:4px}}
.subtitle{{color:#cbd5e1;font-size:14px;margin-top:4px}}
.body{{padding:36px;display:grid;grid-template-columns:1fr 200px;gap:32px}}
.section{{margin-bottom:24px}}
.section-title{{font-size:11px;color:#64748b;font-weight:900;letter-spacing:2px;margin-bottom:10px}}
.skill{{display:inline-block;background:linear-gradient(135deg,#ecfeff,#dbeafe);color:#1e40af;padding:6px 12px;border-radius:999px;font-size:12px;font-weight:700;margin:0 4px 6px 0;border:1px solid #bae6fd}}
.breakdown{{background:#f8fafc;border-radius:12px;padding:16px}}
.bd-row{{display:flex;justify-content:space-between;font-size:13px;padding:6px 0;color:#475569}}
.bd-row strong{{color:#0f172a}}
.qr-section{{text-align:center;border-right:2px solid #e2e8f0;padding-right:24px}}
.qr-section img{{width:160px;height:160px;border-radius:8px;border:2px solid #e2e8f0}}
.vid{{font-family:monospace;background:#0f172a;color:#67e8f9;padding:6px 10px;border-radius:6px;font-size:11px;display:inline-block;margin-top:8px;letter-spacing:1px}}
.footer{{background:#f1f5f9;padding:16px 36px;font-size:11px;color:#64748b;display:flex;justify-content:space-between}}
.badge{{display:inline-flex;align-items:center;gap:6px;background:#10b981;color:#fff;padding:6px 14px;border-radius:999px;font-size:11px;font-weight:900;letter-spacing:1px}}
@media print{{body{{background:#fff;padding:0}}.card{{box-shadow:none}}}}
</style></head><body>
<div class="card">
  <div class="header">
    <div class="brand">
      <div class="brand-logo">C</div>
      <div><div class="brand-text">CREW EVEREST</div><div class="brand-tag">AI TALENT INTELLIGENCE</div></div>
    </div>
    <div class="crs">
      <div>
        <div class="crs-score">{int(resume['crs_score'])}</div>
        <div class="crs-meta">CAREER READINESS SCORE / 100</div>
      </div>
      <div style="flex:1">
        <div class="name">{user['name']}</div>
        <div class="subtitle">{(profile or {}).get('specialization_name_ar','')} · {(profile or {}).get('years_experience',0)} سنوات خبرة</div>
        <div style="margin-top:14px"><span class="badge">✓ VERIFIED</span></div>
      </div>
    </div>
  </div>
  <div class="body">
    <div>
      <div class="section">
        <div class="section-title">المهارات الموثّقة</div>
        <div>{skills_html}</div>
      </div>
      <div class="section">
        <div class="section-title">تفصيل التقييم</div>
        <div class="breakdown">
          <div class="bd-row"><span>تقييم الخبير (50%)</span><strong>{crs['breakdown']['expert']['score']} → {crs['breakdown']['expert']['contribution']}</strong></div>
          <div class="bd-row"><span>تحليل AI للمقابلة (30%)</span><strong>{crs['breakdown']['ai_video']['score']} → {crs['breakdown']['ai_video']['contribution']}</strong></div>
          <div class="bd-row"><span>التقييم الذكي (20%)</span><strong>{crs['breakdown']['assessment']['score']} → {crs['breakdown']['assessment']['contribution']}</strong></div>
        </div>
      </div>
    </div>
    <div class="qr-section">
      <img src="data:image/png;base64,{qr_b64}" alt="Verify QR">
      <div class="vid">{resume['verification_id_code']}</div>
      <div style="margin-top:8px;font-size:10px;color:#64748b">امسح للتحقق</div>
    </div>
  </div>
  <div class="footer">
    <span>صادر في: {resume['issued_at'][:10]}</span>
    <span>صالح حتى: {resume['expires_at'][:10]}</span>
    <span>CREW EVEREST · بنية الثقة للمواهب</span>
  </div>
</div>
</body></html>"""
    return HTMLResponse(content=html)


@api_router.get("/admin/audit-logs")
async def admin_audit_logs(limit: int = 100, user: dict = Depends(require_role("admin"))):
    logs = await db.audit_logs.find({}, {"_id": 0}).sort("timestamp", -1).to_list(limit)
    return logs


@api_router.get("/admin/stats")
async def admin_stats(user: dict = Depends(require_role("admin"))):
    return {
        "users_total": await db.users.count_documents({}),
        "candidates": await db.users.count_documents({"role": "candidate"}),
        "experts": await db.users.count_documents({"role": "recruitment_expert"}),
        "verifications_in_progress": await db.verifications.count_documents({"current_stage": {"$nin": ["verified", "failed"]}}),
        "verifications_passed": await db.verifications.count_documents({"current_stage": "verified"}),
        "pending_exceptions": await db.exception_requests.count_documents({"status": "pending"}),
        "pending_corp_verifications": (
            await db.employer_profiles.count_documents({"verification_status": "manual_review_pending"})
            + await db.training_provider_profiles.count_documents({"verification_status": "manual_review_pending"})
        ),
        "assessments_completed": await db.assessment_sessions.count_documents({"status": "completed"}),
        "verified_resumes_issued": await db.verified_resumes.count_documents({"revoked": False}),
    }


# -------------------- Subscriptions (Mock B2B) --------------------
SUBSCRIPTION_PLANS = [
    {"id": "starter", "name": "Starter", "name_ar": "البداية", "price_sar": 999, "candidates_limit": 50, "videos_limit": 20, "features": ["تصفح 50 مرشّح موثّق", "مشاهدة 20 فيديو/شهر", "بحث أساسي"]},
    {"id": "pro", "name": "Pro", "name_ar": "احترافي", "price_sar": 2499, "candidates_limit": -1, "videos_limit": -1, "features": ["مرشحون غير محدودين", "فيديوهات غير محدودة", "بحث AI متقدم", "تنبيهات مرشحين جدد"]},
    {"id": "enterprise", "name": "Enterprise", "name_ar": "المؤسسات", "price_sar": 4999, "candidates_limit": -1, "videos_limit": -1, "features": ["كل ميزات Pro", "وصول API", "خبراء حصريون", "مدير حساب مخصص"]},
]


@api_router.get("/subscriptions/plans")
async def list_plans():
    return SUBSCRIPTION_PLANS


@api_router.get("/subscriptions/me")
async def my_subscription(user: dict = Depends(get_current_user)):
    sub = await db.subscriptions.find_one({"user_id": user["id"], "active": True}, {"_id": 0})
    return sub or {"active": False}


@api_router.post("/subscriptions/subscribe")
async def subscribe(payload: dict, user: dict = Depends(get_current_user)):
    plan_id = payload.get("plan_id")
    plan = next((p for p in SUBSCRIPTION_PLANS if p["id"] == plan_id), None)
    if not plan:
        raise HTTPException(status_code=400, detail="خطة غير صالحة")
    if user["role"] not in ("recruiter", "admin"):
        raise HTTPException(status_code=403, detail="الاشتراك للشركات فقط (Recruiter)")
    # Mock: instantly activate for 30 days
    await db.subscriptions.update_many({"user_id": user["id"]}, {"$set": {"active": False}})
    sub_doc = {
        "id": str(uuid.uuid4()),
        "user_id": user["id"],
        "plan_id": plan["id"],
        "plan_name": plan["name"],
        "plan_name_ar": plan["name_ar"],
        "price_sar": plan["price_sar"],
        "active": True,
        "mock": True,
        "created_at": now_utc().isoformat(),
        "expires_at": (now_utc() + timedelta(days=30)).isoformat(),
    }
    await db.subscriptions.insert_one(sub_doc)
    sub_doc.pop("_id", None)
    return sub_doc


async def require_active_subscription(user: dict = Depends(get_current_user)) -> dict:
    if user["role"] == "admin":
        return user
    if user["role"] != "recruiter":
        raise HTTPException(status_code=403, detail="هذه الميزة متاحة للشركات فقط")
    sub = await db.subscriptions.find_one({"user_id": user["id"], "active": True})
    if not sub:
        raise HTTPException(status_code=402, detail="تحتاج اشتراك نشط لمشاهدة المرشحين")
    return user


# -------------------- Interview Videos --------------------
INTERVIEW_PROMPTS_DEFAULT = [
    {"id": "intro", "title": "التعريف بالنفس", "prompt": "قدّم نفسك خلال دقيقة: من أنت، خبرتك، وما الذي يميزك؟", "duration_sec": 60},
    {"id": "strength", "title": "أبرز إنجاز مهني", "prompt": "اذكر أبرز إنجاز حققته في عملك وكيف أثّر على فريقك أو شركتك.", "duration_sec": 90},
    {"id": "challenge", "title": "تحدي تقني", "prompt": "اشرح تحدياً تقنياً واجهته وكيف قمت بحله. ما الذي تعلمته منه؟", "duration_sec": 120},
    {"id": "goals", "title": "الأهداف المستقبلية", "prompt": "ما هي خططك المهنية في السنوات الثلاث القادمة؟", "duration_sec": 60},
    {"id": "teamwork", "title": "العمل ضمن فريق", "prompt": "صف موقفاً عملت فيه ضمن فريق متعدد الثقافات وكيف ساهمت في نجاحه.", "duration_sec": 90},
]


@api_router.get("/interviews/prompts")
async def get_interview_prompts(user: dict = Depends(get_current_user)):
    """Returns interview prompts. Personalized based on CV skill_gaps if available."""
    prompts = list(INTERVIEW_PROMPTS_DEFAULT)
    profile = await db.cv_profiles.find_one({"user_id": user["id"]}, {"_id": 0})
    if profile and profile.get("analysis", {}).get("skill_gaps"):
        for gap in profile["analysis"]["skill_gaps"][:2]:
            prompts.append({
                "id": f"gap_{gap['skill'].lower().replace(' ', '_')[:20]}",
                "title": f"خبرتك في {gap['skill']}",
                "prompt": f"بناءً على تحليل سيرتك الذاتية، تحدث عن خبرتك أو خطتك لتطوير مهارة {gap['skill']}.",
                "duration_sec": 90,
                "personalized": True,
            })
    return prompts


@api_router.post("/interviews/upload")
async def upload_interview_video(
    file: UploadFile = File(...),
    prompt_id: str = "intro",
    prompt_title: str = "",
    prompt_text: str = "",
    duration_sec: int = 0,
    user: dict = Depends(get_current_user),
):
    content = await file.read()
    if len(content) > 100 * 1024 * 1024:
        raise HTTPException(status_code=400, detail="حجم الفيديو أكبر من 100MB")
    if len(content) < 1024:
        raise HTTPException(status_code=400, detail="ملف الفيديو فارغ أو صغير جداً")
    content_type = file.content_type or "video/webm"
    try:
        s3_key = upload_video(content, user["id"], content_type)
    except Exception as e:
        logger.error(f"S3 upload error: {e}")
        raise HTTPException(status_code=500, detail="فشل رفع الفيديو إلى التخزين")
    doc = {
        "id": str(uuid.uuid4()),
        "candidate_id": user["id"],
        "candidate_name": user["name"],
        "prompt_id": prompt_id,
        "prompt_title": prompt_title or prompt_id,
        "prompt_text": prompt_text,
        "duration_sec": int(duration_sec or 0),
        "s3_key": s3_key,
        "size_bytes": len(content),
        "content_type": content_type,
        "status": "published",
        "created_at": now_utc().isoformat(),
    }
    await db.interview_videos.insert_one(doc)
    doc.pop("_id", None)
    return doc


@api_router.get("/interviews/mine")
async def list_my_interviews(user: dict = Depends(get_current_user)):
    items = await db.interview_videos.find({"candidate_id": user["id"]}, {"_id": 0}).sort("created_at", -1).to_list(100)
    return items


@api_router.get("/interviews/{video_id}/stream")
async def stream_interview(video_id: str, user: dict = Depends(get_current_user)):
    video = await db.interview_videos.find_one({"id": video_id}, {"_id": 0})
    if not video:
        raise HTTPException(status_code=404, detail="الفيديو غير موجود")
    # Authorization: owner OR admin OR active-subscribed recruiter
    if user["id"] != video["candidate_id"] and user["role"] != "admin":
        if user["role"] != "recruiter":
            raise HTTPException(status_code=403, detail="لا تملك صلاحية مشاهدة هذا الفيديو")
        sub = await db.subscriptions.find_one({"user_id": user["id"], "active": True})
        if not sub:
            raise HTTPException(status_code=402, detail="تحتاج اشتراك نشط لمشاهدة الفيديوهات")
    url = presigned_get_url(video["s3_key"], expires_in=3600)
    return {"video_url": url, "expires_in": 3600, "video": video}


@api_router.delete("/interviews/{video_id}")
async def delete_interview(video_id: str, user: dict = Depends(get_current_user)):
    video = await db.interview_videos.find_one({"id": video_id})
    if not video:
        raise HTTPException(status_code=404, detail="الفيديو غير موجود")
    if video["candidate_id"] != user["id"] and user["role"] != "admin":
        raise HTTPException(status_code=403, detail="غير مصرح")
    delete_video(video["s3_key"])
    await db.interview_videos.delete_one({"id": video_id})
    return {"ok": True}


# -------------------- Recruiter Dashboard --------------------
@api_router.get("/recruiter/candidates")
async def recruiter_candidates(q: Optional[str] = None, user: dict = Depends(require_active_subscription)):
    # Match candidates who have a CV profile AND at least one video
    pipeline = [
        {"$match": {"role": "candidate"}},
        {"$lookup": {"from": "cv_profiles", "localField": "id", "foreignField": "user_id", "as": "profile"}},
        {"$lookup": {"from": "interview_videos", "localField": "id", "foreignField": "candidate_id", "as": "videos"}},
        {"$lookup": {"from": "verified_resumes", "localField": "id", "foreignField": "user_id", "as": "resume"}},
        {"$match": {"profile.0": {"$exists": True}}},
        {"$project": {
            "_id": 0,
            "id": 1,
            "name": 1,
            "email": 1,
            "profile": {"$arrayElemAt": ["$profile", 0]},
            "videos_count": {"$size": "$videos"},
            "resume": {"$arrayElemAt": ["$resume", 0]},
        }},
    ]
    rows = await db.users.aggregate(pipeline).to_list(200)
    # Optional filter by skill query
    if q:
        ql = q.lower()
        rows = [
            r for r in rows
            if ql in (r.get("name", "") + " " + r.get("email", "") + " " + " ".join(r.get("profile", {}).get("analysis", {}).get("skills", []))).lower()
        ]
    # Clean & shape — only mark is_verified=true if a non-revoked
    # verified_resume actually exists (Wave-1 trust fix)
    out = []
    for r in rows:
        a = r.get("profile", {}).get("analysis", {}) or {}
        resume = r.get("resume") or {}
        is_verified = bool(resume and not resume.get("revoked"))
        out.append({
            "id": r["id"],
            "name": r["name"],
            "email": r["email"],
            "overall_score": a.get("overall_score"),
            "skills": a.get("skills", [])[:8],
            "summary": a.get("summary", ""),
            "videos_count": r.get("videos_count", 0),
            "is_verified": is_verified,
            "crs_score": resume.get("crs_score") if is_verified else None,
            "verification_id_code": resume.get("verification_id_code") if is_verified else None,
        })
    out.sort(key=lambda x: (x.get("crs_score") or x.get("overall_score") or 0), reverse=True)
    return out


@api_router.get("/recruiter/candidates/{user_id}")
async def recruiter_candidate_detail(user_id: str, user: dict = Depends(require_active_subscription)):
    candidate = await db.users.find_one({"id": user_id, "role": "candidate"}, {"_id": 0, "password_hash": 0})
    if not candidate:
        raise HTTPException(status_code=404, detail="المرشح غير موجود")
    profile = await db.cv_profiles.find_one({"user_id": user_id}, {"_id": 0})
    videos = await db.interview_videos.find({"candidate_id": user_id}, {"_id": 0}).sort("created_at", -1).to_list(100)
    return {
        "candidate": {"id": candidate["id"], "name": candidate["name"], "email": candidate["email"]},
        "profile": profile,
        "videos": videos,
    }


# -------------------- Root --------------------
@api_router.get("/")
async def root():
    return {"app": "CrewEverest", "status": "ok"}


app.include_router(api_router)

app.add_middleware(
    CORSMiddleware,
    allow_credentials=True,
    allow_origins=os.environ.get("CORS_ORIGINS", "*").split(","),
    allow_methods=["*"],
    allow_headers=["*"],
)


# -------------------- Startup: seed admin + indexes + experts --------------------
@app.on_event("startup")
async def startup_event():
    await db.users.create_index("email", unique=True)
    await db.cv_profiles.create_index("user_id", unique=True)
    await db.cv_profiles.create_index("verification_token")
    await db.experts.create_index("id", unique=True)
    await db.payment_transactions.create_index("session_id", unique=True)
    await db.interview_videos.create_index("candidate_id")
    await db.subscriptions.create_index("user_id")
    await db.specializations.create_index("code", unique=True)
    await db.configurations.create_index("key", unique=True)
    await db.candidate_profiles.create_index("user_id", unique=True)
    await db.verifications.create_index("user_id", unique=True)
    await db.exception_requests.create_index("user_id")
    await db.audit_logs.create_index([("timestamp", -1)])
    await db.user_consents.create_index("user_id")
    await db.assessment_sessions.create_index("user_id")
    await db.cv_uploads.create_index("user_id")
    await db.employer_profiles.create_index("user_id")
    await db.training_provider_profiles.create_index("user_id")
    await db.interview_bookings.create_index("candidate_id")
    await db.career_readiness_scores.create_index("user_id")
    await db.verified_resumes.create_index("verification_token")

    # Wave-1 migration: unify career_guidance_seeker → candidate
    migrated = await db.users.update_many(
        {"role": "career_guidance_seeker"}, {"$set": {"role": "candidate"}}
    )
    if migrated.modified_count:
        logger.info(f"Migrated {migrated.modified_count} seeker users → candidate")

    # Seed Specializations
    spec_count = await db.specializations.count_documents({})
    if spec_count == 0:
        docs = []
        for idx, spec in enumerate(SPECIALIZATIONS_SEED):
            docs.append({
                "id": str(uuid.uuid4()),
                "code": spec["code"],
                "name_ar": spec["name_ar"],
                "name_en": spec["name_en"],
                "sub": spec["sub"],
                "order": idx,
                "created_at": now_utc().isoformat(),
            })
        await db.specializations.insert_many(docs)
        logger.info(f"Seeded {len(docs)} specializations")

    # Seed Default Configurations
    config_count = await db.configurations.count_documents({})
    if config_count == 0:
        docs = []
        for cfg in DEFAULT_CONFIGS:
            docs.append({
                "id": str(uuid.uuid4()),
                "key": cfg["key"],
                "value": cfg["value"],
                "category": cfg.get("category", "general"),
                "description": cfg.get("description", ""),
                "created_at": now_utc().isoformat(),
            })
        await db.configurations.insert_many(docs)
        logger.info(f"Seeded {len(docs)} configurations")
    invalidate_config_cache()  # ensure fresh reads

    admin_email = os.environ["ADMIN_EMAIL"].lower()
    admin_password = os.environ["ADMIN_PASSWORD"]
    existing = await db.users.find_one({"email": admin_email})
    if not existing:
        await db.users.insert_one({
            "id": str(uuid.uuid4()),
            "email": admin_email,
            "name": "Admin",
            "role": "admin",
            "password_hash": hash_password(admin_password),
            "created_at": now_utc().isoformat(),
        })
        logger.info(f"Seeded admin: {admin_email}")
    elif not verify_password(admin_password, existing["password_hash"]):
        await db.users.update_one({"email": admin_email}, {"$set": {"password_hash": hash_password(admin_password)}})
        logger.info("Updated admin password")

    # Seed experts if collection is empty
    count = await db.experts.count_documents({})
    if count == 0:
        sample = [
            {"id": str(uuid.uuid4()), "name": "سارة العتيبي", "title": "قائدة هندسة بيانات · 12 سنة خبرة", "category": "tech", "rating": 5.0, "sessions": 48, "price_sar": 350.0, "avatar_color": "from-blue-500 to-cyan-400", "bio": "خبيرة في تحليل البيانات والتعلم الآلي"},
            {"id": str(uuid.uuid4()), "name": "عبدالله الشهري", "title": "مدير تنفيذي · قيادة وتطوير مسار", "category": "leadership", "rating": 5.0, "sessions": 73, "price_sar": 500.0, "avatar_color": "from-teal-500 to-green-400", "bio": "مدرّب قيادة معتمد دولياً"},
            {"id": str(uuid.uuid4()), "name": "نورة القحطاني", "title": "خبيرة تعلّم آلي · مدرّبة معتمدة", "category": "tech", "rating": 5.0, "sessions": 31, "price_sar": 420.0, "avatar_color": "from-purple-500 to-pink-400", "bio": "متخصصة في Machine Learning وPython"},
            {"id": str(uuid.uuid4()), "name": "فهد المطيري", "title": "مستشار موارد بشرية · توظيف تقني", "category": "career", "rating": 4.5, "sessions": 56, "price_sar": 300.0, "avatar_color": "from-orange-500 to-amber-400", "bio": "خبير في التوظيف التقني والمقابلات"},
            {"id": str(uuid.uuid4()), "name": "ريم الزهراني", "title": "مهندسة برمجيات أولى · تطوير مهني", "category": "career", "rating": 5.0, "sessions": 24, "price_sar": 380.0, "avatar_color": "from-rose-500 to-red-400", "bio": "مرشدة لمسار تطوير البرمجيات"},
            {"id": str(uuid.uuid4()), "name": "خالد الدوسري", "title": "مدير منتج · استراتيجية وقيادة", "category": "leadership", "rating": 5.0, "sessions": 67, "price_sar": 450.0, "avatar_color": "from-indigo-500 to-blue-400", "bio": "خبير إدارة منتجات تقنية"},
        ]
        await db.experts.insert_many(sample)
        logger.info(f"Seeded {len(sample)} experts")


@app.on_event("shutdown")
async def shutdown_event():
    client.close()
