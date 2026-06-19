import React, { useEffect, useState } from "react";
import { api } from "@/lib/api";
import { Users, ShieldCheck, AlertCircle, Settings, Activity, Building2, BarChart3, CheckCircle2, XCircle, Clock, FileText, RefreshCw, Save } from "lucide-react";

const TABS = [
  { id: "overview", label: "نظرة عامة", icon: BarChart3 },
  { id: "pipeline", label: "مسار التحقق", icon: Activity },
  { id: "exceptions", label: "طلبات الاستثناء", icon: AlertCircle },
  { id: "corp", label: "تحقق الشركات", icon: Building2 },
  { id: "config", label: "الإعدادات", icon: Settings },
  { id: "audit", label: "سجل التدقيق", icon: FileText },
];

export default function AdminPanel() {
  const [tab, setTab] = useState("overview");
  return (
    <main className="max-w-6xl mx-auto px-5 py-6 fade-in">
      <div className="mb-6">
        <h1 className="text-3xl font-black text-slate-900">لوحة الإدارة</h1>
        <p className="text-slate-500 text-sm">إدارة مسار التحقق، الاستثناءات، الإعدادات، والتدقيق.</p>
      </div>
      <div className="flex flex-wrap gap-1 border-b border-slate-200 mb-6 overflow-x-auto" data-testid="admin-tabs">
        {TABS.map((t) => {
          const Ic = t.icon;
          const active = tab === t.id;
          return (
            <button key={t.id} onClick={() => setTab(t.id)}
              className={`flex items-center gap-1.5 px-4 py-3 text-sm font-bold border-b-2 whitespace-nowrap ${active ? "border-slate-900 text-slate-900" : "border-transparent text-slate-500 hover:text-slate-800"}`}
              data-testid={`admin-tab-${t.id}`}
            >
              <Ic className="w-4 h-4" /> {t.label}
            </button>
          );
        })}
      </div>
      {tab === "overview" && <OverviewTab />}
      {tab === "pipeline" && <PipelineTab />}
      {tab === "exceptions" && <ExceptionsTab />}
      {tab === "corp" && <CorpVerificationsTab />}
      {tab === "config" && <ConfigTab />}
      {tab === "audit" && <AuditTab />}
    </main>
  );
}

function OverviewTab() {
  const [stats, setStats] = useState(null);
  useEffect(() => { api.get("/admin/stats").then((r) => setStats(r.data)); }, []);
  if (!stats) return <div className="text-slate-400 text-center py-10">جارٍ التحميل…</div>;
  const cards = [
    { l: "إجمالي المستخدمين", v: stats.users_total, color: "from-slate-700 to-slate-900" },
    { l: "المرشحون", v: stats.candidates, color: "from-cyan-500 to-blue-600" },
    { l: "في مسار التحقق", v: stats.verifications_in_progress, color: "from-amber-500 to-orange-500" },
    { l: "Verified موثّقون", v: stats.verifications_passed, color: "from-emerald-500 to-teal-600" },
    { l: "Resume صادر", v: stats.verified_resumes_issued, color: "from-purple-500 to-pink-500" },
    { l: "تقييمات منجزة", v: stats.assessments_completed, color: "from-blue-500 to-indigo-600" },
    { l: "طلبات استثناء", v: stats.pending_exceptions, color: "from-rose-500 to-red-500" },
    { l: "تحقق شركات معلّق", v: stats.pending_corp_verifications, color: "from-yellow-500 to-amber-500" },
  ];
  return (
    <div className="grid md:grid-cols-4 gap-4">
      {cards.map((c) => (
        <div key={c.l} className="bg-white rounded-2xl border border-slate-200 p-5 shadow-sm">
          <div className={`text-4xl font-black bg-clip-text text-transparent bg-gradient-to-br ${c.color}`}>{c.v}</div>
          <div className="text-xs text-slate-500 font-bold mt-1">{c.l}</div>
        </div>
      ))}
    </div>
  );
}

