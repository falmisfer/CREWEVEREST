# CREW EVEREST — Architecture Review v2 (Final)
**Date:** 2026-06-19 · **Scope:** Complete platform vs PRD + Approved Scope + new test findings · **Status:** AUDIT ONLY (no code modified)

> هذا الإصدار الثاني يدمج التدقيق السابق مع ملاحظاتك السبع الجديدة من الاختبار الفعلي. كل بند يأتي بـ:
> Status · Gap · Recommended Fix · **Priority (P0/P1/P2/P3)** · Effort

---

## A) الملاحظات الجديدة من الاختبار الفعلي — التحقق منها في الكود

### A.1 — توحيد حساب "المرشح" مع "الباحث عن الإرشاد المهني" 🔴 P0

**الحالة الحالية في الكود:**

| موقع | السلوك |
|---|---|
| `Register.jsx:6-13` | يعرضان كـ **دورين منفصلين** عند التسجيل |
| `server.py:40` | `ROLES_PUBLIC` يحتوي كليهما |
| `server.py:176, 313, 981` | معاملة شبه متطابقة (نفس صلاحية CV/Profile/LinkedIn) |
| Schema الـ DB | حقل `users.role` واحد — مستخدم لا يمكنه أن يكون كلاهما |
| `Header.jsx:34-38` | نفس tabs لـ `individualTabs` |
| `/advisory` route | مفتوح لكل الأدوار (App.js:63) → المرشح يستطيع الوصول فعلياً |

**الانحراف عن متطلبك الجديد:**
- المستخدم يُجبر على اختيار شخصية واحدة عند التسجيل → بريد منفصل، ملف منفصل
- لا يستطيع موظف على رأس العمل أن يجمع بين "تطوير مساري" + "البحث عن وظيفة" بنفس الحساب
- شخصياً المنطق الفني يدعم التوحيد، لكن الـ UX ينقسم خطأ في `Register.jsx` و`Header.jsx`

| Status | Gap | Recommended Fix | Effort |
|---|---|---|---|
| **FAIL** | فصل غير مبرر بين شخصيتين متطابقتين وظيفياً | (1) دمج الـ role إلى `candidate` واحد فقط (مع migration `career_guidance_seeker → candidate`). (2) إضافة حقل `candidate_profiles.intents: ["job_search", "career_growth"]` متعدد القيم. (3) في `Register.jsx` استبدال الدورين بقسم يسأل "ما اهتمامك؟" (multi-select). (4) في الـ Header إظهار tab "🛤️ التحقق المهني" + tab "🧭 الإرشاد المهني" لنفس الحساب. (5) RBAC: `/advisory` و`/verification` كلاهما متاح لـ `candidate`. | **M (1-2 يوم)** |

### A.2 — مراجعة RBAC الكاملة 🔴 P0

**الحالة الحالية — جدول مسارات الفرونت/الباك:**

| المسار / Route | الـ Role المُصرَّح | الـ Role المُتوقَّع | الانحراف |
|---|---|---|---|
| `/setup` | `INDIVIDUAL_ROLES + admin` | candidate فقط (بعد التوحيد) | admin/expert/mentor يصلون → wizard خاطئ |
| `/cv`, `/assessment`, `/book-interview`, `/verified-profile`, `/interviews` | `INDIVIDUAL_ROLES + admin` | candidate فقط | expert/mentor/admin يحصلون على رحلة مرشح |
| `/advisory` | **مفتوح للكل** (لا roles filter) | candidate فقط | **خطأ** — employer/training_provider/admin يصلون |
| `/recruiter` | `recruiter, employer, admin` | employer فقط | "recruiter" ليس role معتمد + admin له لوحة خاصة |
| `/subscription` | `recruiter, employer, admin` | employer فقط | نفس المشكلة |
| `/admin` | admin فقط ✓ | admin فقط | **PASS** |
| `/verify/:token` | عام بدون auth ✓ | عام | **PASS** |
| `/exception-request` | candidate, seeker, expert, mentor | candidate, expert, mentor (LinkedIn-required) | seeker لا يحتاجه (LinkedIn اختياري لـ <3 سنوات) |
| Backend `HomeRoute` | training_provider → fallback **Seeker page** | dashboard خاص | **انتهاك جسيم** |
| Backend `HomeRoute` | recruitment_expert / career_mentor → individualTabs | dashboard خاص لكل واحد | **انتهاك** — لا dashboard للخبير/المرشد |
| Backend `HomeRoute` | employer → `/recruiter` | dashboard موحّد للشركة | partial |

**جدول الـ Roles × Permissions الذي يجب تطبيقه:**

