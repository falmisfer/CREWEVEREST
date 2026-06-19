import React, { useEffect, useState } from "react";
import { Link } from "react-router-dom";
import { api } from "@/lib/api";
import { Check, Circle, Clock, FileText, ClipboardCheck, Video, BrainCircuit, Award, Lock } from "lucide-react";

const STEPS = [
  { id: "profile_setup_complete", title: "إعداد الملف الشخصي", icon: FileText, href: "/setup" },
  { id: "cv_analyzed", title: "رفع وتحليل السيرة الذاتية", icon: FileText, href: "/cv" },
  { id: "assessment_completed", title: "التقييم الذكي التكيّفي", icon: ClipboardCheck, href: "/assessment" },
  { id: "interview_scheduled", title: "حجز مقابلة الخبير", icon: Video, href: "/book-interview" },
  { id: "interview_completed", title: "تسجيل المقابلة", icon: Video, href: "/interviews" },
  { id: "under_review", title: "معالجة AI + Career Readiness Score", icon: BrainCircuit, href: "/verified-profile" },
  { id: "verified", title: "Verified Resume الموثّق", icon: Award, href: "/verified-profile" },
];

export default function VerificationTracker() {
  const [data, setData] = useState(null);

  useEffect(() => {
    api.get("/profile/me").then((r) => setData(r.data));
  }, []);

  if (!data) return <div className="text-center text-slate-400 py-20">جارٍ التحميل…</div>;

  const currentStage = data.verification?.current_stage || "registered";
  const stageOrder = STEPS.map(s => s.id);
  // current_stage represents the LAST COMPLETED stage. Next step = currentIdx + 1
  const currentIdx = stageOrder.indexOf(currentStage);
  // -1 means none of the stages started yet
  const nextActiveIdx = currentIdx + 1;

  return (
    <main className="max-w-3xl mx-auto px-5 py-8 fade-in">
      <div className="mb-7">
        <div className="text-xs text-cyan-600 font-bold tracking-wider mb-2">CREW EVEREST · رحلة التحقق</div>
        <h1 className="text-3xl font-black text-slate-900 mb-2">مسار هويتك المهنية</h1>
        <p className="text-slate-500">تتبع تقدّمك خطوة بخطوة نحو الملف الموثّق.</p>
      </div>

      {data.profile && (
        <div className="bg-gradient-to-br from-slate-900 to-blue-900 text-white rounded-2xl p-5 mb-6 grain relative overflow-hidden">
          <div className="relative z-10">
            <div className="text-xs text-cyan-300 mb-1">ملفك المهني</div>
            <div className="text-xl font-black mb-1">{data.user.name}</div>
            <div className="text-sm text-slate-200 mb-3">{data.profile.specialization_name_ar} · {data.profile.experience_level === "entry" ? "مبتدئ" : data.profile.experience_level === "mid" ? "متوسط" : data.profile.experience_level === "senior" ? "خبير" : "تنفيذي"} · {data.profile.years_experience} سنوات</div>
            <div className="flex gap-2">
              <span className="text-[10px] bg-white/10 px-2 py-1 rounded-full border border-white/20">
                LinkedIn: {data.user.linkedin_status === "connected" ? "✓ موصول" : data.user.linkedin_status === "exception_approved" ? "✓ استثناء" : data.user.linkedin_status === "exception_pending" ? "⏳ قيد المراجعة" : "غير مرتبط"}
              </span>
              {data.profile.languages.map((l) => (
                <span key={l} className="text-[10px] bg-white/10 px-2 py-1 rounded-full border border-white/20">{l.toUpperCase()}</span>
              ))}
            </div>
          </div>
        </div>
      )}

      <div className="space-y-3" data-testid="verification-steps">
        {STEPS.map((s, idx) => {
          const Ic = s.icon;
          const done = idx <= currentIdx;
          const active = idx === nextActiveIdx;
          const locked = idx > nextActiveIdx;
          return (
            <div key={s.id} className={`bg-white rounded-2xl border-2 p-4 flex items-center gap-4 transition-all ${active ? "border-cyan-400 shadow-md" : done ? "border-emerald-200" : "border-slate-200 opacity-60"}`} data-testid={`step-${s.id}`}>
              <div className={`w-10 h-10 rounded-xl flex items-center justify-center flex-shrink-0 ${done ? "bg-emerald-500 text-white" : active ? "bg-gradient-to-br from-cyan-400 to-blue-600 text-white" : "bg-slate-100 text-slate-400"}`}>
                {done ? <Check className="w-5 h-5" /> : locked ? <Lock className="w-5 h-5" /> : <Ic className="w-5 h-5" />}
              </div>
              <div className="flex-1 min-w-0">
                <div className={`font-bold ${done ? "text-emerald-700" : active ? "text-slate-900" : "text-slate-500"}`}>{s.title}</div>
                <div className="text-xs text-slate-400 mt-0.5">
                  {done ? "✓ مكتمل" : active ? "الخطوة الحالية" : "في الانتظار"}
                </div>
              </div>
              {active && s.href && (
                <Link to={s.href} className="bg-gradient-to-r from-cyan-500 to-blue-600 text-white text-xs font-bold px-4 py-2 rounded-lg hover:shadow-md whitespace-nowrap" data-testid={`step-action-${s.id}`}>
                  ابدأ →
                </Link>
              )}
            </div>
          );
        })}
      </div>

      <div className="mt-8 text-xs text-slate-400 text-center">
        كل خطوة موثّقة في سجل التدقيق · بياناتك محميّة وفق نظام حماية البيانات
      </div>
    </main>
  );
}
