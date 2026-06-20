import React from "react";
import { Link, useLocation, useNavigate } from "react-router-dom";
import { useAuth } from "@/lib/auth";
import { LogOut, ShieldCheck } from "lucide-react";

const ROLE_LABELS = {
  candidate: "مرشّح / إرشاد مهني",
  recruitment_expert: "خبير توظيف",
  career_mentor: "مرشد مهني",
  employer: "موظّف توظيف",
  training_provider: "مزوّد تدريب",
  admin: "مشرف",
};

export default function Header() {
  const { user, logout } = useAuth();
  const loc = useLocation();
  const nav = useNavigate();

  const path = loc.pathname;
  const tabBase = "px-4 py-3 text-sm font-bold border-b-2 transition-all duration-200 flex items-center gap-2 whitespace-nowrap";

  // Strict per-role tab maps (Wave-1 RBAC unification)
  const candidateTabs = [
    { to: "/verification", id: "verification", label: "🛤️ رحلة التحقق", match: (p) => p === "/" || p.startsWith("/verification") || p.startsWith("/setup") },
    { to: "/cv", id: "cv", label: "📄 السيرة الذاتية", match: (p) => p.startsWith("/cv") },
    { to: "/interviews", id: "interviews", label: "🎥 مقابلاتي", match: (p) => p.startsWith("/interviews") },
    { to: "/advisory", id: "advisory", label: "🧭 الإرشاد المهني", match: (p) => p.startsWith("/advisory") || p.startsWith("/booking") },
  ];

  const expertTabs = [
    { to: "/verification", id: "expert-tracker", label: "🛤️ حسابي", match: (p) => p === "/" || p.startsWith("/verification") || p.startsWith("/setup") },
  ];

  const mentorTabs = [
    { to: "/verification", id: "mentor-tracker", label: "🛤️ حسابي", match: (p) => p === "/" || p.startsWith("/verification") || p.startsWith("/setup") },
  ];

  const employerTabs = [
    { to: "/recruiter", id: "recruiter", label: "👥 المرشحون الموثّقون", match: (p) => p === "/" || p.startsWith("/recruiter") },
    { to: "/subscription", id: "subscription", label: "💼 خطط الشركات", match: (p) => p.startsWith("/subscription") },
  ];

  const adminTabs = [
    { to: "/admin", id: "admin", label: "🛡️ لوحة الإدارة", match: (p) => p === "/" || p.startsWith("/admin") },
  ];

  let tabs = [];
  if (user) {
    if (user.role === "candidate") tabs = candidateTabs;
    else if (user.role === "recruitment_expert") tabs = expertTabs;
    else if (user.role === "career_mentor") tabs = mentorTabs;
    else if (user.role === "employer") tabs = employerTabs;
    else if (user.role === "admin") tabs = adminTabs;
    // training_provider has no tabs yet (Wave-2 will add its portal)
  }

  const roleLabel = ROLE_LABELS[user?.role] || user?.role;

  return (
    <header className="sticky top-0 z-40 bg-slate-900 text-white border-b border-slate-800 grain relative" data-testid="app-header">
      <div className="max-w-6xl mx-auto px-5 py-4 flex items-center justify-between relative z-10">
        <Link to="/" className="flex items-center gap-3" data-testid="brand-logo">
          <div className="w-10 h-10 rounded-xl bg-gradient-to-br from-cyan-400 to-blue-600 flex items-center justify-center font-black text-white shadow-lg shadow-cyan-500/20">
            C
          </div>
          <div>
            <div className="font-extrabold leading-tight text-base">CREW EVEREST</div>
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
                <span className="text-cyan-300">{roleLabel}</span>
              </div>
              <button
                onClick={async () => { await logout(); nav("/login"); }}
                className="text-xs flex items-center gap-1.5 px-3 py-1.5 rounded-full bg-white/5 hover:bg-white/10 border border-white/10 transition-colors"
                data-testid="logout-btn"
              >
                <LogOut className="w-3.5 h-3.5" /> خروج
              </button>
            </>
          ) : (
            <Link to="/login" className="text-xs bg-gradient-to-r from-cyan-400 to-blue-500 text-slate-900 font-bold px-4 py-2 rounded-full" data-testid="header-login-btn">
              تسجيل الدخول
            </Link>
          )}
        </div>
      </div>

      {user && tabs.length > 0 && (
        <div className="max-w-6xl mx-auto px-5 relative z-10 overflow-x-auto">
          <div className="flex gap-1">
            {tabs.map((t) => {
              const active = t.match(path);
              return (
                <Link
                  key={t.id}
                  to={t.to}
                  data-testid={`tab-${t.id}`}
                  className={`${tabBase} ${active ? "border-cyan-400 text-cyan-300" : "border-transparent text-slate-400 hover:text-slate-200"}`}
                >
                  {t.label}
                </Link>
              );
            })}
          </div>
        </div>
      )}
    </header>
  );
}
