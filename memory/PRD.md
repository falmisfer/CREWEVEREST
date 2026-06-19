# CrewEverest — Product Requirements (PRD)

## Original Problem Statement
بناء منصة CrewEverest — منصة ذكاء المواهب بالذكاء الاصطناعي باللغة العربية (RTL). نموذج HTML أولي بشاشتين أساسيتين (CV + AI + QR، الإرشاد المهني)، ثم إضافة: فيديوهات المقابلة (للمرشحين)، لوحة الشركات (Recruiters)، واشتراك شهري للشركات.

## Tech Stack
- Backend: FastAPI + Motor (MongoDB async) + boto3 (S3)
- Frontend: React 19 + Tailwind + lucide-react + react-router-dom v7
- AI: GPT-5.2 via Emergent LLM Key (emergentintegrations)
- Payments: Stripe Checkout (SAR) للحجوزات الفردية + Mock subscriptions للشركات
- Auth: JWT (Bearer + httpOnly cookies) + bcrypt + roles (candidate/recruiter/admin)
- Storage: AWS S3 (bucket: `creweverest-videos`, region: `us-east-1`) للفيديوهات
- Video: WebRTC `getUserMedia` + `MediaRecorder` API داخل المتصفح
- QR: python `qrcode` → PNG base64

## User Personas
- **Candidate** (الباحث عن عمل): يرفع CV، يحلل بـ AI، يستخرج QR موثّق، يسجل فيديوهات إجابات على أسئلة مقابلة شخصية، يحجز جلسات مع خبراء.
- **Recruiter / Company** (الشركات): يشترك بخطة شهرية، يتصفح المرشحين الموثّقين حسب التقييم + المهارات + الفيديوهات، يشاهد فيديوهات المقابلات.
- **Admin** (مشرف): إدارة كاملة (يرى كل شيء).

## Core Requirements (static)
- Arabic RTL throughout, Tajawal font
- Real AI CV analysis (GPT-5.2)
- Real QR code with `/api/verify/{token}` endpoint
- Stripe Checkout in SAR for one-time bookings
- JWT + RBAC
- AWS S3 storage for interview videos with presigned URLs (1hr)
- Subscribed-only access to candidate videos for recruiters
- Mock B2B subscriptions (3 plans)

## Implemented
### Iteration 1 (2026-06-18) ✅
- JWT auth + admin seed + bcrypt + cookies + Bearer
- AI CV analysis (skills, scores, gaps, summary) via GPT-5.2
- QR code with verification URL
- 6 expert mentors + category filters
- Stripe Checkout (SAR) for booking sessions
- Frontend: Login, Register, Seeker, Advisory, BookingSuccess
- 22/22 backend tests + all frontend E2E pass

### Iteration 2 (2026-06-19) ✅
- **Video Interviews**: WebRTC `MediaRecorder` recording in-browser, S3 upload, personalized prompts (5 default + up to 2 from CV skill_gaps)
- **Recruiter Dashboard**: Browse verified candidates (CV + videos), search by skill, detail modal with video player
- **Mock B2B Subscriptions**: 3 plans (Starter 999 / Pro 2499 / Enterprise 4999 SAR/month), `mock=true` flag, 30-day expiry
- **Role-aware Header**: Different tabs for candidate vs recruiter vs admin; recruiter `/` redirects to `/recruiter`
- **Authorization**: 402 if recruiter has no subscription, 403 cross-role, owner/admin always allowed
- 48/48 backend tests (22 regression + 26 new) + all frontend flows pass

## Backlog (P1)
- Live two-way WebRTC video call between expert and candidate (with WebSocket signaling)
- Real Stripe Subscriptions (recurring) for B2B plans
- Booking calendar / time slots after Stripe payment
- AI-generated personalized interview questions (more dynamic, per session)
- Recruiter "shortlist" / favorites
- Email notifications (SendGrid)

## Backlog (P2)
- Admin dashboard for expert + plan CRUD
- Multi-tenancy for enterprise accounts
- API access for Enterprise plan
- Skill progression tracking
- Public profile page (richer than current verify endpoint)
- Refactor server.py into routers (auth/cv/experts/payments/interviews/subscriptions/recruiter)

## Test Credentials
See `/app/memory/test_credentials.md`
