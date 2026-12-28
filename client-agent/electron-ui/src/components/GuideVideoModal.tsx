import { useEffect, useRef, useState } from "react";
import { ChevronLeft, ChevronRight, Pause, Play, Volume2, VolumeX, X } from "lucide-react";
import { GlassButton, GlassCard } from "@/components/liquid-glass";

export type StudentGuideId = "lock_login" | "setup_password" | "widget_help" | "vault_guest";

interface GuideStep {
  duration: number;
  img: string;
  cursor: { x: number; y: number };
  zoom: { scale: number; ox: number; oy: number };
  callout: { x: number; y: number; w: number; h: number };
  subtitle: string;
}

const STUDENT_GUIDES: Record<
  StudentGuideId,
  { title: string; badge: string; steps: GuideStep[] }
> = {
  lock_login: {
    title: "Kilit Ekranından Oturum İsteme",
    badge: "Öğrenci Rehberi",
    steps: [
      {
        duration: 6.9,
        img: "./assets/guides/lockscreen.png",
        cursor: { x: 13, y: 92 },
        zoom: { scale: 1.45, ox: 18, oy: 92 },
        callout: { x: 6, y: 86, w: 18, h: 10 },
        subtitle:
          "1. Sol alttaki 'Oturum İste' çubuğuna Okul Numaranızı ve Kütüphane Şifrenizi yazın.",
      },
      {
        duration: 7.3,
        img: "./assets/guides/lockscreen.png",
        cursor: { x: 26, y: 92 },
        zoom: { scale: 1.5, ox: 26, oy: 92 },
        callout: { x: 21, y: 86, w: 11, h: 10 },
        subtitle:
          "2. İhtiyacınıza göre 10 dk, 40 dk veya 80 dk süresini seçip 'Başlat' butonuna basın.",
      },
      {
        duration: 10.9,
        img: "./assets/guides/lockscreen.png",
        cursor: { x: 34, y: 92 },
        zoom: { scale: 1.35, ox: 34, oy: 90 },
        callout: { x: 30, y: 86, w: 10, h: 10 },
        subtitle:
          "3. Talebiniz nöbetçiye anında düşer. Onaylandığında bilgisayar açılır ve 50 MB Profil Kasanız otomatik yüklenir.",
      },
    ],
  },
  setup_password: {
    title: "6 Haneli Kodla Şifre Oluşturma",
    badge: "İlk Giriş / Şifre Unuttum",
    steps: [
      {
        duration: 10.0,
        img: "./assets/guides/lockscreen.png",
        cursor: { x: 43, y: 92 },
        zoom: { scale: 1.48, ox: 42, oy: 92 },
        callout: { x: 37, y: 86, w: 13, h: 10 },
        subtitle:
          "1. İlk kez giriyorsanız veya şifrenizi unuttuysanız nöbetçiden 15 dakika geçerli 6 haneli tek kullanımlık kurulum kodu isteyin.",
      },
      {
        duration: 12.5,
        img: "./assets/guides/lockscreen.png",
        cursor: { x: 44, y: 74 },
        zoom: { scale: 1.35, ox: 44, oy: 78 },
        callout: { x: 32, y: 58, w: 22, h: 30 },
        subtitle:
          "2. 'Şifre Oluştur' butonuna basıp Okul No, 6 haneli kod ve yeni şifrenizi girin. Şifrenizi kimse görmez; ardından doğrudan giriş yapabilirsiniz.",
      },
    ],
  },
  widget_help: {
    title: "Ek Süre, USB İzni & Yardım Talebi",
    badge: "Aktif Oturum",
    steps: [
      {
        duration: 10.5,
        img: "./assets/guides/miniwidget.png",
        cursor: { x: 24, y: 66 },
        zoom: { scale: 1.25, ox: 30, oy: 66 },
        callout: { x: 6, y: 54, w: 34, h: 22 },
        subtitle:
          "1. Süreniz azaldığında 'Süre İste' butonundan +10, +40 veya +80 dk ek süre isteyebilirsiniz; uygulamalarınız kapanmaz.",
      },
      {
        duration: 9.8,
        img: "./assets/guides/miniwidget.png",
        cursor: { x: 52, y: 66 },
        zoom: { scale: 1.25, ox: 52, oy: 66 },
        callout: { x: 38, y: 54, w: 28, h: 22 },
        subtitle:
          "2. Klavye/fare, internet veya ödev konusunda destek gerekirse 'Yardım' butonuyla nöbetçiye tek tıkla haber verebilirsiniz.",
      },
      {
        duration: 10.1,
        img: "./assets/guides/miniwidget.png",
        cursor: { x: 78, y: 66 },
        zoom: { scale: 1.25, ox: 76, oy: 66 },
        callout: { x: 65, y: 54, w: 30, h: 22 },
        subtitle:
          "3. USB bellekler güvenlik gereği salt okunurdur. Dosya kaydetmek için 'USB İzni' butonundan geçici yazma izni isteyin.",
      },
    ],
  },
  vault_guest: {
    title: "Profil Kasası (50 MB) & Misafir Modu",
    badge: "Güvenlik",
    steps: [
      {
        duration: 11.2,
        img: "./assets/guides/miniwidget.png",
        cursor: { x: 78, y: 38 },
        zoom: { scale: 1.25, ox: 70, oy: 38 },
        callout: { x: 8, y: 28, w: 84, h: 22 },
        subtitle:
          "1. Kendi şifrenizle giriş yaptığınızda Masaüstü ve Belgeleriniz oturum bitince Profil Kasanıza yedeklenir, başka PC'de otomatik geri gelir.",
      },
      {
        duration: 13.4,
        img: "./assets/guides/miniwidget.png",
        cursor: { x: 50, y: 42 },
        zoom: { scale: 1.22, ox: 50, oy: 42 },
        callout: { x: 8, y: 30, w: 84, h: 20 },
        subtitle:
          "2. Misafir oturumlarda kişisel Profil Kasası güvenlik gereği kapalıdır ve dosyalar yedeklenmez. Ayrıca son kullanım zamanınız şeffaflık için burada görünür.",
      },
    ],
  },
};

