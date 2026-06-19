# CREW EVEREST — Product Requirements (PRD)

## Vision
Trust infrastructure for human capital — a verification layer that turns professional claims into verifiable assets, where AI augments expert judgment to produce decision-grade signals.

## Tech Stack
- Backend: FastAPI + MongoDB (Motor async) + boto3 (S3)
- Frontend: React 19 + Tailwind + react-router-dom v7
- AI: GPT-5.2 via Emergent LLM Key (provider-agnostic layer; will migrate to AWS Bedrock if needed)
- Storage: AWS S3 (us-east-1) for videos + (planned) CVs + Verified Resumes
- Payments: Stripe (one-time bookings) + Mock subscriptions
- Auth: JWT (Bearer + httpOnly cookies) + bcrypt
- QR: python `qrcode`

## User Roles (7)
- **candidate**, **career_guidance_seeker**, **recruitment_expert**, **career_mentor**, **employer**, **training_provider**, **admin**

## LinkedIn Policy (configurable)
- candidate/seeker, experience < 3 → optional (recommended)
- candidate/seeker, experience ≥ 3 → mandatory
- recruitment_expert / career_mentor → always mandatory
- Admin Exception workflow for all "mandatory" cases

## Career Readiness Score (configurable)
```
CRS = 0.50 × expert_evaluation + 0.30 × ai_video_analysis + 0.20 × assessment_score
Pass: CRS ≥ 80   |   Needs Development: 60 ≤ CRS < 80   |   Failed: CRS < 60
```

## Implementation Progress

### Cycle 1 — Foundation ✅ (2026-06-19)
7-role registration with consent collection, Configuration Engine (24 default policies), Specializations tree seed (8 main + 27 sub), 3-step Profile Setup wizard, LinkedIn Conditional Policy logic, Exception Request workflow, Verification State Machine, Audit Logging, User Consents (PDPL), Verification Tracker UI, role-aware Header.

### Cycle 2 — CV Deep + Assessment + Corp Verification Scaffold ✅ (2026-06-19)
CV deep extraction (skills/experience/education/certs) + LinkedIn consistency, CV versioning, Adaptive Assessment Engine (15 questions: 9 MCQ + 4 short + 2 scenario), anti-cheat layout, per-question timer, competency breakdown, 30-day cooldown, auto-advance state. Employer & Training-Provider verification scaffold (hybrid auto/manual).

### Cycle 3 — Interview Booking + AI Analysis + CRS + Verified Resume ✅ (2026-06-19)
Interview Booking (Sun–Thu, 3 slots/day), MediaRecorder Interview Room, AI Interview Analysis (6 dimensions + strengths/red_flags/summary), CRS engine (50/30/20), Verified Resume HTML with branded header, CRS, Verification ID `CE-YYYY-XXXX-YYYY`, QR code, skills, score breakdown, expiry.

### Cycle 4 — Admin Panel + Public Verification + E2E ✅ (2026-06-19)
- **Admin Panel `/admin`** with 6 tabs:
  - Overview: 8 metric cards (users, candidates, in-progress, passed, resumes issued, assessments, pending exceptions, pending corp)
  - Pipeline: candidate verification table (specialization, experience, LinkedIn, stage, updated_at)
  - Exceptions: filters (pending/approved/rejected/all) + approve/reject with notes
  - Corp Verifications: employer / training-provider toggle + approve/reject + signal breakdown
  - Config: editable list of all 24 policy keys (live save)
  - Audit Logs: latest sensitive actions
- **Public Verification page `/verify/:token`** (no auth required) — renders candidate name, CRS, Verification ID, skills, validity, CRS breakdown
- **Enhanced `/api/verify/{token}`** — returns full verified resume info; handles revoked/legacy/invalid states
- **Fixed hardcoded URL** in `/api/verification/verified-resume-html` (now uses `request.base_url`)
- **E2E verified**: cv2@test.com → CRS 83.3 → `CE-2026-4FAE-FA85` → Public verify page renders perfectly
- Frontend testing 14/14 PASS (iteration_4.json); Backend testing 20/24 PASS (iteration_3.json — 4 test-script issues only, not product bugs)

## Out of Scope (deferred — P1/P2/P3)
- **P1**: Employer & Training-Provider Registration UI (backend scaffold ready); AWS Chime SDK live video (replaces MediaRecorder); 8-min Interview Highlights auto-gen.
- **P2**: Mentorship Marketplace; Job Posting + Auto-Distribution Engine v1; Stripe Billing for employer subscriptions.
- **P3**: Labor Market / Salary Intelligence; Executive Verification Track.

## Refactoring backlog
- Split `server.py` (2082 lines) into routers: `auth`, `profile`, `cv`, `assessments`, `interviews`, `verification`, `admin`, `subscriptions`, `recruiter`, `experts`, `payments` (≈10 modules).
- Consider extracting AdminPanel.jsx tabs into separate files if growth continues.

## Test Credentials
See `/app/memory/test_credentials.md`
