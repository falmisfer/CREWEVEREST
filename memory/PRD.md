# CrewEverest — Product Requirements (PRD)

## Original Problem Statement
بناء منصة CrewEverest — منصة ذكاء المواهب بالذكاء الاصطناعي باللغة العربية (RTL). نموذج HTML أولي بشاشتين: (1) "الباحثون عن عمل" يرفع المستخدم سيرته الذاتية ويتم تحليلها بالذكاء الاصطناعي مع تقييم (87/100)، استخراج المهارات، فجوات مهارية، ورمز QR للهوية الموثّقة؛ (2) "الإرشاد المهني" يعرض كروت خبراء معتمدين مع نظام حجز جلسات بالريال السعودي. يجب تحويل النموذج إلى تطبيق React + FastAPI + MongoDB كامل.

## Tech Stack
- Backend: FastAPI + Motor (MongoDB async)
- Frontend: React 19 + Tailwind + lucide-react + react-router-dom v7
- AI: GPT-5.2 via Emergent LLM Key (emergentintegrations)
- Payments: Stripe Checkout (SAR) via emergentintegrations
- Auth: JWT (Bearer + httpOnly cookies) + bcrypt + roles (candidate/recruiter/admin)
- QR: python `qrcode` library → PNG base64 data URL

## User Personas
- **Candidate** (الباحث عن عمل): uploads CV, gets AI analysis + verified QR identity, books advisory sessions.
- **Recruiter** (موظف توظيف): browses verified candidates (future feature).
- **Admin** (مشرف): manages experts catalog and verification.

## Core Requirements (static)
- Arabic RTL throughout, Tajawal font
- Real AI CV analysis (skills, scores, gap analysis, summary)
- Real QR code generation with a public `/api/verify/{token}` endpoint
- Stripe checkout in SAR currency with backend-defined prices (no tampering)
- JWT auth with role-based protection
- Persistent profile in MongoDB

## Implemented (2026-06-18)
- ✅ JWT auth: register / login / logout / me with bcrypt + cookies + Bearer
- ✅ Admin seeded automatically on startup; 6 expert mentors auto-seeded
- ✅ CV upload (PDF/DOCX/TXT) → text extraction → GPT-5.2 analysis → structured JSON
- ✅ QR code with verification URL stored in MongoDB
- ✅ Experts list + category filters (tech / leadership / career / all)
- ✅ Stripe Checkout session creation in SAR with payment_transactions tracking
- ✅ Frontend: Login, Register, Seeker (CV + scoring + QR), Advisory (experts + booking), BookingSuccess (polling)
- ✅ 22/22 backend pytest tests passing; all frontend E2E flows pass

## Backlog (P1)
- Recruiter dashboard to browse verified candidates by skill
- Admin dashboard for expert CRUD + verification
- Email notifications after successful booking (SendGrid)
- Booking calendar / time slots
- Profile editing (name, photo, bio) outside CV analysis

## Backlog (P2)
- Multi-tenancy for companies
- AI-generated interview questions based on CV gaps
- Skill progress tracking dashboard
- Public profile page (not just QR JSON)

## Test Credentials
See `/app/memory/test_credentials.md`
