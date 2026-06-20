import React from "react";
import { BrowserRouter, Routes, Route, Navigate, useLocation } from "react-router-dom";
import { AuthProvider, useAuth } from "@/lib/auth";
import Header from "@/components/Header";
import Login from "@/pages/Login";
import Register from "@/pages/Register";
import ProfileSetup from "@/pages/ProfileSetup";
import ExceptionRequest from "@/pages/ExceptionRequest";
import VerificationTracker from "@/pages/VerificationTracker";
import Seeker from "@/pages/Seeker";
import Advisory from "@/pages/Advisory";
import BookingSuccess from "@/pages/BookingSuccess";
import Interviews from "@/pages/Interviews";
import Subscription from "@/pages/Subscription";
import Recruiter from "@/pages/Recruiter";
import Assessment from "@/pages/Assessment";
import InterviewBooking from "@/pages/InterviewBooking";
import VerifiedProfile from "@/pages/VerifiedProfile";
import AdminPanel from "@/pages/AdminPanel";
import PublicVerification from "@/pages/PublicVerification";
import "@/App.css";

// --------- ROLE MAP (Wave-1 RBAC unification) ---------
// Single source of truth for which role(s) may access each route.
// `candidate` covers BOTH the former "candidate" and "career_guidance_seeker"
// personas (they are now ONE account with both capabilities).
const CANDIDATE_ROLES = ["candidate"];
const COACH_ROLES = ["recruitment_expert", "career_mentor"];
const EMPLOYER_ROLES = ["employer"];
const TRAINING_PROVIDER_ROLES = ["training_provider"];

function Protected({ children, roles }) {
  const { user, loading } = useAuth();
  const loc = useLocation();
  if (loading) return <div className="min-h-screen flex items-center justify-center text-slate-400">جارٍ التحميل…</div>;
  if (!user) return <Navigate to="/login" state={{ from: loc }} replace />;
  if (roles && !roles.includes(user.role)) return <Navigate to="/" replace />;
  return children;
}

function HomeRoute() {
  const { user } = useAuth();
  if (!user) return null;
  // Admin → admin panel
  if (user.role === "admin") return <Navigate to="/admin" replace />;
  // Employer → employer dashboard
  if (user.role === "employer") return <Navigate to="/recruiter" replace />;
  // Candidate → setup or tracker
  if (user.role === "candidate") {
    if (!user.profile_setup_complete) return <Navigate to="/setup" replace />;
    return <Navigate to="/verification" replace />;
  }
  // Recruitment Expert → expert tracker (until dedicated portal lands in Wave 2)
  if (user.role === "recruitment_expert") return <Navigate to="/verification" replace />;
  // Career Mentor → same placeholder until dedicated portal lands in Wave 2
  if (user.role === "career_mentor") return <Navigate to="/verification" replace />;
  // Training Provider → placeholder dashboard (Wave 2 builds the real one)
  if (user.role === "training_provider") return <TrainingProviderPlaceholder />;
  // Final fallback (should never hit)
  return <Navigate to="/login" replace />;
}

function TrainingProviderPlaceholder() {
  return (
    <main className="max-w-2xl mx-auto px-5 py-16 text-center" data-testid="tp-placeholder">
      <div className="bg-white border border-slate-200 rounded-2xl p-10 shadow-sm">
        <h1 className="text-2xl font-black text-slate-900 mb-2">بوابة مزوّد التدريب</h1>
        <p className="text-slate-500 text-sm">حسابك قيد المراجعة من إدارة المنصة. ستتلقى إشعاراً فور الاعتماد، وستفعّل بوابتك المخصّصة (لوحة البرامج + الإحالات).</p>
      </div>
    </main>
  );
}

function Shell() {
  return (
    <div className="min-h-screen bg-slate-50">
      <Header />
      <Routes>
        {/* Public */}
        <Route path="/login" element={<Login />} />
        <Route path="/register" element={<Register />} />
        <Route path="/verify/:token" element={<PublicVerification />} />

        {/* Home — role-aware */}
        <Route path="/" element={<Protected><HomeRoute /></Protected>} />

        {/* CANDIDATE journey */}
        <Route path="/setup" element={<Protected roles={CANDIDATE_ROLES}><ProfileSetup /></Protected>} />
        <Route path="/exception-request" element={<Protected roles={[...CANDIDATE_ROLES, ...COACH_ROLES]}><ExceptionRequest /></Protected>} />
        <Route path="/verification" element={<Protected roles={[...CANDIDATE_ROLES, ...COACH_ROLES]}><VerificationTracker /></Protected>} />
        <Route path="/cv" element={<Protected roles={CANDIDATE_ROLES}><Seeker /></Protected>} />
        <Route path="/assessment" element={<Protected roles={CANDIDATE_ROLES}><Assessment /></Protected>} />
        <Route path="/book-interview" element={<Protected roles={CANDIDATE_ROLES}><InterviewBooking /></Protected>} />
        <Route path="/verified-profile" element={<Protected roles={CANDIDATE_ROLES}><VerifiedProfile /></Protected>} />
        <Route path="/interviews" element={<Protected roles={CANDIDATE_ROLES}><Interviews /></Protected>} />

        {/* CANDIDATE advisory (now part of single candidate account) */}
        <Route path="/advisory" element={<Protected roles={CANDIDATE_ROLES}><Advisory /></Protected>} />
        <Route path="/booking/success" element={<Protected roles={CANDIDATE_ROLES}><BookingSuccess /></Protected>} />

        {/* EMPLOYER */}
        <Route path="/recruiter" element={<Protected roles={EMPLOYER_ROLES}><Recruiter /></Protected>} />
        <Route path="/subscription" element={<Protected roles={EMPLOYER_ROLES}><Subscription /></Protected>} />

        {/* ADMIN */}
        <Route path="/admin" element={<Protected roles={["admin"]}><AdminPanel /></Protected>} />

        <Route path="*" element={<Navigate to="/" replace />} />
      </Routes>
      <footer className="text-center text-xs text-slate-400 py-8" data-testid="footer">
        CREW EVEREST — ذكاء المواهب الموثّقة · 2026
      </footer>
    </div>
  );
}

export default function App() {
  return (
    <AuthProvider>
      <BrowserRouter>
        <Shell />
      </BrowserRouter>
    </AuthProvider>
  );
}
