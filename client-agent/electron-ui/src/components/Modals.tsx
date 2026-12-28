import { useEffect, useRef, useState } from "react";
import { AlertTriangle, Bell, Eye, LogOut, Monitor, Power, RotateCcw, ShieldAlert, Volume2, VolumeX } from "lucide-react";
import {
  GlassActionButton,
  GlassButton,
  GlassCard,
  GlassSlideToConfirm,
} from "@/components/liquid-glass";
import {
  GlassDialog,
  GlassDialogClose,
  GlassDialogContent,
  GlassDialogDescription,
  GlassDialogFooter,
  GlassDialogIcon,
  GlassDialogTitle,
} from "@/components/liquid-glass/glass-dialog";
import { GlassInput } from "@/components/liquid-glass/glass-input";
import type { AnnounceMessage, TamperData, WatchBannerData } from "@/types";

/* 1. Acil Yönetici PIN & Acil Menü Modalı (Ctrl+Shift+Alt+F12) */
interface AdminPinDialogProps {
  open: boolean;
  onOpenChange: (open: boolean) => void;
  onVerifyPin: (pin: string) => Promise<boolean>;
  onAdminAction: (pin: string, action: "exit_kiosk" | "switch_admin" | "restart" | "shutdown") => void;
}

export function AdminPinDialog({
  open,
  onOpenChange,
  onVerifyPin,
  onAdminAction,
}: AdminPinDialogProps) {
  const [pin, setPin] = useState("");
  const [verifiedPin, setVerifiedPin] = useState("");
  const [error, setError] = useState("");

  const handleClose = (next: boolean) => {
    if (!next) {
      setPin("");
      setVerifiedPin("");
      setError("");
    }
    onOpenChange(next);
  };

  const handleVerify = async () => {
    const ok = await onVerifyPin(pin.trim());
    if (ok) {
      setVerifiedPin(pin.trim());
      setError("");
    } else {
      setError("Hatalı yönetici PIN kodu.");
      setPin("");
      throw new Error("Hatalı PIN");
    }
  };

  return (
    <GlassDialog open={open} onOpenChange={handleClose}>
      <GlassDialogContent className="text-neutral-900 dark:text-white">
        <GlassDialogIcon>
          <ShieldAlert className="text-sky-500" />
        </GlassDialogIcon>
        <GlassDialogTitle>
          {verifiedPin ? "Yönetici Acil Menüsü" : "Acil Yönetici Çıkışı"}
        </GlassDialogTitle>
        <GlassDialogDescription>
          {verifiedPin
            ? "Yapmak istediğiniz sistem işlemini seçin."
            : "Kilit ekranından çıkmak için yönetici PIN kodunu girin."}
        </GlassDialogDescription>

        {!verifiedPin ? (
          <div className="space-y-3 pt-1">
            <GlassInput
              type="password"
              placeholder="Yönetici PIN"
              value={pin}
              onChange={(e) => setPin(e.target.value)}
              onKeyDown={(e) => {
                if (e.key === "Enter") handleVerify().catch(() => {});
              }}
              className="w-full"
            />
            {error && <p className="text-xs font-semibold text-rose-500">{error}</p>}
            <GlassDialogFooter>
              <GlassDialogClose variant="quiet">İptal</GlassDialogClose>
              <GlassActionButton
                material="tinted"
                className="bg-sky-500 text-white"
                pendingLabel="Doğrulanıyor"
                successLabel="Onaylandı"
                errorLabel="Hatalı PIN"
                resetAfter={1200}
                onAction={handleVerify}
              >
                Doğrula
              </GlassActionButton>
            </GlassDialogFooter>
          </div>
        ) : (
          <div className="space-y-2.5 pt-1">
            {/* 3 independent GlassButtons so hovering/clicking one never highlights the others */}
            <GlassButton
              size="lg"
              material="tinted"
              className="w-full justify-start bg-sky-500 text-white"
              icon={<Monitor className="size-4" />}
              iconPosition="start"
              onClick={() => onAdminAction(verifiedPin, "exit_kiosk")}
            >
              Masaüstüne Geç (Kiosk&apos;tan Çık)
            </GlassButton>

            <GlassButton
              size="lg"
              material="clear"
              className="w-full justify-start"
              icon={<LogOut className="size-4" />}
              iconPosition="start"
              onClick={() => onAdminAction(verifiedPin, "switch_admin")}
            >
              Yönetici Hesabına Geç (Oturumu Kapat)
            </GlassButton>

            <GlassButton
              size="lg"
              material="clear"
              className="w-full justify-start"
              icon={<RotateCcw className="size-4" />}
              iconPosition="start"
              onClick={() => onAdminAction(verifiedPin, "restart")}
            >
              Bilgisayarı Yeniden Başlat
            </GlassButton>

            <div className="pt-1">
              <GlassSlideToConfirm
                size="md"
                icon={<Power className="size-4" />}
                fillClassName="bg-rose-600 text-white"
                pendingLabel="Kapatılıyor"
                successLabel="Kapatılıyor"
                onConfirm={() => onAdminAction(verifiedPin, "shutdown")}
              >
                Bilgisayarı Kapatmak İçin Kaydır
              </GlassSlideToConfirm>
            </div>

            <GlassDialogFooter>
              <GlassDialogClose variant="quiet">İptal</GlassDialogClose>
            </GlassDialogFooter>
          </div>
        )}
      </GlassDialogContent>
    </GlassDialog>
  );
}

