import React, { useState } from "react";
import { Link, useNavigate } from "react-router-dom";
import { useAuth, formatErr } from "@/lib/auth";
import { Briefcase, GraduationCap, Users, UserCheck, Building2, BookOpen, ShieldCheck } from "lucide-react";

const ROLES = [
  { v: "candidate", l: "مرشّح / باحث عن عمل", desc: "أبني هويتي المهنية الموثّقة", icon: Briefcase, color: "from-cyan-500 to-blue-600" },
  { v: "career_guidance_seeker", l: "أبحث عن إرشاد مهني", desc: "أتعلم وأتطوّر من خبراء", icon: GraduationCap, color: "from-purple-500 to-pink-500" },
  { v: "recruitment_expert", l: "خبير توظيف", desc: "أقيّم المرشحين وأرشّحهم للشركات", icon: UserCheck, color: "from-teal-500 to-emerald-500" },
  { v: "career_mentor", l: "مرشد مهني", desc: "أقدّم جلسات إرشاد للمحترفين", icon: Users, color: "from-amber-500 to-orange-500" },
  { v: "employer", l: "شركة / موظّف توظيف", desc: "أبحث عن مرشحين موثّقين", icon: Building2, color: "from-indigo-500 to-blue-500" },
  { v: "training_provider", l: "مزوّد تدريب", desc: "أقدّم برامج تطوير مهارات", icon: BookOpen, color: "from-rose-500 to-red-500" },
];

const INDIVIDUAL_ROLES = new Set(["candidate", "career_guidance_seeker", "recruitment_expert", "career_mentor"]);

