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
    role: str = "candidate"  # candidate | recruiter | admin


class LoginRequest(BaseModel):
    email: EmailStr
    password: str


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
async def register(payload: RegisterRequest, response: Response):
    email = payload.email.lower().strip()
    if await db.users.find_one({"email": email}):
        raise HTTPException(status_code=400, detail="هذا البريد مسجّل مسبقاً")
    role = payload.role if payload.role in ("candidate", "recruiter") else "candidate"
    user_id = str(uuid.uuid4())
    user_doc = {
        "id": user_id,
        "email": email,
        "name": payload.name.strip(),
        "role": role,
        "password_hash": hash_password(payload.password),
        "created_at": now_utc().isoformat(),
    }
    await db.users.insert_one(user_doc)
    token = create_access_token(user_id, email, role)
    response.set_cookie("access_token", token, httponly=True, samesite="lax", max_age=86400, path="/")
    return {"id": user_id, "email": email, "name": user_doc["name"], "role": role, "token": token}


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
    }


@api_router.post("/auth/logout")
async def logout(response: Response):
    response.delete_cookie("access_token", path="/")
    return {"ok": True}


@api_router.get("/auth/me")
async def auth_me(user: dict = Depends(get_current_user)):
    return user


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
    profile = await db.cv_profiles.find_one({"verification_token": token}, {"_id": 0, "user_id": 0})
    if not profile:
        raise HTTPException(status_code=404, detail="رمز التحقق غير صالح")
    user = await db.users.find_one({"id": (await db.cv_profiles.find_one({"verification_token": token}))["user_id"]}, {"_id": 0, "password_hash": 0})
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
