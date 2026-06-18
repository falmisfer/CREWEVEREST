import React, { useEffect, useState } from "react";
import { api } from "@/lib/api";
import { ShieldCheck, Star, Sparkles } from "lucide-react";

const CATEGORIES = [
  { id: "all", label: "الكل" },
  { id: "tech", label: "تقنية" },
  { id: "leadership", label: "قيادة" },
  { id: "career", label: "تطوير مسار" },
];

export default function Advisory() {
  const [experts, setExperts] = useState([]);
  const [filter, setFilter] = useState("all");
  const [profile, setProfile] = useState(null);
  const [bookingExpert, setBookingExpert] = useState(null);
  const [bookingState, setBookingState] = useState(""); // loading | error
  const [bookingErr, setBookingErr] = useState("");

  useEffect(() => {
    api.get(`/experts${filter !== "all" ? `?category=${filter}` : ""}`).then((r) => setExperts(r.data));
  }, [filter]);

  useEffect(() => {
    api.get("/cv/profile").then((r) => setProfile(r.data)).catch(() => {});
  }, []);

  const startBooking = (expert) => {
    setBookingExpert(expert);
    setBookingErr("");
  };

  const confirmPay = async () => {
    if (!bookingExpert) return;
    setBookingState("loading"); setBookingErr("");
    try {
      const { data } = await api.post("/bookings/checkout", {
        expert_id: bookingExpert.id,
        origin_url: window.location.origin,
      });
      window.location.href = data.url;
    } catch (err) {
      setBookingState("error");
      const detail = err.response?.data?.detail;
      setBookingErr(typeof detail === "string" ? detail : "تعذر بدء عملية الدفع");
    }
  };

  const gap = profile?.analysis?.skill_gaps?.[0];
  const score = profile?.analysis?.overall_score;

  return (
    <main className="max-w-6xl mx-auto px-5 py-8 fade-in">
      <div className="mb-6">
        <h1 className="text-3xl font-black text-slate-900 mb-2">الإرشاد المهني</h1>
        <p className="text-slate-500 max-w-2xl">تواصل مع خبراء موثّقين في مجالك لجلسات استشارة فردية تسرّع نموك المهني.</p>
      </div>

      {gap && (
        <div className="bg-gradient-to-l from-blue-600 via-blue-600 to-cyan-500 text-white rounded-2xl p-5 mb-6 flex items-center justify-between flex-wrap gap-3 shadow-lg shadow-blue-500/20" data-testid="recommended-path">
          <div>
            <div className="font-bold mb-1 text-base">مسار مقترح لك بناءً على تقييمك</div>
            <div className="text-sm text-blue-50">سدّ فجوة "{gap.skill}" → ارفع تقييمك من {score} إلى {Math.min(100, (score || 0) + 7)}</div>
          </div>
          <span className="bg-white/15 backdrop-blur px-3 py-1.5 rounded-full text-xs font-bold flex items-center gap-1.5 border border-white/20">
            <Sparkles className="w-3.5 h-3.5" /> مدعوم بالذكاء الاصطناعي
          </span>
        </div>
      )}

      <div className="flex gap-2 mb-6 flex-wrap" data-testid="category-filters">
        {CATEGORIES.map((c) => (
          <button
            key={c.id}
            onClick={() => setFilter(c.id)}
            className={`text-xs px-4 py-2 rounded-full font-bold transition-all ${filter === c.id ? "bg-slate-900 text-white shadow-md" : "bg-white border border-slate-200 text-slate-600 hover:border-slate-400"}`}
            data-testid={`filter-${c.id}`}
          >
            {c.label}
          </button>
        ))}
      </div>

      <div className="grid md:grid-cols-2 gap-5">
        {experts.map((ex) => (
          <div key={ex.id} className="bg-white rounded-2xl p-5 border border-slate-200 shadow-sm hover:shadow-md transition-shadow" data-testid={`expert-card-${ex.id}`}>
            <div className="flex items-start gap-4">
              <div className={`w-14 h-14 rounded-full bg-gradient-to-br ${ex.avatar_color} flex items-center justify-center text-white font-black text-xl shadow-md flex-shrink-0`}>
                {ex.name.charAt(0)}
              </div>
              <div className="flex-1 min-w-0">
                <div className="flex items-center gap-1.5 mb-0.5">
                  <h3 className="font-bold text-slate-900">{ex.name}</h3>
                  <ShieldCheck className="w-4 h-4 text-cyan-500" />
                </div>
                <p className="text-xs text-slate-500 mb-2">{ex.title}</p>
                <div className="text-xs text-amber-500 mb-3 flex items-center gap-1">
                  {Array.from({ length: 5 }).map((_, i) => (
                    <Star key={i} className={`w-3.5 h-3.5 ${i < Math.round(ex.rating) ? "fill-amber-400 text-amber-400" : "text-slate-200"}`} />
                  ))}
                  <span className="text-slate-400 mr-1">({ex.sessions} جلسة)</span>
                </div>
                <div className="flex items-center justify-between">
                  <span className="text-sm font-black text-slate-900">{ex.price_sar} <span className="text-xs text-slate-500 font-bold">ر.س / جلسة</span></span>
                  <button onClick={() => startBooking(ex)} className="bg-gradient-to-r from-cyan-500 to-blue-600 text-white text-xs font-bold px-4 py-2 rounded-lg shadow-sm hover:shadow-md active:scale-95 transition-all" data-testid={`book-btn-${ex.id}`}>
                    احجز جلسة
                  </button>
                </div>
              </div>
            </div>
          </div>
        ))}
      </div>

      {/* Booking Modal */}
      {bookingExpert && (
        <div className="fixed inset-0 bg-black/60 backdrop-blur-sm flex items-center justify-center p-5 z-50" data-testid="booking-modal">
          <div className="bg-white rounded-2xl p-7 max-w-sm w-full fade-in">
            <div className="text-center mb-5">
              <div className={`w-16 h-16 mx-auto rounded-full bg-gradient-to-br ${bookingExpert.avatar_color} flex items-center justify-center text-white font-black text-2xl mb-3 shadow-lg`}>
                {bookingExpert.name.charAt(0)}
              </div>
              <h3 className="font-black text-lg text-slate-900">احجز جلسة مع {bookingExpert.name}</h3>
              <p className="text-xs text-slate-500 mt-1">{bookingExpert.title}</p>
            </div>
            <div className="bg-slate-50 rounded-xl p-4 mb-5 flex justify-between items-center">
              <span className="text-sm text-slate-600">إجمالي المبلغ</span>
              <span className="text-2xl font-black text-slate-900">{bookingExpert.price_sar} <span className="text-sm font-bold text-slate-500">ر.س</span></span>
            </div>
            {bookingErr && <div className="text-xs text-red-600 bg-red-50 border border-red-100 rounded-lg p-3 mb-3" data-testid="booking-error">{bookingErr}</div>}
            <button
              onClick={confirmPay}
              disabled={bookingState === "loading"}
              className="w-full bg-gradient-to-r from-cyan-500 to-blue-600 text-white font-bold py-3 rounded-xl shadow-md hover:shadow-lg active:scale-[0.98] transition-all disabled:opacity-60 mb-2"
              data-testid="confirm-pay-btn"
            >
              {bookingState === "loading" ? "جارٍ التحويل إلى الدفع…" : "ادفع الآن عبر Stripe"}
            </button>
            <button
              onClick={() => { setBookingExpert(null); setBookingState(""); }}
              className="w-full text-sm text-slate-500 hover:text-slate-700 font-bold py-2"
              data-testid="cancel-booking-btn"
            >
              إلغاء
            </button>
          </div>
        </div>
      )}
    </main>
  );
}
