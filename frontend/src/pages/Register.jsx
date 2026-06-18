import React, { useState } from "react";
import { Link, useNavigate } from "react-router-dom";
import { useAuth, formatErr } from "@/lib/auth";

export default function Register() {
  const { register } = useAuth();
  const nav = useNavigate();
  const [form, setForm] = useState({ name: "", email: "", password: "", role: "candidate" });
  const [error, setError] = useState("");
  const [loading, setLoading] = useState(false);

  const upd = (k) => (e) => setForm({ ...form, [k]: e.target.value });

  const submit = async (e) => {
    e.preventDefault();
    setError(""); setLoading(true);
    try {
      await register(form);
      nav("/");
    } catch (err) {
      setError(formatErr(err.response?.data?.detail) || err.message);
    } finally { setLoading(false); }
  };

  return (
    <div className="min-h-[calc(100vh-80px)] flex items-center justify-center px-5 py-10">
      <div className="w-full max-w-md fade-in">
        <div className="text-center mb-8">
          <div className="inline-flex w-14 h-14 rounded-2xl bg-gradient-to-br from-cyan-400 to-blue-600 items-center justify-center font-black text-white text-2xl shadow-xl shadow-cyan-500/20 mb-4">C</div>
          <h1 className="text-3xl font-black text-slate-900 mb-1">ابدأ رحلتك المهنية</h1>
          <p className="text-slate-500 text-sm">أنشئ هويتك المهنية الموثّقة بالذكاء الاصطناعي</p>
        </div>

        <form onSubmit={submit} className="bg-white rounded-2xl border border-slate-200 p-7 shadow-sm space-y-4" data-testid="register-form">
          <div>
            <label className="block text-xs font-bold text-slate-700 mb-2">الاسم الكامل</label>
            <input required value={form.name} onChange={upd("name")} className="w-full px-4 py-3 bg-slate-50 border border-slate-200 rounded-xl text-sm focus:border-cyan-400 focus:bg-white focus:outline-none" data-testid="reg-name" />
          </div>
          <div>
            <label className="block text-xs font-bold text-slate-700 mb-2">البريد الإلكتروني</label>
            <input type="email" required value={form.email} onChange={upd("email")} className="w-full px-4 py-3 bg-slate-50 border border-slate-200 rounded-xl text-sm focus:border-cyan-400 focus:bg-white focus:outline-none" data-testid="reg-email" />
          </div>
          <div>
            <label className="block text-xs font-bold text-slate-700 mb-2">كلمة المرور</label>
            <input type="password" required minLength={6} value={form.password} onChange={upd("password")} className="w-full px-4 py-3 bg-slate-50 border border-slate-200 rounded-xl text-sm focus:border-cyan-400 focus:bg-white focus:outline-none" data-testid="reg-password" />
          </div>
          <div>
            <label className="block text-xs font-bold text-slate-700 mb-2">نوع الحساب</label>
            <div className="grid grid-cols-2 gap-2">
              {[
                { v: "candidate", l: "مرشح / باحث عن عمل" },
                { v: "recruiter", l: "موظف توظيف" },
              ].map((opt) => (
                <button type="button" key={opt.v}
                  onClick={() => setForm({ ...form, role: opt.v })}
                  className={`px-3 py-2.5 text-xs font-bold rounded-xl border transition-all ${form.role === opt.v ? "bg-slate-900 text-white border-slate-900" : "bg-white text-slate-700 border-slate-200 hover:border-slate-400"}`}
                  data-testid={`reg-role-${opt.v}`}
                >{opt.l}</button>
              ))}
            </div>
          </div>
          {error && <div className="text-xs text-red-600 bg-red-50 border border-red-100 rounded-lg p-3" data-testid="reg-error">{error}</div>}
          <button type="submit" disabled={loading} className="w-full bg-gradient-to-r from-cyan-500 to-blue-600 text-white font-bold py-3 rounded-xl hover:shadow-lg hover:shadow-blue-500/20 active:scale-[0.98] transition-all disabled:opacity-60" data-testid="reg-submit">
            {loading ? "جارٍ الإنشاء…" : "إنشاء الحساب"}
          </button>
          <p className="text-center text-xs text-slate-500">
            لديك حساب؟ <Link to="/login" className="text-blue-600 font-bold hover:underline" data-testid="login-link">سجّل دخولك</Link>
          </p>
        </form>
      </div>
    </div>
  );
}
