import React, { useEffect, useState } from "react";
import { Link, useNavigate } from "react-router-dom";
import { api } from "@/lib/api";
import { Search, Video, ShieldCheck, Lock, Play, Mail, Star } from "lucide-react";

export default function Recruiter() {
  const [candidates, setCandidates] = useState([]);
  const [q, setQ] = useState("");
  const [loading, setLoading] = useState(true);
  const [locked, setLocked] = useState(false);
  const [selected, setSelected] = useState(null);
  const [detail, setDetail] = useState(null);
  const [playing, setPlaying] = useState(null);
  const nav = useNavigate();

  const load = async (query = "") => {
    setLoading(true);
    try {
      const { data } = await api.get(`/recruiter/candidates${query ? `?q=${encodeURIComponent(query)}` : ""}`);
      setCandidates(data);
      setLocked(false);
    } catch (err) {
      if (err.response?.status === 402 || err.response?.status === 403) {
        setLocked(true);
      }
    } finally { setLoading(false); }
  };

  useEffect(() => { load(); }, []);

  const openCandidate = async (c) => {
    setSelected(c);
    const { data } = await api.get(`/recruiter/candidates/${c.id}`);
    setDetail(data);
  };

  const playVideo = async (v) => {
    const { data } = await api.get(`/interviews/${v.id}/stream`);
    setPlaying({ ...v, video_url: data.video_url });
  };

  if (locked) {
    return (
      <main className="max-w-2xl mx-auto px-5 py-16 text-center fade-in">
        <div className="inline-flex w-16 h-16 rounded-2xl bg-slate-100 items-center justify-center mb-5">
          <Lock className="w-8 h-8 text-slate-500" />
        </div>
        <h1 className="text-2xl font-black text-slate-900 mb-2">تحتاج اشتراك نشط</h1>
        <p className="text-slate-500 mb-6">للوصول إلى المرشحين الموثّقين ومشاهدة فيديوهات مقابلاتهم، اشترك في إحدى خطط الشركات.</p>
        <Link to="/subscription" className="inline-block bg-gradient-to-r from-cyan-500 to-blue-600 text-white font-bold px-6 py-3 rounded-xl shadow-lg hover:shadow-xl active:scale-[0.98] transition-all" data-testid="goto-subscription">
          عرض خطط الاشتراك
        </Link>
      </main>
    );
  }

  return (
    <main className="max-w-6xl mx-auto px-5 py-8 fade-in">
      <div className="mb-7">
        <h1 className="text-3xl font-black text-slate-900 mb-2">المرشّحون الموثّقون</h1>
        <p className="text-slate-500">تصفّح مرشحين تم التحقق من سيرهم ومشاهدة فيديوهات مقابلاتهم.</p>
      </div>

      <div className="relative mb-6">
        <Search className="absolute right-4 top-1/2 -translate-y-1/2 w-4 h-4 text-slate-400" />
        <input
          value={q}
          onChange={(e) => setQ(e.target.value)}
          onKeyDown={(e) => e.key === "Enter" && load(q)}
          placeholder="ابحث بالاسم أو المهارة (مثل: Python, SQL, قيادة)"
          className="w-full bg-white border border-slate-200 rounded-2xl pr-11 pl-4 py-3 text-sm focus:border-cyan-400 focus:outline-none shadow-sm"
          data-testid="search-input"
        />
      </div>

      {loading ? (
        <div className="text-center text-slate-400 py-10">جارٍ التحميل…</div>
      ) : candidates.length === 0 ? (
        <div className="bg-slate-50 border-2 border-dashed border-slate-200 rounded-2xl p-10 text-center text-slate-400 text-sm">
          لا يوجد مرشحون موثّقون بعد. ادعُ مرشحين لرفع سيرهم وتسجيل مقابلاتهم.
        </div>
      ) : (
        <div className="grid md:grid-cols-2 lg:grid-cols-3 gap-4">
          {candidates.map((c) => (
            <button onClick={() => openCandidate(c)} key={c.id} className="bg-white rounded-2xl p-5 border border-slate-200 shadow-sm hover:shadow-md hover:border-cyan-300 transition-all text-right" data-testid={`candidate-${c.id}`}>
              <div className="flex items-start gap-3 mb-3">
                <div className="w-12 h-12 rounded-full bg-gradient-to-br from-cyan-500 to-blue-600 flex items-center justify-center text-white font-black text-lg flex-shrink-0">
                  {c.name.charAt(0)}
                </div>
                <div className="flex-1 min-w-0">
                  <div className="flex items-center gap-1.5">
                    <h3 className="font-bold text-slate-900 truncate">{c.name}</h3>
                    {c.is_verified && <ShieldCheck className="w-4 h-4 text-cyan-500 flex-shrink-0" data-testid="verified-badge" />}
                  </div>
                  <p className="text-xs text-slate-500 truncate">{c.email}</p>
                </div>
                <div className="text-center">
                  <div className="text-2xl font-black bg-clip-text text-transparent bg-gradient-to-br from-cyan-500 to-blue-600">{c.overall_score || "—"}</div>
                  <div className="text-[10px] text-slate-400">/100</div>
                </div>
              </div>
              <div className="flex flex-wrap gap-1 mb-3">
                {(c.skills || []).slice(0, 5).map((s, i) => (
                  <span key={i} className="text-[10px] bg-blue-50 text-blue-700 px-2 py-0.5 rounded-full font-bold">{s}</span>
                ))}
                {c.skills?.length > 5 && <span className="text-[10px] text-slate-400">+{c.skills.length - 5}</span>}
              </div>
              <div className="flex items-center justify-between text-xs text-slate-500 pt-3 border-t border-slate-100">
                <span className="flex items-center gap-1"><Video className="w-3.5 h-3.5" /> {c.videos_count} فيديو</span>
                <span className="text-blue-600 font-bold">عرض الملف ←</span>
              </div>
            </button>
          ))}
        </div>
      )}

      {/* Candidate Detail Modal */}
      {selected && (
        <div className="fixed inset-0 bg-black/60 backdrop-blur-sm flex items-start justify-center p-4 z-50 overflow-y-auto" onClick={() => { setSelected(null); setDetail(null); }} data-testid="candidate-modal">
          <div className="bg-white rounded-2xl max-w-3xl w-full my-10 overflow-hidden fade-in" onClick={(e) => e.stopPropagation()}>
            <div className="bg-gradient-to-br from-slate-900 to-blue-900 p-6 text-white">
              <div className="flex items-start justify-between gap-3 mb-3">
                <div className="flex items-center gap-3 flex-1 min-w-0">
                  <div className="w-16 h-16 rounded-full bg-gradient-to-br from-cyan-400 to-blue-500 flex items-center justify-center font-black text-2xl flex-shrink-0">
                    {selected.name.charAt(0)}
                  </div>
                  <div className="min-w-0">
                    <div className="flex items-center gap-2">
                      <h2 className="text-xl font-black truncate">{selected.name}</h2>
                      {selected.is_verified && <ShieldCheck className="w-5 h-5 text-cyan-300" data-testid="modal-verified-badge" />}
                    </div>
                    <p className="text-xs text-cyan-300 flex items-center gap-1 mt-1"><Mail className="w-3 h-3" />{selected.email}</p>
                  </div>
                </div>
                <button onClick={() => { setSelected(null); setDetail(null); }} className="text-3xl leading-none opacity-70 hover:opacity-100">×</button>
              </div>
              {selected.overall_score && (
                <div className="flex items-center gap-4 bg-white/5 rounded-xl p-3 border border-white/10">
                  <div className="text-center">
                    <div className="text-3xl font-black text-cyan-300">{selected.overall_score}</div>
                    <div className="text-[10px] text-cyan-200">تقييم AI</div>
                  </div>
                  <div className="flex-1 text-xs text-slate-200">{detail?.profile?.analysis?.summary}</div>
                </div>
              )}
            </div>

            <div className="p-6 max-h-[60vh] overflow-y-auto">
              <h3 className="font-black text-slate-900 mb-3">المهارات</h3>
              <div className="flex flex-wrap gap-2 mb-6">
                {(detail?.profile?.analysis?.skills || []).map((s, i) => (
                  <span key={i} className="text-xs bg-gradient-to-r from-cyan-50 to-blue-50 text-blue-700 px-3 py-1.5 rounded-full font-bold border border-cyan-100">{s}</span>
                ))}
              </div>

              <h3 className="font-black text-slate-900 mb-3 flex items-center gap-2">
                <Video className="w-4 h-4 text-blue-600" /> فيديوهات المقابلة ({detail?.videos?.length || 0})
              </h3>
              {(!detail?.videos || detail.videos.length === 0) ? (
                <div className="text-sm text-slate-400 bg-slate-50 rounded-xl p-5 text-center">لم يسجّل المرشّح فيديوهات بعد.</div>
              ) : (
                <div className="grid grid-cols-2 gap-3">
                  {detail.videos.map((v) => (
                    <button onClick={() => playVideo(v)} key={v.id} className="bg-slate-50 rounded-xl p-3 text-right hover:bg-slate-100 transition-colors group" data-testid={`rec-video-${v.id}`}>
                      <div className="aspect-video bg-gradient-to-br from-slate-900 to-blue-900 rounded-lg flex items-center justify-center mb-2 relative">
                        <Play className="w-8 h-8 text-white/80 group-hover:scale-110 transition-transform" />
                      </div>
                      <div className="font-bold text-sm text-slate-900 truncate">{v.prompt_title}</div>
                      <div className="text-[10px] text-slate-500">{Math.floor((v.duration_sec || 0) / 60)}:{String((v.duration_sec || 0) % 60).padStart(2, "0")}</div>
                    </button>
                  ))}
                </div>
              )}
            </div>
          </div>
        </div>
      )}

      {playing && (
        <div className="fixed inset-0 bg-black/95 flex items-center justify-center p-4 z-[60]" onClick={() => setPlaying(null)} data-testid="rec-player">
          <div className="max-w-4xl w-full" onClick={(e) => e.stopPropagation()}>
            <div className="flex items-center justify-between mb-3 text-white">
              <div>
                <div className="font-bold">{playing.prompt_title}</div>
                <div className="text-xs text-white/60">{playing.prompt_text}</div>
              </div>
              <button onClick={() => setPlaying(null)} className="text-3xl leading-none hover:opacity-70">×</button>
            </div>
            <video src={playing.video_url} controls autoPlay className="w-full rounded-xl bg-black" />
          </div>
        </div>
      )}
    </main>
  );
}