| Capability | candidate (موحّد) | recruitment_expert | career_mentor | employer | training_provider | admin |
|---|---|---|---|---|---|---|
| Profile Setup (CV-driven) | ✅ | — | — | — | — | — |
| Verification Journey | ✅ | — | — | — | — | — |
| Browse Mentors (`/advisory`) | ✅ | — | — | — | — | — |
| Book Mentor Session | ✅ | — | — | — | — | — |
| Conduct Expert Interview | — | ✅ | — | — | — | — |
| Evaluate Candidate | — | ✅ | — | — | — | — |
| Provide Mentorship | — | — | ✅ | — | — | — |
| Browse Verified Candidates | — | — | — | ✅ | — | — |
| Browse Verified Experts (hire) | — | — | — | ✅ | — | — |
| Browse Verified Training Providers | — | — | — | ✅ | — | — |
| Post Programs / Receive Referrals | — | — | — | — | ✅ | — |
| Configure / Approve / Audit | — | — | — | — | — | ✅ |

| Status | Gap | Recommended Fix | Effort |
|---|---|---|---|
| **FAIL** | 7 من 12 route لها RBAC مكسور/مفتوح | (1) كتابة Module واحد `rolemap.js` يحدد route → roles. (2) `<Protected roles={[...]} />` صارمة لكل route. (3) backend `require_role` على endpoints المتأثرة. (4) `HomeRoute` يوجّه كل role لـ dashboard مناسبة. | **S (نصف يوم) لـ RBAC fixes فقط، L (3 أيام) إذا أُضيفت الـ portals الناقصة** |

### A.3 — بوابة الشركات كنقطة وصول موحَّدة 🔴 P0

**الحالة الحالية:**

| Sub-Feature | Current Status |
|---|---|
| البحث عن مرشحين موثّقين | `Recruiter.jsx` يعمل ✓ (مع paywall فوري FAIL) |
| البحث عن خبراء توظيف معتمدين | **غير موجود** — `db.experts` بيانات وهمية ثابتة |
| البحث عن مزودي تدريب معتمدين | **غير موجود** — `training_provider_profiles` لا UI |
| Dashboard موحَّد (مجاني preview) | **غير موجود** — يدخل employer مباشرة على شاشة قفل |

**الانحرافات:**
- `Recruiter.jsx:42-54` يدفع الشركة فوراً إلى `/subscription` قبل أي تجربة منتج
- لا واجهة لاستعراض الخبراء أو مزودي التدريب من قِبَل الشركة
- `subscription.jsx:22` يحوّل بعد الاشتراك إلى `/recruiter` (المرشحين فقط) — لا dashboard موحَّد

| Status | Gap | Recommended Fix | Effort |
|---|---|---|---|
| **FAIL** | بوابة الشركات منقوصة ≈ 40% من رؤية المنتج | (1) إعادة تصميم `/employer` كـ dashboard 3 أقسام: Candidates · Experts · Training Providers. (2) Preview مجاني (10 مرشحين، 3 خبراء، 3 مزودين) ثم paywall للوصول الكامل. (3) Endpoints جديدة: `/api/employer/candidates`, `/api/employer/experts`, `/api/employer/training-providers` — كلها مع verified-only filter. (4) إزالة دفعة `/recruiter → /subscription` الفورية. | **L (3-4 أيام)** |

### A.4 — Training Provider بوابة مستقلة 🔴 P0

**الحالة الحالية:**

| Element | State |
|---|---|
| `training_provider_profiles` collection | scaffold backend ✓ |
| Registration | `register-stub` endpoint ✓ — **لا UI** |
| Dashboard / Portal UI | **غير موجود** |
| HomeRoute للـ training_provider | **يقع في fallback → صفحة Seeker (سيرة ذاتية مرشح)** ← انتهاك جسيم |
| Header tabs لـ training_provider | **لا tabs أصلاً** (Header.jsx لا يتعامل مع هذا الـ role) |
| Verification workflow للمزود | Admin يستطيع approve/reject من Admin Panel ✓ |

| Status | Gap | Recommended Fix | Effort |
|---|---|---|---|
| **FAIL (≈10%)** | بوابة مزود التدريب غير موجودة كلياً + يرى صفحات مرشح | (1) صفحة `/training-provider/setup` (تأكيد الدومين، رفع الشهادات، اختيار التخصصات). (2) صفحة `/training-provider` dashboard (إحصاءات + برامج + إحالات). (3) Endpoints: `/api/training-provider/profile`, `/api/training-provider/programs`, `/api/training-provider/referrals`. (4) إصلاح `HomeRoute`. (5) Header tabs خاصة. | **L (3 أيام)** |

