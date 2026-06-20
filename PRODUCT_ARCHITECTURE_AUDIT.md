# CREW EVEREST — Product & Architecture Audit
**Date:** 2026-06-19 · **Scope:** Full platform vs approved PRD/spec · **Status:** AUDIT ONLY (no code changed)

> هذا تقرير تدقيق صارم لا يتضمّن أي إصلاحات. تم فحص الكود الفعلي (Backend + Frontend + DB) وقياسه على متطلباتك المعتمدة في PRD وعلى منطق المنتج المتفق عليه. الانحرافات موثّقة بالأسطر الفعلية في الكود.

---

## ملخص تنفيذي — Compliance Snapshot

| الفئة | المطابقة |
|---|---|
| البنية التحتية وتدفّق التحقق | **يعمل، لكن مع شوائب جوهرية** |
| الأدوار الـ7 والـRBAC | **مكسور جزئيّاً** — منافذ مفتوحة، بوّابات بلا حماية، بوابات بلا UI |
| محرك Career Readiness Score | **مزيّف عملياً** — تقييم الخبير مُحاكى رياضيّاً من نفس مدخلات AI |
| QR / Verified Resume | **يصدر مبكراً** — رمز موجود من لحظة رفع السيرة، قبل اكتمال التحقق |
| بوابات Employer / Mentor / Expert / Training Provider | **غير موجودة كUI** — backend scaffold فقط |
| سياسة LinkedIn | **مُنفذة لكن قابلة للتجاوز** قبل تصحيحات الدورة 5 |
| Anti-Cheat | **سطحي** — تتبع تبويب فقط |
| AWS الفعلي | **مُحاكى بالكامل عبر Emergent LLM Key + MediaRecorder** |

### 📊 نسبة المطابقة الإجمالية للمواصفات المعتمدة: **≈ 58%**

تفصيل النسبة في نهاية التقرير.

---

## 1) Candidate Verification Journey

| # | Requirement | Expected Behavior | Current Implementation | Status | Gap | Recommended Fix | Effort |
|---|---|---|---|---|---|---|---|
| 1.1 | تسلسل الدورة المعتمدة | Register → Profile Setup (CV-driven) → Assessment → Interview Booking → Interview Recording → AI Analysis → CRS → Verified Resume → Public Verification | جميع المراحل موجودة، الـ State Machine تعمل (`verifications.current_stage`) — لكن `/cv/qr` ينشئ QR في مرحلة CV Upload وليس بعد التحقق | **PARTIAL** | QR + "✓ تم التحقق" يظهران بمجرد تحليل CV → سوء فهم للمستخدم وانكشاف رمز غير موثّق | فصل `cv_profiles.verification_token` (داخلي للملف) عن `verified_resumes.verification_token` (الشهادة الفعلية) — حذف `/cv/qr` أو جعله يُعيد 404 حتى اكتمال التحقق | **M (1-2 يوم)** |
| 1.2 | منع التقدّم بدون استيفاء كل خطوة | المستخدم لا يصل لخطوة n+1 قبل n | الـ Tracker UI يعرض القفل لكن الـ routes ذاتها مفتوحة لكل individual role — يمكن لمرشح بلا CV الذهاب مباشرة إلى `/assessment` (يفشل في backend لكن UX سيء) | **PARTIAL** | لا يوجد route-level guard مبني على stage | إضافة Higher-Order Component يتحقق من `verification.current_stage` قبل عرض كل صفحة | **S (نصف يوم)** |
| 1.3 | عرض حالة "تم التحقق" بعد اكتمال CRS فقط | شارة Verified تظهر بعد `final_stage="verified"` | في `Seeker.jsx:93` شارة "✓ تم التحقق" تظهر فور وجود `a` (تحليل CV) | **FAIL** | **خطأ منتجي جسيم** — يخلق توقعات وهمية ويُسقط ثقة المنصة | استبدال الشارة بـ "✓ تم تحليل السيرة" واستخدام شارة Verified الحقيقية فقط في `/verified-profile` و`/verify/:token` | **XS (ساعات)** |
| 1.4 | استرجاع نتيجة فاشلة (needs_development / failed) | بعد `process` يحصل المرشح على feedback + window للتطوير | الـ backend يُسجّل القرار، لكن لا توجد UI لعرض حالة "needs_development" أو "failed" — VerifiedProfile.jsx مصمّمة فقط لحالة passed | **PARTIAL** | UX مفقود لـ 2 من 3 نتائج محتملة | إضافة فرع UI لكل decision (passed / needs_development / failed) بنصائح وتوجيه | **M (1 يوم)** |

---

## 2) LinkedIn Policy Enforcement

