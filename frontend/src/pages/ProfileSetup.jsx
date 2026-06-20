import React, { useEffect, useRef, useState } from "react";
import { useNavigate } from "react-router-dom";
import { api } from "@/lib/api";
import { useAuth } from "@/lib/auth";
import { Briefcase, AlertTriangle, Linkedin, FileText, CheckCircle2, ChevronLeft, ShieldAlert, Upload, Sparkles, Loader2 } from "lucide-react";

const EXPERIENCE_LEVELS = [
  { v: "entry", l: "مبتدئ (0-2 سنوات)", years: 1 },
  { v: "mid", l: "متوسط (3-5 سنوات)", years: 4 },
  { v: "senior", l: "خبير (6-10 سنوات)", years: 8 },
  { v: "executive", l: "تنفيذي (10+ سنوات)", years: 12 },
];

const LANGUAGES = [
  { v: "ar", l: "العربية" },
  { v: "en", l: "English" },
  { v: "fr", l: "Français" },
  { v: "es", l: "Español" },
];

const TOTAL_STEPS = 4; // Step 0 CV → 1 Specialization → 2 Experience → 3 LinkedIn

export default function ProfileSetup() {
  const { user, setUser } = useAuth();
  const nav = useNavigate();
  const fileRef = useRef(null);

  const [specs, setSpecs] = useState([]);
  const [step, setStep] = useState(0);

  const [cvFile, setCvFile] = useState(null);
  const [analyzing, setAnalyzing] = useState(false);
  const [cvAnalysis, setCvAnalysis] = useState(null);
  const [cvError, setCvError] = useState("");
  const [cvEngine, setCvEngine] = useState(null);

  const [form, setForm] = useState({
    specialization_code: "",
    sub_specialization_code: "",
    experience_level: "mid",
    years_experience: 4,
    languages: ["ar", "en"],
    phone: "",
    linkedin_url: "",
  });
  const [policy, setPolicy] = useState(null);
  const [loading, setLoading] = useState(false);
  const [error, setError] = useState("");
  const [linkedInBlock, setLinkedInBlock] = useState(null);

  // Load specializations + check if user already has a CV uploaded
  useEffect(() => {
    api.get("/specializations").then((r) => setSpecs(r.data));
    api.get("/cv/profile").then((r) => {
      if (r.data?.analysis) {
        setCvAnalysis(r.data.analysis);
        setCvEngine(r.data.extractor_engine);
        // Already have CV → start from confirmation step
        setStep(1);
      }
    }).catch(() => {});
  }, []);

  // Re-apply extracted fields whenever specs OR cvAnalysis change
  // (handles race where specs load AFTER cv/profile response)
  useEffect(() => {
    if (cvAnalysis && specs.length > 0) {
      applyExtractedToForm(cvAnalysis);
    }
    // eslint-disable-next-line react-hooks/exhaustive-deps
  }, [cvAnalysis, specs]);

  // Re-evaluate LinkedIn policy whenever years change
  useEffect(() => {
    if (form.years_experience >= 0) {
      api.get(`/profile/linkedin-policy?years_experience=${form.years_experience}`).then((r) => setPolicy(r.data));
    }
  }, [form.years_experience, user?.role]);

  const applyExtractedToForm = (a) => {
    // Map extracted fields → form values; user can still edit them
    const next = { ...form };
    if (a.years_experience != null) next.years_experience = parseInt(a.years_experience);
    const levelMap = { junior: "entry", mid: "mid", senior: "senior", expert: "executive" };
    if (a.experience_level && levelMap[a.experience_level]) next.experience_level = levelMap[a.experience_level];
    // Try to match extracted specialization Arabic name to taxonomy
    const guess = a.specialization_guess?.main_area_ar;
    if (guess && specs.length > 0) {
      const found = specs.find((s) => s.name_ar === guess || s.name_ar.includes(guess) || guess.includes(s.name_ar));
      if (found) next.specialization_code = found.code;
      const subGuess = a.specialization_guess?.sub_area_ar;
      if (subGuess && found) {
        const subFound = (found.sub || []).find((s) => s.name_ar === subGuess || s.name_ar.includes(subGuess) || subGuess.includes(s.name_ar));
        if (subFound) next.sub_specialization_code = subFound.code;
      }
    }
    if (a.personal_info?.phone) next.phone = a.personal_info.phone;
    if (a.personal_info?.linkedin) next.linkedin_url = a.personal_info.linkedin;
    // Languages: take first 2 names if available
    const extractedLangs = (a.skills_categorized?.languages || []).map((l) => {
      if (typeof l === "string") return l.toLowerCase();
      return (l.name || "").toLowerCase();
    });
    const langCodes = [];
    if (extractedLangs.some((l) => l.includes("عرب") || l.includes("arab"))) langCodes.push("ar");
    if (extractedLangs.some((l) => l.includes("english") || l.includes("إنجل"))) langCodes.push("en");
    if (extractedLangs.some((l) => l.includes("français") || l.includes("french") || l.includes("فرنس"))) langCodes.push("fr");
    if (extractedLangs.some((l) => l.includes("español") || l.includes("spanish") || l.includes("إسبان"))) langCodes.push("es");
    if (langCodes.length > 0) next.languages = langCodes;
    setForm(next);
  };

  const onPick = () => fileRef.current?.click();
  const onFile = (e) => {
    const f = e.target.files?.[0];
    if (f) setCvFile(f);
  };

  const analyzeCV = async () => {
    if (!cvFile) return;
    setAnalyzing(true); setCvError("");
    try {
      const fd = new FormData();
      fd.append("file", cvFile);
      const { data } = await api.post("/cv/analyze-deep", fd, { headers: { "Content-Type": "multipart/form-data" } });
      setCvAnalysis(data.analysis);
      setCvEngine(data.extractor_engine);
      applyExtractedToForm(data.analysis);
      setStep(1); // jump to review
    } catch (err) {
      const d = err.response?.data?.detail;
      setCvError(typeof d === "string" ? d : "فشل التحليل. حاول مجدّداً أو جرّب صيغة DOCX.");
    } finally { setAnalyzing(false); }
  };

  const skipCV = () => setStep(1);

  const selectedSpec = specs.find((s) => s.code === form.specialization_code);
  const toggleLang = (v) => {
    setForm({ ...form, languages: form.languages.includes(v) ? form.languages.filter((x) => x !== v) : [...form.languages, v] });
  };
  const setExpLevel = (lvl) => setForm({ ...form, experience_level: lvl.v, years_experience: lvl.years });

  const submit = async () => {
    setLoading(true); setError(""); setLinkedInBlock(null);
    try {
      const { data } = await api.post("/profile/setup", { ...form, linkedin_url: form.linkedin_url.trim() || null });
      if (data.ok === false && data.linkedin_required) { setLinkedInBlock(data); return; }
      const me = await api.get("/auth/me");
      setUser(me.data);
      nav("/verification");
    } catch (err) {
      const d = err.response?.data?.detail;
      setError(typeof d === "string" ? d : "حدث خطأ");
    } finally { setLoading(false); }
  };

  const canProceed1 = !!form.specialization_code;
  const canProceed2 = !!form.experience_level && form.languages.length > 0;

  return (
    <main className="max-w-3xl mx-auto px-5 py-8 fade-in">
      <div className="mb-6">
        <div className="flex items-center gap-2 text-xs text-slate-500 mb-2">
          <span>الإعداد الأوّلي</span><span>›</span>
          <span className="font-bold text-slate-900">خطوة {step + 1} من {TOTAL_STEPS}</span>
        </div>
        <h1 className="text-3xl font-black text-slate-900 mb-2">أكمل ملفك المهني</h1>
        <p className="text-slate-500">ارفع سيرتك الذاتية أوّلاً — سيتم استخراج البيانات تلقائياً وعليك المراجعة والتأكيد فقط.</p>
      </div>

      {/* Progress */}
      <div className="flex gap-2 mb-8">
        {[0, 1, 2, 3].map((s) => (
          <div key={s} className={`h-1.5 flex-1 rounded-full transition-all ${s <= step ? "bg-gradient-to-r from-cyan-500 to-blue-600" : "bg-slate-200"}`} />
        ))}
      </div>

      {/* STEP 0 — CV Upload */}
      {step === 0 && (
        <div className="bg-white rounded-2xl border border-slate-200 p-6 shadow-sm" data-testid="step-0">
          <div className="flex items-center gap-2 mb-2">
            <FileText className="w-5 h-5 text-blue-600" />
            <h2 className="font-black text-slate-900">ارفع سيرتك الذاتية</h2>
          </div>
          <p className="text-sm text-slate-500 mb-5">PDF أو Word — سيستخرج الذكاء الاصطناعي تخصصك، خبرتك، مهاراتك، لغاتك وشهاداتك تلقائيّاً.</p>

          <div className="border-2 border-dashed border-slate-300 rounded-2xl p-8 text-center hover:border-cyan-400 transition-colors cursor-pointer" onClick={onPick} data-testid="setup-cv-dropzone">
            <div className="w-14 h-14 mx-auto rounded-2xl bg-gradient-to-br from-cyan-50 to-blue-50 flex items-center justify-center mb-3">
              <Upload className="w-7 h-7 text-blue-600" />
            </div>
            <p className="text-sm font-bold mb-1">اضغط لاختيار ملف</p>
            <p className="text-xs text-slate-400 mb-3">PDF أو DOCX · حتى 10MB · يدعم النص العربي والإنجليزي</p>
            <input ref={fileRef} type="file" hidden accept=".pdf,.docx,.txt" onChange={onFile} data-testid="setup-cv-file" />
            {cvFile && <p className="text-xs text-emerald-600 font-bold mb-2 truncate" data-testid="setup-cv-filename">📎 {cvFile.name}</p>}
          </div>

          {cvError && <p className="text-xs text-red-600 bg-red-50 border border-red-100 rounded-lg p-3 mt-3" data-testid="setup-cv-error">{cvError}</p>}

          <div className="flex items-center gap-2 mt-5">
            <button
              onClick={(e) => { e.stopPropagation(); analyzeCV(); }}
              disabled={!cvFile || analyzing}
              className="flex-1 bg-gradient-to-r from-cyan-500 to-blue-600 text-white font-bold px-6 py-3 rounded-xl hover:shadow-lg active:scale-[0.98] transition-all disabled:opacity-40 flex items-center justify-center gap-2"
              data-testid="setup-analyze-btn"
            >
              {analyzing ? <><Loader2 className="w-4 h-4 animate-spin" /> جارٍ التحليل (15-20 ثانية)…</> : <><Sparkles className="w-4 h-4" /> حلّل واستخرج البيانات</>}
            </button>
            <button onClick={skipCV} className="text-xs text-slate-500 hover:text-slate-900 font-bold px-4 py-3" data-testid="setup-skip-cv">
              تخطّي وإدخال يدوي
            </button>
          </div>
        </div>
      )}

      {/* STEP 1 — Specialization (with extracted preview banner) */}
      {step === 1 && (
        <div className="bg-white rounded-2xl border border-slate-200 p-6 shadow-sm" data-testid="step-1">
          {cvAnalysis && (
            <div className="bg-gradient-to-br from-emerald-50 to-cyan-50 rounded-xl p-4 border border-emerald-200 mb-5" data-testid="extracted-banner">
              <div className="flex items-start gap-2">
                <CheckCircle2 className="w-5 h-5 text-emerald-700 flex-shrink-0 mt-0.5" />
                <div className="flex-1 text-sm">
                  <div className="font-black text-emerald-900 mb-1">تم استخراج البيانات من سيرتك (المحرك: {cvEngine})</div>
                  <div className="grid sm:grid-cols-2 gap-2 text-xs text-slate-700">
                    <div><b>الاسم:</b> {cvAnalysis.personal_info?.full_name || "—"}</div>
                    <div><b>المسمى:</b> {cvAnalysis.personal_info?.headline || "—"}</div>
                    <div><b>سنوات الخبرة:</b> {cvAnalysis.years_experience ?? "—"}</div>
                    <div><b>التخصص:</b> {cvAnalysis.specialization_guess?.main_area_ar || "—"}</div>
                  </div>
                  <div className="text-[11px] text-emerald-800 mt-2">يمكنك تعديل أيّ حقل قبل المتابعة.</div>
                </div>
              </div>
            </div>
          )}
          <div className="flex items-center gap-2 mb-4">
            <Briefcase className="w-5 h-5 text-blue-600" />
            <h2 className="font-black text-slate-900">تخصصك الرئيسي</h2>
          </div>
          <div className="grid md:grid-cols-2 gap-2 mb-5">
            {specs.map((s) => (
              <button key={s.code} type="button"
                onClick={() => setForm({ ...form, specialization_code: s.code, sub_specialization_code: "" })}
                className={`text-right px-4 py-3 rounded-xl border-2 transition-all text-sm font-bold ${form.specialization_code === s.code ? "border-slate-900 bg-slate-900 text-white" : "border-slate-200 bg-white text-slate-700 hover:border-slate-400"}`}
                data-testid={`spec-${s.code}`}
              >
                {s.name_ar}
              </button>
            ))}
          </div>
          {selectedSpec && selectedSpec.sub?.length > 0 && (
            <>
              <div className="text-xs font-bold text-slate-700 mb-2">التخصص الفرعي (اختياري)</div>
              <div className="grid md:grid-cols-2 gap-2 mb-2">
                {selectedSpec.sub.map((sub) => (
                  <button key={sub.code} type="button"
                    onClick={() => setForm({ ...form, sub_specialization_code: form.sub_specialization_code === sub.code ? "" : sub.code })}
                    className={`text-right px-3 py-2 rounded-lg border text-xs font-bold transition-all ${form.sub_specialization_code === sub.code ? "border-cyan-500 bg-cyan-50 text-cyan-700" : "border-slate-200 bg-white text-slate-600 hover:border-slate-400"}`}
                    data-testid={`subspec-${sub.code}`}
                  >
                    {sub.name_ar}
                  </button>
                ))}
              </div>
            </>
          )}
          <div className="flex justify-between mt-6">
            <button onClick={() => setStep(0)} className="text-sm text-slate-600 font-bold hover:text-slate-900 flex items-center gap-1" data-testid="back-1">
              <ChevronLeft className="w-4 h-4" /> السابق
            </button>
            <button disabled={!canProceed1} onClick={() => setStep(2)} className="bg-gradient-to-r from-cyan-500 to-blue-600 text-white font-bold px-6 py-2.5 rounded-xl hover:shadow-lg active:scale-[0.98] transition-all disabled:opacity-40" data-testid="next-1">
              التالي ←
            </button>
          </div>
        </div>
      )}

      {/* STEP 2 — Experience */}
      {step === 2 && (
        <div className="bg-white rounded-2xl border border-slate-200 p-6 shadow-sm" data-testid="step-2">
          <h2 className="font-black text-slate-900 mb-2">مستوى خبرتك</h2>
          {cvAnalysis?.years_experience != null && (
            <p className="text-xs text-emerald-700 bg-emerald-50 border border-emerald-200 rounded-lg p-2 mb-4">
              تم استخراج <b>{cvAnalysis.years_experience} سنة</b> من سيرتك — راجعها قبل المتابعة.
            </p>
          )}
          <div className="grid md:grid-cols-2 gap-2 mb-5">
            {EXPERIENCE_LEVELS.map((lvl) => (
              <button key={lvl.v} type="button" onClick={() => setExpLevel(lvl)}
                className={`text-right px-4 py-3 rounded-xl border-2 transition-all text-sm font-bold ${form.experience_level === lvl.v ? "border-slate-900 bg-slate-900 text-white" : "border-slate-200 bg-white text-slate-700 hover:border-slate-400"}`}
                data-testid={`exp-${lvl.v}`}
              >{lvl.l}</button>
            ))}
          </div>
          <div className="mb-5">
            <label className="block text-xs font-bold text-slate-700 mb-2">عدد سنوات الخبرة بالضبط</label>
            <input type="number" min="0" max="60" value={form.years_experience}
              onChange={(e) => setForm({ ...form, years_experience: parseInt(e.target.value || "0") })}
              className="w-full px-4 py-3 bg-slate-50 border border-slate-200 rounded-xl text-sm focus:border-cyan-400 focus:bg-white focus:outline-none"
              data-testid="years-input"
            />
          </div>
          <div className="mb-5">
            <label className="block text-xs font-bold text-slate-700 mb-2">لغات المقابلة المفضّلة</label>
            <div className="flex flex-wrap gap-2">
              {LANGUAGES.map((l) => {
                const sel = form.languages.includes(l.v);
                return (
                  <button key={l.v} type="button" onClick={() => toggleLang(l.v)}
                    className={`px-4 py-2 rounded-full text-xs font-bold border transition-all ${sel ? "bg-blue-600 text-white border-blue-600" : "bg-white text-slate-600 border-slate-200 hover:border-slate-400"}`}
                    data-testid={`lang-${l.v}`}
                  >{l.l}</button>
                );
              })}
            </div>
          </div>
          <div>
            <label className="block text-xs font-bold text-slate-700 mb-2">رقم الجوال (اختياري)</label>
            <input type="tel" dir="ltr" placeholder="+966..." value={form.phone}
              onChange={(e) => setForm({ ...form, phone: e.target.value })}
              className="w-full px-4 py-3 bg-slate-50 border border-slate-200 rounded-xl text-sm focus:border-cyan-400 focus:bg-white focus:outline-none"
              data-testid="phone-input"
            />
          </div>
          <div className="flex justify-between mt-6">
            <button onClick={() => setStep(1)} className="text-sm text-slate-600 font-bold hover:text-slate-900 flex items-center gap-1" data-testid="back-2">
              <ChevronLeft className="w-4 h-4" /> السابق
            </button>
            <button disabled={!canProceed2} onClick={() => setStep(3)} className="bg-gradient-to-r from-cyan-500 to-blue-600 text-white font-bold px-6 py-2.5 rounded-xl hover:shadow-lg active:scale-[0.98] transition-all disabled:opacity-40" data-testid="next-2">
              التالي ←
            </button>
          </div>
        </div>
      )}

      {/* STEP 3 — LinkedIn (enforced based on FINAL years_experience) */}
      {step === 3 && (
        <div className="bg-white rounded-2xl border border-slate-200 p-6 shadow-sm" data-testid="step-3">
          <div className="flex items-center gap-2 mb-4">
            <Linkedin className="w-5 h-5 text-blue-600" />
            <h2 className="font-black text-slate-900">حساب LinkedIn</h2>
          </div>
          {policy && (
            <div className={`rounded-xl p-3 mb-4 text-sm border ${policy.required ? "bg-amber-50 border-amber-200 text-amber-800" : "bg-cyan-50 border-cyan-200 text-cyan-800"}`} data-testid="linkedin-policy">
              <div className="flex items-start gap-2">
                {policy.required ? <AlertTriangle className="w-4 h-4 mt-0.5 flex-shrink-0" /> : <CheckCircle2 className="w-4 h-4 mt-0.5 flex-shrink-0" />}
                <div>
                  <div className="font-bold mb-0.5">{policy.required ? "LinkedIn إلزامي" : "LinkedIn اختياري"}</div>
                  <div className="text-xs">{policy.reason}</div>
                </div>
              </div>
            </div>
          )}
          <label className="block text-xs font-bold text-slate-700 mb-2">رابط بروفايل LinkedIn</label>
          <input
            type="url" dir="ltr"
            placeholder="https://www.linkedin.com/in/your-profile"
            value={form.linkedin_url}
            onChange={(e) => setForm({ ...form, linkedin_url: e.target.value })}
            className="w-full px-4 py-3 bg-slate-50 border border-slate-200 rounded-xl text-sm focus:border-cyan-400 focus:bg-white focus:outline-none mb-3"
            data-testid="linkedin-input"
          />
          {linkedInBlock && (
            <div className="bg-red-50 border border-red-200 rounded-xl p-4 mb-3" data-testid="linkedin-block">
              <div className="flex items-start gap-2 mb-2">
                <ShieldAlert className="w-5 h-5 text-red-600 flex-shrink-0" />
                <div>
                  <div className="font-bold text-red-900 text-sm">{linkedInBlock.message}</div>
                  <div className="text-xs text-red-700 mt-1">{linkedInBlock.reason}</div>
                </div>
              </div>
              {linkedInBlock.can_request_exception && (
                <button onClick={() => nav("/exception-request")} className="text-xs bg-amber-500 hover:bg-amber-600 text-white font-bold px-4 py-2 rounded-lg" data-testid="goto-exception">
                  طلب استثناء من الإدارة ←
                </button>
              )}
            </div>
          )}
          {error && <div className="text-xs text-red-600 bg-red-50 border border-red-100 rounded-lg p-3 mb-3">{error}</div>}
          <div className="flex justify-between mt-6">
            <button onClick={() => setStep(2)} className="text-sm text-slate-600 font-bold hover:text-slate-900 flex items-center gap-1" data-testid="back-3">
              <ChevronLeft className="w-4 h-4" /> السابق
            </button>
            <button onClick={submit} disabled={loading} className="bg-gradient-to-r from-cyan-500 to-blue-600 text-white font-bold px-6 py-2.5 rounded-xl hover:shadow-lg active:scale-[0.98] transition-all disabled:opacity-60" data-testid="submit-setup">
              {loading ? "جارٍ الحفظ…" : "إكمال الإعداد"}
            </button>
          </div>
        </div>
      )}
    </main>
  );
}