### A.5 — Recruitment Expert بوابة مستقلة 🔴 P0

**الحالة الحالية:**

| Element | State |
|---|---|
| Registration | `recruitment_expert` role موجود في `auth/register` ✓ |
| Onboarding | يستخدم نفس `/setup` للمرشح (wizard CV+تخصص+LinkedIn) — غير مناسب |
| Profile / Verification | **لا verification خاصة بالخبير** — LinkedIn فقط |
| Dashboard / Portal | **غير موجود** |
| `db.experts` collection | **بيانات ثابتة وهمية مفصولة عن users.role** |
| Workflow التقييم | **غير موجود** — `expert_evaluations` تُولَّد محاكاة رياضياً (`server.py:1660`) |
| HomeRoute | يقع على individualTabs ⇒ يشاهد رحلة مرشح |

**الانحراف الأخطر:**
- الـ CRS Engine يفترض 50% تقييم خبير، لكن لا خبير حقيقي يدخل بياناته → الـ"50% خبير" = صيغة رياضية من نفس مدخلات AI

| Status | Gap | Recommended Fix | Effort |
|---|---|---|---|
| **FAIL (0%)** | لا توجد بوابة خبير على الإطلاق | (1) إعادة هيكلة `db.experts` → ربط بـ `users.role="recruitment_expert"` + collection `expert_profiles` (specializations, languages, hourly_rate, verification_signals). (2) `/expert/setup` onboarding مع رفع شهادات + LinkedIn إلزامي + admin review. (3) `/expert` dashboard (المقابلات القادمة + الفيديوهات + Earnings). (4) `/expert/evaluate/:booking_id` — نموذج إدخال 6-أبعاد + توصية. (5) حذف محاكاة `expert_score` من `process_full_verification`. | **XL (5-7 أيام)** |

### A.6 — مشاكل الثقة والتحقق 🔴 P0

**هذا تكرار من التدقيق السابق — الإصلاحات لم تُنفَّذ بعد.**

| # | Issue | السطور | Recommended Fix |
|---|---|---|---|
| A.6.1 | QR Verification قبل اكتمال التحقق | `Seeker.jsx:220-244` + `server.py:643-654` | حذف `/api/cv/qr` + قسم QR من Seeker.jsx |
| A.6.2 | شارة "تم التحقق" بعد رفع CV فقط | `Seeker.jsx:93` | استبدال بـ "✓ تم تحليل السيرة" |
| A.6.3 | `/verify/{token}` يقبل رمز CV كشهادة (legacy fallback) | `server.py:683-689` | حذف فرع cv_profiles من الـ endpoint |
| A.6.4 | الـ shield-check icon في `Recruiter.jsx:94` يظهر للمرشحين قبل verified_resume | `Recruiter.jsx:94,130` | تقييد العرض بـ `c.is_verified === true` فقط |

| Status | Priority | Effort |
|---|---|---|
| **FAIL** على كل البنود الأربعة | **P0** (يخالف هوية المنصة كـ "بنية ثقة") | **XS (نصف يوم لكل البنود الأربعة)** |

### A.7 — مشاكل التقييم واللغة 🟠 P1

**التحقق:**

| Issue | الكود | السبب |
|---|---|---|
| تضارب لغة السؤال/الإجابات | `server.py:1141` | الـ prompt مكتوب "العربية مع مصطلحات تقنية بالإنجليزية حسب الحاجة" → AI يختلط في الـ MCQ options |
| لغة المستخدم تُحفظ في `profile.languages` لكن لا تُمرَّر للـ assessment | `server.py:1132-1147` | الـ generation لا يستخدم `profile.languages` |
| لا تحقق post-generation من تطابق لغة السؤال مع لغة الخيارات | — | — |

**Anti-Cheat — التحقق:**

| Mechanism | State |
|---|---|
| Tab visibility tracking | ✓ موجود (`Assessment.jsx:22-28`) |
| Copy/Paste prevention | ❌ غير موجود |
| Right-click block | ❌ غير موجود |
| Fullscreen lock + اكتشاف الخروج | ❌ غير موجود |
| Multi-monitor detection | ❌ غير موجود — يمكن عبر `window.screen` properties |
| Camera consent + face presence check | ❌ غير موجود |
| تسجيل الأحداث وإرسالها للإدارة | جزئياً — `anti_cheat_events` يُحفظ في session لكن لا alert/UI للأدمن |