function PipelineTab() {
  const [rows, setRows] = useState([]);
  useEffect(() => { api.get("/admin/verifications").then((r) => setRows(r.data)); }, []);
  return (
    <div className="bg-white rounded-2xl border border-slate-200 overflow-hidden">
      <table className="w-full text-right text-sm" data-testid="pipeline-table">
        <thead className="bg-slate-50 text-xs text-slate-500 font-bold">
          <tr><th className="p-3">المرشح</th><th className="p-3">التخصص</th><th className="p-3">الخبرة</th><th className="p-3">LinkedIn</th><th className="p-3">المرحلة</th><th className="p-3">آخر تحديث</th></tr>
        </thead>
        <tbody>
          {rows.length === 0 && <tr><td colSpan={6} className="text-center py-10 text-slate-400">لا توجد سجلات</td></tr>}
          {rows.map((r, i) => (
            <tr key={i} className="border-t border-slate-100 hover:bg-slate-50">
              <td className="p-3"><div className="font-bold">{r.user_name}</div><div className="text-xs text-slate-400">{r.user_email}</div></td>
              <td className="p-3 text-xs">{r.specialization || "—"}</td>
              <td className="p-3 text-xs">{r.experience_level} · {r.years_experience}س</td>
              <td className="p-3"><span className={`text-xs font-bold px-2 py-1 rounded-full ${r.linkedin_status === "connected" ? "bg-emerald-50 text-emerald-700" : "bg-slate-100 text-slate-600"}`}>{r.linkedin_status}</span></td>
              <td className="p-3"><span className="text-xs font-bold px-2 py-1 rounded-full bg-cyan-50 text-cyan-700">{r.current_stage}</span></td>
              <td className="p-3 text-xs text-slate-400">{r.updated_at ? new Date(r.updated_at).toLocaleString("ar-SA") : "—"}</td>
            </tr>
          ))}
        </tbody>
      </table>
    </div>
  );
}

function ExceptionsTab() {
  const [rows, setRows] = useState([]);
  const [filter, setFilter] = useState("pending");
  const load = () => api.get(`/admin/exceptions?filter_status=${filter}`).then((r) => setRows(r.data));
  useEffect(() => { load(); }, [filter]);
  const decide = async (id, decision) => {
    const notes = prompt(decision === "approve" ? "ملاحظات (اختياري):" : "سبب الرفض:") || "";
    await api.post(`/admin/exceptions/${id}/decide`, { decision, notes });
    load();
  };
  return (
    <div>
      <div className="flex gap-2 mb-4">
        {["pending", "approved", "rejected", "all"].map((f) => (
          <button key={f} onClick={() => setFilter(f)} className={`text-xs px-3 py-1.5 rounded-full font-bold ${filter === f ? "bg-slate-900 text-white" : "bg-white border border-slate-200 text-slate-600"}`} data-testid={`filter-${f}`}>{f}</button>
        ))}
      </div>
      <div className="space-y-3" data-testid="exceptions-list">
        {rows.length === 0 && <div className="text-center text-slate-400 py-10">لا توجد طلبات</div>}
        {rows.map((r) => (
          <div key={r.id} className="bg-white rounded-2xl border border-slate-200 p-5">
            <div className="flex items-start justify-between gap-3 mb-2">
              <div>
                <div className="font-bold">{r.user_name}</div>
                <div className="text-xs text-slate-400">{r.user_email} · {r.role}</div>
              </div>
              <span className={`text-xs font-bold px-2 py-1 rounded-full ${r.status === "pending" ? "bg-amber-50 text-amber-700" : r.status === "approved" ? "bg-emerald-50 text-emerald-700" : "bg-red-50 text-red-700"}`}>{r.status}</span>
            </div>
            <p className="text-sm text-slate-700 mb-2"><strong>السبب:</strong> {r.reason}</p>
            <p className="text-xs text-slate-600 mb-3"><strong>المصداقية:</strong> {r.credibility_statement}</p>
            {r.status === "pending" && (
              <div className="flex gap-2">
                <button onClick={() => decide(r.id, "approve")} className="bg-emerald-600 hover:bg-emerald-700 text-white text-xs font-bold px-4 py-2 rounded-lg flex items-center gap-1" data-testid={`approve-${r.id}`}><CheckCircle2 className="w-3.5 h-3.5" /> موافقة</button>
                <button onClick={() => decide(r.id, "reject")} className="bg-red-600 hover:bg-red-700 text-white text-xs font-bold px-4 py-2 rounded-lg flex items-center gap-1" data-testid={`reject-${r.id}`}><XCircle className="w-3.5 h-3.5" /> رفض</button>
              </div>
            )}
            {r.admin_notes && <div className="text-xs bg-slate-50 rounded-lg p-2 mt-2"><strong>ملاحظات:</strong> {r.admin_notes}</div>}
          </div>
        ))}
      </div>
    </div>
  );
}

