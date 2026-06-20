import React, { useEffect, useState } from "react";
import { Link, useNavigate } from "react-router-dom";
import { api } from "@/lib/api";
import { Check, Sparkles, Building2 } from "lucide-react";

export default function Subscription() {
  const [plans, setPlans] = useState([]);
  const [current, setCurrent] = useState(null);
  const [loading, setLoading] = useState(null);
  const nav = useNavigate();

  useEffect(() => {
    api.get("/subscriptions/plans").then((r) => setPlans(r.data));
    api.get("/subscriptions/me").then((r) => setCurrent(r.data));
  }, []);

  const subscribe = async (plan_id) => {
    setLoading(plan_id);
    try {
      const { data } = await api.post("/subscriptions/subscribe", { plan_id });
      setCurrent(data);
      // Note: no auto-redirect — employer chooses when to leave the page
    } catch (err) {
      const d = err.response?.data?.detail;
      alert(typeof d === "string" ? d : "تعذر الاشتراك");
    } finally { setLoading(null); }
  };

  return (
    <main className="max-w-6xl mx-auto px-5 py-10 fade-in">
      <div className="text-center mb-10">
        <div className="inline-flex w-14 h-14 rounded-2xl bg-gradient-to-br from-slate-900 to-blue-900 items-center justify-center mb-4 shadow-xl">
          <Building2 className="w-7 h-7 text-cyan-300" />
        </div>
        <h1 className="text-4xl font-black text-slate-900 mb-3">خطط الشركات</h1>
        <p className="text-slate-500 max-w-2xl mx-auto">اكتشف مرشحين موثّقين بالذكاء الاصطناعي، شاهد مقابلاتهم بالفيديو، ووظّف الأفضل لشركتك.</p>
        {current?.active && (
          <div className="mt-5 inline-flex items-center gap-2 bg-emerald-50 border border-emerald-200 text-emerald-700 px-4 py-2 rounded-full text-sm font-bold" data-testid="active-sub-banner">
            <Check className="w-4 h-4" /> اشتراكك النشط: {current.plan_name_ar}
          </div>
        )}
      </div>

      <div className="grid md:grid-cols-3 gap-5">
        {plans.map((p, i) => {
          const featured = p.id === "pro";
          const isActive = current?.plan_id === p.id && current?.active;
          return (
            <div
              key={p.id}
              className={`relative rounded-2xl p-6 border-2 transition-all ${featured ? "bg-gradient-to-br from-slate-900 to-blue-900 text-white border-slate-900 shadow-2xl shadow-blue-500/20 md:scale-105" : "bg-white border-slate-200 hover:border-slate-400"}`}
              data-testid={`plan-${p.id}`}
            >
              {featured && (
                <div className="absolute -top-3 right-1/2 translate-x-1/2 bg-gradient-to-r from-cyan-400 to-blue-500 text-slate-900 text-[10px] font-black px-3 py-1 rounded-full flex items-center gap-1">
                  <Sparkles className="w-3 h-3" /> الأكثر شيوعاً
                </div>
              )}
              <h3 className={`text-2xl font-black mb-1 ${featured ? "text-white" : "text-slate-900"}`}>{p.name_ar}</h3>
              <p className={`text-xs mb-5 ${featured ? "text-cyan-300" : "text-slate-500"}`}>{p.name}</p>

              <div className="mb-6">
                <span className={`text-5xl font-black ${featured ? "text-white" : "text-slate-900"}`}>{p.price_sar.toLocaleString()}</span>
                <span className={`text-sm font-bold mr-1 ${featured ? "text-cyan-300" : "text-slate-500"}`}>ر.س / شهر</span>
              </div>

              <ul className="space-y-3 mb-7 min-h-[140px]">
                {p.features.map((f, j) => (
                  <li key={j} className="flex items-start gap-2 text-sm">
                    <Check className={`w-4 h-4 mt-0.5 flex-shrink-0 ${featured ? "text-cyan-300" : "text-emerald-500"}`} />
                    <span className={featured ? "text-slate-200" : "text-slate-700"}>{f}</span>
                  </li>
                ))}
              </ul>

              <button
                onClick={() => subscribe(p.id)}
                disabled={loading === p.id || isActive}
                className={`w-full font-bold py-3 rounded-xl transition-all active:scale-[0.98] disabled:opacity-60 ${
                  isActive
                    ? "bg-emerald-50 text-emerald-700 border border-emerald-200"
                    : featured
                    ? "bg-white text-slate-900 hover:shadow-xl"
                    : "bg-slate-900 text-white hover:bg-slate-800"
                }`}
                data-testid={`subscribe-btn-${p.id}`}
              >
                {isActive ? "✓ خطتك الحالية" : loading === p.id ? "جارٍ التفعيل…" : "اشترك الآن"}
              </button>
              <p className={`text-[10px] text-center mt-3 ${featured ? "text-white/50" : "text-slate-400"}`}>دفع تجريبي · بدون بطاقة</p>
            </div>
          );
        })}
      </div>

      {current?.active && (
        <div className="text-center mt-8">
          <Link to="/recruiter" className="text-blue-600 font-bold hover:underline" data-testid="goto-recruiter">→ انتقل إلى لوحة المرشحين</Link>
        </div>
      )}
    </main>
  );
}