| Status | Gap | Recommended Fix | Effort |
|---|---|---|---|
| **PARTIAL** | لغة مختلطة + anti-cheat سطحي | (1) تمرير `language: ar\|en` من المستخدم إلى assessment_start. (2) تشديد الـ prompt: "كل العناصر بنفس اللغة المختارة بدون استثناء — لا مصطلحات بالإنجليزية إذا اللغة عربية." (3) post-validation: detect language mismatch بين نص السؤال والـ options، رفض الجلسة وأعد التوليد. (4) إضافة 5 آليات anti-cheat كاملة. (5) Admin: alert events + threshold flag. | **M (2 يوم لغة + 2 يوم anti-cheat)** |

---

## B) جدول المطابقة الكامل (24 محور + الجديد)

### B.1 — Identity & Roles (جديد)

| # | Requirement | Status | Priority | Effort |
|---|---|---|---|---|
| B.1.1 | candidate + seeker موحَّدان في حساب واحد | **FAIL** | **P0** | M |
| B.1.2 | recruitment_expert role له onboarding + portal مستقل | **FAIL** | **P0** | XL |
| B.1.3 | career_mentor له portal مستقل | **FAIL** | **P0** | L |
| B.1.4 | employer له portal موحَّد (3 خدمات) | **PARTIAL (40%)** | **P0** | L |
| B.1.5 | training_provider له portal مستقل | **FAIL (10%)** | **P0** | L |
| B.1.6 | admin له لوحة خاصة | **PASS** | — | — |

### B.2 — Candidate Verification Journey

| # | Requirement | Status | Priority |
|---|---|---|---|
| B.2.1 | تسلسل الـ7 مراحل (state machine) | **PASS** | — |
| B.2.2 | إصدار QR/Verified فقط بعد passed | **FAIL** | **P0** |
| B.2.3 | فرع UI لـ needs_development و failed | **FAIL** | P1 |
| B.2.4 | منع تخطّي المراحل | **PARTIAL** | P1 |
| B.2.5 | منع الرجوع للحالة السابقة (state transition) | **PARTIAL** | P2 |

### B.3 — LinkedIn Policy

| # | Requirement | Status | Priority |
|---|---|---|---|
| B.3.1 | إلزامي لمرشح ≥ 3 سنوات | **PASS** (دورة 5) | — |
| B.3.2 | إلزامي دائماً للخبير/المرشد | **PARTIAL** (المنطق صحيح، لكن لا setup UI خاص) | **P0** |
| B.3.3 | Exception Request workflow | **PASS** | — |

### B.4 — CV & Extraction & PDF/OCR

| # | Requirement | Status | Priority |
|---|---|---|---|
| B.4.1 | استخراج 9 حقول كاملة | **PASS** | — |
| B.4.2 | OCR للملفات الممسوحة | **PASS** | — |
| B.4.3 | يقود الـ Profile Setup | **PASS** | — |
| B.4.4 | منع الهلوسة (regex-validated phone/email) | **PARTIAL** | P2 |
| B.4.5 | UI لإصدارات CV السابقة | **FAIL** | P3 |

### B.5 — Assessment

| # | Requirement | Status | Priority |
|---|---|---|---|
| B.5.1 | 15 سؤال تكيّفي حسب التخصص والمستوى | **PASS** | — |
| B.5.2 | لغة موحَّدة (لا اختلاط ar/en) | **FAIL** | **P0** |
| B.5.3 | fallback bank عند فشل AI | **FAIL** | P1 |
| B.5.4 | manual review عند فشل grading بدلاً من 50 سري | **PARTIAL** | P2 |
| B.5.5 | 30-day cooldown | **PASS** | — |
| B.5.6 | competency breakdown | **PASS** | — |

### B.6 — Anti-Cheat

| # | Requirement | Status | Priority |
|---|---|---|---|
| B.6.1 | tab visibility | **PASS** | — |
| B.6.2 | منع copy/paste | **FAIL** | **P0** |
| B.6.3 | منع right-click | **FAIL** | P1 |
| B.6.4 | Fullscreen lock | **FAIL** | **P0** |
| B.6.5 | Multi-monitor detect | **FAIL** | P1 |
| B.6.6 | Camera + face presence (with consent) | **FAIL** | **P0** |
| B.6.7 | Admin alerts لتجاوز عتبة الأحداث | **FAIL** | P1 |
| B.6.8 | تسجيل الأحداث في DB | **PASS** | — |

### B.7 — Expert Matching & Interview

