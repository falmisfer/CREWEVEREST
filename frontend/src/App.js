import React from "react";
import { BrowserRouter, Routes, Route, Navigate, useLocation } from "react-router-dom";
import { AuthProvider, useAuth } from "@/lib/auth";
import Header from "@/components/Header";
import Login from "@/pages/Login";
import Register from "@/pages/Register";
import Seeker from "@/pages/Seeker";
import Advisory from "@/pages/Advisory";
import BookingSuccess from "@/pages/BookingSuccess";
import Interviews from "@/pages/Interviews";
import Subscription from "@/pages/Subscription";
import Recruiter from "@/pages/Recruiter";
import "@/App.css";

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
  if (user?.role === "recruiter") return <Navigate to="/recruiter" replace />;
  return <Seeker />;
}

function Shell() {
  return (
    <div className="min-h-screen bg-slate-50">
      <Header />
      <Routes>
        <Route path="/login" element={<Login />} />
        <Route path="/register" element={<Register />} />
        <Route path="/" element={<Protected><HomeRoute /></Protected>} />
        <Route path="/advisory" element={<Protected><Advisory /></Protected>} />
        <Route path="/booking/success" element={<Protected><BookingSuccess /></Protected>} />
        <Route path="/interviews" element={<Protected roles={["candidate", "admin"]}><Interviews /></Protected>} />
        <Route path="/subscription" element={<Protected roles={["recruiter", "admin"]}><Subscription /></Protected>} />
        <Route path="/recruiter" element={<Protected roles={["recruiter", "admin"]}><Recruiter /></Protected>} />
        <Route path="*" element={<Navigate to="/" replace />} />
      </Routes>
      <footer className="text-center text-xs text-slate-400 py-8" data-testid="footer">
        CrewEverest — ذكاء المواهب · 2026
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
