import React, { useEffect, useState } from "react";
import { useParams } from "react-router-dom";
import axios from "axios";
import { ShieldCheck, AlertCircle, XCircle, Calendar, Briefcase, Award } from "lucide-react";

const BACKEND = process.env.REACT_APP_BACKEND_URL;

export default function PublicVerification() {
  const { token } = useParams();
  const [state, setState] = useState({ loading: true });

  useEffect(() => {
    axios.get(`${BACKEND}/api/verify/${token}`)
      .then((r) => setState({ loading: false, data: r.data }))
      .catch((e) => setState({ loading: false, error: e.response?.data?.detail || "رمز التحقق غير صالح" }));
  }, [token]);

  if (state.loading) {
    return (
      <main className="min-h-screen bg-slate-50 flex items-center justify-center" data-testid="public-verify-loading">
        <div className="text-slate-400 text-sm">جارٍ التحقق…</div>
      </main>
    );
  }

  if (state.error || !state.data) {
    return (
      <main className="min-h-screen bg-slate-50 flex items-center justify-center px-5" data-testid="public-verify-invalid">
        <div className="bg-white rounded-3xl border border-red-200 p-10 max-w-md text-center shadow-xl">
          <XCircle className="w-16 h-16 text-red-500 mx-auto mb-4" />
          <h1 className="text-2xl font-black text-slate-900 mb-2">شهادة غير صالحة</h1>
          <p className="text-sm text-slate-500">{state.error || "هذا الرمز غير معروف في نظام CREW EVEREST."}</p>
        </div>
      </main>
    );
  }

  const d = state.data;

  if (d.valid === false) {
    return (
      <main className="min-h-screen bg-slate-50 flex items-center justify-center px-5" data-testid="public-verify-revoked">
        <div className="bg-white rounded-3xl border border-amber-200 p-10 max-w-md text-center shadow-xl">
          <AlertCircle className="w-16 h-16 text-amber-500 mx-auto mb-4" />
          <h1 className="text-2xl font-black text-slate-900 mb-2">تم سحب التوثيق</h1>
          <p className="text-sm text-slate-500 mb-3">هذا الرمز كان موثّقاً سابقاً لكنّه أُلغي.</p>
          {d.verification_id_code && <code className="text-xs font-mono bg-slate-100 px-3 py-1.5 rounded-full text-slate-600">{d.verification_id_code}</code>}
        </div>
      </main>
    );
  }

  return (
    <main className="min-h-screen bg-gradient-to-br from-slate-100 to-slate-50 py-12 px-5" data-testid="public-verify-valid">
      <div className="max-w-2xl mx-auto">
        {/* Header card */}
        <div className="bg-gradient-to-br from-slate-900 via-slate-900 to-blue-900 rounded-3xl p-8 mb-6 text-white shadow-2xl relative overflow-hidden">
          <div className="flex items-center gap-2 text-cyan-300 text-xs font-black tracking-[0.2em] mb-6">
            <ShieldCheck className="w-4 h-4" /> CREW EVEREST · VERIFIED
          </div>
          <div className="flex items-end gap-6">
            <div>
              <div className="text-7xl font-black bg-clip-text text-transparent bg-gradient-to-br from-cyan-300 to-blue-400" data-testid="public-crs">
                {d.crs_score ? Math.round(d.crs_score) : "—"}
              </div>
              <div className="text-[10px] text-cyan-300 font-bold tracking-widest mt-1">CAREER READINESS / 100</div>
            </div>
            <div className="flex-1 pb-2">
              <div className="text-2xl font-black" data-testid="public-name">{d.user?.name || "—"}</div>
              {d.specialization && (
                <div className="text-sm text-slate-300 flex items-center gap-1.5 mt-1">
                  <Briefcase className="w-3.5 h-3.5" /> {d.specialization}
                  {d.years_experience ? <span className="text-cyan-300">· {d.years_experience} سنوات خبرة</span> : null}
                </div>
              )}
            </div>
          </div>
          {d.verification_id_code && (
            <div className="mt-6 inline-block">
              <code className="font-mono text-[11px] bg-white/10 border border-white/20 px-3 py-1.5 rounded-full text-cyan-200" data-testid="public-vid">
                {d.verification_id_code}
              </code>
            </div>
          )}
        </div>

        {/* Dates */}
        <div className="grid sm:grid-cols-2 gap-3 mb-6">
          <div className="bg-white rounded-2xl border border-slate-200 p-4 shadow-sm">
            <div className="text-xs font-bold text-slate-500 mb-1 flex items-center gap-1.5"><Calendar className="w-3.5 h-3.5" /> صادر في</div>
            <div className="font-bold text-slate-900" dir="ltr">{(d.issued_at || "").slice(0, 10) || "—"}</div>
          </div>
          <div className="bg-white rounded-2xl border border-slate-200 p-4 shadow-sm">
            <div className="text-xs font-bold text-slate-500 mb-1 flex items-center gap-1.5"><Calendar className="w-3.5 h-3.5" /> صالح حتى</div>
            <div className="font-bold text-slate-900" dir="ltr">{(d.expires_at || "").slice(0, 10) || "—"}</div>
          </div>
        </div>

        {/* Skills */}
        {d.skills?.length > 0 && (
          <div className="bg-white rounded-2xl border border-slate-200 p-6 shadow-sm mb-6">
            <div className="text-xs font-black text-slate-500 mb-3 tracking-wider">المهارات الموثّقة</div>
            <div className="flex flex-wrap gap-2" data-testid="public-skills">
              {d.skills.map((s, i) => (
                <span key={i} className="text-xs font-bold bg-gradient-to-r from-cyan-50 to-blue-50 text-blue-800 border border-blue-100 px-3 py-1.5 rounded-full">{s}</span>
              ))}
            </div>
          </div>
        )}

        {/* CRS Breakdown */}
        {d.crs_breakdown && (
          <div className="bg-white rounded-2xl border border-slate-200 p-6 shadow-sm mb-6">
            <div className="flex items-center gap-2 mb-3">
              <Award className="w-4 h-4 text-blue-600" />
              <div className="text-sm font-black text-slate-900">تفصيل التقييم</div>
            </div>
            <div className="space-y-2 text-sm">
              <Row label="تقييم الخبير (50%)" value={d.crs_breakdown.expert} />
              <Row label="تحليل AI للمقابلة (30%)" value={d.crs_breakdown.ai_video} />
              <Row label="التقييم الذكي (20%)" value={d.crs_breakdown.assessment} />
            </div>
          </div>
        )}

        <div className="text-center text-xs text-slate-400 mt-8">
          هذه الصفحة عامة وتُمثّل التحقق الرسمي من CREW EVEREST
        </div>
      </div>
    </main>
  );
}

function Row({ label, value }) {
  if (!value) return null;
  return (
    <div className="flex items-center justify-between border-b border-slate-100 pb-2 last:border-0">
      <span className="text-slate-600">{label}</span>
      <span className="font-black text-slate-900">{value.score} <span className="text-xs text-slate-400 font-normal">→ {value.contribution}</span></span>
    </div>
  );
}