| # | Requirement | Status | Priority |
|---|---|---|---|
| B.7.1 | Experts = حسابات حقيقية (لا بيانات وهمية) | **FAIL** | **P0** |
| B.7.2 | Matching حقيقي (specialization+language+rating+price) | **FAIL** | **P0** |
| B.7.3 | Availability حقيقي يديره الخبير | **FAIL** | **P0** |
| B.7.4 | الخبير يؤكد/يرفض الحجز | **FAIL** | P1 |
| B.7.5 | غرفة Chime SDK ثنائية الاتجاه | **FAIL** | P2 (Phase-2 مذكور سابقاً) |
| B.7.6 | تسجيل + رفع S3 | **PASS** | — |
| B.7.7 | الخبير يقيّم الـ6 أبعاد يدوياً (UI) | **FAIL** | **P0** |
| B.7.8 | الـ 8min highlights (MediaConvert) | **FAIL** | P3 |

### B.8 — AI Interview Analysis

| # | Requirement | Status | Priority |
|---|---|---|---|
| B.8.1 | تحليل 6 أبعاد | **PASS** | — |
| B.8.2 | الـ AI يحلل الفيديو الفعلي (Transcribe + Rekognition) | **FAIL** | **P0** |
| B.8.3 | اتساق الدرجة مع التقييم الذكي | **PARTIAL** | P2 |
| B.8.4 | الـ structured output (strengths/red_flags) | **PASS** | — |

### B.9 — CRS Engine

| # | Requirement | Status | Priority |
|---|---|---|---|
| B.9.1 | معادلة 50/30/20 شفافة | **PASS** | — |
| B.9.2 | عتبات قابلة للضبط | **PASS** | — |
| B.9.3 | تقييم الخبير = مدخل بشري حقيقي | **FAIL** | **P0** |
| B.9.4 | breakdown مرئي للمرشح | **PASS** | — |

### B.10 — Verified Resume & QR

| # | Requirement | Status | Priority |
|---|---|---|---|
| B.10.1 | يُصدر فقط بعد passed | **PASS** | — |
| B.10.2 | Verification ID + 12 شهر صلاحية | **PASS** | — |
| B.10.3 | HTML احترافي | **PASS** | — |
| B.10.4 | QR يحترم state التحقق | **FAIL** | **P0** |
| B.10.5 | Public Verify لا يقبل tokens غير صالحة | **FAIL** (legacy fallback) | **P0** |
| B.10.6 | Revoke UI للأدمن | **FAIL** | P1 |
| B.10.7 | تنزيل PDF فعلي | **FAIL** | P2 |

### B.11 — Employer Portal

| # | Requirement | Status | Priority |
|---|---|---|---|
| B.11.1 | Browse Candidates | **PASS** | — |
| B.11.2 | Browse Experts (موحَّد) | **FAIL** | **P0** |
| B.11.3 | Browse Training Providers (موحَّد) | **FAIL** | **P0** |
| B.11.4 | Dashboard مجاني preview قبل paywall | **FAIL** | **P0** |
| B.11.5 | Shortlist / Save | **FAIL** | P1 |
| B.11.6 | Contact / In-app messaging | **FAIL** | P2 |
| B.11.7 | Job Posting + Distribution | **FAIL** | P2 |
| B.11.8 | Subscription (mock) | **PASS** | — |

### B.12 — Training Provider Portal

| # | Requirement | Status | Priority |
|---|---|---|---|
| B.12.1 | Registration + Verification scaffold backend | **PASS** | — |
| B.12.2 | Registration UI | **FAIL** | **P0** |
| B.12.3 | Dashboard | **FAIL** | **P0** |
| B.12.4 | Programs Catalog | **FAIL** | P1 |
| B.12.5 | Referral Engine من needs_development | **FAIL** | P1 |
| B.12.6 | إصلاح HomeRoute (يقع حالياً على صفحة مرشح) | **FAIL** | **P0** |

### B.13 — Recruitment Expert Portal

| # | Requirement | Status | Priority |
|---|---|---|---|
| B.13.1 | Expert Registration + LinkedIn إلزامي | **PARTIAL** | **P0** |
| B.13.2 | Expert Verification workflow (admin review) | **FAIL** | **P0** |
| B.13.3 | Expert Dashboard (المقابلات القادمة) | **FAIL** | **P0** |
| B.13.4 | Live Interview Room (الخبير) | **FAIL** | **P0** |
| B.13.5 | Evaluation Form (6 أبعاد يدوي) | **FAIL** | **P0** |
| B.13.6 | Earnings / Payouts | **FAIL** | P2 |

### B.14 — Mentor Portal

| # | Requirement | Status | Priority |
|---|---|---|---|
| B.14.1 | Mentor Onboarding + Verification | **FAIL** | P1 |
| B.14.2 | Sessions Calendar | **FAIL** | P1 |
| B.14.3 | Public Profile في Advisory Marketplace | **PARTIAL** (المعروض حالياً بيانات وهمية ثابتة) | **P0** |

### B.15 — Admin Panel