/* 2. Nöbetçi Duyurusu / Süre Uyarısı Modalı (show_message) */
interface AnnounceDialogProps {
  message: AnnounceMessage | null;
  onClose: () => void;
}

export function AnnounceDialog({ message, onClose }: AnnounceDialogProps) {
  const accent =
    message?.level === "urgent"
      ? "text-rose-500"
      : message?.level === "warning"
      ? "text-amber-500"
      : "text-sky-500";

  return (
    <GlassDialog alert open={Boolean(message)} onOpenChange={(o) => !o && onClose()}>
      <GlassDialogContent>
        <GlassDialogIcon>
          <Bell className={accent} />
        </GlassDialogIcon>
        <GlassDialogTitle>{message?.title || "Kütüphane Duyurusu"}</GlassDialogTitle>
        <GlassDialogDescription>{message?.body || ""}</GlassDialogDescription>
        <GlassDialogFooter>
          <GlassDialogClose variant="solid" onClick={onClose}>
            Tamam
          </GlassDialogClose>
        </GlassDialogFooter>
      </GlassDialogContent>
    </GlassDialog>
  );
}

/* 3. Anti-Tamper Tam Ekran Güvenlik Overlay'i (Zararsız Retro "You Are An Idiot" Bouncing Smiley + Chiptune) */
const EVENT_LABELS: Record<string, string> = {
  tamper_tool: "YETKİSİZ SİSTEM ARACI",
  banned_app: "YASAKLI UYGULAMA",
  clock_tamper: "SİSTEM SAATİ HİLESİ",
  registry_tamper: "KAYIT DEFTERİ MÜDAHALESİ",
  focus_tamper: "KİLİT EKRANI ATLATMA",
  usb_exec: "USB .EXE ÇALIŞTIRMA",
  watchdog_restart: "KİOSK SÜRECİ SONLANDIRMA",
};

const MAX_BOUNCERS = 8; // Strictly bounded -> zero RAM leak, 60 FPS GPU translate3d

interface Bouncer {
  id: number;
  x: number;
  y: number;
  vx: number;
  vy: number;
  title: string;
}