function CorpVerificationsTab() {
  const [type, setType] = useState("employer");
  const [rows, setRows] = useState([]);
  const load = () => api.get(`/admin/corp-verifications?target_type=${type}`).then((r) => setRows(r.data));
  useEffect(() => { load(); }, [type]);
  const decide = async (id, decision) => {
    const notes = prompt(decision === "approve" ? "ملاحظات (اختياري):" : "سبب الرفض:") || "";
    await api.post(`/admin/corp-verifications/${type}/${id}/decide`, { decision, notes });
    load();
  };
  return (
    <div>
      <div className="flex gap-2 mb-4">
        {[{ v: "employer", l: "الشركات" }, { v: "training_provider", l: "مزوّدو التدريب" }].map((t) => (
          <button key={t.v} onClick={() => setType(t.v)} className={`text-xs px-3 py-1.5 rounded-full font-bold ${type === t.v ? "bg-slate-900 text-white" : "bg-white border border-slate-200"}`}>{t.l}</button>
        ))}
      </div>
      <div className="space-y-3">
        {rows.length === 0 && <div className="text-center text-slate-400 py-10">لا توجد سجلات</div>}
        {rows.map((r) => (
          <div key={r.id} className="bg-white rounded-2xl border border-slate-200 p-5">
            <div className="flex items-start justify-between gap-3 mb-2">
              <div>
                <div className="font-bold">{r.company_name || r.provider_name}</div>
                <div className="text-xs text-slate-500" dir="ltr">{r.corporate_email} · {r.company_website || r.provider_website}</div>
              </div>
              <span className={`text-xs font-bold px-2 py-1 rounded-full ${r.verification_status === "auto_verified" || r.verification_status === "manual_approved" ? "bg-emerald-50 text-emerald-700" : r.verification_status === "rejected" ? "bg-red-50 text-red-700" : "bg-amber-50 text-amber-700"}`}>{r.verification_status}</span>
            </div>
            {r.verification_signals && (
              <div className="text-xs text-slate-600 bg-slate-50 rounded-lg p-3 grid grid-cols-2 md:grid-cols-4 gap-2 mb-3">
                <div>Domain Match: <strong>{r.verification_signals.domain_match ? "✓" : "✗"}</strong></div>
                <div>Email Valid: <strong>{!r.verification_signals.email_in_blacklist ? "✓" : "✗"}</strong></div>
                <div>Website Valid: <strong>{r.verification_signals.website_valid_url ? "✓" : "✗"}</strong></div>
                <div>Confidence: <strong>{r.verification_signals.confidence}</strong></div>
              </div>
            )}
            {r.verification_status === "manual_review_pending" && (
              <div className="flex gap-2">
                <button onClick={() => decide(r.id, "approve")} className="bg-emerald-600 text-white text-xs font-bold px-4 py-2 rounded-lg">موافقة</button>
                <button onClick={() => decide(r.id, "reject")} className="bg-red-600 text-white text-xs font-bold px-4 py-2 rounded-lg">رفض</button>
              </div>
            )}
          </div>
        ))}
      </div>
    </div>
  );
}