| # | Requirement | Status | Priority |
|---|---|---|---|
| B.15.1 | Overview + Pipeline + Exceptions + Corp Verifications + Config + Audit | **PASS** | — |
| B.15.2 | Drill-down على مرشح | **FAIL** | P1 |
| B.15.3 | Revoke Verified Resume | **FAIL** | P1 |
| B.15.4 | Force Re-verify | **FAIL** | P2 |
| B.15.5 | Cheat Events Alerts | **FAIL** | P1 |

### B.16 — RBAC

| # | Requirement | Status | Priority |
|---|---|---|---|
| B.16.1 | كل route له roles filter صريح | **FAIL** (7 مسارات مفتوحة/خاطئة) | **P0** |
| B.16.2 | HomeRoute يوجّه كل role لـ dashboard مناسبة | **FAIL** | **P0** |
| B.16.3 | Header tabs صحيحة لكل role | **FAIL** (4 أدوار بـ tabs خاطئة) | **P0** |
| B.16.4 | Backend `require_role` على كل endpoint حساس | **PARTIAL** | P1 |

### B.17 — AWS Integration (لم يتغير)

| # | Service | Status | Priority |
|---|---|---|---|
| B.17.1 | S3 | **PASS** | — |
| B.17.2 | Bedrock | **مُحاكى Emergent LLM** | P2 (يعمل وظيفياً) |
| B.17.3 | Textract | **بديل PyMuPDF + Tesseract** | P3 |
| B.17.4 | Transcribe | **FAIL** | **P0** (لـ AI interview analysis حقيقي) |
| B.17.5 | Rekognition | **FAIL** | **P0** (لـ anti-cheat + face match) |
| B.17.6 | Chime SDK | **FAIL** (MediaRecorder) | P2 |
| B.17.7 | MediaConvert | **FAIL** | P3 |
| B.17.8 | SES / SNS | **FAIL** | P1 (إشعارات) |
| B.17.9 | CloudFront | **FAIL** | P3 |

### B.18 — Configuration Engine

| # | Requirement | Status | Priority |
|---|---|---|---|
| B.18.1 | 24 سياسة قابلة للتعديل live | **PASS** | — |
| B.18.2 | Validation (crs weights = 1.0) | **FAIL** | P2 |
| B.18.3 | History لتعديلات السياسات | **PARTIAL** | P3 |

### B.19 — Audit Logs & Consents

| # | Requirement | Status | Priority |
|---|---|---|---|
| B.19.1 | تسجيل كل الإجراءات الحساسة | **PASS** | — |
| B.19.2 | User Consents مخزّنة | **PASS** | — |
| B.19.3 | Admin يستعرض consents | **FAIL** | P2 |
| B.19.4 | PDPL export / حق الحذف | **FAIL** | P1 |

### B.20 — Database

| # | Requirement | Status | Priority |
|---|---|---|---|
| B.20.1 | Collections متوافقة مع PRD | **PARTIAL** | P1 |
| B.20.2 | `db.experts` مرتبطة بـ `users` | **FAIL** | **P0** |
| B.20.3 | `cv_extractions` collection فعلية | **FAIL** (محتواها داخل cv_profiles) | P2 |
| B.20.4 | Indexes كافية | **PASS** | — |
| B.20.5 | BaseDocument / PyObjectId pattern | **PARTIAL** | P3 |

---

## C) قائمة الإصلاحات مرتّبة حسب الأولوية

### 🔴 P0 — Critical (يجب قبل أي تطوير جديد) — 14 بند

| # | بند | Effort | Tracking |
|---|---|---|---|
| P0-1 | **حذف QR + شارة Verified قبل التحقق** (B.10.4, A.6.1, A.6.2) | XS | يستعيد الثقة |
| P0-2 | **إيقاف legacy fallback في `/verify/{token}`** (B.10.5, A.6.3) | XS | يستعيد الثقة |
| P0-3 | **توحيد candidate + seeker في حساب واحد** (A.1, B.1.1) | M | UX رئيسي |
| P0-4 | **مراجعة RBAC شاملة (App.js + Header + backend)** (A.2, B.16.1-3) | S→M | حوكمة |
| P0-5 | **إعادة هيكلة `db.experts` لربطها بـ users.role** (B.7.1, B.20.2) | L | بنية تحتية |
| P0-6 | **Expert Portal كامل (onboarding + dashboard + evaluation UI)** (B.13, A.5) | XL | بنية المنصة |
| P0-7 | **إيقاف محاكاة `expert_score` الرياضية** (B.9.3) | XS بعد P0-6 | الثقة في CRS |
| P0-8 | **Training Provider Portal + إصلاح HomeRoute** (B.12, A.4) | L | بوابة كاملة |
| P0-9 | **Employer Portal موحَّد (3 خدمات + preview قبل paywall)** (B.11.2-4, A.3) | L | بوابة كاملة |
| P0-10 | **Mentor Portal (Marketplace حقيقي بدلاً من بيانات وهمية)** (B.14.3) | M | تكامل مع Advisory |
| P0-11 | **توحيد لغة Assessment + post-validation** (A.7, B.5.2) | S | UX التقييم |
| P0-12 | **Anti-Cheat: copy/paste + Fullscreen + Camera consent** (B.6.2, B.6.4, B.6.6) | M | حوكمة التقييم |
| P0-13 | **AI Interview Analysis يقرأ Transcribe الفعلي** (B.8.2, B.17.4) | L | الثقة في AI |
| P0-14 | **LinkedIn setup خاص للخبير/المرشد** (B.3.2) | S | إغلاق حلقة |

