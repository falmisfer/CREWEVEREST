import React, { useEffect, useState } from "react";
import { useNavigate } from "react-router-dom";
import { api } from "@/lib/api";
import { ShieldCheck, Star, Calendar, Video, ChevronLeft, Loader2 } from "lucide-react";

// Generate next 5 business days × 3 slots
function generateSlots() {
  const slots = [];
  const now = new Date();
  for (let d = 1; d <= 7; d++) {
    const date = new Date(now);
    date.setDate(date.getDate() + d);
    if (date.getDay() === 5 || date.getDay() === 6) continue; // skip Fri/Sat (KSA weekend)
    [10, 14, 18].forEach(hour => {
      const dt = new Date(date);
      dt.setHours(hour, 0, 0, 0);
      slots.push(dt);
    });
  }
  return slots.slice(0, 12);
}

export default function InterviewBooking() {
  const nav = useNavigate();
  const [experts, setExperts] = useState([]);
  const [selected, setSelected] = useState(null);
  const [slot, setSlot] = useState(null);
  const [loading, setLoading] = useState(false);
  const [error, setError] = useState("");
  const [existing, setExisting] = useState(null);
  const slots = generateSlots();

  useEffect(() => {
    api.get("/experts").then((r) => setExperts(r.data));
    api.get("/verification/my-booking").then((r) => { if (r.data && r.data.id) setExisting(r.data); });
  }, []);

  const book = async () => {
    if (!selected || !slot) return;
    setLoading(true); setError("");
    try {
      const { data } = await api.post("/verification/book-interview", {
        expert_id: selected.id,
        scheduled_at: slot.toISOString(),
        duration_min: 60,
        language: "ar",
      });
      setExisting(data);
    } catch (err) {
      const d = err.response?.data?.detail;
      setError(typeof d === "string" ? d : "تعذّر الحجز");
    } finally { setLoading(false); }
  };

  if (existing && existing.id) {
    return (
      <main className="max-w-2xl mx-auto px-5 py-8 fade-in">
        <h1 className="text-2xl font-black text-slate-900 mb-2">مقابلتك القادمة</h1>
        <p className="text-slate-500 text-sm mb-6">تم حجز موعدك بنجاح. سجّل المقابلة في الوقت المحدّد.</p>

        <div className="bg-gradient-to-br from-slate-900 to-blue-900 text-white rounded-2xl p-6 mb-6 grain relative overflow-hidden" data-testid="existing-booking">
          <div className="relative z-10">
            <div className="flex items-center gap-1.5 text-cyan-300 text-xs font-bold mb-3"><ShieldCheck className="w-4 h-4" /> مقابلة موثّقة</div>
            <div className="text-2xl font-black mb-1">{existing.expert_name}</div>
            <div className="text-sm text-slate-300 mb-3">{new Date(existing.scheduled_at).toLocaleString("ar-SA", { dateStyle: "full", timeStyle: "short" })}</div>
            <div className="text-xs text-cyan-300">{existing.duration_min} دقيقة · لغة {existing.language === "ar" ? "العربية" : "الإنجليزية"}</div>
          </div>
        </div>

        <button onClick={() => nav("/interviews")} className="w-full bg-gradient-to-r from-cyan-500 to-blue-600 text-white font-bold py-3 rounded-xl flex items-center justify-center gap-2" data-testid="goto-record">
          <Video className="w-4 h-4" /> سجّل المقابلة الآن
        </button>
        <button onClick={() => nav("/verification")} className="w-full text-sm text-slate-600 font-bold py-2 mt-2">العودة للرحلة</button>
      </main>
    );
  }

  return (
    <main className="max-w-3xl mx-auto px-5 py-8 fade-in">
      <button onClick={() => nav("/verification")} className="text-xs text-slate-500 hover:text-slate-900 font-bold mb-4 flex items-center gap-1"><ChevronLeft className="w-4 h-4" /> رحلة التحقق</button>
      <h1 className="text-3xl font-black text-slate-900 mb-2">احجز مقابلة الخبير</h1>
      <p className="text-slate-500 text-sm mb-6">اختر خبيراً معتمداً من قائمتنا، ثم اختر موعداً يناسبك.</p>

      <h2 className="text-sm font-bold text-slate-700 mb-3">1. اختر الخبير</h2>
      <div className="grid md:grid-cols-2 gap-3 mb-6">
        {experts.map((ex) => (
          <button key={ex.id} onClick={() => setSelected(ex)}
            className={`text-right p-4 rounded-2xl border-2 transition-all ${selected?.id === ex.id ? "border-slate-900 bg-white shadow-md" : "border-slate-200 bg-white hover:border-slate-400"}`}
            data-testid={`expert-${ex.id}`}
          >
            <div className="flex items-start gap-3">
              <div className={`w-12 h-12 rounded-full bg-gradient-to-br ${ex.avatar_color} flex items-center justify-center text-white font-black flex-shrink-0`}>{ex.name.charAt(0)}</div>
              <div className="flex-1 min-w-0">
                <div className="flex items-center gap-1"><span className="font-bold text-slate-900 truncate">{ex.name}</span><ShieldCheck className="w-3.5 h-3.5 text-cyan-500 flex-shrink-0" /></div>
                <div className="text-xs text-slate-500 truncate mb-1">{ex.title}</div>
                <div className="flex items-center gap-1 text-xs text-amber-500">
                  {Array.from({length:5}).map((_,i) => <Star key={i} className={`w-3 h-3 ${i < Math.round(ex.rating) ? "fill-amber-400 text-amber-400" : "text-slate-200"}`} />)}
                  <span className="text-slate-400 mr-1">({ex.sessions})</span>
                </div>
              </div>
            </div>
          </button>
        ))}
      </div>

      {selected && (
        <>
          <h2 className="text-sm font-bold text-slate-700 mb-3">2. اختر الموعد</h2>
          <div className="grid grid-cols-3 md:grid-cols-4 gap-2 mb-6" data-testid="slots-grid">
            {slots.map((s) => {
              const sel = slot && slot.getTime() === s.getTime();
              return (
                <button key={s.toISOString()} onClick={() => setSlot(s)}
                  className={`p-3 rounded-xl border-2 text-xs font-bold transition-all ${sel ? "border-cyan-500 bg-cyan-50 text-cyan-900" : "border-slate-200 bg-white text-slate-700 hover:border-slate-400"}`}
                  data-testid={`slot-${s.toISOString()}`}
                >
                  <div>{s.toLocaleDateString("ar-SA", { weekday: "short", day: "numeric", month: "short" })}</div>
                  <div className="text-cyan-600 mt-1 font-black">{s.toLocaleTimeString("ar-SA", { hour: "2-digit", minute: "2-digit" })}</div>
                </button>
              );
            })}
          </div>
        </>
      )}

      {error && <div className="text-xs text-red-600 bg-red-50 border border-red-100 rounded-lg p-3 mb-3">{error}</div>}

      <button onClick={book} disabled={!selected || !slot || loading} className="w-full bg-gradient-to-r from-cyan-500 to-blue-600 text-white font-bold py-3 rounded-xl flex items-center justify-center gap-2 disabled:opacity-40 active:scale-[0.98] transition-all" data-testid="confirm-booking">
        <Calendar className="w-4 h-4" />
        {loading ? "جارٍ الحجز…" : "تأكيد الحجز"}
      </button>
    </main>
  );
}
