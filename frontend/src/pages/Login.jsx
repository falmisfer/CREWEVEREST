import React, { useState } from "react";
import { Link, useNavigate } from "react-router-dom";
import { useAuth, formatErr } from "@/lib/auth";

export default function Login() {
  const { login } = useAuth();
  const nav = useNavigate();
  const [email, setEmail] = useState("");
  const [password, setPassword] = useState("");
  const [error, setError] = useState("");
  const [loading, setLoading] = useState(false);

  const submit = async (e) => {
    e.preventDefault();
    setError(""); setLoading(true);
    try {
      await login(email, password);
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
          <h1 className="text-3xl font-black text-slate-900 mb-1">أهلاً بعودتك</h1>
          <p className="text-slate-500 text-sm">سجّل دخولك للوصول إلى هويتك المهنية الموثّقة</p>
        </div>

        <form onSubmit={submit} className="bg-white rounded-2xl border border-slate-200 p-7 shadow-sm" data-testid="login-form">
          <div className="mb-4">
            <label className="block text-xs font-bold text-slate-700 mb-2">البريد الإلكتروني</label>
            <input
              type="email" required value={email} onChange={(e) => setEmail(e.target.value)}
              className="w-full px-4 py-3 bg-slate-50 border border-slate-200 rounded-xl text-sm focus:border-cyan-400 focus:bg-white focus:outline-none transition-colors"
              placeholder="you@example.com"
              data-testid="login-email"
            />
          </div>
          <div className="mb-5">
            <label className="block text-xs font-bold text-slate-700 mb-2">كلمة المرور</label>
            <input
              type="password" required value={password} onChange={(e) => setPassword(e.target.value)}
              className="w-full px-4 py-3 bg-slate-50 border border-slate-200 rounded-xl text-sm focus:border-cyan-400 focus:bg-white focus:outline-none transition-colors"
              placeholder="••••••••"
              data-testid="login-password"
            />
          </div>
          {error && <div className="text-xs text-red-600 bg-red-50 border border-red-100 rounded-lg p-3 mb-4" data-testid="login-error">{error}</div>}
          <button
            type="submit" disabled={loading}
            className="w-full bg-gradient-to-r from-cyan-500 to-blue-600 text-white font-bold py-3 rounded-xl hover:shadow-lg hover:shadow-blue-500/20 active:scale-[0.98] transition-all disabled:opacity-60"
            data-testid="login-submit"
          >
            {loading ? "جارٍ الدخول…" : "دخول"}
          </button>
          <p className="text-center text-xs text-slate-500 mt-5">
            ليس لديك حساب؟{" "}
            <Link to="/register" className="text-blue-600 font-bold hover:underline" data-testid="register-link">أنشئ حساباً جديداً</Link>
          </p>
        </form>
      </div>
    </div>
  );
}