const BOUNCER_TITLES = [
  "YAKALANDIN!",
  "NANEYİ YEDİN!",
  "İŞİN YAŞ!",
  "NÖBETÇİ GÖRDÜ!",
  "KAMERA KAYITTA!",
  "KAÇIŞ YOK!",
  "SİSTEM KİLİTLİ!",
  "AKSU MTAL GUARD",
];

function RetroSmiley({ inverted }: { inverted: boolean }) {
  const stroke = inverted ? "#ffffff" : "#000000";
  const fill = inverted ? "#000000" : "#ffffff";
  return (
    <svg viewBox="0 0 64 64" className="w-11 h-11 shrink-0" aria-hidden>
      <circle cx="32" cy="32" r="28" fill={fill} stroke={stroke} strokeWidth="4.5" />
      <circle cx="22" cy="24" r="4" fill={stroke} />
      <circle cx="42" cy="24" r="4" fill={stroke} />
      <path d="M18 38 Q32 52 46 38" fill="none" stroke={stroke} strokeWidth="4.5" strokeLinecap="round" />
    </svg>
  );
}

interface TamperOverlayProps {
  tamper: TamperData;
  onVerifyPin: (pin: string) => Promise<boolean>;
}

export function TamperOverlay({ tamper, onVerifyPin }: TamperOverlayProps) {
  const [pin, setPin] = useState("");
  const [err, setErr] = useState("");
  const [strobe, setStrobe] = useState(false);
  const [muted, setMuted] = useState(false);
  const [bouncers, setBouncers] = useState<Bouncer[]>([
    { id: 1, x: 40, y: 40, vx: 4.2, vy: 3.6, title: BOUNCER_TITLES[0] },
    { id: 2, x: 640, y: 120, vx: -3.8, vy: 4.4, title: BOUNCER_TITLES[1] },
  ]);

  const cardRefs = useRef<Map<number, HTMLDivElement>>(new Map());
  const stateRef = useRef<Bouncer[]>(bouncers);
  const mutedRef = useRef(false);
  mutedRef.current = muted;

  const headline = tamper.student_name
    ? `${tamper.student_name} — YAKALANDIN!`
    : "YAKALANDIN!";
  const eventBadge = EVENT_LABELS[tamper.event || ""] || "GÜVENLİK İHLALİ";

  // Classic black/white strobe tick (420ms — lively retro rhythm, not hazardous)
  useEffect(() => {
    const id = setInterval(() => setStrobe((s) => !s), 420);
    return () => clearInterval(id);
  }, []);

  // Spawn up to MAX_BOUNCERS harmless bouncing smiley mini-windows
  useEffect(() => {
    const id = setInterval(() => {
      if (stateRef.current.length >= MAX_BOUNCERS) return;
      const nextId = stateRef.current.length + 1;
      const w = window.innerWidth || 1280;
      const h = window.innerHeight || 720;
      const item: Bouncer = {
        id: nextId,
        x: Math.max(16, Math.random() * (w - 280)),
        y: Math.max(16, Math.random() * (h - 160)),
        vx: (Math.random() < 0.5 ? -1 : 1) * (3.2 + Math.random() * 2.6),
        vy: (Math.random() < 0.5 ? -1 : 1) * (3.0 + Math.random() * 2.4),
        title: BOUNCER_TITLES[(nextId - 1) % BOUNCER_TITLES.length],
      };
      stateRef.current = [...stateRef.current, item];
      setBouncers([...stateRef.current]);
    }, 950);
    return () => clearInterval(id);
  }, []);

  // Smooth 60 FPS GPU bounce animation loop (mutates CSS transform directly -> zero React re-renders)
  useEffect(() => {
    let raf = 0;
    const CARD_W = 248;
    const CARD_H = 128;

    const step = () => {
      const maxX = Math.max(20, window.innerWidth - CARD_W);
      const maxY = Math.max(20, window.innerHeight - CARD_H);
      for (const b of stateRef.current) {
        b.x += b.vx;
        b.y += b.vy;
        if (b.x <= 0) { b.x = 0; b.vx = Math.abs(b.vx); }
        else if (b.x >= maxX) { b.x = maxX; b.vx = -Math.abs(b.vx); }
        if (b.y <= 0) { b.y = 0; b.vy = Math.abs(b.vy); }
        else if (b.y >= maxY) { b.y = maxY; b.vy = -Math.abs(b.vy); }
        const el = cardRefs.current.get(b.id);
        if (el) {
          el.style.transform = `translate3d(${Math.round(b.x)}px, ${Math.round(b.y)}px, 0)`;
        }
      }
      raf = requestAnimationFrame(step);
    };
    raf = requestAnimationFrame(step);
    return () => cancelAnimationFrame(raf);
  }, []);

  // Real classic audio clip (./assets/tamper.mp3), looping cleanly with mute & instant stop on unmount
  const audioRef = useRef<HTMLAudioElement | null>(null);

  useEffect(() => {
    const audio = new Audio("./assets/tamper.mp3");
    audio.loop = true;
    audio.volume = 0.45;
    audio.muted = mutedRef.current;
    audioRef.current = audio;

    const tryPlay = () => {
      if (!audioRef.current) return;
      audioRef.current.play().catch(() => {});
    };

    tryPlay();
    window.addEventListener("pointerdown", tryPlay);
    window.addEventListener("keydown", tryPlay);

    return () => {
      window.removeEventListener("pointerdown", tryPlay);
      window.removeEventListener("keydown", tryPlay);
      audio.pause();
      audio.currentTime = 0;
      audioRef.current = null;
    };
  }, []);

  useEffect(() => {
    if (audioRef.current) {
      audioRef.current.muted = muted;
      if (!muted) {
        audioRef.current.play().catch(() => {});
      }
    }
  }, [muted]);

  const handleUnlock = async () => {
    const ok = await onVerifyPin(pin.trim());
    if (!ok) {
      setErr("Hatalı yönetici PIN kodu.");
      setPin("");
      throw new Error("Hatalı PIN");
    }
  };

  return (
    <div
      className="fixed inset-0 z-50 overflow-hidden select-none transition-colors duration-150"
      style={{ backgroundColor: strobe ? "#180308" : "#060608" }}
    >
      {/* Harmless Bounded Bouncing Retro Smiley Mini-Windows (max 8) */}
      <div className="absolute inset-0 pointer-events-none z-10">
        {bouncers.map((b, i) => {
          const inv = (i % 2 === 0) ? strobe : !strobe;
          return (
            <div
              key={b.id}
              ref={(el) => {
                if (el) cardRefs.current.set(b.id, el);
                else cardRefs.current.delete(b.id);
              }}
              style={{
                transform: `translate3d(${Math.round(b.x)}px, ${Math.round(b.y)}px, 0)`,
                backgroundColor: inv ? "#09090b" : "#f8fafc",
                color: inv ? "#ffffff" : "#09090b",
                borderColor: inv ? "#f43f5e" : "#09090b",
              }}
              className="absolute top-0 left-0 w-[248px] rounded-2xl border-2 shadow-2xl overflow-hidden will-change-transform"
            >
              <div
                className="px-3 py-1 text-[11px] font-black tracking-wider flex items-center justify-between"
                style={{
                  backgroundColor: inv ? "#f43f5e" : "#09090b",
                  color: "#ffffff",
                }}
              >
                <span>{b.title}</span>
                <span>×</span>
              </div>
              <div className="p-3 flex flex-col items-center gap-1.5">
                <div className="flex items-center justify-center gap-2">
                  <RetroSmiley inverted={inv} />
                  <RetroSmiley inverted={inv} />
                  <RetroSmiley inverted={inv} />
                </div>
                <div className="text-xs font-black tracking-widest uppercase">
                  SEN NANEYİ YEDİN ☺
                </div>
              </div>
            </div>
          );
        })}
      </div>

      {/* Center Always-Accessible Liquid Glass PIN Unlock Card */}
      <div className="relative z-30 w-full h-full flex items-center justify-center p-6">
        <div className="rounded-[32px] max-w-xl w-full p-7 text-center space-y-4 text-white bg-black/78 border-2 border-rose-500/70 backdrop-blur-2xl shadow-[0_0_90px_rgba(244,63,94,0.45)]">
          <div className="flex items-center justify-between">
            <span className="rounded-full px-3 py-1 text-[11px] font-extrabold tracking-widest uppercase bg-rose-600 text-white">
              {eventBadge}
            </span>
            <button
              type="button"
              onClick={() => setMuted((m) => !m)}
              className="inline-flex items-center gap-1.5 rounded-full px-3 py-1 text-xs font-bold bg-white/10 hover:bg-white/20 text-white cursor-pointer"
              title={muted ? "Sesi Aç" : "Sesi Kapat"}
            >
              {muted ? <VolumeX className="size-3.5" /> : <Volume2 className="size-3.5" />}
              {muted ? "Sessiz" : "Ses Açık"}
            </button>
          </div>

          <div className="flex items-center justify-center gap-3 pt-1">
            <RetroSmiley inverted={strobe} />
            <AlertTriangle className="size-11 text-rose-400" />
            <RetroSmiley inverted={!strobe} />
          </div>

          <h1 className="text-4xl font-black tracking-tight text-rose-400">
            {headline}
          </h1>
          <p className="text-lg font-extrabold text-white">
            Sen naneyi yedin, işin yaş! Nöbetçiye kanıt ekran görüntüsüyle bildirim gitti.
          </p>
          <p className="text-xs text-rose-100/85">
            {tamper.detail ||
              "Kütüphane istemcisine yetkisiz müdahale tespit edildi ve kayıt altına alındı."}
          </p>

          <div className="flex flex-wrap items-center justify-center gap-3 pt-2">
            <GlassInput
              type="password"
              placeholder="Yönetici PIN"
              value={pin}
              onChange={(e) => setPin(e.target.value)}
              onKeyDown={(e) => {
                if (e.key === "Enter") handleUnlock().catch(() => {});
              }}
              className="w-48"
            />
            <GlassActionButton
              material="tinted"
              className="bg-cyan-400 text-slate-950"
              pendingLabel="Kontrol"
              successLabel="Açıldı"
              errorLabel="Hatalı PIN"
              resetAfter={1500}
              onAction={handleUnlock}
            >
              Kilidi Kapat
            </GlassActionButton>
          </div>
          {err && <p className="text-xs font-semibold text-amber-300">{err}</p>}
        </div>
      </div>
    </div>
  );
}

/* 4. Canlı Ekran İzleme Uyarı Banner'ı (Click-Through Top-Center Window) */
export function WatchBanner({ data }: { data: WatchBannerData }) {
  return (
    <div className="w-full h-full flex items-center justify-center p-2">
      <GlassCard
        surface="frosted"
        tintColor="#2a1c08d8"
        className="rounded-full px-6 py-3 flex items-center gap-3.5 text-white border border-amber-400/50"
      >
        <span className="rounded-full px-3 py-1 text-[10px] font-extrabold tracking-wider uppercase bg-amber-400 text-neutral-950 whitespace-nowrap">
          Canlı İzleme
        </span>
        <Eye className="size-5 text-amber-300 shrink-0" />
        <div className="leading-tight">
          <div className="text-sm font-extrabold tracking-wide text-amber-300">
            {data.banner_text || "EKRANINIZ NÖBETÇİ TARAFINDAN İZLENİYOR"}
          </div>
          <div className="text-xs text-white/85">
            İzleyen: <strong>{data.operator || "Nöbetçi"}</strong> — Şeffaf canlı izleme aktif.
          </div>
        </div>
      </GlassCard>
    </div>
  );
}