**Total P0 Effort: ≈ 22-27 يوم عمل (single developer)**

### 🟠 P1 — High (قبل إطلاق إنتاجي)

| # | بند | Effort |
|---|---|---|
| P1-1 | فرع UI لـ needs_development و failed (B.2.3) | M |
| P1-2 | منع تخطّي المراحل (B.2.4) | S |
| P1-3 | Backend `require_role` صارمة على كل endpoint (B.16.4) | S |
| P1-4 | Fallback question bank لـ assessment (B.5.3) | M |
| P1-5 | Anti-Cheat: right-click + multi-monitor + admin alerts (B.6.3, B.6.5, B.6.7) | M |
| P1-6 | Expert يؤكد/يرفض الحجز (B.7.4) | M |
| P1-7 | Revoke Verified Resume من Admin (B.15.3) | XS |
| P1-8 | Mentor onboarding + sessions calendar (B.14.1-2) | L |
| P1-9 | Shortlist في Employer Portal (B.11.5) | S |
| P1-10 | Training Provider: programs + referrals (B.12.4-5) | L |
| P1-11 | Admin: drill-down candidate + cheat alerts (B.15.2, B.15.5) | M |
| P1-12 | PDPL export / حق الحذف (B.19.4) | M |
| P1-13 | SES/SNS notifications (B.17.8) | M |

### 🟡 P2 — Medium (تحسينات إنتاجية)

| # | بند | Effort |
|---|---|---|
| P2-1 | Chime SDK live video (B.7.5) | XL |
| P2-2 | تنزيل PDF فعلي للـ Verified Resume (B.10.7) | S |
| P2-3 | Force Re-verify candidate (B.15.4) | S |
| P2-4 | Manual review عند فشل grading (B.5.4) | S |
| P2-5 | Contact / messaging في Employer Portal (B.11.6) | M |
| P2-6 | Job posting (B.11.7) | L |
| P2-7 | Earnings/Payouts للخبير (B.13.6) | M |
| P2-8 | Validation للـ Config (B.18.2) | XS |
| P2-9 | Admin consents UI (B.19.3) | S |
| P2-10 | Hallucination guards في CV extraction (B.4.4) | S |
| P2-11 | State transition validator (B.2.5) | S |
| P2-12 | AI/expert consistency check (B.8.3) | S |
| P2-13 | `cv_extractions` collection فعلية (B.20.3) | XS |
| P2-14 | Bedrock الفعلي (B.17.2) | L |

### 🟢 P3 — Future (Phase-2/3)

| # | بند | Effort |
|---|---|---|
| P3-1 | UI لإصدارات CV (B.4.5) | S |
| P3-2 | MediaConvert highlights (B.7.8) | L |
| P3-3 | CloudFront (B.17.9) | M |
| P3-4 | BaseDocument/PyObjectId refactor (B.20.5) | M |
| P3-5 | Configuration history UI (B.18.3) | S |
| P3-6 | Textract الحقيقي (B.17.3) | M |

---

## D) نسبة المطابقة المُحدَّثة