export default function Register() {
  const { register } = useAuth();
  const nav = useNavigate();
  const [step, setStep] = useState(1);
  const [form, setForm] = useState({
    role: "candidate",
    name: "",
    email: "",
    password: "",
    consent_privacy: false,
    consent_ai_analysis: false,
    consent_recording: false,
  });
  const [error, setError] = useState("");
  const [loading, setLoading] = useState(false);

  const upd = (k) => (e) => setForm({ ...form, [k]: e.target.value });
  const toggle = (k) => () => setForm({ ...form, [k]: !form[k] });
  const needsConsent = INDIVIDUAL_ROLES.has(form.role);

  const submit = async (e) => {
    e.preventDefault();
    setError(""); setLoading(true);
    try {
      const data = await register(form);
      // Navigate based on role
      if (INDIVIDUAL_ROLES.has(data.role) && !data.profile_setup_complete) {
        nav("/setup");
      } else {
        nav("/");
      }
    } catch (err) {
      setError(formatErr(err.response?.data?.detail) || err.message);
    } finally { setLoading(false); }
  };

  const selectedRole = ROLES.find((r) => r.v === form.role);

  return (
    <div className="min-h-[calc(100vh-80px)] flex items-center justify-center px-5 py-8">
      <div className="w-full max-w-2xl fade-in">
        {step === 1 && (
          <>
            <div className="text-center mb-8">
              <div className="inline-flex w-14 h-14 rounded-2xl bg-gradient-to-br from-cyan-400 to-blue-600 items-center justify-center font-black text-white text-2xl shadow-xl shadow-cyan-500/20 mb-4">C</div>
              <h1 className="text-3xl font-black text-slate-900 mb-2">انضم إلى CREW EVEREST</h1>
              <p className="text-slate-500 text-sm">اختر الدور الذي يصفك بشكل أفضل</p>
            </div>

            <div className="grid md:grid-cols-2 gap-3 mb-6" data-testid="role-selector">
              {ROLES.map((r) => {
                const Ic = r.icon;
                const active = form.role === r.v;
                return (
                  <button key={r.v} type="button"
                    onClick={() => setForm({ ...form, role: r.v })}
                    className={`text-right p-4 rounded-2xl border-2 transition-all ${active ? "border-slate-900 bg-white shadow-md scale-[1.01]" : "border-slate-200 bg-white hover:border-slate-400"}`}
                    data-testid={`role-${r.v}`}
                  >
                    <div className={`w-10 h-10 rounded-xl bg-gradient-to-br ${r.color} flex items-center justify-center mb-2`}>
                      <Ic className="w-5 h-5 text-white" />
                    </div>
                    <div className="font-bold text-slate-900 text-sm">{r.l}</div>
                    <div className="text-xs text-slate-500 mt-0.5">{r.desc}</div>
                  </button>
                );
              })}
            </div>

            <button
              type="button"
              onClick={() => setStep(2)}
              className="w-full bg-gradient-to-r from-cyan-500 to-blue-600 text-white font-bold py-3 rounded-xl hover:shadow-lg active:scale-[0.98] transition-all"
              data-testid="next-step-btn"
            >
              متابعة كـ {selectedRole.l}
            </button>
            <p className="text-center text-xs text-slate-500 mt-4">
              لديك حساب؟ <Link to="/login" className="text-blue-600 font-bold hover:underline">سجّل دخولك</Link>
            </p>
          </>
        )}

        {step === 2 && (
          <form onSubmit={submit} className="bg-white rounded-2xl border border-slate-200 p-7 shadow-sm space-y-4" data-testid="register-form">
            <div className="flex items-center justify-between mb-2">
              <div>
                <div className="text-xs text-slate-500">دور مختار</div>
                <div className="font-bold text-slate-900">{selectedRole.l}</div>
              </div>
              <button type="button" onClick={() => setStep(1)} className="text-xs text-blue-600 font-bold hover:underline">تغيير</button>
            </div>

            <div>
              <label className="block text-xs font-bold text-slate-700 mb-2">الاسم الكامل</label>
              <input required value={form.name} onChange={upd("name")} className="w-full px-4 py-3 bg-slate-50 border border-slate-200 rounded-xl text-sm focus:border-cyan-400 focus:bg-white focus:outline-none" data-testid="reg-name" />
            </div>
            <div>
              <label className="block text-xs font-bold text-slate-700 mb-2">البريد الإلكتروني</label>
              <input type="email" required value={form.email} onChange={upd("email")} className="w-full px-4 py-3 bg-slate-50 border border-slate-200 rounded-xl text-sm focus:border-cyan-400 focus:bg-white focus:outline-none" data-testid="reg-email" />
            </div>
            <div>
              <label className="block text-xs font-bold text-slate-700 mb-2">كلمة المرور (6 أحرف على الأقل)</label>
              <input type="password" required minLength={6} value={form.password} onChange={upd("password")} className="w-full px-4 py-3 bg-slate-50 border border-slate-200 rounded-xl text-sm focus:border-cyan-400 focus:bg-white focus:outline-none" data-testid="reg-password" />
            </div>

            {needsConsent && (
              <div className="bg-slate-50 rounded-xl p-4 space-y-3 border border-slate-200" data-testid="consent-block">
                <div className="flex items-center gap-2 text-xs font-bold text-slate-700">
                  <ShieldCheck className="w-4 h-4 text-cyan-600" />
                  الموافقات المطلوبة (وفق نظام حماية البيانات)
                </div>
                {[
                  { k: "consent_privacy", l: "أوافق على سياسة الخصوصية وشروط الاستخدام" },
                  { k: "consent_ai_analysis", l: "أوافق على تحليل سيرتي الذاتية ومقابلاتي بواسطة الذكاء الاصطناعي" },
                  { k: "consent_recording", l: "أوافق على تسجيل وحفظ المقابلات لأغراض التحقق المهني" },
                ].map((c) => (
                  <label key={c.k} className="flex items-start gap-2 cursor-pointer">
                    <input type="checkbox" checked={form[c.k]} onChange={toggle(c.k)} className="mt-1 w-4 h-4 accent-cyan-600" data-testid={`consent-${c.k}`} />
                    <span className="text-xs text-slate-600 leading-relaxed">{c.l}</span>
                  </label>
                ))}
              </div>
            )}

            {error && <div className="text-xs text-red-600 bg-red-50 border border-red-100 rounded-lg p-3" data-testid="reg-error">{error}</div>}

            <button type="submit" disabled={loading} className="w-full bg-gradient-to-r from-cyan-500 to-blue-600 text-white font-bold py-3 rounded-xl hover:shadow-lg active:scale-[0.98] transition-all disabled:opacity-60" data-testid="reg-submit">
              {loading ? "جارٍ الإنشاء…" : "إنشاء الحساب"}
            </button>
          </form>
        )}
      </div>
    </div>
  );
}
