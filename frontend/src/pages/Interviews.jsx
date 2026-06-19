import React, { useEffect, useRef, useState } from "react";
import { api } from "@/lib/api";
import { Video, Square, Upload, Trash2, Play, Clock, Sparkles, ChevronDown, AlertCircle } from "lucide-react";

export default function Interviews() {
  const [prompts, setPrompts] = useState([]);
  const [myVideos, setMyVideos] = useState([]);
  const [activePrompt, setActivePrompt] = useState(null);
  const [streamReady, setStreamReady] = useState(false);
  const [recording, setRecording] = useState(false);
  const [recordedBlob, setRecordedBlob] = useState(null);
  const [recordedUrl, setRecordedUrl] = useState(null);
  const [uploading, setUploading] = useState(false);
  const [elapsed, setElapsed] = useState(0);
  const [error, setError] = useState("");
  const [playingVideo, setPlayingVideo] = useState(null);

  const videoRef = useRef(null);
  const previewRef = useRef(null);
  const streamRef = useRef(null);
  const mediaRecorderRef = useRef(null);
  const chunksRef = useRef([]);
  const timerRef = useRef(null);

  useEffect(() => { loadAll(); }, []);

  const loadAll = async () => {
    const [p, v] = await Promise.all([
      api.get("/interviews/prompts"),
      api.get("/interviews/mine"),
    ]);
    setPrompts(p.data);
    setMyVideos(v.data);
  };

  const openCamera = async (prompt) => {
    setError(""); setRecordedBlob(null); setRecordedUrl(null); setElapsed(0);
    setActivePrompt(prompt);
    try {
      const stream = await navigator.mediaDevices.getUserMedia({
        video: { width: 1280, height: 720, facingMode: "user" },
        audio: true,
      });
      streamRef.current = stream;
      setStreamReady(true);
      setTimeout(() => {
        if (videoRef.current) {
          videoRef.current.srcObject = stream;
          videoRef.current.play();
        }
      }, 100);
    } catch (e) {
      setError("لم نتمكن من الوصول للكاميرا والميكروفون. يرجى منح الإذن.");
      setActivePrompt(null);
    }
  };

  const startRecording = () => {
    if (!streamRef.current) return;
    chunksRef.current = [];
    const mime = MediaRecorder.isTypeSupported("video/webm;codecs=vp9,opus")
      ? "video/webm;codecs=vp9,opus"
      : "video/webm";
    const mr = new MediaRecorder(streamRef.current, { mimeType: mime });
    mr.ondataavailable = (e) => { if (e.data.size > 0) chunksRef.current.push(e.data); };
    mr.onstop = () => {
      const blob = new Blob(chunksRef.current, { type: "video/webm" });
      setRecordedBlob(blob);
      setRecordedUrl(URL.createObjectURL(blob));
    };
    mr.start();
    mediaRecorderRef.current = mr;
    setRecording(true);
    setElapsed(0);
    timerRef.current = setInterval(() => setElapsed((s) => s + 1), 1000);
  };

  const stopRecording = () => {
    if (mediaRecorderRef.current && mediaRecorderRef.current.state !== "inactive") {
      mediaRecorderRef.current.stop();
    }
    setRecording(false);
    if (timerRef.current) clearInterval(timerRef.current);
  };

  const closeCamera = () => {
    stopRecording();
    if (streamRef.current) {
      streamRef.current.getTracks().forEach((t) => t.stop());
      streamRef.current = null;
    }
    setStreamReady(false);
    setActivePrompt(null);
    setRecordedBlob(null);
    if (recordedUrl) URL.revokeObjectURL(recordedUrl);
    setRecordedUrl(null);
    setElapsed(0);
  };

  const uploadVideo = async () => {
    if (!recordedBlob || !activePrompt) return;
    setUploading(true); setError("");
    try {
      const fd = new FormData();
      fd.append("file", recordedBlob, `${activePrompt.id}.webm`);
      const params = new URLSearchParams({
        prompt_id: activePrompt.id,
        prompt_title: activePrompt.title,
        prompt_text: activePrompt.prompt,
        duration_sec: String(elapsed),
      });
      const { data: vid } = await api.post(`/interviews/upload?${params.toString()}`, fd, {
        headers: { "Content-Type": "multipart/form-data" },
      });
      // If user has a verification booking — mark it as recorded
      try {
        const b = await api.get("/verification/my-booking");
        if (b.data && b.data.id && b.data.status !== "recorded") {
          await api.post("/verification/mark-recording-complete", { booking_id: b.data.id, video_id: vid.id });
        }
      } catch (_) {}
      await loadAll();
      closeCamera();
    } catch (err) {
      const d = err.response?.data?.detail;
      setError(typeof d === "string" ? d : "فشل رفع الفيديو");
    } finally { setUploading(false); }
  };

  const deleteVideo = async (id) => {
    if (!window.confirm("هل تريد حذف هذا الفيديو نهائياً؟")) return;
    await api.delete(`/interviews/${id}`);
    setMyVideos((v) => v.filter((x) => x.id !== id));
  };

  const playVideo = async (v) => {
    try {
      const { data } = await api.get(`/interviews/${v.id}/stream`);
      setPlayingVideo({ ...v, video_url: data.video_url });
    } catch (e) {
      console.error("play error", e);
    }
  };

  const fmtTime = (s) => `${String(Math.floor(s / 60)).padStart(2, "0")}:${String(s % 60).padStart(2, "0")}`;
  const recordedIds = new Set(myVideos.map((v) => v.prompt_id));

  return (
    <main className="max-w-6xl mx-auto px-5 py-8 fade-in">
      <div className="mb-7">
        <h1 className="text-3xl font-black text-slate-900 mb-2 flex items-center gap-3">
          <Video className="w-8 h-8 text-blue-600" /> فيديوهات المقابلة
        </h1>
        <p className="text-slate-500 max-w-2xl">سجّل إجاباتك على أسئلة المقابلة الموثّقة. ستراها الشركات المشتركة كأدلة بصرية على مهاراتك.</p>
      </div>

      {/* Prompts grid */}
      <div className="grid md:grid-cols-2 gap-4 mb-10">
        {prompts.map((p) => {
          const done = recordedIds.has(p.id);
          return (
            <div key={p.id} className="bg-white rounded-2xl p-5 border border-slate-200 shadow-sm hover:shadow-md transition-shadow" data-testid={`prompt-card-${p.id}`}>
              <div className="flex items-start justify-between mb-2 gap-3">
                <div className="flex-1 min-w-0">
                  <div className="flex items-center gap-2 mb-1.5">
                    <h3 className="font-bold text-slate-900">{p.title}</h3>
                    {p.personalized && (
                      <span className="text-[10px] bg-gradient-to-r from-amber-100 to-orange-100 text-amber-700 px-2 py-0.5 rounded-full font-bold flex items-center gap-1 border border-amber-200">
                        <Sparkles className="w-2.5 h-2.5" /> مخصص لك
                      </span>
                    )}
                    {done && <span className="text-[10px] bg-emerald-100 text-emerald-700 px-2 py-0.5 rounded-full font-bold">✓ مسجل</span>}
                  </div>
                  <p className="text-sm text-slate-600 leading-relaxed">{p.prompt}</p>
                </div>
                <span className="text-xs text-slate-400 flex items-center gap-1 whitespace-nowrap"><Clock className="w-3 h-3" /> {p.duration_sec}ث</span>
              </div>
              <button
                onClick={() => openCamera(p)}
                className={`mt-3 w-full text-sm font-bold py-2.5 rounded-xl transition-all active:scale-[0.98] ${done ? "bg-slate-100 text-slate-700 hover:bg-slate-200" : "bg-gradient-to-r from-cyan-500 to-blue-600 text-white hover:shadow-lg"}`}
                data-testid={`record-btn-${p.id}`}
              >
                {done ? "إعادة التسجيل" : "ابدأ التسجيل"}
              </button>
            </div>
          );
        })}
      </div>

      {/* My recordings */}
      <h2 className="text-xl font-black text-slate-900 mb-4">تسجيلاتي ({myVideos.length})</h2>
      {myVideos.length === 0 ? (
        <div className="bg-slate-50 border-2 border-dashed border-slate-200 rounded-2xl p-8 text-center text-slate-400 text-sm">
          لم تسجل أي مقابلة بعد. اختر سؤالاً أعلاه وابدأ.
        </div>
      ) : (
        <div className="grid md:grid-cols-3 gap-4">
          {myVideos.map((v) => (
            <div key={v.id} className="bg-white rounded-2xl p-4 border border-slate-200 shadow-sm" data-testid={`my-video-${v.id}`}>
              <div className="aspect-video bg-gradient-to-br from-slate-900 to-blue-900 rounded-xl flex items-center justify-center mb-3 cursor-pointer relative overflow-hidden group" onClick={() => playVideo(v)}>
                <Play className="w-12 h-12 text-white/80 group-hover:scale-110 transition-transform" />
                <span className="absolute bottom-2 left-2 text-[10px] bg-black/50 text-white px-2 py-0.5 rounded-full">{fmtTime(v.duration_sec || 0)}</span>
              </div>
              <div className="font-bold text-sm text-slate-900 mb-1 truncate">{v.prompt_title}</div>
              <div className="text-xs text-slate-400 mb-2 truncate">{new Date(v.created_at).toLocaleDateString("ar-SA")}</div>
              <div className="flex gap-2">
                <button onClick={() => playVideo(v)} className="flex-1 text-xs bg-slate-900 text-white font-bold py-2 rounded-lg hover:bg-slate-800 transition-colors" data-testid={`play-${v.id}`}>مشاهدة</button>
                <button onClick={() => deleteVideo(v.id)} className="text-xs bg-red-50 text-red-600 font-bold p-2 rounded-lg hover:bg-red-100 transition-colors" data-testid={`delete-${v.id}`}>
                  <Trash2 className="w-3.5 h-3.5" />
                </button>
              </div>
            </div>
          ))}
        </div>
      )}

      {/* Recording Modal */}
      {activePrompt && (
        <div className="fixed inset-0 bg-black/80 backdrop-blur-sm flex items-center justify-center p-4 z-50" data-testid="record-modal">
          <div className="bg-white rounded-2xl max-w-3xl w-full overflow-hidden fade-in">
            <div className="p-5 border-b border-slate-100 flex items-start justify-between gap-4">
              <div className="flex-1 min-w-0">
                <h3 className="font-black text-slate-900">{activePrompt.title}</h3>
                <p className="text-sm text-slate-500 mt-1">{activePrompt.prompt}</p>
              </div>
              <button onClick={closeCamera} className="text-slate-400 hover:text-slate-700 text-2xl leading-none" data-testid="close-record-modal">×</button>
            </div>

            <div className="bg-slate-900 aspect-video relative">
              {!recordedUrl ? (
                <video ref={videoRef} muted playsInline className="w-full h-full object-cover" />
              ) : (
                <video ref={previewRef} src={recordedUrl} controls className="w-full h-full object-contain" data-testid="recorded-preview" />
              )}
              {recording && (
                <div className="absolute top-3 right-3 bg-red-600 text-white text-xs font-bold px-3 py-1.5 rounded-full flex items-center gap-2 animate-pulse">
                  <span className="w-2 h-2 bg-white rounded-full" />
                  تسجيل · {fmtTime(elapsed)}
                </div>
              )}
              {!streamReady && !recordedUrl && (
                <div className="absolute inset-0 flex items-center justify-center text-white/60 text-sm">جارٍ تشغيل الكاميرا…</div>
              )}
            </div>

            {error && <div className="px-5 py-3 bg-red-50 text-red-700 text-xs border-t border-red-100 flex items-center gap-2"><AlertCircle className="w-4 h-4" />{error}</div>}

            <div className="p-5 flex items-center justify-between gap-3 flex-wrap">
              {!recordedUrl ? (
                !recording ? (
                  <button onClick={startRecording} disabled={!streamReady} className="flex-1 bg-red-600 text-white font-bold py-3 rounded-xl hover:bg-red-700 active:scale-[0.98] transition-all disabled:opacity-60 flex items-center justify-center gap-2" data-testid="start-rec-btn">
                    <span className="w-3 h-3 bg-white rounded-full" /> ابدأ التسجيل
                  </button>
                ) : (
                  <button onClick={stopRecording} className="flex-1 bg-slate-900 text-white font-bold py-3 rounded-xl hover:bg-slate-800 active:scale-[0.98] transition-all flex items-center justify-center gap-2" data-testid="stop-rec-btn">
                    <Square className="w-4 h-4" /> إيقاف التسجيل
                  </button>
                )
              ) : (
                <>
                  <button onClick={() => { setRecordedBlob(null); URL.revokeObjectURL(recordedUrl); setRecordedUrl(null); setElapsed(0); }} className="text-sm font-bold text-slate-600 hover:text-slate-900 px-4 py-2" data-testid="retake-btn">
                    إعادة التسجيل
                  </button>
                  <button onClick={uploadVideo} disabled={uploading} className="flex-1 bg-gradient-to-r from-cyan-500 to-blue-600 text-white font-bold py-3 rounded-xl hover:shadow-lg active:scale-[0.98] transition-all disabled:opacity-60 flex items-center justify-center gap-2" data-testid="upload-rec-btn">
                    <Upload className="w-4 h-4" />
                    {uploading ? "جارٍ الرفع إلى AWS S3…" : "حفظ ونشر للشركات"}
                  </button>
                </>
              )}
            </div>
          </div>
        </div>
      )}

      {/* Video Player Modal */}
      {playingVideo && (
        <div className="fixed inset-0 bg-black/90 flex items-center justify-center p-4 z-50" onClick={() => setPlayingVideo(null)} data-testid="player-modal">
          <div className="max-w-4xl w-full" onClick={(e) => e.stopPropagation()}>
            <div className="flex items-center justify-between mb-3 text-white">
              <div>
                <div className="font-bold">{playingVideo.prompt_title}</div>
                <div className="text-xs text-white/60">{playingVideo.prompt_text}</div>
              </div>
              <button onClick={() => setPlayingVideo(null)} className="text-3xl leading-none hover:opacity-70">×</button>
            </div>
            <video src={playingVideo.video_url} controls autoPlay className="w-full rounded-xl bg-black" data-testid="player-video" />
          </div>
        </div>
      )}
    </main>
  );
}
