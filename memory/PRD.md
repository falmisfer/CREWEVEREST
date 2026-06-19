# CREW EVEREST — Product Requirements (PRD)

## Vision
Trust infrastructure for human capital — a verification layer that turns professional claims into verifiable assets, where AI augments expert judgment to produce decision-grade signals.

## Tech Stack
- Backend: FastAPI + MongoDB (Motor async) + boto3 (S3)
- Frontend: React 19 + Tailwind + react-router-dom v7
- AI: GPT-5.2 via Emergent LLM Key (provider-agnostic Layer; will migrate to AWS Bedrock if needed)
- Storage: AWS S3 (us-east-1) for videos + (planned) CVs + Verified Resumes
- Payments: Stripe (one-time bookings) + Mock subscriptions
- Auth: JWT (Bearer + httpOnly cookies) + bcrypt
- QR: python `qrcode`

## User Roles (7)
- **candidate** — مرشّح / باحث عن عمل
- **career_guidance_seeker** — يبحث عن إرشاد مهني
- **recruitment_expert** — خبير توظيف
- **career_mentor** — مرشد مهني
- **employer** — شركة / موظّف توظيف
- **training_provider** — مزوّد تدريب
- **admin** — مشرف

## LinkedIn Policy (configurable)
- candidate/career_guidance_seeker with experience < 3 years → optional (recommended)
- candidate/career_guidance_seeker with experience ≥ 3 years → mandatory
- recruitment_expert / career_mentor → always mandatory
- Admin Exception workflow available for all "mandatory" cases

## Core Workflows (in scope for current build)
1. Candidate Verification (full journey)
2. Expert Verification + Onboarding
3. AI Assessment (adaptive)
4. Interview Recording
5. AI Interview Analysis
6. Career Readiness Score (50% expert + 30% AI video + 20% assessment)
7. Verified Resume (PDF + QR + Verification ID)
8. Employer Verification (scaffold)
9. Training Provider Verification (scaffold)

## Out of Scope (deferred)
- Executive Hiring Track
- Mentorship Marketplace
- Labor Market Intelligence
- ATS Integrations
- Live Chime SDK Video (using MediaRecorder for now)
- Real Stripe Subscriptions (mock for now)

## Implementation Progress

### Cycle 1 — Foundation (2026-06-19) ✅
- 7-role registration with consent collection (Privacy + AI + Recording)
- Configuration Engine (24 default policies, editable from Admin)
- Specializations tree seed (8 main + 27 sub)
- Profile Setup wizard (3 steps: specialization, experience, LinkedIn)
- LinkedIn Conditional Policy evaluation logic
- Exception Request submission + Admin approval queue
- Verification State Machine (verifications collection + history)
- Audit Logging (all sensitive actions)
- User Consents (PDPL-compliant audit trail)
- Verification Tracker page (7-step visualization)
- Role-aware Header + routing

### Cycle 2 — CV Deep + Assessment + Corp Verification Scaffold (2026-06-19) ✅
- **CV Deep Analysis**: structured extraction (skills categorized, work_experience, education, certifications) + LinkedIn consistency check (score + matches + discrepancies)
- **CV versioning**: cv_uploads collection tracks all uploads with version numbers
- **Adaptive Assessment Engine**: 15 questions generated dynamically by GPT-5.2 per candidate's specialization + experience level
  - 9 MCQ (auto-graded) + 4 short-answer (AI-graded) + 2 scenario (AI-graded)
  - Anti-cheat: tab visibility tracking, copy/paste disabled, per-question timer (120s configurable)
  - Final score weighted by question importance + breakdown by competency
  - 30-day cooldown on failure (configurable)
  - Auto-advances verification stage to `assessment_completed` on pass
- **Assessment UI**: Intro → Live (one question at a time, timer, anti-cheat) → Result (score + competency breakdown)
- **Employer & Training Provider Verification Scaffold**:
  - Database collections + verification logic (`verify_corporate_signals`)
  - Hybrid auto-approve: domain match check + email blacklist + confidence threshold
  - Admin queues + decide endpoints
- Updated `/api/cv/analyze-deep`, `/api/assessments/*`, `/api/employers/register-stub`, `/api/training-providers/register-stub`, `/api/admin/corp-verifications*`

### Cycle 3 — Interview Booking + AI Analysis + CRS + Verified Resume (2026-06-19) ✅
- **Interview Booking**: candidate selects expert + time slot (Sun-Thu, 3 slots/day). Auto-advances state to `interview_scheduled`.
- **Interview Recording**: existing MediaRecorder flow now ties video upload to active booking → advances to `interview_completed`.
- **AI Interview Analysis** (6 dimensions): content, communication, technical, leadership, problem_solving, consistency. Plus strengths[], red_flags[], summary. Uses CV + Assessment + Interview metadata as inputs.
- **Career Readiness Score**: transparent 50/30/20 (expert/AI/assessment) with breakdown stored in `career_readiness_scores`. Decision tree: ≥80 = passed, 60-79 = needs_development, <60 = failed.
- **Verified Resume**: PDF-style HTML rendered at `/api/verification/verified-resume-html` with:
  - CREW EVEREST branded header (dark gradient + cyan accent)
  - Career Readiness Score (large prominent)
  - Verification ID code (format: `CE-YYYY-XXXX-YYYY`)
  - QR code (embedded base64) linking to public `/verify/{token}` endpoint
  - Verified skills (top 12)
  - Score breakdown (50/30/20 with contributions)
  - Issued + Expires dates (12 months default, configurable)
- **End-to-end demo verified**: cv2@test.com → CRS 83.3 → CE-2026-4FAE-FA85 → Verified Resume rendered.
- New endpoints: `/api/verification/book-interview`, `/api/verification/my-booking`, `/api/verification/mark-recording-complete`, `/api/verification/process`, `/api/verification/my-result`, `/api/verification/verified-resume-html`
### Cycle 4 — Admin Panel + E2E Testing + Demo (pending)

## Career Readiness Score Formula (configurable)
```
CRS = 0.50 × expert_evaluation
    + 0.30 × ai_video_analysis
    + 0.20 × assessment_score

Pass: CRS >= 80
Needs Development: 60 <= CRS < 80 (90-day window)
Failed: CRS < 60
```

## Test Credentials
See `/app/memory/test_credentials.md`
