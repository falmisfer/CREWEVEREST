import React, { useEffect, useState } from "react";
import { useNavigate } from "react-router-dom";
import { api } from "@/lib/api";
import { Sparkles, CheckCircle2, AlertCircle, XCircle, Loader2, Award, Download, ExternalLink, BrainCircuit } from "lucide-react";

const BACKEND = process.env.REACT_APP_BACKEND_URL;

export default function VerifiedProfile() {
  const nav = useNavigate();
  const [result, setResult] = useState(null);
  const [processing, setProcessing] = useState(false);
  const [error, setError] = useState("");

  useEffect(() => {
    api.get("/verification/my-result").then((r) => setResult(r.data));
  }, []);

  const process = async () => {
    setProcessing(true); setError("");
    try {
      await api.post("/verification/process");
      const { data } = await api.get("/verification/my-result");
      setResult(data);
    } catch (err) {
      const d = err.response?.data?.detail;
      setError(typeof d === "string" ? d : "فشلت المعالجة");
    } finally { setProcessing(false); }
  };

  if (!result) return <div className="text-center text-slate-400 py-20">جارٍ التحميل…</div>;

  const crs = result.crs;
  const resume = result.verified_resume;
  const ai = result.ai_analysis;
  const stage = result.verification?.current_stage;

  // Not processed yet
  if (!crs) {
    const ready = stage === "interview_completed";
    return (
      <main className="max-w-2xl mx-auto px-5 py-10 fade-in">
        <div className="text-center mb-8">
          <div className="inline-flex w-16 h-16 rounded-2xl bg-gradient-to-br from-cyan-400 to-blue-600 items-center justify-center mb-4 shadow-xl">
            <BrainCircuit className="w-8 h-8 text-white" />
          </div>
          <h1 className="text-3xl font-black text-slate-900 mb-2">معالجة التحقق النهائية</h1>
          <p className="text-slate-500 max-w-lg mx-auto">يحلّل الذكاء الاصطناعي بياناتك ويحسب Career Readiness Score الشفاف ويصدر هويتك المهنية الموثّقة.</p>
        </div>

        <div className="bg-white rounded-2xl border border-slate-200 p-6 shadow-sm mb-6">
          <div className="text-xs font-bold text-slate-500 mb-3">يجمع التحقق بين:</div>
          <div className="space-y-3 text-sm">
            <div className="flex items-center gap-3"><span className="w-12 h-12 rounded-xl bg-cyan-50 text-cyan-700 flex items-center justify-center font-black">50%</span><span className="text-slate-700">تقييم الخبير المتعدد الأبعاد</span></div>
            <div className="flex items-center gap-3"><span className="w-12 h-12 rounded-xl bg-blue-50 text-blue-700 flex items-center justify-center font-black">30%</span><span className="text-slate-700">تحليل AI للمقابلة (6 أبعاد)</span></div>
            <div className="flex items-center gap-3"><span className="w-12 h-12 rounded-xl bg-emerald-50 text-emerald-700 flex items-center justify-center font-black">20%</span><span className="text-slate-700">نتيجة التقييم الذكي التكيّفي</span></div>
          </div>
        </div>

        {!ready && (
          <div className="bg-amber-50 border border-amber-200 rounded-xl p-4 mb-4 text-sm text-amber-900 flex items-start gap-2">
            <AlertCircle className="w-5 h-5 flex-shrink-0" />
            <div>يجب إكمال جميع الخطوات السابقة (CV + التقييم + حجز + تسجيل المقابلة) قبل المعالجة.</div>
          </div>
        )}

        {error && <div className="text-xs text-red-600 bg-red-50 border border-red-100 rounded-lg p-3 mb-3">{error}</div>}

        <button onClick={process} disabled={!ready || processing} className="w-full bg-gradient-to-r from-cyan-500 to-blue-600 text-white font-bold py-3 rounded-xl hover:shadow-lg active:scale-[0.98] transition-all disabled:opacity-40 flex items-center justify-center gap-2" data-testid="process-btn">
          {processing ? <><Loader2 className="w-4 h-4 animate-spin" /> جارٍ المعالجة (15-20 ثانية)…</> : <><Sparkles className="w-4 h-4" /> ابدأ المعالجة النهائية</>}
        </button>
        <button onClick={() => nav("/verification")} className="w-full mt-2 text-sm text-slate-500 hover:text-slate-900 font-bold py-2">العودة للرحلة</button>
      </main>
    );
  }

  const passed = crs.decision === "passed";
  const needsDev = crs.decision === "needs_development";
  const failed = crs.decision === "failed";

  return (
    <main className="max-w-3xl mx-auto px-5 py-8 fade-in" data-testid="verified-profile">
      {passed && (
        <>
          <div className="bg-gradient-to-br from-slate-900 via-slate-900 to-blue-900 text-white rounded-3xl p-8 mb-6 grain relative overflow-hidden">
            <div className="relative z-10">
              <div className="flex items-center justify-between mb-5">
                <div className="flex items-center gap-2 text-cyan-300 text-xs font-black tracking-wider"><Award className="w-4 h-4" /> CREW EVEREST VERIFIED</div>
                <span className="text-[10px] font-mono bg-white/10 px-2 py-1 rounded-full border border-white/20" data-testid="verification-id">{resume.verification_id_code}</span>
              </div>
              <div className="flex items-end gap-6 mb-5">
                <div>
                  <div className="text-7xl font-black bg-clip-text text-transparent bg-gradient-to-br from-cyan-300 to-blue-400" data-testid="crs-final">{crs.final_score}</div>
                  <div className="text-xs text-cyan-300 tracking-widest font-bold">CAREER READINESS SCORE</div>
                </div>
                <div className="flex-1 pb-2 text-right">
                  <div className="text-3xl font-black">مهنياً موثّق</div>
                  <div className="text-sm text-cyan-300">صالح حتى {resume.expires_at?.slice(0, 10)}</div>
                </div>
              </div>
              <a href={`${BACKEND}/api/verification/verified-resume-html`} target="_blank" rel="noreferrer" className="inline-flex items-center gap-2 bg-white text-slate-900 font-black px-5 py-3 rounded-xl hover:shadow-2xl transition-all" data-testid="open-resume-btn">
                <ExternalLink className="w-4 h-4" /> افتح الـ Verified Resume الكامل
              </a>
            </div>
          </div>
        </>
      )}

      {needsDev && (
        <div className="bg-amber-50 border-2 border-amber-200 rounded-2xl p-6 mb-6 text-center">
          <AlertCircle className="w-12 h-12 mx-auto text-amber-600 mb-3" />
          <h2 className="text-xl font-black text-amber-900 mb-1">يحتاج تطوير</h2>
          <p className="text-sm text-amber-700">CRS: {crs.final_score} · لديك 90 يوماً لتطوير المهارات وإعادة التقييم</p>
        </div>
      )}

      {failed && (
        <div className="bg-red-50 border-2 border-red-200 rounded-2xl p-6 mb-6 text-center">
          <XCircle className="w-12 h-12 mx-auto text-red-500 mb-3" />
          <h2 className="text-xl font-black text-red-900 mb-1">لم يُجتز التحقق</h2>
          <p className="text-sm text-red-700">CRS: {crs.final_score} · يمكنك إعادة المحاولة بعد 90 يوماً</p>
        </div>
      )}

      <div className="grid md:grid-cols-3 gap-4 mb-6">
        {[
          { l: "تقييم الخبير", k: "expert", color: "from-cyan-500 to-blue-600" },
          { l: "تحليل AI", k: "ai_video", color: "from-blue-500 to-indigo-600" },
          { l: "التقييم الذكي", k: "assessment", color: "from-emerald-500 to-teal-600" },
        ].map((d) => {
          const b = crs.breakdown[d.k];
          return (
            <div key={d.k} className="bg-white rounded-2xl border border-slate-200 p-5 shadow-sm" data-testid={`crs-${d.k}`}>
              <div className="text-xs font-bold text-slate-500 mb-2">{d.l} ({Math.round(b.weight * 100)}%)</div>
              <div className={`text-4xl font-black bg-clip-text text-transparent bg-gradient-to-br ${d.color}`}>{b.score}</div>
              <div className="text-xs text-slate-400 mt-1">يساهم بـ {b.contribution} نقطة</div>
            </div>
          );
        })}
      </div>

      {ai && (
        <div className="bg-white rounded-2xl border border-slate-200 p-6 shadow-sm mb-6">
          <div className="flex items-center gap-2 mb-4">
            <BrainCircuit className="w-5 h-5 text-blue-600" />
            <h3 className="font-black text-slate-900">تحليل AI متعدد الأبعاد</h3>
          </div>
          <div className="grid grid-cols-2 md:grid-cols-3 gap-3 mb-5">
            {[
              ["محتوى", "content_score"],
              ["تواصل", "communication_score"],
              ["تقني", "technical_score"],
              ["قيادة", "leadership_score"],
              ["حل مشكلات", "problem_solving_score"],
              ["اتساق", "consistency_score"],
            ].map(([l, k]) => (
              <div key={k} className="bg-slate-50 rounded-xl p-3 text-center" data-testid={`dim-${k}`}>
                <div className="text-2xl font-black text-slate-900">{ai[k]}</div>
                <div className="text-[10px] text-slate-500 font-bold">{l}</div>
              </div>
            ))}
          </div>
          {ai.strengths?.length > 0 && (
            <div className="mb-3">
              <div className="text-xs font-bold text-emerald-700 mb-1">✓ نقاط القوة</div>
              <ul className="text-sm text-slate-700 list-disc list-inside space-y-1">{ai.strengths.map((s, i) => <li key={i}>{s}</li>)}</ul>
            </div>
          )}
          {ai.summary && <p className="text-sm text-slate-600 leading-relaxed mt-3 bg-slate-50 rounded-xl p-3">{ai.summary}</p>}
        </div>
      )}

      <button onClick={() => nav("/verification")} className="w-full bg-slate-900 hover:bg-slate-800 text-white font-bold py-3 rounded-xl">العودة للرحلة</button>
    </main>
  );
}
