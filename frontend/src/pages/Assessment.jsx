import React, { useEffect, useRef, useState } from "react";
import { useNavigate } from "react-router-dom";
import { api } from "@/lib/api";
import { Clock, ShieldAlert, ChevronLeft, Sparkles, CheckCircle2, XCircle, AlertTriangle, Loader2 } from "lucide-react";

export default function Assessment() {
  const nav = useNavigate();
  const [phase, setPhase] = useState("intro"); // intro | live | result
  const [session, setSession] = useState(null);
  const [currentIdx, setCurrentIdx] = useState(0);
  const [answer, setAnswer] = useState("");
  const [mcqIdx, setMcqIdx] = useState(null);
  const [timeLeft, setTimeLeft] = useState(0);
  const [loading, setLoading] = useState(false);
  const [result, setResult] = useState(null);
  const [error, setError] = useState("");
  const [cheatEvents, setCheatEvents] = useState([]);
  const [language, setLanguage] = useState("ar");
  const [cameraConsent, setCameraConsent] = useState(false);
  const [cameraStream, setCameraStream] = useState(null);
  const [cameraError, setCameraError] = useState("");
  const timerRef = useRef(null);
  const startTsRef = useRef(0);
  const videoRef = useRef(null);
  const containerRef = useRef(null);

  const recordEvent = (type, extra = {}) => {
    setCheatEvents((prev) => [...prev, { type, at: new Date().toISOString(), ...extra }]);
  };

  // ==== Anti-Cheat: comprehensive set of listeners (only active in live phase) ====
  useEffect(() => {
    if (phase !== "live") return;

    // 1) Tab visibility / window blur
    const onVis = () => { if (document.hidden) recordEvent("tab_hidden"); };
    const onBlur = () => recordEvent("window_blur");
    document.addEventListener("visibilitychange", onVis);
    window.addEventListener("blur", onBlur);

    // 2) Copy / paste / cut prevention
    const blockClipboard = (e) => { e.preventDefault(); recordEvent(`clipboard_${e.type}`); };
    document.addEventListener("copy", blockClipboard);
    document.addEventListener("paste", blockClipboard);
    document.addEventListener("cut", blockClipboard);

    // 3) Right-click context menu
    const blockCtx = (e) => { e.preventDefault(); recordEvent("right_click"); };
    document.addEventListener("contextmenu", blockCtx);

    // 4) DevTools shortcut detection (best-effort)
    const blockShortcut = (e) => {
      const k = e.key?.toLowerCase();
      if (e.key === "F12" || ((e.ctrlKey || e.metaKey) && e.shiftKey && ["i","j","c"].includes(k)) || ((e.ctrlKey || e.metaKey) && k === "u")) {
        e.preventDefault();
        recordEvent("devtools_shortcut", { key: e.key });
      }
    };
    document.addEventListener("keydown", blockShortcut);

    // 5) Multi-monitor / resolution change detection
    const screenInfo = `${window.screen.width}x${window.screen.height}@${window.screen.colorDepth}`;
    const initialMonitors = window.screen.isExtended ? "extended" : "single";
    recordEvent("screen_baseline", { screen: screenInfo, monitors: initialMonitors });
    const onResize = () => recordEvent("window_resize", { w: window.innerWidth, h: window.innerHeight });
    window.addEventListener("resize", onResize);

    // 6) Fullscreen exit detection
    const onFsChange = () => {
      if (!document.fullscreenElement) recordEvent("fullscreen_exit");
    };
    document.addEventListener("fullscreenchange", onFsChange);

    return () => {
      document.removeEventListener("visibilitychange", onVis);
      window.removeEventListener("blur", onBlur);
      document.removeEventListener("copy", blockClipboard);
      document.removeEventListener("paste", blockClipboard);
      document.removeEventListener("cut", blockClipboard);
      document.removeEventListener("contextmenu", blockCtx);
      document.removeEventListener("keydown", blockShortcut);
      window.removeEventListener("resize", onResize);
      document.removeEventListener("fullscreenchange", onFsChange);
    };
  }, [phase]);

  // ==== Camera preview lifecycle ====
  useEffect(() => {
    if (phase !== "live" || !cameraConsent) return;
    let cancelled = false;
    (async () => {
      try {
        const stream = await navigator.mediaDevices.getUserMedia({ video: { width: 320, height: 240 }, audio: false });
        if (cancelled) { stream.getTracks().forEach((t) => t.stop()); return; }
        setCameraStream(stream);
        if (videoRef.current) videoRef.current.srcObject = stream;
      } catch (e) {
        recordEvent("camera_denied", { msg: e.message });
        setCameraError("لم نتمكن من الوصول للكاميرا — يمكنك المتابعة لكن المخالفة ستُسجّل");
      }
    })();
    return () => {
      cancelled = true;
      if (cameraStream) cameraStream.getTracks().forEach((t) => t.stop());
    };
  }, [phase, cameraConsent]);

  const enterFullscreen = async () => {
    try {
      const el = containerRef.current || document.documentElement;
      if (el.requestFullscreen) await el.requestFullscreen();
    } catch (_) { /* user can decline — event already recorded if they exit */ }
  };

  const startSession = async () => {
    setLoading(true); setError("");
    try {
      const { data } = await api.post("/assessments/start", { language });
      setSession(data);
      setPhase("live");
      setCurrentIdx(data.current_index || 0);
      startQuestionTimer(data.time_per_question_sec || 120);
      // Request fullscreen after entering live phase
      setTimeout(enterFullscreen, 100);
    } catch (err) {
      const d = err.response?.data?.detail;
      setError(typeof d === "string" ? d : "تعذّر بدء التقييم");
    } finally { setLoading(false); }
  };

  const startQuestionTimer = (sec) => {
    setTimeLeft(sec);
    startTsRef.current = Date.now();
    if (timerRef.current) clearInterval(timerRef.current);
    timerRef.current = setInterval(() => {
      setTimeLeft((t) => {
        if (t <= 1) {
          clearInterval(timerRef.current);
          submitCurrent(); // auto-submit on timeout
          return 0;
        }
        return t - 1;
      });
    }, 1000);
  };

  const submitCurrent = async () => {
    if (!session) return;
    const q = session.questions[currentIdx];
    if (!q) return;
    const elapsed = Math.floor((Date.now() - startTsRef.current) / 1000);
    const finalAnswer = q.type === "mcq" ? (mcqIdx !== null ? String(mcqIdx) : "") : answer;
    try {
      await api.post(`/assessments/${session.id}/answer`, {
        question_id: q.id,
        answer: finalAnswer,
        time_taken_sec: elapsed,
        anti_cheat_events: cheatEvents,
      });
    } catch (_) { /* answer submit failure is non-fatal */ }

    if (timerRef.current) clearInterval(timerRef.current);
    setAnswer(""); setMcqIdx(null); setCheatEvents([]);
    const next = currentIdx + 1;
    if (next >= session.questions.length) {
      await finalize();
    } else {
      setCurrentIdx(next);
      startQuestionTimer(session.time_per_question_sec || 120);
    }
  };

  const finalize = async () => {
    setLoading(true);
    try {
      const { data } = await api.post(`/assessments/${session.id}/finalize`);
      setResult(data);
      setPhase("result");
    } catch (err) {
      setError(err.response?.data?.detail || "فشل إنهاء التقييم");
    } finally { setLoading(false); }
  };

  const fmtTime = (s) => `${String(Math.floor(s / 60)).padStart(2, "0")}:${String(s % 60).padStart(2, "0")}`;
  const q = session?.questions?.[currentIdx];
  const progress = session ? ((currentIdx + 1) / session.questions.length) * 100 : 0;

  // INTRO
  if (phase === "intro") {
    return (
      <main className="max-w-2xl mx-auto px-5 py-10 fade-in">
        <div className="text-center mb-8">
          <div className="inline-flex w-16 h-16 rounded-2xl bg-gradient-to-br from-cyan-400 to-blue-600 items-center justify-center mb-4 shadow-xl">
            <Sparkles className="w-8 h-8 text-white" />
          </div>
          <h1 className="text-3xl font-black text-slate-900 mb-2">التقييم الذكي التكيّفي</h1>
          <p className="text-slate-500 max-w-lg mx-auto">تقييم مخصّص لتخصصك ومستوى خبرتك، مولّد بالذكاء الاصطناعي.</p>
        </div>

        <div className="bg-white rounded-2xl border border-slate-200 p-6 shadow-sm space-y-4 mb-6">
          {[
            { l: "15 سؤال متنوع (اختيار من متعدد + إجابات قصيرة + سيناريوهات)", icon: CheckCircle2 },
            { l: "حوالي 30 دقيقة (دقيقتان لكل سؤال)", icon: Clock },
            { l: "درجة النجاح: 70 من 100", icon: CheckCircle2 },
            { l: "في حال الرسوب: إعادة المحاولة بعد 30 يوماً", icon: AlertTriangle },
          ].map((r, i) => {
            const Ic = r.icon;
            return (
              <div key={i} className="flex items-start gap-3 text-sm text-slate-700">
                <Ic className="w-5 h-5 text-cyan-600 flex-shrink-0 mt-0.5" />
                <span>{r.l}</span>
              </div>
            );
          })}
        </div>

        <div className="bg-amber-50 border border-amber-200 rounded-2xl p-4 mb-6 text-sm text-amber-900">
          <div className="font-bold mb-2 flex items-center gap-2"><ShieldAlert className="w-4 h-4" /> سياسة النزاهة</div>
          <ul className="text-xs space-y-1 list-disc list-inside">
            <li>لا يُسمح بالنسخ واللصق ولا قائمة الفأرة الأيمن</li>
            <li>سيتم رصد مغادرة التبويب أو فتح نوافذ أخرى</li>
            <li>سيُطلب منك الدخول في وضع ملء الشاشة</li>
            <li>تفعيل الكاميرا اختياري لكنه يعزّز نزاهة التقييم</li>
            <li>كل المخالفات تُرسل تلقائياً للإدارة</li>
          </ul>
        </div>

        {/* Language selector */}
        <div className="bg-white border border-slate-200 rounded-2xl p-4 mb-4">
          <div className="text-xs font-bold text-slate-700 mb-2">لغة التقييم · Assessment Language</div>
          <div className="grid grid-cols-2 gap-2">
            <button onClick={() => setLanguage("ar")} className={`px-4 py-3 rounded-xl border-2 text-sm font-bold transition-all ${language === "ar" ? "border-slate-900 bg-slate-900 text-white" : "border-slate-200 bg-white text-slate-700"}`} data-testid="lang-ar">العربية</button>
            <button onClick={() => setLanguage("en")} className={`px-4 py-3 rounded-xl border-2 text-sm font-bold transition-all ${language === "en" ? "border-slate-900 bg-slate-900 text-white" : "border-slate-200 bg-white text-slate-700"}`} data-testid="lang-en">English</button>
          </div>
          <p className="text-[11px] text-slate-500 mt-2">كل الأسئلة والخيارات ستكون بنفس اللغة المختارة بدون اختلاط.</p>
        </div>

        {/* Camera consent */}
        <label className="bg-white border border-slate-200 rounded-2xl p-4 mb-6 flex items-start gap-3 cursor-pointer" data-testid="camera-consent-row">
          <input type="checkbox" checked={cameraConsent} onChange={(e) => setCameraConsent(e.target.checked)} className="mt-1" data-testid="camera-consent" />
          <div>
            <div className="text-sm font-bold text-slate-900">تفعيل الكاميرا أثناء التقييم</div>
            <div className="text-[11px] text-slate-500 leading-relaxed">سيتم إظهار معاينة الكاميرا فقط ولن يُسجَّل أي فيديو. الموافقة اختيارية.</div>
          </div>
        </label>

        {error && <div className="text-xs text-red-600 bg-red-50 border border-red-100 rounded-lg p-3 mb-4">{error}</div>}

        <div className="flex gap-3">
          <button onClick={() => nav("/verification")} className="px-5 py-3 text-sm font-bold text-slate-600 hover:text-slate-900">العودة</button>
          <button onClick={startSession} disabled={loading} className="flex-1 bg-gradient-to-r from-cyan-500 to-blue-600 text-white font-bold py-3 rounded-xl hover:shadow-lg active:scale-[0.98] transition-all disabled:opacity-60" data-testid="start-assessment-btn">
            {loading ? "جارٍ التحضير…" : "ابدأ التقييم الآن"}
          </button>
        </div>
      </main>
    );
  }

  // LIVE
  if (phase === "live" && q) {
    return (
      <main ref={containerRef} className="max-w-2xl mx-auto px-5 py-8 fade-in" onCopy={(e) => e.preventDefault()} onPaste={(e) => e.preventDefault()} onContextMenu={(e) => e.preventDefault()}>
        {cameraConsent && (
          <div className="fixed top-4 left-4 z-50 bg-black/80 rounded-lg overflow-hidden border-2 border-cyan-400 shadow-2xl" data-testid="camera-preview">
            <video ref={videoRef} autoPlay muted playsInline className="w-32 h-24 object-cover" />
            <div className="text-[9px] text-cyan-300 text-center py-0.5 font-bold tracking-wider">CAMERA · LIVE</div>
          </div>
        )}
        {cameraError && (
          <div className="text-[10px] text-amber-700 bg-amber-50 border border-amber-200 rounded-lg p-2 mb-3" data-testid="camera-error">
            {cameraError}
          </div>
        )}
        <div className="flex items-center justify-between mb-3">
          <div className="text-xs font-bold text-slate-500">سؤال {currentIdx + 1} من {session.questions.length}</div>
          <div className={`flex items-center gap-1.5 text-sm font-black ${timeLeft <= 15 ? "text-red-600" : "text-slate-900"}`} data-testid="timer">
            <Clock className="w-4 h-4" />
            {fmtTime(timeLeft)}
          </div>
        </div>
        <div className="h-1.5 bg-slate-200 rounded-full mb-6 overflow-hidden">
          <div className="h-full bg-gradient-to-r from-cyan-500 to-blue-600 transition-all" style={{ width: `${progress}%` }} />
        </div>

        <div className="bg-white rounded-2xl border border-slate-200 p-6 shadow-sm mb-4" data-testid="question-card">
          <div className="text-[10px] font-bold text-cyan-600 tracking-wider mb-2">
            {q.type === "mcq" ? "اختيار من متعدد" : q.type === "short_answer" ? "إجابة قصيرة" : "سيناريو"}
            {q.competency && ` · ${q.competency}`}
          </div>
          <p className="text-base text-slate-900 leading-relaxed mb-5 select-none">{q.text}</p>

          {q.type === "mcq" && (
            <div className="space-y-2" data-testid="mcq-options">
              {q.options?.map((opt, i) => (
                <button key={i} onClick={() => setMcqIdx(i)}
                  className={`w-full text-right px-4 py-3 rounded-xl border-2 transition-all text-sm ${mcqIdx === i ? "border-cyan-500 bg-cyan-50 text-cyan-900 font-bold" : "border-slate-200 bg-white text-slate-700 hover:border-slate-400"}`}
                  data-testid={`option-${i}`}
                >
                  <span className="font-bold text-slate-400 ml-2">{String.fromCharCode(65 + i)}.</span>
                  {opt}
                </button>
              ))}
            </div>
          )}

          {(q.type === "short_answer" || q.type === "scenario") && (
            <textarea
              value={answer}
              onChange={(e) => setAnswer(e.target.value)}
              placeholder={q.type === "scenario" ? "صف نهجك لحل هذا الموقف..." : "اكتب إجابتك..."}
              rows={6}
              className="w-full px-4 py-3 bg-slate-50 border border-slate-200 rounded-xl text-sm focus:border-cyan-400 focus:bg-white focus:outline-none resize-none"
              data-testid="answer-textarea"
            />
          )}
        </div>

        {cheatEvents.length > 0 && (
          <div className="text-xs text-amber-700 mb-3 flex items-center gap-1">
            <AlertTriangle className="w-3 h-3" /> تم تسجيل {cheatEvents.length} حدث anti-cheat
          </div>
        )}

        <button
          onClick={submitCurrent}
          disabled={loading || (q.type === "mcq" && mcqIdx === null) || (q.type !== "mcq" && !answer.trim())}
          className="w-full bg-slate-900 hover:bg-slate-800 text-white font-bold py-3 rounded-xl active:scale-[0.98] transition-all disabled:opacity-40"
          data-testid="submit-question-btn"
        >
          {currentIdx + 1 === session.questions.length ? "إنهاء التقييم" : "السؤال التالي ←"}
        </button>
      </main>
    );
  }

  if (phase === "live" && loading) {
    return (
      <div className="min-h-[60vh] flex flex-col items-center justify-center text-slate-400">
        <Loader2 className="w-10 h-10 animate-spin mb-3 text-blue-500" />
        <p className="text-sm">جارٍ تصحيح التقييم بالذكاء الاصطناعي…</p>
      </div>
    );
  }

  // RESULT
  if (phase === "result" && result) {
    const passed = result.passed;
    return (
      <main className="max-w-2xl mx-auto px-5 py-10 fade-in">
        <div className="bg-white rounded-2xl border border-slate-200 p-8 text-center shadow-sm mb-6" data-testid="assessment-result">
          <div className={`w-20 h-20 mx-auto rounded-full flex items-center justify-center mb-4 ${passed ? "bg-emerald-100" : "bg-red-50"}`}>
            {passed ? <CheckCircle2 className="w-12 h-12 text-emerald-600" /> : <XCircle className="w-12 h-12 text-red-500" />}
          </div>
          <h2 className="text-2xl font-black text-slate-900 mb-1">{passed ? "أحسنت! نجحت في التقييم" : "لم تجتز التقييم"}</h2>
          <p className="text-slate-500 text-sm mb-6">{passed ? "يمكنك الآن المتابعة لخطوة حجز مقابلة الخبير" : "يمكنك إعادة المحاولة بعد 30 يوماً"}</p>

          <div className="text-6xl font-black bg-clip-text text-transparent bg-gradient-to-br from-cyan-500 to-blue-600 mb-1" data-testid="final-score">
            {result.final_score}
          </div>
          <div className="text-xs text-slate-400 mb-6">من 100 · درجة النجاح {result.passing_threshold}</div>

          <div className="text-right">
            <div className="text-xs font-bold text-slate-700 mb-2">التفصيل حسب الكفاءة</div>
            <div className="space-y-2" data-testid="breakdown">
              {Object.entries(result.breakdown || {}).map(([comp, score]) => (
                <div key={comp}>
                  <div className="flex justify-between text-xs mb-1">
                    <span className="text-slate-600">{comp}</span>
                    <span className="font-bold text-slate-900">{score}%</span>
                  </div>
                  <div className="h-1.5 bg-slate-100 rounded-full overflow-hidden">
                    <div className={`h-full rounded-full ${score >= 70 ? "bg-emerald-500" : score >= 50 ? "bg-amber-500" : "bg-red-500"}`} style={{ width: `${score}%` }} />
                  </div>
                </div>
              ))}
            </div>
          </div>
        </div>

        <button onClick={() => nav("/verification")} className="w-full bg-gradient-to-r from-cyan-500 to-blue-600 text-white font-bold py-3 rounded-xl hover:shadow-lg" data-testid="back-tracker">
          العودة لرحلة التحقق
        </button>
      </main>
    );
  }

  return <div className="text-center text-slate-400 py-20">جارٍ التحميل…</div>;
}