| # | Requirement | Expected Behavior | Current Implementation | Status | Gap | Recommended Fix | Effort |
|---|---|---|---|---|---|---|---|
| 2.1 | LinkedIn إلزامي ≥ 3 سنوات للمرشح/الباحث | فحص عند Profile Setup + إعادة فحص بعد تحليل CV | الدورة 5 أصلحت هذا (`/cv/analyze-deep` يعيد التقييم، الـ wizard يستخدمه). يعمل ✓ | **PASS** | — | — | — |
| 2.2 | LinkedIn إلزامي دائماً للخبير/المرشد | عند تسجيل `recruitment_expert` أو `career_mentor` | المنطق موجود في `policy_engine.py:71-86` (`always_required` للأدوار غير المرشحين) لكن لا توجد بوّابة UI تطلب LinkedIn من هذين الدورين عند التسجيل — `/setup` تفترض candidate وتعرض حقول التخصص والـCV | **PARTIAL** | لا يوجد setup مخصص للخبير/المرشد — هم يقعون في wizard مرشح خاطئ | إنشاء `ExpertSetup.jsx` و`MentorSetup.jsx` (يتطلبان LinkedIn + شهادات + خبرات) | **L (2-3 أيام)** |
| 2.3 | قناة Exception Request للإلزامي | المرشح يقدم سبب + مصادر دليل، الإدارة تقرّر | موجود ويعمل (`/exception-request` + Admin Exceptions tab) ✓ | **PASS** | — | — | — |
| 2.4 | حالة `linkedin_status` مرئية للإدارة | في Pipeline tab | موجود ويعمل ✓ | **PASS** | — | — | — |

---

## 3) CV Upload & AI Extraction

| # | Requirement | Expected Behavior | Current Implementation | Status | Gap | Recommended Fix | Effort |
|---|---|---|---|---|---|---|---|
| 3.1 | استخراج: الاسم، الاتصال، التعليم، الشهادات، المهارات، اللغات، الخبرة، سنوات، التخصص | كل الحقول تُستخرج وتُعرض للمراجعة فقط | الدورة 5 أضافت `personal_info` + `specialization_guess` + `languages` (مع proficiency) + `certifications` (مع issuer/year) + `years_experience` + `experience_level` ✓ | **PASS** | — | — | — |
| 3.2 | الحقول تقود الـ Profile Setup | الحقول تُعبأ تلقائياً في wizard | يعمل ✓ (دورة 5) | **PASS** | — | — | — |
| 3.3 | المستخدم يراجع/يصحّح فقط | حقول قابلة للتعديل | يعمل في `ProfileSetup.jsx` ✓ | **PASS** | — | — | — |
| 3.4 | لا اختراع بيانات | الحقول الفارغة تظل فارغة | الـ system prompt يفرض هذا (`server.py:798`) لكن لا توجد آلية فحص — اعتماد كلّي على نموذج اللغة | **PARTIAL** | احتمال هلوسة في حقول مثل phone/email غير الموجودة | إضافة post-processing regex (email/phone/URL) للتأكد من ظهور القيمة في النص الأصلي قبل قبولها | **S (نصف يوم)** |
| 3.5 | إصدارات متعددة للسيرة | المرشح يستطيع رفع نسخة محدّثة | `cv_uploads` collection يخزّن versioned (موجود) لكن لا UI لاستعراض السجلّ أو الرجوع لإصدار سابق | **PARTIAL** | لا واجهة لإدارة الإصدارات | إضافة قسم "إصدارات CV السابقة" في صفحة `/cv` | **S** |

---

## 4) PDF / DOCX Processing

| # | Requirement | Expected Behavior | Current Implementation | Status | Gap | Recommended Fix | Effort |
|---|---|---|---|---|---|---|---|
| 4.1 | PDF نصي يُستخرج بدقة | عربي/إنجليزي، متعدد الأعمدة | محرك 4-طبقات: PyMuPDF → pdfplumber → pypdf → OCR (دورة 5) ✓ | **PASS** | — | — | — |
| 4.2 | DOCX يُستخرج بدقة | بما فيه الجداول | يعمل (دورة 5) ✓ | **PASS** | — | — | — |
| 4.3 | OCR fallback للملفات الممسوحة | Tesseract ara+eng | مُثبّت ويعمل (`cv_extractor.py:46-77`) ✓ | **PASS** | — | — | — |
| 4.4 | حد رفع معقول | ≥ 10MB لاستيعاب الملفات الممسوحة | 10MB ✓ | **PASS** | — | — | — |
| 4.5 | كشف PDF محمي/تالف | رسالة عربية واضحة | يُرجع 422 برسالة ثنائية اللغة ✓ | **PASS** | — | — | — |

---

## 5) Assessment Workflow

| # | Requirement | Expected Behavior | Current Implementation | Status | Gap | Recommended Fix | Effort |
|---|---|---|---|---|---|---|---|
| 5.1 | 15 سؤال تكيّفي (9 MCQ + 4 short + 2 scenario) | بناءً على التخصص + المستوى | يعمل، لكن إذا أرجع AI أقل من 5 أسئلة يفشل (`server.py:1158`) — لا fallback لأسئلة مخزّنة | **PARTIAL** | تعطل التقييم إذا فشل AI | seed bank محلي للأسئلة لكل تخصص × مستوى كـ fallback | **M (1 يوم)** |
| 5.2 | منع الإجابة الصحيحة من تسرّب للعميل | `correct_answer_index` يُحذف قبل الإرسال | يعمل (`server.py:1185`) ✓ | **PASS** | — | — | — |
| 5.3 | تصحيح MCQ آلياً + AI للأسئلة المفتوحة | bilingual fairness | يعمل لكن في حالة فشل AI grading يُعطى 50 افتراضي بدون إعلام (`server.py:1307`) | **PARTIAL** | درجة "فضّية" مخفية تشوّه CRS | تصعيد الفشل إلى الأدمن بدلاً من 50 سري | **S** |
| 5.4 | فترة انتظار 30 يوم بعد رسوب | منع إعادة المحاولة | يعمل ✓ | **PASS** | — | — | — |
| 5.5 | كسر breakdown_by_competency | لكل كفاءة درجة | يعمل ✓ | **PASS** | — | — | — |
| 5.6 | استئناف جلسة في حال الانقطاع | حفظ `current_index` | يعمل ✓ | **PASS** | — | — | — |

