import React, { useEffect, useRef, useState } from "react";
import { Link } from "react-router-dom";
import { api } from "@/lib/api";
import { ShieldCheck, Upload, CheckCircle2, AlertTriangle, Sparkles } from "lucide-react";

export default function Seeker() {
  const fileRef = useRef(null);
  const [file, setFile] = useState(null);
  const [analyzing, setAnalyzing] = useState(false);
  const [profile, setProfile] = useState(null);
  const [qr, setQr] = useState(null);
  const [error, setError] = useState("");

  const loadProfile = async () => {
    try {
      const { data } = await api.get("/cv/profile");
      if (data && data.analysis) {
        setProfile(data);
        const qrRes = await api.get("/cv/qr");
        setQr(qrRes.data);
      }
    } catch (_) {}
  };

  useEffect(() => { loadProfile(); }, []);

  const onPick = () => fileRef.current?.click();

  const onFile = (e) => {
    const f = e.target.files?.[0];
    if (f) setFile(f);
  };

  const analyze = async () => {
    if (!file) { onPick(); return; }
    setAnalyzing(true); setError("");
    try {
      const form = new FormData();
      form.append("file", file);
      const { data } = await api.post("/cv/analyze-deep", form, { headers: { "Content-Type": "multipart/form-data" } });
      setProfile({ analysis: data.analysis, verification_token: data.verification_token, filename: file.name });
      const qrRes = await api.get("/cv/qr");
      setQr(qrRes.data);
    } catch (err) {
      const detail = err.response?.data?.detail;
      setError(typeof detail === "string" ? detail : "فشل التحليل. حاول مرة أخرى.");
    } finally { setAnalyzing(false); }
  };

  const a = profile?.analysis;

  return (
    <main className="max-w-6xl mx-auto px-5 py-8 fade-in">
      <div className="mb-7">
        <h1 className="text-3xl font-black text-slate-900 mb-2">هويتك المهنية الموثّقة</h1>
        <p className="text-slate-500 max-w-2xl">ارفع سيرتك الذاتية، ودع الذكاء الاصطناعي يحلّل مهاراتك ويبني لك بروفايل موثّق ينتقل معك أينما ذهبت.</p>
      </div>

      <div className="grid md:grid-cols-3 gap-5 mb-5">
        {/* Upload */}
        <div className="bg-white rounded-2xl p-6 border border-slate-200 shadow-sm">
          <div className="border-2 border-dashed border-slate-300 rounded-xl p-6 text-center hover:border-cyan-400 transition-colors cursor-pointer" onClick={onPick} data-testid="cv-dropzone">
            <div className="w-12 h-12 mx-auto rounded-2xl bg-gradient-to-br from-cyan-50 to-blue-50 flex items-center justify-center mb-3">
              <Upload className="w-6 h-6 text-blue-600" />
            </div>
            <p className="text-sm font-bold mb-1">ارفع سيرتك الذاتية</p>
            <p className="text-xs text-slate-400 mb-3">PDF أو Word — حتى 10MB</p>
            <input ref={fileRef} type="file" hidden accept=".pdf,.docx,.txt" onChange={onFile} data-testid="cv-file-input" />
            {file && <p className="text-xs text-emerald-600 font-bold mb-2 truncate" data-testid="cv-file-name">📎 {file.name}</p>}
            <button
              onClick={(e) => { e.stopPropagation(); analyze(); }}
              disabled={analyzing}
              className="bg-gradient-to-r from-cyan-500 to-blue-600 text-white text-sm font-bold px-4 py-2.5 rounded-xl w-full hover:shadow-lg hover:shadow-blue-500/20 active:scale-[0.98] transition-all disabled:opacity-60 flex items-center justify-center gap-2"
              data-testid="cv-analyze-btn"
            >
              <Sparkles className="w-4 h-4" />
              {analyzing ? "جارٍ التحليل…" : file ? "تحليل بالذكاء الاصطناعي" : "اختر ملف"}
            </button>
          </div>
          {error && <p className="text-xs text-red-600 mt-3 text-center" data-testid="cv-error">{error}</p>}
          {profile && !analyzing && !error && (
            <p className="text-xs text-emerald-600 mt-3 text-center font-bold flex items-center justify-center gap-1" data-testid="cv-status">
              <CheckCircle2 className="w-3.5 h-3.5" /> تم تحليل: {profile.filename || "السيرة"}
            </p>
          )}
        </div>

        {/* Score */}
        <div className="bg-white rounded-2xl p-6 border border-slate-200 md:col-span-2 shadow-sm" data-testid="ai-score-card">
          <div className="flex items-center justify-between mb-5">
            <h3 className="font-bold text-slate-900">تقييم الذكاء الاصطناعي</h3>
            <span className="text-xs bg-emerald-50 text-emerald-700 px-2.5 py-1 rounded-full font-bold border border-emerald-100 flex items-center gap-1">
              <CheckCircle2 className="w-3 h-3" /> {a ? "تم التحقق" : "بانتظار التحليل"}
            </span>
          </div>
          <div className="flex items-center gap-6">
            <div className="text-center min-w-[90px]">
              <div className={`text-6xl font-black bg-clip-text text-transparent bg-gradient-to-br from-cyan-500 to-blue-600 ${!a ? "opacity-30" : ""}`} data-testid="overall-score">
                {a ? a.overall_score : "—"}
              </div>
              <div className="text-xs text-slate-400 font-bold">من 100</div>
            </div>
            <div className="flex-1 space-y-3.5">
              <ScoreBar label="المهارات التقنية" value={a?.technical_score} color="from-cyan-400 to-blue-600" />
              <ScoreBar label="الخبرة العملية" value={a?.experience_score} color="from-blue-500 to-indigo-600" />
              <ScoreBar label="المهارات الناعمة" value={a?.soft_skills_score} color="from-teal-400 to-emerald-500" />
            </div>
          </div>
        </div>
      </div>

      {/* Review extracted personal info (auto-populated from CV) */}
      {a?.personal_info && (
        <div className="bg-gradient-to-br from-emerald-50 to-cyan-50 rounded-2xl p-5 border border-emerald-200 mb-5" data-testid="extracted-info-card">
          <div className="flex items-center justify-between mb-3">
            <h3 className="font-black text-emerald-900 text-sm flex items-center gap-1.5">
              <CheckCircle2 className="w-4 h-4" /> تم استخراج بياناتك تلقائيّاً — راجعها وعدّلها إن لزم
            </h3>
            <Link to="/setup" className="text-[11px] font-bold text-emerald-700 hover:text-emerald-900 underline" data-testid="edit-profile-link">
              تعديل الملف الشخصي
            </Link>
          </div>
          <div className="grid sm:grid-cols-2 md:grid-cols-4 gap-3 text-xs">
            <InfoCell label="الاسم" value={a.personal_info.full_name} testid="ext-name" />
            <InfoCell label="المسمى" value={a.personal_info.headline} testid="ext-headline" />
            <InfoCell label="البريد" value={a.personal_info.email} testid="ext-email" dir="ltr" />
            <InfoCell label="الهاتف" value={a.personal_info.phone} testid="ext-phone" dir="ltr" />
            <InfoCell label="الموقع" value={a.personal_info.location} testid="ext-location" />
            <InfoCell label="التخصص" value={a.specialization_guess?.main_area_ar} sub={a.specialization_guess?.sub_area_ar} testid="ext-spec" />
            <InfoCell label="سنوات الخبرة" value={a.years_experience != null ? `${a.years_experience} سنة` : null} sub={a.experience_level} testid="ext-years" />
            <InfoCell
              label="اللغات"
              value={(a.skills_categorized?.languages || []).map((l) => typeof l === "string" ? l : `${l.name} (${l.proficiency})`).join(" · ") || null}
              testid="ext-languages"
            />
          </div>
          {a.skills_categorized?.certifications?.length > 0 && (
            <div className="mt-3 pt-3 border-t border-emerald-200">
              <div className="text-[11px] font-bold text-emerald-800 mb-1.5">الشهادات والاعتمادات</div>
              <div className="flex flex-wrap gap-2" data-testid="ext-certs">
                {a.skills_categorized.certifications.map((c, i) => {
                  const txt = typeof c === "string" ? c : [c.name, c.issuer, c.year].filter(Boolean).join(" · ");
                  return <span key={i} className="text-[11px] bg-white text-emerald-800 px-2.5 py-1 rounded-full border border-emerald-200 font-bold">{txt}</span>;
                })}
              </div>
            </div>
          )}
        </div>
      )}

      {/* Skills + QR */}
      <div className="grid md:grid-cols-3 gap-5">
        <div className="bg-white rounded-2xl p-6 border border-slate-200 md:col-span-2 shadow-sm">
          <h3 className="font-bold mb-3 text-slate-900">المهارات المستخرجة</h3>
          {!a && <p className="text-sm text-slate-400">سيتم استخراج المهارات تلقائياً بعد تحليل السيرة الذاتية.</p>}
          {a && (
            <div className="flex flex-wrap gap-2 mb-6" data-testid="skills-list">
              {a.skills.map((s, i) => (
                <span key={i} className="text-xs bg-gradient-to-r from-cyan-50 to-blue-50 text-blue-700 px-3 py-1.5 rounded-full font-bold border border-cyan-100">{s}</span>
              ))}
            </div>
          )}

          {a && a.skill_gaps && a.skill_gaps.length > 0 && (
            <>
              <h3 className="font-bold mb-2 text-sm text-amber-600 flex items-center gap-1">
                <AlertTriangle className="w-4 h-4" /> فجوات مهارية مقترح تطويرها
              </h3>
              <div className="space-y-2" data-testid="skill-gaps">
                {a.skill_gaps.slice(0, 3).map((g, i) => (
                  <div key={i} className="bg-gradient-to-l from-amber-50 to-orange-50 rounded-xl p-3.5 flex items-center justify-between border border-amber-100">
                    <div className="flex-1">
                      <div className="text-sm font-bold text-slate-900">{g.skill}</div>
                      <div className="text-xs text-slate-500 mt-0.5">مطلوبة لـ {g.demand_percent}% من وظائفك المستهدفة</div>
                    </div>
                    <Link to="/advisory" className="text-xs bg-gradient-to-r from-amber-500 to-orange-500 text-white px-3 py-1.5 rounded-lg font-bold whitespace-nowrap shadow-sm hover:shadow-md transition-shadow" data-testid={`develop-skill-${i}`}>
                      طوّر مهارتك
                    </Link>
                  </div>
                ))}
              </div>
            </>
          )}

          {a?.summary && (
            <div className="mt-6 p-4 bg-slate-50 rounded-xl border border-slate-100">
              <div className="text-xs font-bold text-slate-700 mb-1">ملخص الذكاء الاصطناعي</div>
              <p className="text-sm text-slate-600 leading-relaxed" data-testid="ai-summary">{a.summary}</p>
            </div>
          )}

          {a?.consistency_check && (
            <div className="mt-4 p-4 bg-gradient-to-l from-cyan-50 to-blue-50 rounded-xl border border-cyan-100" data-testid="consistency-check">
              <div className="flex items-center justify-between mb-2">
                <div className="text-xs font-bold text-slate-700">فحص الاتساق CV ↔ LinkedIn</div>
                <span className={`text-xs font-black ${a.consistency_check.score >= 80 ? "text-emerald-600" : a.consistency_check.score >= 50 ? "text-amber-600" : "text-red-600"}`}>
                  {a.consistency_check.score}%
                </span>
              </div>
              <p className="text-xs text-slate-600">{a.consistency_check.notes}</p>
              {a.consistency_check.discrepancies?.length > 0 && (
                <div className="mt-2">
                  <div className="text-[10px] font-bold text-amber-700 mb-1">⚠ تباينات</div>
                  <ul className="text-xs text-slate-600 list-disc list-inside space-y-0.5">
                    {a.consistency_check.discrepancies.slice(0, 3).map((d, i) => <li key={i}>{d}</li>)}
                  </ul>
                </div>
              )}
            </div>
          )}

          {a && (
            <Link to="/assessment" className="mt-5 w-full bg-gradient-to-r from-cyan-500 to-blue-600 text-white text-sm font-bold py-3 rounded-xl flex items-center justify-center gap-2 hover:shadow-lg active:scale-[0.98] transition-all" data-testid="goto-assessment-btn">
              متابعة للتقييم الذكي ←
            </Link>
          )}
        </div>

        {/* QR */}
        <div className="bg-gradient-to-br from-slate-900 via-slate-900 to-blue-900 text-white rounded-2xl p-6 relative overflow-hidden grain shadow-xl" data-testid="qr-card">
          <div className="relative z-10">
            <div className="flex items-center gap-1.5 text-cyan-300 text-xs font-bold mb-4">
              <ShieldCheck className="w-4 h-4" /> الهوية الموثّقة
            </div>
            <div className="bg-white rounded-xl p-3 flex items-center justify-center mb-4 aspect-square">
              {qr ? (
                <img src={qr.qr_data_url} alt="QR" className="w-full h-full object-contain" data-testid="qr-image" />
              ) : (
                <div className="text-slate-400 text-xs text-center px-4">حلّل سيرتك الذاتية لتوليد رمز التحقق</div>
              )}
            </div>
            <p className="text-xs text-slate-300 leading-relaxed mb-3">
              امسح للتحقق الفوري من الهوية والاعتمادات في أي مقابلة أو فعالية.
            </p>
            <div className="text-[11px] text-cyan-300 space-y-1.5">
              <div className="flex items-center gap-1.5">✓ <span>سيرة ذاتية موثّقة</span></div>
              <div className="flex items-center gap-1.5">✓ <span>نتائج تقييم محفوظة</span></div>
              <div className="flex items-center gap-1.5">✓ <span>سجل مقابلات موثّق</span></div>
            </div>
            {qr && (
              <a href={qr.verify_url} target="_blank" rel="noreferrer" className="block mt-4 text-[11px] text-cyan-400 hover:text-cyan-300 truncate underline" data-testid="qr-verify-link">
                {qr.verify_url}
              </a>
            )}
          </div>
        </div>
      </div>
    </main>
  );
}

function ScoreBar({ label, value, color }) {
  const v = value || 0;
  return (
    <div>
      <div className="flex justify-between text-xs mb-1.5">
        <span className="text-slate-600">{label}</span>
        <span className="font-black text-slate-900">{value != null ? `${v}%` : "—"}</span>
      </div>
      <div className="h-2 bg-slate-100 rounded-full overflow-hidden progress-track">
        <div className={`h-full bg-gradient-to-r ${color} rounded-full transition-all duration-700`} style={{ width: value != null ? `${v}%` : "0%" }} />
      </div>
    </div>
  );
}

function InfoCell({ label, value, sub, testid, dir }) {
  return (
    <div className="bg-white rounded-xl p-2.5 border border-emerald-100" data-testid={testid}>
      <div className="text-[10px] text-emerald-700 font-bold mb-0.5">{label}</div>
      <div className="text-sm font-bold text-slate-900 truncate" dir={dir} title={value || ""}>{value || <span className="text-slate-300">—</span>}</div>
      {sub && <div className="text-[10px] text-slate-500 mt-0.5 truncate">{sub}</div>}
    </div>
  );
}