let studentVoiceAudio: HTMLAudioElement | null = null;
let studentVoiceDone = true;

function stopTTS() {
  studentVoiceDone = true;
  if (studentVoiceAudio) {
    try {
      studentVoiceAudio.onended = null;
      studentVoiceAudio.onerror = null;
      studentVoiceAudio.pause();
      studentVoiceAudio.currentTime = 0;
    } catch {
      // ignore
    }
    studentVoiceAudio = null;
  }
}

function playStudentVoice(guideId: StudentGuideId, stepIdx: number) {
  stopTTS();
  studentVoiceDone = false;
  try {
    const a = new Audio(`./assets/audio/${guideId}_${stepIdx}.mp3`);
    a.volume = 1.0;
    a.onended = () => {
      studentVoiceDone = true;
    };
    a.onerror = () => {
      studentVoiceDone = true;
    };
    studentVoiceAudio = a;
    a.play().catch(() => {
      studentVoiceDone = true;
    });
  } catch {
    studentVoiceDone = true;
  }
}

interface GuideVideoModalProps {
  guideId: StudentGuideId | null;
  onClose: () => void;
  compact?: boolean;
}

export function GuideVideoModal({ guideId, onClose, compact = false }: GuideVideoModalProps) {
  const guide = guideId ? STUDENT_GUIDES[guideId] : null;
  const [stepIdx, setStepIdx] = useState(0);
  const [playing, setPlaying] = useState(true);
  const [progress, setProgress] = useState(0);
  const [tts, setTts] = useState(false); // Muted by default
  const [durations, setDurations] = useState<Record<string, number>>({});
  const elapsedRef = useRef(0);

  useEffect(() => {
    fetch("./assets/audio/durations.json")
      .then((r) => (r.ok ? r.json() : {}))
      .then((d) => setDurations(d || {}))
      .catch(() => {});
  }, []);

  useEffect(() => {
    setStepIdx(0);
    setPlaying(true);
    setProgress(0);
    elapsedRef.current = 0;
    return () => stopTTS();
  }, [guideId]);

  useEffect(() => {
    if (!guide || !guideId) return;
    if (!tts) {
      stopTTS();
      return;
    }
    elapsedRef.current = 0;
    if (playing) {
      playStudentVoice(guideId, stepIdx);
    }
  }, [guide, guideId, stepIdx, tts]);

  useEffect(() => {
    if (!tts || !studentVoiceAudio) return;
    if (playing) {
      if (!studentVoiceDone) {
        studentVoiceAudio.play().catch(() => {});
      }
    } else {
      try {
        studentVoiceAudio.pause();
      } catch {
        // ignore
      }
    }
  }, [playing, tts]);

  useEffect(() => {
    if (!guide || !guideId || !playing) return;
    let raf = 0;
    let last = performance.now();
    const stepDur = (idx: number) => {
      const clip = durations[`${guideId}_${idx}`] || 0;
      const base = guide.steps[idx]?.duration || 8;
      return clip > 0 ? Math.max(base, clip + 1.4) : base;
    };
    const total = guide.steps.reduce((acc, _, i) => acc + stepDur(i), 0);

    const loop = (now: number) => {
      const dt = Math.min(0.25, (now - last) / 1000);
      last = now;
      elapsedRef.current += dt;
      const curDur = stepDur(stepIdx);
      const before = guide.steps.slice(0, stepIdx).reduce((acc, _, i) => acc + stepDur(i), 0);
      setProgress(Math.min(100, ((before + Math.min(elapsedRef.current, curDur)) / total) * 100));

      const audioStillSpeaking = tts && !studentVoiceDone;

      if (elapsedRef.current >= curDur && !audioStillSpeaking) {
        elapsedRef.current = 0;
        if (stepIdx < guide.steps.length - 1) {
          setStepIdx((i) => i + 1);
        } else {
          setPlaying(false);
          setProgress(100);
          return;
        }
      }
      raf = requestAnimationFrame(loop);
    };
    raf = requestAnimationFrame(loop);
    return () => cancelAnimationFrame(raf);
  }, [guide, guideId, playing, stepIdx, tts, durations]);

  if (!guide) return null;
  const step = guide.steps[stepIdx] || guide.steps[0];

  if (compact) {
    return (
      <div className="electron-no-drag space-y-2 pt-2 border-t border-white/15">
        <div className="flex items-center justify-between gap-2">
          <span className="text-[11px] font-bold text-cyan-300 truncate">{guide.title}</span>
          <div className="flex items-center gap-1">
            <button
              type="button"
              onClick={() => setTts((v) => !v)}
              className="rounded-full p-1 bg-white/10 hover:bg-white/20 text-white"
              title="Müziksiz Türkçe sesli anlatımı aç/kapat"
            >
              {tts ? <Volume2 className="size-3.5 text-cyan-300" /> : <VolumeX className="size-3.5" />}
            </button>
            <button
              type="button"
              onClick={() => {
                stopTTS();
                onClose();
              }}
              className="rounded-full p-1 bg-white/10 hover:bg-white/20 text-white"
              title="Rehberi kapat"
            >
              <X className="size-3.5" />
            </button>
          </div>
        </div>

        <div className="relative w-full aspect-video rounded-xl overflow-hidden bg-slate-950 border border-white/15">
          <img
            src={step.img}
            alt={guide.title}
            className="w-full h-full object-cover transition-transform duration-700 ease-out"
            style={{
              transformOrigin: `${step.zoom.ox}% ${step.zoom.oy}%`,
              transform: `scale(${step.zoom.scale})`,
            }}
          />
          <div
            className="absolute rounded-lg border-2 border-cyan-300 bg-cyan-400/15 transition-all duration-700 pointer-events-none"
            style={{
              left: `${step.callout.x}%`,
              top: `${step.callout.y}%`,
              width: `${step.callout.w}%`,
              height: `${step.callout.h}%`,
              boxShadow: "0 0 18px rgba(34,211,238,0.45)",
            }}
          />
          <div
            className="absolute w-3.5 h-3.5 -translate-x-1.5 -translate-y-1.5 rounded-full bg-cyan-300 ring-4 ring-cyan-400/40 animate-pulse transition-all duration-700 pointer-events-none"
            style={{ left: `${step.cursor.x}%`, top: `${step.cursor.y}%` }}
          />
        </div>

        <div className="rounded-xl bg-slate-950/85 border border-white/15 p-2 text-[11.5px] leading-snug text-white">
          <span className="inline-block mr-1.5 px-1.5 py-0.5 rounded bg-cyan-400 text-slate-950 font-extrabold text-[10px]">
            {stepIdx + 1}/{guide.steps.length}
          </span>
          {step.subtitle}
        </div>

        <div className="flex items-center gap-1.5">
          <button
            type="button"
            onClick={() => {
              if (!playing && progress >= 99) {
                setStepIdx(0);
                elapsedRef.current = 0;
              }
              setPlaying((v) => !v);
            }}
            className="rounded-lg px-2 py-1 text-[11px] font-semibold bg-white/10 hover:bg-white/20 text-white"
          >
            {playing ? "Duraklat" : "Oynat"}
          </button>
          <div className="flex-1 h-1.5 rounded-full bg-white/15 overflow-hidden">
            <div
              className="h-full bg-cyan-400 transition-all duration-150"
              style={{ width: `${progress}%` }}
            />
          </div>
          <button
            type="button"
            onClick={() => {
              elapsedRef.current = 0;
              setStepIdx((i) => (i + 1) % guide.steps.length);
              setPlaying(true);
            }}
            className="rounded-lg px-2 py-1 text-[11px] font-semibold bg-white/10 hover:bg-white/20 text-white"
          >
            Sonraki
          </button>
        </div>
      </div>
    );
  }

  return (
    <div
      className="fixed inset-0 z-50 flex items-center justify-center bg-black/70 backdrop-blur-md p-4"
      onClick={() => {
        stopTTS();
        onClose();
      }}
    >
      <div className="w-full max-w-3xl" onClick={(e) => e.stopPropagation()}>
        <GlassCard
          surface="clear"
          tintAmount="tinted"
          tintColor="#0b1320e0"
          className="rounded-[28px] p-5 text-white space-y-4 border border-white/20"
        >
          <div className="flex items-center justify-between gap-3">
            <div>
              <span className="inline-block rounded-full px-2.5 py-0.5 text-[10.5px] font-bold bg-cyan-400/20 text-cyan-200 border border-cyan-300/40">
                {guide.badge}
              </span>
              <h3 className="text-lg font-extrabold mt-1">{guide.title}</h3>
            </div>
            <div className="flex items-center gap-2">
              <GlassButton
                size="sm"
                className="text-white"
                icon={tts ? <Volume2 className="size-3.5" /> : <VolumeX className="size-3.5" />}
                iconPosition="start"
                onClick={() => setTts((v) => !v)}
              >
                {tts ? "Sesli (TR)" : "Sessiz"}
              </GlassButton>
              <GlassButton
                size="sm"
                className="text-white"
                icon={<X className="size-4" />}
                onClick={() => {
                  stopTTS();
                  onClose();
                }}
              >
                Kapat
              </GlassButton>
            </div>
          </div>

          <div className="relative w-full aspect-video rounded-2xl overflow-hidden bg-slate-950 border border-white/15">
            <img
              src={step.img}
              alt={guide.title}
              className="w-full h-full object-cover transition-transform duration-1000 ease-out"
              style={{
                transformOrigin: `${step.zoom.ox}% ${step.zoom.oy}%`,
                transform: `scale(${step.zoom.scale})`,
              }}
            />
            <div
              className="absolute rounded-xl border-2 border-cyan-300 bg-cyan-400/15 transition-all duration-700 pointer-events-none"
              style={{
                left: `${step.callout.x}%`,
                top: `${step.callout.y}%`,
                width: `${step.callout.w}%`,
                height: `${step.callout.h}%`,
                boxShadow: "0 0 28px rgba(34,211,238,0.45)",
              }}
            />
            <div
              className="absolute w-5 h-5 -translate-x-2 -translate-y-2 rounded-full bg-cyan-300 ring-8 ring-cyan-400/35 animate-pulse transition-all duration-700 pointer-events-none"
              style={{ left: `${step.cursor.x}%`, top: `${step.cursor.y}%` }}
            />
            <div className="absolute left-3 right-3 bottom-3 rounded-xl bg-slate-950/90 backdrop-blur-md border border-white/15 px-4 py-2.5 flex items-center gap-3">
              <span className="rounded-full px-2.5 py-0.5 text-xs font-extrabold bg-cyan-400 text-slate-950 shrink-0">
                {stepIdx + 1} / {guide.steps.length}
              </span>
              <span className="text-sm font-medium leading-snug">{step.subtitle}</span>
            </div>
          </div>

          <div className="flex items-center gap-2">
            <GlassButton
              size="sm"
              className="text-white"
              icon={playing ? <Pause className="size-3.5" /> : <Play className="size-3.5" />}
              iconPosition="start"
              onClick={() => {
                if (!playing && progress >= 99) {
                  setStepIdx(0);
                  elapsedRef.current = 0;
                }
                setPlaying((v) => !v);
              }}
            >
              {playing ? "Duraklat" : "Oynat"}
            </GlassButton>
            <GlassButton
              size="sm"
              className="text-white"
              icon={<ChevronLeft className="size-3.5" />}
              onClick={() => {
                elapsedRef.current = 0;
                setStepIdx((i) => Math.max(0, i - 1));
              }}
            />
            <div className="flex-1 h-2 rounded-full bg-white/15 overflow-hidden">
              <div
                className="h-full bg-gradient-to-r from-cyan-400 to-sky-300 transition-all duration-150"
                style={{ width: `${progress}%` }}
              />
            </div>
            <GlassButton
              size="sm"
              className="text-white"
              icon={<ChevronRight className="size-3.5" />}
              onClick={() => {
                elapsedRef.current = 0;
                setStepIdx((i) => Math.min(guide.steps.length - 1, i + 1));
              }}
            />
          </div>
        </GlassCard>
      </div>
    </div>
  );
}