| المحور | الوزن | النسبة | المساهمة |
|---|---|---|---|
| Identity & Roles (B.1) | 8% | 25% | 2.0% |
| Candidate Verification Journey (B.2) | 10% | 70% | 7.0% |
| LinkedIn Policy (B.3) | 4% | 80% | 3.2% |
| CV/PDF/OCR (B.4) | 6% | 90% | 5.4% |
| Assessment (B.5) | 6% | 60% | 3.6% |
| Anti-Cheat (B.6) | 5% | 20% | 1.0% |
| Expert Matching + Interview (B.7) | 7% | 20% | 1.4% |
| AI Interview Analysis (B.8) | 5% | 45% | 2.25% |
| CRS Engine (B.9) | 5% | 50% | 2.5% |
| Verified Resume + QR (B.10) | 5% | 50% | 2.5% |
| Employer Portal (B.11) | 6% | 35% | 2.1% |
| Training Provider Portal (B.12) | 5% | 10% | 0.5% |
| Recruitment Expert Portal (B.13) | 6% | 5% | 0.3% |
| Mentor Portal (B.14) | 3% | 5% | 0.15% |
| Admin Panel (B.15) | 4% | 70% | 2.8% |
| RBAC (B.16) | 6% | 30% | 1.8% |
| AWS Integration (B.17) | 3% | 25% | 0.75% |
| Configuration Engine (B.18) | 2% | 80% | 1.6% |
| Audit & Consents (B.19) | 2% | 65% | 1.3% |
| Database Architecture (B.20) | 2% | 70% | 1.4% |
| **الإجمالي** | **100%** | | **≈ 43.05%** |

### 📊 نسبة المطابقة الحقيقية: **≈ 43%**

> الرقم الفعلي **أقل** من تدقيق المرّة السابقة (66%) لسببين:
> 1. التدقيق الجديد أعاد قياس الـ Identity & Roles + 3 portals بشكل مستقل ⇒ كشف 0%/5%/10% حقيقية حيث كانت مخفية تحت "scaffold"
> 2. الـ portals الناقصة (Expert/Mentor/TP) تمثل ≈25% من المنتج المتفق عليه
>
> القيمة الإنتاجية الحقيقية للمنصة كـ"بنية ثقة عاملة" حالياً **≈ 43%** من الـ MVP المعتمد.

---

## E) ما هو "PASS" بالكامل دون قلق

✅ CV Extraction (9 حقول كاملة + OCR)
✅ LinkedIn Policy للمرشح
✅ Exception Workflow
✅ State Machine (تتبع المراحل + history)
✅ Admin Panel الأساسية (6 تبويبات)
✅ Configuration Engine (24 سياسة)
✅ Audit Logs + Consents
✅ Verified Resume HTML + Verification ID + صلاحية
✅ Public Verification Page (للـ tokens الصالحة)
✅ S3 Integration

---

## F) ما هو "FAIL" يحتاج إصلاح فوري (P0)

❌ توحيد candidate + seeker
❌ Expert Portal (0%)
❌ Mentor Portal (5%)
❌ Training Provider Portal (10%)
❌ Employer Portal الموحَّد
❌ QR + Verified status قبل التحقق
❌ Public verify يقبل tokens مرشح
❌ db.experts بيانات وهمية
❌ expert_score محاكى رياضياً
❌ AI interview لا يقرأ الفيديو الفعلي
❌ RBAC مفتوح في 7 routes
❌ HomeRoute training_provider → صفحة مرشح
❌ Header tabs خاطئة لـ 4 أدوار
❌ Assessment language mismatch
❌ Anti-Cheat سطحي (copy/paste/fullscreen/camera)
❌ LinkedIn setup للخبير/المرشد

---

## G) خطة استرداد مُقترَحة (للنقاش)

أقترح موجتين قبل أي feature جديدة:

### الموجة 1 — **Trust + Identity Foundation** (≈ 1 أسبوع)
- P0-1, P0-2: حذف QR/Verified premature + legacy fallback (نصف يوم)
- P0-3: توحيد candidate + seeker (2 يوم)
- P0-4: RBAC شامل + HomeRoute fix (1 يوم)
- P0-11, P0-12: لغة Assessment + anti-cheat (3 أيام)
- P0-14: LinkedIn setup للخبير/المرشد (نصف يوم)

### الموجة 2 — **Portals + Real Trust** (≈ 3-4 أسابيع)
- P0-5: إعادة هيكلة db.experts (1 يوم)
- P0-6: Expert Portal كامل (5-7 أيام)
- P0-7: إزالة محاكاة expert_score (نصف يوم بعد P0-6)
- P0-8: Training Provider Portal (3 أيام)
- P0-9: Employer Portal موحَّد + preview (3-4 أيام)
- P0-10: Mentor Portal (2 يوم)
- P0-13: AI interview = Transcribe حقيقي (3-4 أيام)

**إجمالي الإصلاح P0: ≈ 4-5 أسابيع developer واحد.**

بعد إنجاز P0 الكامل، نسبة المطابقة المتوقّعة: **≈ 80-85%** — وعندها تصبح المنصة جاهزة فعلياً لإطلاق MVP موثوق.

---

**انتهى التقرير. لا تعديلات بُذلت. بانتظار قرارك بأولويات الإصلاح.**