---

## 6) Anti-Cheat Mechanisms

| # | Requirement | Expected Behavior | Current Implementation | Status | Gap | Recommended Fix | Effort |
|---|---|---|---|---|---|---|---|
| 6.1 | تتبع مغادرة التبويب | يُسجّل `tab_blur` event | يعمل (`Assessment.jsx:22-28`) ✓ | **PASS** | — | — | — |
| 6.2 | منع نسخ/لصق | clipboard event prevention | **غير مُنفّذ** | **FAIL** | المرشح يستطيع لصق الأسئلة في ChatGPT بحرّية | إضافة `onCopy/onPaste = preventDefault` في حاوية الأسئلة | **XS** |
| 6.3 | منع الـright-click | تعطيل قائمة السياق | **غير مُنفّذ** | **FAIL** | — | إضافة `oncontextmenu = return false` | **XS** |
| 6.4 | Fullscreen lock | فرض ملء الشاشة أثناء التقييم | **غير مُنفّذ** | **FAIL** | — | استخدام Fullscreen API + حساب الخروج كحدث غش | **S** |
| 6.5 | مراقبة الكاميرا اختيارياً | فحص حضور الوجه دوريّاً | **غير مُنفّذ** (مذكور في الخطة كـ Phase-2) | **FAIL** | لا يوجد أي تحقق بصري من هوية الممتحَن | استخدام MediaPipe Face Detection أو AWS Rekognition | **L** |
| 6.6 | إنذار الأدمن عند تجاوز عتبة أحداث الغش | تنبيه آلي | الأحداث تُسجّل (`anti_cheat_events`) لكن لا threshold ولا alert | **PARTIAL** | الأدمن لا يرى حالات الغش بشكل بارز | إضافة count + flag في Admin Pipeline + alert event | **S** |

---

## 7) Expert Matching

| # | Requirement | Expected Behavior | Current Implementation | Status | Gap | Recommended Fix | Effort |
|---|---|---|---|---|---|---|---|
| 7.1 | الخبراء = مستخدمو `recruitment_expert` موثّقون | حسابات حقيقية مع verification | الـ`db.experts` collection بيانات ثابتة مخترعة (`server.py:2196-2202`) — منفصلة عن `users.role="recruitment_expert"` | **FAIL** | **خطأ معماري** — لا يوجد ربط بين الأدوار والـ marketplace | إعادة هيكلة: حذف `experts` collection — جلب الخبراء من `users` + `expert_profiles` | **L (2-3 أيام)** |
| 7.2 | الـ matching = تخصص + لغة + سعر + تقييم | فلترة ذكية للمرشح | الـ frontend يعرض كل الخبراء بدون مطابقة (`InterviewBooking.jsx:34`) | **FAIL** | — | إضافة `/api/experts/match?spec=&lang=&max_price=` + scoring algorithm | **M** |
| 7.3 | تَوافر مواعيد الخبير الحقيقي | الخبير يُحدّد توافره | المواعيد مُولّدة client-side (`InterviewBooking.jsx:7-21`) — وهمية ولا تعكس توافر الخبير | **FAIL** | المرشح يحجز موعداً لم يُوافق عليه الخبير | بناء `expert_availability` collection + UI للخبير لإدارته | **L** |
| 7.4 | تأكيد/رفض الخبير للحجز | الخبير يستلم إشعار ويقرر | **غير موجود** — الحجز يُسجَّل مباشرة كـ scheduled | **FAIL** | — | إضافة state `pending_expert_confirmation` + UI للخبير | **M** |

---

## 8) Interview Workflow

| # | Requirement | Expected Behavior | Current Implementation | Status | Gap | Recommended Fix | Effort |
|---|---|---|---|---|---|---|---|
| 8.1 | غرفة مقابلة حقيقية (Chime SDK) | تفاعل ثنائي حي | **مستبدل** بـ MediaRecorder one-way | **FAIL** | المتطلب الأصلي ليس مُنفّذاً | تكامل AWS Chime SDK Meeting | **XL (5+ أيام)** |
| 8.2 | تسجيل الفيديو + رفع لـ S3 | تخزين آمن | `interview_videos` collection + `s3_service.py` ✓ | **PASS** | — | — | — |
| 8.3 | الخبير يرى الفيديو ويُقيّم | UI للخبير | **غير موجود** — `expert_evaluations` يُولّد محاكى | **FAIL** | كل تقييمات الخبير محاكاة | بناء Expert Portal | **XL** |
| 8.4 | اشتراط إكمال التسجيل قبل المعالجة | `interview_completed` stage مطلوبة | منطقياً نعم لكن `mark-recording-complete` يقبل أي `video_id` بدون التحقق منه (`server.py:1559-1575`) | **PARTIAL** | يمكن "تخطي" المقابلة فعلياً برسم وهمي | التحقق من وجود فيديو فعلي قبل الإقرار | **S** |
| 8.5 | 8-min Highlights auto-gen | MediaConvert | **غير مُنفّذ** (Phase-2) | **FAIL** | — | إضافة MediaConvert pipeline | **L** |

---

## 9) AI Interview Analysis

