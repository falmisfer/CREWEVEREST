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

const INDIVIDUAL_ROLES = new Set(["candidate", "career_guidance_seeker", "recruitment_expert", "career_mentor"]);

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
  // Recruiters → recruiter dashboard
  if (user?.role === "employer" || user?.role === "recruiter") return <Navigate to="/recruiter" replace />;
  // Individuals needing setup → setup
  if (INDIVIDUAL_ROLES.has(user?.role) && !user?.profile_setup_complete) return <Navigate to="/setup" replace />;
  // Individuals with setup complete → tracker
  if (INDIVIDUAL_ROLES.has(user?.role)) return <Navigate to="/verification" replace />;
  // Fallback: candidate-like CV page
  return <Seeker />;
}

function Shell() {
  return (
    <div className="min-h-screen bg-slate-50">
      <Header />
      <Routes>
        <Route path="/login" element={<Login />} />
        <Route path="/register" element={<Register />} />
        <Route path="/verify/:token" element={<PublicVerification />} />
        <Route path="/" element={<Protected><HomeRoute /></Protected>} />
        <Route path="/setup" element={<Protected roles={[...INDIVIDUAL_ROLES, "admin"]}><ProfileSetup /></Protected>} />
        <Route path="/exception-request" element={<Protected roles={[...INDIVIDUAL_ROLES]}><ExceptionRequest /></Protected>} />
        <Route path="/verification" element={<Protected roles={[...INDIVIDUAL_ROLES, "admin"]}><VerificationTracker /></Protected>} />
        <Route path="/cv" element={<Protected roles={[...INDIVIDUAL_ROLES, "admin"]}><Seeker /></Protected>} />
        <Route path="/assessment" element={<Protected roles={[...INDIVIDUAL_ROLES, "admin"]}><Assessment /></Protected>} />
        <Route path="/book-interview" element={<Protected roles={[...INDIVIDUAL_ROLES, "admin"]}><InterviewBooking /></Protected>} />
        <Route path="/verified-profile" element={<Protected roles={[...INDIVIDUAL_ROLES, "admin"]}><VerifiedProfile /></Protected>} />
        <Route path="/admin" element={<Protected roles={["admin"]}><AdminPanel /></Protected>} />
        <Route path="/advisory" element={<Protected><Advisory /></Protected>} />
        <Route path="/booking/success" element={<Protected><BookingSuccess /></Protected>} />
        <Route path="/interviews" element={<Protected roles={[...INDIVIDUAL_ROLES, "admin"]}><Interviews /></Protected>} />
        <Route path="/subscription" element={<Protected roles={["recruiter", "employer", "admin"]}><Subscription /></Protected>} />
        <Route path="/recruiter" element={<Protected roles={["recruiter", "employer", "admin"]}><Recruiter /></Protected>} />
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