function ConfigTab() {
  const [items, setItems] = useState([]);
  const [edited, setEdited] = useState({});
  const load = () => api.get("/admin/config").then((r) => setItems(r.data));
  useEffect(() => { load(); }, []);
  const save = async (key) => {
    let value = edited[key];
    try { value = JSON.parse(value); } catch (_) {}
    await api.put(`/admin/config/${encodeURIComponent(key)}`, { value });
    setEdited((e) => { const c = { ...e }; delete c[key]; return c; });
    load();
  };
  const groups = items.reduce((acc, it) => { (acc[it.category || "general"] = acc[it.category || "general"] || []).push(it); return acc; }, {});
  return (
    <div className="space-y-6">
      {Object.entries(groups).map(([cat, group]) => (
        <div key={cat}>
          <h3 className="font-black text-slate-900 mb-2 capitalize">{cat}</h3>
          <div className="bg-white rounded-2xl border border-slate-200 overflow-hidden">
            <table className="w-full text-right text-sm">
              <tbody>
                {group.map((it) => (
                  <tr key={it.key} className="border-t border-slate-100">
                    <td className="p-3 w-1/3"><div className="font-mono text-xs" dir="ltr">{it.key}</div><div className="text-xs text-slate-400">{it.description}</div></td>
                    <td className="p-3">
                      <input
                        defaultValue={typeof it.value === "object" ? JSON.stringify(it.value) : String(it.value)}
                        onChange={(e) => setEdited({ ...edited, [it.key]: e.target.value })}
                        className="w-full px-3 py-2 bg-slate-50 border border-slate-200 rounded-lg text-xs font-mono" dir="ltr"
                        data-testid={`cfg-${it.key}`}
                      />
                    </td>
                    <td className="p-3 w-20">
                      {edited[it.key] !== undefined && <button onClick={() => save(it.key)} className="bg-slate-900 text-white text-xs font-bold px-3 py-2 rounded-lg flex items-center gap-1"><Save className="w-3 h-3" /> حفظ</button>}
                    </td>
                  </tr>
                ))}
              </tbody>
            </table>
          </div>
        </div>
      ))}
    </div>
  );
}

function AuditTab() {
  const [logs, setLogs] = useState([]);
  useEffect(() => { api.get("/admin/audit-logs?limit=100").then((r) => setLogs(r.data)); }, []);
  return (
    <div className="bg-white rounded-2xl border border-slate-200 overflow-hidden">
      <table className="w-full text-right text-xs">
        <thead className="bg-slate-50 text-slate-500 font-bold"><tr><th className="p-3">الوقت</th><th className="p-3">الفاعل</th><th className="p-3">الإجراء</th><th className="p-3">الهدف</th><th className="p-3">تفاصيل</th></tr></thead>
        <tbody>
          {logs.length === 0 && <tr><td colSpan={5} className="text-center py-10 text-slate-400">لا توجد سجلات</td></tr>}
          {logs.map((l, i) => (
            <tr key={i} className="border-t border-slate-100">
              <td className="p-3 text-slate-400" dir="ltr">{new Date(l.timestamp).toLocaleString("ar-SA")}</td>
              <td className="p-3">{l.actor_role}</td>
              <td className="p-3 font-mono" dir="ltr">{l.action}</td>
              <td className="p-3 text-slate-500">{l.target_type}</td>
              <td className="p-3 text-slate-500 font-mono text-[10px]" dir="ltr">{JSON.stringify(l.payload).slice(0, 60)}</td>
            </tr>
          ))}
        </tbody>
      </table>
    </div>
  );
}