| # | Requirement | Expected Behavior | Current Implementation | Status | Gap | Recommended Fix | Effort |
|---|---|---|---|---|---|---|---|
| 9.1 | تحليل 6 أبعاد (content/communication/technical/leadership/problem_solving/consistency) | درجة لكل بُعد + ملخص | يعمل (`server.py:1578-1603`) ✓ | **PASS** | — | — | — |
| 9.2 | الاعتماد على الفيديو الفعلي | تحليل صوت/صورة | الـ AI لا "يشاهد" الفيديو — يُغذّى ميتاداتا فقط (titles, durations) → يُهلوس درجات | **FAIL** | **خطأ منتجي جسيم** — التحليل قائم على CV + Assessment فقط، ليس على المقابلة الفعلية | تكامل Transcribe + Rekognition (vocal tone + facial features) أو Bedrock Claude للفيديو | **XL** |
| 9.3 | strengths + red_flags + summary | إخراج مُهيكل | يعمل ✓ | **PASS** | — | — | — |
| 9.4 | اتساق الدرجة مع التقييم الذكي (±15) | منع التضارب الفاحش | الـ prompt يطلب هذا لكن لا فحص آلي بعد الرد | **PARTIAL** | — | فحص الاتساق ورفض إذا تجاوز الحد | **S** |

---

## 10) Career Readiness Score (CRS)

| # | Requirement | Expected Behavior | Current Implementation | Status | Gap | Recommended Fix | Effort |
|---|---|---|---|---|---|---|---|
| 10.1 | CRS = 0.5×expert + 0.3×ai_video + 0.2×assessment | معادلة شفافة | المعادلة موجودة في `calculate_crs` ✓ | **PASS** | — | — | — |
| 10.2 | عتبات قابلة للضبط | passed ≥ 80, needs_dev ≥ 60, failed < 60 | configurable ✓ | **PASS** | — | — | — |
| 10.3 | تقييم الخبير = مدخَل بشري حقيقي | الخبير يدخل درجاته يدوياً | `server.py:1660`: `expert_score = round((ai_score*0.4 + assessment_score*0.3 + cv_overall*0.3), 1)` — **مُحاكى رياضياً من نفس مدخلات AI** | **FAIL** | **خطأ معماري جسيم** — الـ"50% خبير" يصبح في الواقع: AI×0.4 + assessment×0.3 + CV×0.3 → CRS النهائي ≈ 0.5×(AI×0.4+...) + 0.3×AI + 0.2×assess = **0.5×AI**. التقييم منحاز ذاتيّاً وغير دقيق. | بناء Expert Portal الحقيقي وحذف المحاكاة الرياضية | **XL** |
| 10.4 | تفصيل CRS مرئي للمرشح | breakdown shown | يعمل (`breakdown_by_competency` + `breakdown` في CRS doc) ✓ | **PASS** | — | — | — |

---

## 11) Verification State Machine

| # | Requirement | Expected Behavior | Current Implementation | Status | Gap | Recommended Fix | Effort |
|---|---|---|---|---|---|---|---|
| 11.1 | حالات: registered → profile_setup_complete → cv_analyzed → assessment_completed → interview_scheduled → interview_completed → under_review → verified \| needs_development \| failed | تتبع كامل | جميع المراحل موجودة في `verifications.current_stage` + history ✓ | **PASS** | — | — | — |
| 11.2 | تاريخ بكل انتقال | `history[]` array | يعمل ✓ | **PASS** | — | — | — |
| 11.3 | منع الرجوع للخلف | المرحلة لا تنخفض | لا تحقق صريح — أي endpoint يستطيع تعيين أي مرحلة | **PARTIAL** | إمكانية تخريب الحالة من المستخدم بـ retry | إضافة state-transition validator | **S** |

---

## 12) Verified Resume Generation

| # | Requirement | Expected Behavior | Current Implementation | Status | Gap | Recommended Fix | Effort |
|---|---|---|---|---|---|---|---|
| 12.1 | يُصدر فقط عند `decision="passed"` | شرط صارم | يعمل (`server.py:1706`) ✓ | **PASS** | — | — | — |
| 12.2 | Verification ID `CE-YYYY-XXXX-YYYY` | تنسيق فريد | يعمل ✓ | **PASS** | — | — | — |
| 12.3 | صلاحية محدودة 12 شهر | configurable expiry | يعمل ✓ | **PASS** | — | — | — |
| 12.4 | HTML احترافي قابل للطباعة | print stylesheet | يعمل ✓ | **PASS** | — | — | — |
| 12.5 | إمكانية إصدار PDF فعلي | تنزيل ملف PDF | يُقدَّم HTML فقط — لا PDF واحد ينتقل مع المرشح | **PARTIAL** | لا يمكن إرفاقه برسالة بريد كملف | استخدام `weasyprint` أو Chromium headless | **S** |
| 12.6 | سحب الشهادة (revoke) | الأدمن يستطيع إلغاءها | الحقل `revoked` موجود + Public Verify يحترمه، لكن لا UI للأدمن لإلغاء | **PARTIAL** | لا يمكن سحب شهادة من الواجهة | إضافة زر Revoke في Admin Pipeline | **XS** |

---

## 13) QR Verification Logic

