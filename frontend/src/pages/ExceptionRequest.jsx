import React, { useEffect, useState } from "react";
import { Link, useNavigate } from "react-router-dom";
import { api } from "@/lib/api";
import { ShieldAlert, ArrowRight, Clock, CheckCircle2, XCircle } from "lucide-react";

const STATUS_MAP = {
  pending: { label: "قيد المراجعة", icon: Clock, cls: "bg-amber-50 text-amber-700 border-amber-200" },
  approved: { label: "تمت الموافقة", icon: CheckCircle2, cls: "bg-emerald-50 text-emerald-700 border-emerald-200" },
  rejected: { label: "مرفوض", icon: XCircle, cls: "bg-red-50 text-red-700 border-red-200" },
  info_needed: { label: "مطلوب معلومات إضافية", icon: ShieldAlert, cls: "bg-blue-50 text-blue-700 border-blue-200" },
};

function StatusBadge({ status }) {
  const s = STATUS_MAP[status] || STATUS_MAP.pending;
  const Ic = s.icon;
  return <span className={`inline-flex items-center gap-1.5 text-xs font-bold px-3 py-1.5 rounded-full border ${s.cls}`}><Ic className="w-3.5 h-3.5" />{s.label}</span>;
}

export default function ExceptionRequest() {
  const nav = useNavigate();
  const [existing, setExisting] = useState(null);
  const [form, setForm] = useState({ reason: "", credibility_statement: "", supporting_urls: "" });
  const [loading, setLoading] = useState(false);
  const [error, setError] = useState("");
  const [success, setSuccess] = useState(false);

  useEffect(() => {
    api.get("/exceptions/mine").then((r) => {
      if (r.data && r.data.length > 0) setExisting(r.data[0]);
    });
  }, []);

  const submit = async (e) => {
    e.preventDefault();
    if (form.reason.length < 50) { setError("الرجاء كتابة سبب لا يقل عن 50 حرفاً"); return; }
    if (form.credibility_statement.length < 20) { setError("الرجاء كتابة بيان مصداقية لا يقل عن 20 حرفاً"); return; }
    setLoading(true); setError("");
    try {
      const urls = form.supporting_urls.split("\n").map((s) => s.trim()).filter(Boolean);
      const { data } = await api.post("/exceptions/request", {
        reason: form.reason,
        credibility_statement: form.credibility_statement,
        supporting_urls: urls,
      });
      setExisting(data);
      setSuccess(true);
    } catch (err) {
      const d = err.response?.data?.detail;
      setError(typeof d === "string" ? d : "تعذّر إرسال الطلب");
    } finally { setLoading(false); }
  };

  return (
    <main className="max-w-2xl mx-auto px-5 py-8 fade-in">
      <div className="mb-6">
        <Link to="/setup" className="text-xs text-blue-600 font-bold hover:underline">← العودة إلى الإعداد</Link>
        <h1 className="text-3xl font-black text-slate-900 mt-3 mb-2">طلب استثناء من شرط LinkedIn</h1>
        <p className="text-slate-500 text-sm">يُمنح الاستثناء للمحترفين الذين يثبتون مصداقيتهم عبر قنوات بديلة (موقع شخصي، أعمال منشورة، شهادات معتمدة، صفة تنفيذية، إلخ).</p>
      </div>

      {existing ? (
        <div className="bg-white rounded-2xl border border-slate-200 p-6 shadow-sm" data-testid="existing-request">
          <div className="flex items-center justify-between mb-4">
            <h2 className="font-bold text-slate-900">طلبك السابق</h2>
            <StatusBadge status={existing.status} />
          </div>
          <div className="space-y-3 text-sm">
            <div>
              <div className="text-xs font-bold text-slate-500 mb-1">السبب</div>
              <p className="text-slate-700 leading-relaxed">{existing.reason}</p>
            </div>
            <div>
              <div className="text-xs font-bold text-slate-500 mb-1">بيان المصداقية</div>
              <p className="text-slate-700 leading-relaxed">{existing.credibility_statement}</p>
            </div>
            {existing.supporting_urls?.length > 0 && (
              <div>
                <div className="text-xs font-bold text-slate-500 mb-1">روابط داعمة</div>
                {existing.supporting_urls.map((u, i) => (
                  <a key={i} href={u} target="_blank" rel="noreferrer" className="block text-xs text-blue-600 hover:underline truncate" dir="ltr">{u}</a>
                ))}
              </div>
            )}
            {existing.admin_notes && (
              <div className="bg-slate-50 rounded-xl p-3">
                <div className="text-xs font-bold text-slate-500 mb-1">ملاحظات الإدارة</div>
                <p className="text-sm text-slate-700">{existing.admin_notes}</p>
              </div>
            )}
            <div className="text-xs text-slate-400">أُرسل في: {new Date(existing.submitted_at).toLocaleString("ar-SA")}</div>
          </div>

          {existing.status === "approved" && (
            <button onClick={() => nav("/setup")} className="mt-5 w-full bg-gradient-to-r from-cyan-500 to-blue-600 text-white font-bold py-3 rounded-xl flex items-center justify-center gap-2" data-testid="continue-after-approval">
              <ArrowRight className="w-4 h-4" /> متابعة إعداد الملف
            </button>
          )}
        </div>
      ) : (
        <form onSubmit={submit} className="bg-white rounded-2xl border border-slate-200 p-6 shadow-sm space-y-4" data-testid="exception-form">
          <div>
            <label className="block text-xs font-bold text-slate-700 mb-2">سبب طلب الاستثناء <span className="text-slate-400 font-normal">(50-2000 حرف)</span></label>
            <textarea required rows={5} value={form.reason} onChange={(e) => setForm({ ...form, reason: e.target.value })}
              placeholder="مثال: أعمل في منصب تنفيذي ولا أحتفظ بحساب LinkedIn نشط لأسباب خصوصية مهنية..."
              className="w-full px-4 py-3 bg-slate-50 border border-slate-200 rounded-xl text-sm focus:border-cyan-400 focus:bg-white focus:outline-none resize-none"
              data-testid="reason-input"
            />
            <div className="text-xs text-slate-400 mt-1 text-left" dir="ltr">{form.reason.length} / 2000</div>
          </div>

          <div>
            <label className="block text-xs font-bold text-slate-700 mb-2">بيان المصداقية المهنية <span className="text-slate-400 font-normal">(20-1000 حرف)</span></label>
            <textarea required rows={3} value={form.credibility_statement} onChange={(e) => setForm({ ...form, credibility_statement: e.target.value })}
              placeholder="مثال: لدي 15 سنة خبرة كمدير تنفيذي في قطاع التقنية، ومنشورات في مجلات متخصصة..."
              className="w-full px-4 py-3 bg-slate-50 border border-slate-200 rounded-xl text-sm focus:border-cyan-400 focus:bg-white focus:outline-none resize-none"
              data-testid="credibility-input"
            />
          </div>

          <div>
            <label className="block text-xs font-bold text-slate-700 mb-2">روابط داعمة (سطر لكل رابط)</label>
            <textarea rows={3} value={form.supporting_urls} onChange={(e) => setForm({ ...form, supporting_urls: e.target.value })}
              placeholder="https://your-website.com&#10;https://github.com/yourname"
              dir="ltr"
              className="w-full px-4 py-3 bg-slate-50 border border-slate-200 rounded-xl text-sm focus:border-cyan-400 focus:bg-white focus:outline-none resize-none"
              data-testid="urls-input"
            />
          </div>

          {error && <div className="text-xs text-red-600 bg-red-50 border border-red-100 rounded-lg p-3">{error}</div>}

          <div className="bg-amber-50 border border-amber-200 rounded-xl p-3 text-xs text-amber-800">
            ⏱️ تستغرق المراجعة عادة 72 ساعة. ستتلقى إشعاراً بالقرار. يمكنك متابعة CV والتقييم في انتظار القرار.
          </div>

          <button type="submit" disabled={loading} className="w-full bg-gradient-to-r from-cyan-500 to-blue-600 text-white font-bold py-3 rounded-xl hover:shadow-lg active:scale-[0.98] transition-all disabled:opacity-60" data-testid="submit-exception">
            {loading ? "جارٍ الإرسال…" : "إرسال الطلب للمراجعة"}
          </button>
        </form>
      )}
    </main>
  );
}
