import React, { useEffect, useState } from "react";
import { useNavigate } from "react-router-dom";
import { api } from "@/lib/api";
import { useAuth } from "@/lib/auth";
import { Briefcase, AlertTriangle, Linkedin, FileText, CheckCircle2, ChevronLeft, ShieldAlert } from "lucide-react";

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

export default function ProfileSetup() {
  const { user, setUser } = useAuth();
  const nav = useNavigate();
  const [specs, setSpecs] = useState([]);
  const [step, setStep] = useState(1);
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

  useEffect(() => {
    api.get("/specializations").then((r) => setSpecs(r.data));
  }, []);

  // Re-evaluate policy whenever years change
  useEffect(() => {
    if (form.years_experience >= 0) {
      api.get(`/profile/linkedin-policy?years_experience=${form.years_experience}`).then((r) => setPolicy(r.data));
    }
  }, [form.years_experience, user?.role]);

  const selectedSpec = specs.find((s) => s.code === form.specialization_code);
  const toggleLang = (v) => {
    setForm({ ...form, languages: form.languages.includes(v) ? form.languages.filter((x) => x !== v) : [...form.languages, v] });
  };

  const setExpLevel = (lvl) => {
    setForm({ ...form, experience_level: lvl.v, years_experience: lvl.years });
  };

  const submit = async () => {
    setLoading(true); setError(""); setLinkedInBlock(null);
    try {
      const { data } = await api.post("/profile/setup", {
        ...form,
        linkedin_url: form.linkedin_url.trim() || null,
      });
      if (data.ok === false && data.linkedin_required) {
        setLinkedInBlock(data);
        return;
      }
      // Refresh user state
      const me = await api.get("/auth/me");
      setUser(me.data);
      nav("/verification");
    } catch (err) {
      const d = err.response?.data?.detail;
      setError(typeof d === "string" ? d : "حدث خطأ");
    } finally { setLoading(false); }
  };

  const canProceedStep1 = form.specialization_code;
  const canProceedStep2 = form.experience_level && form.languages.length > 0;

  return (
    <main className="max-w-3xl mx-auto px-5 py-8 fade-in">
      <div className="mb-6">
        <div className="flex items-center gap-2 text-xs text-slate-500 mb-2">
          <span>الإعداد الأوّلي</span>
          <span>›</span>
          <span className="font-bold text-slate-900">خطوة {step} من 3</span>
        </div>
        <h1 className="text-3xl font-black text-slate-900 mb-2">أكمل ملفك المهني</h1>
        <p className="text-slate-500">معلومات أساسية لتفعيل رحلة التحقق وتخصيص التقييم لك.</p>
      </div>

      {/* Progress */}
      <div className="flex gap-2 mb-8">
        {[1, 2, 3].map((s) => (
          <div key={s} className={`h-1.5 flex-1 rounded-full transition-all ${s <= step ? "bg-gradient-to-r from-cyan-500 to-blue-600" : "bg-slate-200"}`} />
        ))}
      </div>

      {step === 1 && (
        <div className="bg-white rounded-2xl border border-slate-200 p-6 shadow-sm" data-testid="step-1">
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

          <div className="flex justify-end mt-6">
            <button disabled={!canProceedStep1} onClick={() => setStep(2)} className="bg-gradient-to-r from-cyan-500 to-blue-600 text-white font-bold px-6 py-2.5 rounded-xl hover:shadow-lg active:scale-[0.98] transition-all disabled:opacity-40" data-testid="next-1">
              التالي ←
            </button>
          </div>
        </div>
      )}

      {step === 2 && (
        <div className="bg-white rounded-2xl border border-slate-200 p-6 shadow-sm" data-testid="step-2">
          <h2 className="font-black text-slate-900 mb-2">مستوى خبرتك</h2>
          <div className="grid md:grid-cols-2 gap-2 mb-5">
            {EXPERIENCE_LEVELS.map((lvl) => (
              <button key={lvl.v} type="button" onClick={() => setExpLevel(lvl)}
                className={`text-right px-4 py-3 rounded-xl border-2 transition-all text-sm font-bold ${form.experience_level === lvl.v ? "border-slate-900 bg-slate-900 text-white" : "border-slate-200 bg-white text-slate-700 hover:border-slate-400"}`}
                data-testid={`exp-${lvl.v}`}
              >
                {lvl.l}
              </button>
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
                  >
                    {l.l}
                  </button>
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
            <button disabled={!canProceedStep2} onClick={() => setStep(3)} className="bg-gradient-to-r from-cyan-500 to-blue-600 text-white font-bold px-6 py-2.5 rounded-xl hover:shadow-lg active:scale-[0.98] transition-all disabled:opacity-40" data-testid="next-2">
              التالي ←
            </button>
          </div>
        </div>
      )}

      {step === 3 && (
        <div className="bg-white rounded-2xl border border-slate-200 p-6 shadow-sm" data-testid="step-3">
          <div className="flex items-center gap-2 mb-4">
            <Linkedin className="w-5 h-5 text-blue-600" />
            <h2 className="font-black text-slate-900">حساب LinkedIn</h2>
          </div>

          {policy && (
            <div className={`rounded-xl p-3 mb-4 text-sm border ${policy.required ? "bg-amber-50 border-amber-200 text-amber-800" : "bg-cyan-50 border-cyan-200 text-cyan-800"}`}>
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
            type="url"
            dir="ltr"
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