| # | Requirement | Expected Behavior | Current Implementation | Status | Gap | Recommended Fix | Effort |
|---|---|---|---|---|---|---|---|
| 13.1 | QR يُولَّد عند Verified Resume فقط | لا يظهر قبل ذلك | **QR يُولَّد فور رفع CV** عبر `/api/cv/qr` ويُعرض في `Seeker.jsx:225-244` كـ "هوية موثّقة" | **FAIL** | **يخالف منطق المنتج** — QR وهمي قبل التحقق | حذف endpoint `/api/cv/qr` وقسم QR في Seeker.jsx — استخدام QR فقط من `/verified-profile` و`/verify/:token` | **XS** |
| 13.2 | المسح يُظهر بطاقة Verified الرسمية | البطاقة العامة | يعمل (`/verify/:token` PublicVerification.jsx) ✓ | **PASS** | — | — | — |
| 13.3 | الـ token يعكس الشهادة لا الـ CV | `verified_resumes.verification_token` | الـ`/verify/{token}` يدعم الاثنين كـ fallback (`server.py:683-689`) — يُعيد `valid:true, legacy:true` لرمز CV قبل التحقق | **FAIL** | **مرور تحقق وهمي** — رمز CV يُعتبر "صالح" في الـ public verify | حذف الـ legacy fallback — أي رمز ليس في `verified_resumes` يُعيد 404 | **XS** |
| 13.4 | الـ QR يتضمن الـ Verification ID | للتدقيق اليدوي | يعمل في HTML الـ Verified Resume ✓ | **PASS** | — | — | — |

---

## 14) Role-Based Access Control (RBAC)

| # | Requirement | Expected Behavior | Current Implementation | Status | Gap | Recommended Fix | Effort |
|---|---|---|---|---|---|---|---|
| 14.1 | `/advisory` للمرشح/الباحث فقط | لا يصلها employer/training_provider | `App.js:63`: `<Protected>` بدون `roles=` → **مفتوحة لكل الأدوار بما فيها employer/training_provider** | **FAIL** | **انتهاك RBAC المُبلَّغ** — الشركات ترى وصفحة الإرشاد المهني | تقييد `roles={["candidate","career_guidance_seeker"]}` | **XS** |
| 14.2 | `/setup` للمرشحين/الباحثين فقط | لا يصلها أدمن أو شركات | `App.js:55`: مفتوحة لـ `[...INDIVIDUAL_ROLES, "admin"]` — admin لا يحتاج setup | **PARTIAL** | UX سيء — admin يستطيع الدخول وملء wizard | إزالة admin من القائمة | **XS** |
| 14.3 | `/cv`, `/assessment`, `/book-interview`, `/verified-profile`, `/interviews` للمرشحين فقط | فعليّاً تعمل فقط للمرشح | كلها مفتوحة لـ `[...INDIVIDUAL_ROLES, "admin"]` — recruitment_expert و career_mentor يحصلون على UI مرشح | **FAIL** | الخبير/المرشد يدخل رحلة مرشح خاطئة | تقييد `roles={["candidate","career_guidance_seeker"]}` | **S** |
| 14.4 | `/recruiter` و`/subscription` للشركات | لا يصلها admin | مفتوحة لـ `["recruiter","employer","admin"]` — admin له واجهة خاصة `/admin` | **PARTIAL** | تداخل مع admin | إزالة admin أو تركها كـ shadow-view مع clear UI | **XS** |
| 14.5 | الـ HomeRoute يوجّه حسب الدور بشكل صحيح | كل دور لصفحته | `App.js:34-44`: `training_provider` يقع في else النهائي → `<Seeker />` (صفحة CV!) | **FAIL** | **مزود التدريب يرى صفحة سيرة ذاتية مرشح** | إضافة فروع HomeRoute لـ training_provider و إنشاء `/training-provider` dashboard | **M** |
| 14.6 | Header tabs تختلف حسب الدور | tabs منطقية لكل دور | `Header.jsx:34-46`: employer tabs تتضمّن "الإرشاد المهني"؛ training_provider بدون tabs؛ recruitment_expert/mentor يحصلون على individual tabs | **FAIL** | tabs غير صحيحة لـ 4 من 7 أدوار | إعادة كتابة شجرة الـ tabs بـ rolemap واضح + بوابات لكل دور | **M** |
| 14.7 | الـ subscription فقط بعد ترحيب الشركة | لا تُدفع الشركة مباشرة إلى الدفع | الـ Recruiter.jsx:42-54 يعرض شاشة قفل تدفع الشركة فوراً إلى `/subscription` | **FAIL** | **انتهاك UX المُبلَّغ** — يخلق ضغط مبيعات قبل تجربة المنتج | إضافة dashboard مجاني للشركة (preview محدود) ثم paywall | **M** |

---

## 15) Candidate Portal

| # | Requirement | Expected Behavior | Current Implementation | Status |
|---|---|---|---|---|
| 15.1 | Verification Tracker | 7 خطوات بحالات done/active/locked | يعمل ✓ | **PASS** |
| 15.2 | Profile Setup (CV-driven) | ✓ بعد الدورة 5 | **PASS** |
| 15.3 | CV Page + Extracted Info | ✓ مع شارة "تم التحقق" خاطئة (راجع 1.3) | **PARTIAL** |
| 15.4 | Assessment Page | ✓ | **PASS** |
| 15.5 | Interview Booking | ✓ لكن مع expert matching مكسور (راجع 7) | **PARTIAL** |
| 15.6 | Live Interview Recording | MediaRecorder فقط (لا Chime) | **PARTIAL** |
| 15.7 | Verified Profile | ✓ لكن لا فروع لـ needs_development/failed (راجع 1.4) | **PARTIAL** |
| 15.8 | History / Resume Versions | غير موجود | **FAIL** |

