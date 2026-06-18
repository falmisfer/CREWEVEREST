import React from "react";
import { Link, useLocation, useNavigate } from "react-router-dom";
import { useAuth } from "@/lib/auth";
import { LogOut, ShieldCheck } from "lucide-react";

export default function Header() {
  const { user, logout } = useAuth();
  const loc = useLocation();
  const nav = useNavigate();

  const onSeeker = loc.pathname === "/" || loc.pathname.startsWith("/seeker");
  const onAdvisory = loc.pathname.startsWith("/advisory") || loc.pathname.startsWith("/booking");

  const tabBase = "px-5 py-3 text-sm font-bold border-b-2 transition-all duration-200 flex items-center gap-2";

  return (
    <header className="sticky top-0 z-40 bg-slate-900 text-white border-b border-slate-800 grain relative" data-testid="app-header">
      <div className="max-w-6xl mx-auto px-5 py-4 flex items-center justify-between relative z-10">
        <Link to="/" className="flex items-center gap-3" data-testid="brand-logo">
          <div className="w-10 h-10 rounded-xl bg-gradient-to-br from-cyan-400 to-blue-600 flex items-center justify-center font-black text-white shadow-lg shadow-cyan-500/20">
            C
          </div>
          <div>
            <div className="font-extrabold leading-tight text-base">CrewEverest</div>
            <div className="text-[10px] text-cyan-300 tracking-[0.2em] font-bold">AI TALENT INTELLIGENCE</div>
          </div>
        </Link>

        <div className="flex items-center gap-3">
          {user ? (
            <>
              <div className="hidden sm:flex items-center gap-2 text-xs bg-white/5 px-3 py-1.5 rounded-full border border-white/10">
                <ShieldCheck className="w-3.5 h-3.5 text-cyan-300" />
                <span data-testid="user-name">{user.name}</span>
                <span className="text-cyan-300">·</span>
                <span className="text-cyan-300">{user.role === "admin" ? "مشرف" : user.role === "recruiter" ? "موظف توظيف" : "مرشح"}</span>
              </div>
              <button
                onClick={async () => { await logout(); nav("/login"); }}
                className="text-xs flex items-center gap-1.5 px-3 py-1.5 rounded-full bg-white/5 hover:bg-white/10 border border-white/10 transition-colors"
                data-testid="logout-btn"
              >
                <LogOut className="w-3.5 h-3.5" />
                خروج
              </button>
            </>
          ) : (
            <Link to="/login" className="text-xs bg-gradient-to-r from-cyan-400 to-blue-500 text-slate-900 font-bold px-4 py-2 rounded-full" data-testid="header-login-btn">
              تسجيل الدخول
            </Link>
          )}
        </div>
      </div>

      {user && (
        <div className="max-w-6xl mx-auto px-5 relative z-10">
          <div className="flex gap-1">
            <Link
              to="/"
              data-testid="tab-seeker"
              className={`${tabBase} ${onSeeker ? "border-cyan-400 text-cyan-300" : "border-transparent text-slate-400 hover:text-slate-200"}`}
            >
              <span>🎯</span> الباحثون عن عمل
            </Link>
            <Link
              to="/advisory"
              data-testid="tab-advisory"
              className={`${tabBase} ${onAdvisory ? "border-cyan-400 text-cyan-300" : "border-transparent text-slate-400 hover:text-slate-200"}`}
            >
              <span>🧭</span> الإرشاد المهني
            </Link>
          </div>
        </div>
      )}
    </header>
  );
}
