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

    if payload.experience_level not in ("entry", "mid", "senior", "executive"):
        raise HTTPException(status_code=400, detail="مستوى خبرة غير صحيح")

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

    # Initialize/update verification record
    existing_v = await db.verifications.find_one({"user_id": user["id"]})
    if not existing_v:
        await db.verifications.insert_one({
            "id": str(uuid.uuid4()),
            "user_id": user["id"],
            "role": role,
            "current_stage": "profile_setup_complete",
            "started_at": now_utc().isoformat(),
            "updated_at": now_utc().isoformat(),
            "history": [{"stage": "profile_setup_complete", "at": now_utc().isoformat()}],
        })
    else:
        await db.verifications.update_one(
            {"user_id": user["id"]},
            {"$set": {"current_stage": "profile_setup_complete", "updated_at": now_utc().isoformat()},
             "$push": {"history": {"stage": "profile_setup_complete", "at": now_utc().isoformat()}}},
        )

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
    name = filename.lower()
    try:
        if name.endswith(".pdf"):
            reader = PdfReader(io.BytesIO(content))
            return "\n".join((page.extract_text() or "") for page in reader.pages)
        elif name.endswith(".docx"):
            doc = DocxDocument(io.BytesIO(content))
            return "\n".join(p.text for p in doc.paragraphs)
        elif name.endswith(".txt"):
            return content.decode("utf-8", errors="ignore")
    except Exception as e:
        logger.error(f"CV extract error: {e}")
    return ""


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
        raise HTTPException(status_code=400, detail="لم يتم العثور على نص في الملف")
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
    if len(content) > 5 * 1024 * 1024:
        raise HTTPException(status_code=400, detail="حجم الملف أكبر من 5MB")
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
    profile = await db.cv_profiles.find_one({"user_id": user["id"]}, {"_id": 0})
    if not profile:
        raise HTTPException(status_code=404, detail="لا توجد سيرة محللة")
    base = str(request.base_url).rstrip("/")
    verify_url = f"{base}/verify/{profile['verification_token']}"
    img = qrcode.make(verify_url)
    buf = io.BytesIO()
    img.save(buf, format="PNG")
    b64 = base64.b64encode(buf.getvalue()).decode("utf-8")
    return {"qr_data_url": f"data:image/png;base64,{b64}", "verify_url": verify_url}


@api_router.get("/verify/{token}")
async def verify_profile(token: str):
    profile = await db.cv_profiles.find_one({"verification_token": token})
    if not profile:
        raise HTTPException(status_code=404, detail="رمز التحقق غير صالح")
    user = await db.users.find_one({"id": profile["user_id"]}, {"_id": 0, "password_hash": 0})
    profile.pop("_id", None)
    profile.pop("user_id", None)
    return {"profile": profile, "user": {"name": user["name"], "email": user["email"], "role": user["role"]} if user else None}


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
        {"$match": {"profile.0": {"$exists": True}}},
        {"$project": {
            "_id": 0,
            "id": 1,
            "name": 1,
            "email": 1,
            "profile": {"$arrayElemAt": ["$profile", 0]},
            "videos_count": {"$size": "$videos"},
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
    # Clean & shape
    out = []
    for r in rows:
        a = r.get("profile", {}).get("analysis", {}) or {}
        out.append({
            "id": r["id"],
            "name": r["name"],
            "email": r["email"],
            "overall_score": a.get("overall_score"),
            "skills": a.get("skills", [])[:8],
            "summary": a.get("summary", ""),
            "videos_count": r.get("videos_count", 0),
        })
    out.sort(key=lambda x: (x.get("overall_score") or 0), reverse=True)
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