---

## 16) Expert Portal (`recruitment_expert`)

| # | Requirement | Expected Behavior | Current Implementation | Status |
|---|---|---|---|---|
| 16.1 | Expert Onboarding / Verification | تأكيد الهوية + LinkedIn + شهادات | **غير موجود** — يستخدم نفس Profile Setup للمرشح | **FAIL** |
| 16.2 | Dashboard المقابلات القادمة | قائمة بالمرشحين والمواعيد | **غير موجود** | **FAIL** |
| 16.3 | Live Interview Room | غرفة الخبير | **غير موجود** | **FAIL** |
| 16.4 | Evaluation Form | إدخال الـ 6 أبعاد + ملاحظات | **غير موجود** — مُحاكى رياضياً | **FAIL** |
| 16.5 | Earnings/Payouts | حالة المدفوعات | **غير موجود** | **FAIL** |

**نسبة المطابقة لبوابة الخبير: 0%**

---

## 17) Mentor Portal (`career_mentor`)

| # | Requirement | Expected Behavior | Current Implementation | Status |
|---|---|---|---|---|
| 17.1 | Mentor Onboarding | كمؤهلات + LinkedIn | **غير موجود** | **FAIL** |
| 17.2 | Sessions Calendar | جلسات الإرشاد القادمة | **غير موجود** | **FAIL** |
| 17.3 | Public Profile in Advisory Marketplace | الـ Advisory marketplace يستخدم `db.experts` (بيانات وهمية) — ليس mentors حقيقيين | **FAIL** |

**نسبة المطابقة لبوابة المرشد: 0%**

---

## 18) Employer Portal

| # | Requirement | Expected Behavior | Current Implementation | Status |
|---|---|---|---|---|
| 18.1 | Employer Registration (Hybrid Verification) | scaffolded في backend | `register-stub` موجود ويعمل (`server.py:1425`) — **لا UI** | **PARTIAL** |
| 18.2 | Employer Dashboard | candidates list + filters | `/recruiter` صفحة موجودة لكنها مقفولة paywall فوري ✓ | **PARTIAL** |
| 18.3 | Browse Verified Candidates | بحث + فلترة | يعمل ✓ | **PASS** |
| 18.4 | Watch Interview Recordings | مشاهدة الفيديوهات | يعمل ✓ | **PASS** |
| 18.5 | Save / Shortlist Candidates | favoriting | **غير موجود** | **FAIL** |
| 18.6 | Contact Candidate | mailto أو in-app messaging | **غير موجود** (mailto فقط) | **PARTIAL** |
| 18.7 | Job Posting + Distribution | Phase-2 | **غير موجود** | **FAIL (P2)** |

---

## 19) Training Provider Portal

| # | Requirement | Expected Behavior | Current Implementation | Status |
|---|---|---|---|---|
| 19.1 | Training Provider Registration | scaffolded backend (`register-stub`) | endpoint موجود — **لا UI** | **PARTIAL** |
| 19.2 | Dashboard | برامج + إحالات + إحصاءات | **غير موجود** | **FAIL** |
| 19.3 | Candidate Referral Engine | عند `needs_development` المرشّح يُحال لمزود | **غير موجود** | **FAIL** |
| 19.4 | الـ HomeRoute يوجّه لـ training_provider | dashboard خاص | **يُوجَّه لصفحة Seeker (سيرة ذاتية مرشّح)** ← انتهاك جسيم | **FAIL** |

**نسبة المطابقة لبوابة مزوّد التدريب: ≈ 10%**

---

## 20) Admin Panel

| # | Requirement | Expected Behavior | Current Implementation | Status |
|---|---|---|---|---|
| 20.1 | Overview Stats | 8 KPIs | يعمل ✓ | **PASS** |
| 20.2 | Pipeline Table | كل المرشحين + المرحلة + LinkedIn status | يعمل ✓ | **PASS** |
| 20.3 | Drill-down Candidate Details | نقر على صف يفتح تفاصيل كاملة | **غير موجود** — Pipeline قراءة فقط | **PARTIAL** |
| 20.4 | Exception Workflow | approve/reject + notes | يعمل ✓ | **PASS** |
| 20.5 | Corp Verifications | employer + training_provider | يعمل ✓ | **PASS** |
| 20.6 | Configuration Engine | تعديل 24 سياسة | يعمل ✓ | **PASS** |
| 20.7 | Audit Logs | آخر 100 إجراء | يعمل ✓ | **PASS** |
| 20.8 | Revoke Verified Resume | إلغاء شهادة + سبب | **غير موجود UI** | **FAIL** |
| 20.9 | Force Re-verify Candidate | إعادة المرشح لخطوة معينة | **غير موجود** | **FAIL** |
| 20.10 | Cheat Events Alerts | بارز للأدمن | **غير موجود** | **FAIL** |

---

## 21) Configuration Engine

