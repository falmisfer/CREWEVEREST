import React, { useEffect, useRef, useState } from "react";
import { useNavigate, useSearchParams } from "react-router-dom";
import { api } from "@/lib/api";
import { CheckCircle2, XCircle, Loader2 } from "lucide-react";

export default function BookingSuccess() {
  const [params] = useSearchParams();
  const sessionId = params.get("session_id");
  const [status, setStatus] = useState("polling"); // polling | paid | failed | expired
  const [tx, setTx] = useState(null);
  const attemptsRef = useRef(0);
  const nav = useNavigate();

  useEffect(() => {
    if (!sessionId) { setStatus("failed"); return; }
    let cancelled = false;
    const poll = async () => {
      if (cancelled) return;
      attemptsRef.current += 1;
      try {
        const { data } = await api.get(`/payments/status/${sessionId}`);
        setTx(data);
        if (data.payment_status === "paid") { setStatus("paid"); return; }
        if (data.status === "expired") { setStatus("expired"); return; }
        if (attemptsRef.current >= 8) { setStatus("failed"); return; }
        setTimeout(poll, 2000);
      } catch (_) {
        if (attemptsRef.current >= 8) setStatus("failed");
        else setTimeout(poll, 2000);
      }
    };
    poll();
    return () => { cancelled = true; };
  }, [sessionId]);

  return (
    <div className="min-h-[calc(100vh-160px)] flex items-center justify-center p-5">
      <div className="max-w-md w-full bg-white rounded-2xl border border-slate-200 p-8 text-center fade-in shadow-sm" data-testid="booking-result">
        {status === "polling" && (
          <>
            <Loader2 className="w-12 h-12 text-blue-600 mx-auto mb-4 animate-spin" />
            <h2 className="text-xl font-black text-slate-900 mb-2">جارٍ التحقق من الدفع…</h2>
            <p className="text-sm text-slate-500">نتحقق من حالة عملية الدفع لديك</p>
          </>
        )}
        {status === "paid" && (
          <>
            <div className="w-16 h-16 mx-auto bg-gradient-to-br from-emerald-100 to-emerald-50 rounded-full flex items-center justify-center mb-4">
              <CheckCircle2 className="w-9 h-9 text-emerald-600" />
            </div>
            <h2 className="text-xl font-black text-slate-900 mb-2" data-testid="payment-success">تم الدفع بنجاح!</h2>
            <p className="text-sm text-slate-500 mb-2">تم تأكيد حجز جلستك مع <span className="font-bold text-slate-900">{tx?.expert_name}</span></p>
            <p className="text-xs text-slate-400 mb-5">سيتواصل معك الخبير لتأكيد الموعد</p>
            <div className="bg-slate-50 rounded-xl p-4 mb-5 text-right">
              <div className="flex justify-between text-xs mb-2"><span className="text-slate-500">المبلغ المدفوع</span><span className="font-black">{tx?.amount} ر.س</span></div>
              <div className="flex justify-between text-xs"><span className="text-slate-500">رقم الجلسة</span><span className="font-mono text-[10px]">{sessionId?.slice(0, 20)}…</span></div>
            </div>
            <button onClick={() => nav("/advisory")} className="w-full bg-gradient-to-r from-cyan-500 to-blue-600 text-white font-bold py-3 rounded-xl hover:shadow-lg transition-shadow" data-testid="back-to-advisory">
              العودة للإرشاد المهني
            </button>
          </>
        )}
        {(status === "failed" || status === "expired") && (
          <>
            <div className="w-16 h-16 mx-auto bg-red-50 rounded-full flex items-center justify-center mb-4">
              <XCircle className="w-9 h-9 text-red-500" />
            </div>
            <h2 className="text-xl font-black text-slate-900 mb-2">تعذر إتمام الدفع</h2>
            <p className="text-sm text-slate-500 mb-5">يبدو أن العملية لم تكتمل. حاول مرة أخرى.</p>
            <button onClick={() => nav("/advisory")} className="w-full bg-slate-900 text-white font-bold py-3 rounded-xl">
              العودة للإرشاد المهني
            </button>
          </>
        )}
      </div>
    </div>
  );
}