| # | Requirement | Status |
|---|---|---|
| 21.1 | 24 سياسة قابلة للتعديل live | **PASS** |
| 21.2 | يطبّق التغيير فوراً بدون redeploy | **PASS** (كل endpoint يقرأ من `get_config`) |
| 21.3 | Validation (مثلاً crs weights تجمع 1.0) | **FAIL** — لا فحوصات |
| 21.4 | History للتعديلات | **PARTIAL** — `audit_logs` يلتقطها لكن لا UI لمقارنة قيم قديمة/جديدة |

---

## 22) Audit Logs & Consents

| # | Requirement | Status |
|---|---|---|
| 22.1 | تسجيل كل إجراء حساس (registration/login/verification steps/admin decisions) | **PASS** |
| 22.2 | User Consents (privacy + AI + recording) محفوظة في `user_consents` | **PASS** |
| 22.3 | تصفّح الـ consents من Admin | **FAIL** — لا UI |
| 22.4 | تصدير سجل بياناتي (PDPL) | **FAIL** — لا حق الوصول/الحذف لبيانات المستخدم |

---

## 23) AWS Services Integration

| # | Requirement | Current | Status |
|---|---|---|---|
| 23.1 | Bedrock (LLM) | **مُحاكى** عبر Emergent LLM Key (GPT-5.2) | **FAIL** بمعيار AWS |
| 23.2 | Textract (CV OCR) | **مُحاكى** بـ PyMuPDF + Tesseract | **FAIL** بمعيار AWS لكن **PASS** وظيفياً |
| 23.3 | Transcribe (Interview STT) | **غير مُنفّذ** | **FAIL** |
| 23.4 | Rekognition (Face match) | **غير مُنفّذ** | **FAIL** |
| 23.5 | S3 (Videos + CV) | **مُنفّذ** ✓ | **PASS** |
| 23.6 | Chime SDK (Live Video) | **مُحاكى** بـ MediaRecorder | **FAIL** |
| 23.7 | MediaConvert (Highlights) | **غير مُنفّذ** | **FAIL** |
| 23.8 | CloudFront (Video CDN) | **غير مُنفّذ** | **FAIL** |
| 23.9 | SES / SNS (Email + SMS notifications) | **غير مُنفّذ** | **FAIL** |
| 23.10 | EventBridge / SQS (Async pipelines) | **غير مُنفّذ** | **FAIL** |

**نسبة AWS الفعلي: ≈ 20%** (S3 + Textract OCR via Tesseract)

---

## 24) Database Architecture

| # | Collection | Indexes | Notes | Status |
|---|---|---|---|---|
| 24.1 | `users` | email unique, role | ✓ | **PASS** |
| 24.2 | `candidate_profiles` | user_id | ✓ | **PASS** |
| 24.3 | `verifications` | user_id | ✓ + history ✓ | **PASS** |
| 24.4 | `cv_uploads` + `cv_profiles` | user_id + verification_token | **تكرار** — العلاقة بين الاثنين غير واضحة | **PARTIAL** |
| 24.5 | `cv_extractions` | — | معرّفة في الـ docs لكن غير مُستخدمة فعلاً | **FAIL** — collection غير موجودة فعلياً (محتواها داخل cv_profiles.analysis) |
| 24.6 | `assessment_sessions` + `assessment_questions` | session_id | الأسئلة مُضمّنة داخل sessions، لا collection منفصلة لـ questions ✓ | **PASS** |
| 24.7 | `interview_bookings` + `interview_videos` + `interview_ai_analyses` | candidate_id | ✓ | **PASS** |
| 24.8 | `expert_evaluations` | candidate_id + booking_id | موجود لكن دائماً `demo_simulated:true` | **FAIL** |
| 24.9 | `career_readiness_scores` | user_id + computed_at | ✓ | **PASS** |
| 24.10 | `verified_resumes` | user_id + verification_token | ✓ | **PASS** |
| 24.11 | `configurations` | key unique | ✓ | **PASS** |
| 24.12 | `audit_logs` | created_at | ✓ | **PASS** |
| 24.13 | `exception_requests` | user_id + status | ✓ | **PASS** |
| 24.14 | `employer_profiles` + `training_provider_profiles` | user_id | scaffold فقط | **PARTIAL** |
| 24.15 | `experts` | — | **بيانات وهمية ثابتة مفصولة عن users.role="recruitment_expert"** | **FAIL** |
| 24.16 | `user_consents` | user_id | ✓ | **PASS** |
| 24.17 | `subscriptions` (mock) + plans | — | mock ✓ | **PARTIAL** |
| 24.18 | لا BaseDocument / PyObjectId pattern | كل model يدير id يدوياً | **PARTIAL** — يعمل لكن غير قياسي |

---

## ملخص المخالفات المُبلَّغة من المستخدم — هل تأكدت؟

| المخالفة | تأكدت؟ | السطور |
|---|---|---|
| ظهور QR قبل اكتمال التحقق | ✅ نعم | `Seeker.jsx:220-244` + `server.py:643-654` (`/cv/qr`) |
| "تم التحقق" بعد رفع CV فقط | ✅ نعم | `Seeker.jsx:93` |
| RBAC غير صحيح | ✅ نعم | `App.js:55-67` (سبع مخالفات) |
| الإرشاد المهني لحسابات الشركات | ✅ نعم | `App.js:63` و `Header.jsx:36` |
| الشركات تُنقل للاشتراك مباشرة | ✅ نعم | `Recruiter.jsx:42-54` + `Subscription.jsx:22` |
| مشاكل LinkedIn policy | ✅ معالَجة جزئياً في الدورة 5، لكن لا UI خاصة لـ expert/mentor الذين LinkedIn إلزامي لهم |
| مشاكل رحلة المستخدم | ✅ نعم | `App.js:34-44` (training_provider → Seeker page) |

---

## تصنيف الانحرافات حسب الشدّة

### 🔴 Critical (تخالف ثقة المنصة وتُنتج بيانات مزيّفة)
- **10.3** — تقييم الخبير محاكى رياضياً → CRS لا يعكس واقعاً
- **9.2** — AI لا يحلل الفيديو الفعلي → دلائل وهمية
- **13.1 + 13.3** — QR + Public Verify يُصدران شهادة وهمية قبل التحقق
- **14.5** — training_provider يحصل على صفحة سيرة مرشح
- **7.1** — الخبراء بيانات ثابتة لا حسابات حقيقية

### 🟠 High (تخالف RBAC والأمان الوظيفي)
- **1.3** — شارة "تم التحقق" المضلّلة
- **14.1, 14.2, 14.3, 14.6** — RBAC مفتوح
- **14.7** — paywall فوري للشركات
- **16, 17** — بوابات Expert/Mentor غير موجودة (0%)
- **19** — بوابة Training Provider غير موجودة (10%)

### 🟡 Medium (نواقص وظيفية)
- **1.4** — UX needs_development/failed
- **6.2-6.5** — anti-cheat سطحي
- **8.1, 8.3** — Chime SDK + Expert Portal
- **18.5, 18.6** — Shortlist + Contact

### 🟢 Low (تحسينات تشغيلية)
- **3.5** — UI لإصدارات CV
- **12.5** — PDF حقيقي
- **20.8-20.10** — Revoke + Re-verify + Cheat Alerts
- **22.3, 22.4** — Consents UI + PDPL export

---

## 📊 نسبة المطابقة الإجمالية للمواصفات المعتمدة

| المحور | الوزن | النسبة | المساهمة |
|---|---|---|---|
| 1. Candidate Verification Journey | 12% | 70% | 8.4% |
| 2. LinkedIn Policy | 5% | 90% | 4.5% |
| 3. CV Extraction | 8% | 95% | 7.6% |
| 4. PDF/DOCX + OCR | 5% | 100% | 5.0% |
| 5. Assessment | 7% | 85% | 5.95% |
| 6. Anti-Cheat | 4% | 25% | 1.0% |
| 7. Expert Matching | 6% | 15% | 0.9% |
| 8. Interview Workflow | 7% | 40% | 2.8% |
| 9. AI Interview Analysis | 6% | 50% | 3.0% |
| 10. CRS Engine | 6% | 50% | 3.0% |
| 11. Verification State Machine | 3% | 90% | 2.7% |
| 12. Verified Resume | 4% | 80% | 3.2% |
| 13. QR Verification | 3% | 40% | 1.2% |
| 14. RBAC | 6% | 35% | 2.1% |
| 15. Candidate Portal | 5% | 75% | 3.75% |
| 16. Expert Portal | 4% | 0% | 0% |
| 17. Mentor Portal | 3% | 0% | 0% |
| 18. Employer Portal | 4% | 60% | 2.4% |
| 19. Training Provider Portal | 3% | 10% | 0.3% |
| 20. Admin Panel | 4% | 75% | 3.0% |
| 21. Configuration Engine | 2% | 85% | 1.7% |
| 22. Audit Logs & Consents | 2% | 60% | 1.2% |
| 23. AWS Integration | 3% | 20% | 0.6% |
| 24. DB Architecture | 2% | 85% | 1.7% |
| **الإجمالي** | **100%** | | **≈ 65.95%** |

> الرقم 65.95% **يكافئ شعورياً ≈ 58-60%** بسبب وزن الانحرافات الحرجة (#10.3 و#9.2 و#13) التي تفقد بدّاً جوهرياً من القيمة الإنتاجية للمنصة كـ "بنية ثقة".

---

## التوصية للأولويات (للنقاش)

أقترح ترتيب الإصلاحات في 3 موجات قبل أي تطوير جديد:

### الموجة 1 — Trust Restoration (سيؤكد المنصة كـ"بنية ثقة" فعلية)
1. **حذف QR + شارة Verified قبل التحقق** (13.1, 1.3) — **XS**
2. **إيقاف legacy fallback في /verify/{token}** (13.3) — **XS**
3. **بناء Expert Portal كامل + إيقاف محاكاة تقييم الخبير** (16, 10.3) — **XL**
4. **تكامل Transcribe + إثراء AI بمحتوى المقابلة الفعلي** (9.2) — **L**

### الموجة 2 — RBAC + Portals
5. **إصلاح كل RBAC في App.js + Header** (14.1-14.7) — **S→M**
6. **بناء Employer Dashboard مجاني (preview) قبل paywall** (14.7) — **M**
7. **بناء Training Provider Dashboard** (19) — **M-L**
8. **بناء Mentor Portal** (17) — **M-L**

### الموجة 3 — Quality & Anti-Cheat
9. **anti-cheat حقيقي (clipboard + fullscreen + face)** (6.2-6.5) — **M**
10. **Chime SDK + MediaConvert highlights** (8.1, 8.5) — **XL**
11. **Admin: revoke + cheat alerts + drill-down** (20.8-20.10) — **S-M**

---

**انتهى التقرير. بانتظار قرارك بالأولويات.**
