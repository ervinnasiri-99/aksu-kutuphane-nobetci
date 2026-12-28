import { memo, useEffect, useRef, useState } from "react";
import { Bell, Clock, HelpCircle, KeyRound, ShieldCheck } from "lucide-react";
import {
  GlassActionButton,
  GlassButton,
  GlassCard,
  GlassTabs,
} from "@/components/liquid-glass";
import { GlassInput } from "@/components/liquid-glass/glass-input";
import {
  GlassPopover,
  GlassPopoverContent,
  GlassPopoverTrigger,
} from "@/components/liquid-glass/glass-popover";
import { GuideVideoModal, type StudentGuideId } from "@/components/GuideVideoModal";
import { LiquidGlassClock } from "@/components/LiquidGlassClock";
import type { AgentState, BellSchedule, BellSlot, SchoolNewsItem, WallpaperKey } from "@/types";

const THEME_CONFIG: Record<
  WallpaperKey,
  {
    bg: string;
    fg: string;
    clockFill: string;
    clockStroke: string;
    clockShadow: string;
    dateColor: string;
    accentText: string;
    accentBtnClass: string;
    pillClass: string;
    clockTop: string;
    clockLeft: string;
    clockSize: string;
    dateTop: string;
    glassTint: string;
    infoCardTint: string;
  }
> = {
  twilight: {
    bg: "./assets/f4_twilight_bg.jpg",
    fg: "./assets/f4_twilight_fg.png",
    /* Refined ultra-clean translucent tinted glass (no garish specular glow) */
    clockFill:
      "linear-gradient(180deg, rgba(255,238,214,0.28) 0%, rgba(255,204,148,0.16) 55%, rgba(235,168,108,0.08) 100%)",
    clockStroke: "1.6px rgba(255, 240, 218, 0.58)",
    clockShadow: "drop-shadow(0 8px 24px rgba(18,12,8,0.20))",
    dateColor: "rgba(255,238,214,0.90)",
    accentText: "#ffd18c",
    accentBtnClass: "bg-amber-400 text-neutral-950",
    pillClass: "bg-amber-400/20 text-amber-200 border border-amber-300/40",
    clockTop: "16%",
    clockLeft: "50%",
    clockSize: "clamp(135px, 21vw, 295px)",
    dateTop: "11.5%",
    glassTint: "#281c1440",
    infoCardTint: "#160f0aa8",
  },
  day: {
    bg: "./assets/f4_day_bg.jpg",
    fg: "./assets/f4_day_fg.png",
    clockFill:
      "linear-gradient(180deg, rgba(24,48,82,0.34) 0%, rgba(48,84,128,0.20) 58%, rgba(86,128,176,0.10) 100%)",
    clockStroke: "1.6px rgba(236, 246, 255, 0.72)",
    clockShadow: "drop-shadow(0 6px 20px rgba(14,28,48,0.22))",
    dateColor: "rgba(24,42,68,0.90)",
    accentText: "#bae6fd",
    accentBtnClass: "bg-sky-400 text-slate-950",
    pillClass: "bg-sky-400/20 text-sky-100 border border-sky-300/40",
    clockTop: "15%",
    clockLeft: "55%",
    clockSize: "clamp(140px, 22.5vw, 310px)",
    dateTop: "10.5%",
    glassTint: "#10203244",
    infoCardTint: "#0b1626ac",
  },
};

function fmtCountdown(sec: number): string {
  const s = Math.max(0, Math.floor(sec));
  const h = String(Math.floor(s / 3600)).padStart(2, "0");
  const m = String(Math.floor((s % 3600) / 60)).padStart(2, "0");
  const r = String(s % 60).padStart(2, "0");
  return `${h}:${m}:${r}`;
}

/* DepthClock moved to dedicated real optical SDF LiquidGlassClock.tsx */

/* 2. Isolated Uncontrolled Session Dock — ZERO React re-renders while typing! */
const SessionDock = memo(function SessionDock({
  wallpaper,
  online,
  denied,
  feedback,
  onRequestSession,
  onSetupPassword,
  onOpenGuide,
}: {
  wallpaper: WallpaperKey;
  online: boolean;
  denied: boolean;
  feedback: string;
  onRequestSession: (studentNo: string, password: string, minutes: number) => Promise<void>;
  onSetupPassword: (studentNo: string, setupCode: string, newPassword: string) => Promise<void>;
  onOpenGuide: (id: StudentGuideId) => void;
}) {
  const theme = THEME_CONFIG[wallpaper];
  const noRef = useRef<HTMLInputElement>(null);
  const pwRef = useRef<HTMLInputElement>(null);
  const setupNoRef = useRef<HTMLInputElement>(null);
  const setupCodeRef = useRef<HTMLInputElement>(null);
  const setupPwRef = useRef<HTMLInputElement>(null);
  const [duration, setDuration] = useState<"10" | "40" | "80">("40");

  const handleSubmit = async () => {
    const sNo = (noRef.current?.value || "").trim();
    const sPw = (pwRef.current?.value || "").trim();
    if (!sNo || !sPw) {
      throw new Error("Okul numarası ve şifre gerekli.");
    }
    await onRequestSession(sNo, sPw, Number(duration));
    if (noRef.current) noRef.current.value = "";
    if (pwRef.current) pwRef.current.value = "";
  };

  const handleSetupSubmit = async () => {
    const sNo = (setupNoRef.current?.value || "").trim();
    const sCode = (setupCodeRef.current?.value || "").trim();
    const sNewPw = (setupPwRef.current?.value || "").trim();
    if (!sNo || !sCode || sNewPw.length < 4) {
      throw new Error("Okul no, 6 haneli kod ve en az 4 karakterli şifre gerekli.");
    }
    await onSetupPassword(sNo, sCode, sNewPw);
    if (setupNoRef.current) setupNoRef.current.value = "";
    if (setupCodeRef.current) setupCodeRef.current.value = "";
    if (setupPwRef.current) setupPwRef.current.value = "";
  };

  return (
    <GlassCard
      surface="clear"
      tintAmount="clear"
      tintColor={theme.glassTint}
      className="rounded-[28px] px-4 py-2.5 flex flex-wrap items-center gap-2.5 text-white max-w-full"
    >
      <span className="text-xs font-bold pr-1 whitespace-nowrap">Oturum İste</span>

      <GlassInput
        ref={noRef}
        size="sm"
        clearable={false}
        placeholder="Okul No"
        className="w-28"
      />

      <GlassInput
        ref={pwRef}
        size="sm"
        clearable={false}
        type="password"
        placeholder="Şifre"
        onKeyDown={(e) => {
          if (e.key === "Enter") handleSubmit().catch(() => {});
        }}
        className="w-32"
      />

      <GlassTabs
        aria-label="Oturum süresi"
        size="sm"
        value={duration}
        onValueChange={(v) => setDuration(v as "10" | "40" | "80")}
        options={[
          { value: "10", label: "10 dk" },
          { value: "40", label: "40 dk" },
          { value: "80", label: "80 dk" },
        ]}
      />

      {/* No px-* or min-w-* override so GlassActionButton's internal droplet spacing stays intact! */}
      <GlassActionButton
        material="tinted"
        size="md"
        className={theme.accentBtnClass}
        pendingLabel="Gönderiliyor"
        successLabel="İletildi"
        errorLabel="Eksik Bilgi"
        resetAfter={2500}
        disabled={!online || denied}
        onAction={handleSubmit}
      >
        Başlat
      </GlassActionButton>

      <GlassPopover from="top">
        <GlassPopoverTrigger
          aria-label="Şifre oluştur veya sıfırla"
          className="!h-9 !px-3 text-white text-xs font-semibold gap-1.5"
          title="İlk kez giriyorsan veya şifreni unuttuysan nöbetçiden 6 haneli kod alıp buradan kendi şifreni belirle"
        >
          <KeyRound className="size-3.5" />
          <span>Şifre Oluştur</span>
        </GlassPopoverTrigger>
        <GlassPopoverContent over="edge" side="top" className="w-72 space-y-2.5 text-xs text-white">
          <div className="flex items-center justify-between gap-2">
            <div className="font-bold text-sm">Kendi Şifreni Belirle</div>
            <button
              type="button"
              onClick={() => onOpenGuide("setup_password")}
              className="text-[11px] font-semibold text-cyan-300 hover:underline"
            >
              ? Nasıl Yapılır
            </button>
          </div>
          <p className="text-[11.5px] text-white/80 leading-relaxed">
            İlk kez giriyorsan veya şifreni unuttuysan nöbetçiden{" "}
            <strong>6 haneli tek kullanımlık kurulum kodu</strong> al. Şifreni yalnızca
            sen bilirsin; Profil Kasan sadece kendi şifrenle açılır.
          </p>
          <GlassInput
            ref={setupNoRef}
            size="sm"
            clearable={false}
            placeholder="Okul No"
            className="w-full"
          />
          <GlassInput
            ref={setupCodeRef}
            size="sm"
            clearable={false}
            placeholder="6 Haneli Kurulum Kodu"
            className="w-full"
          />
          <GlassInput
            ref={setupPwRef}
            size="sm"
            clearable={false}
            type="password"
            placeholder="Yeni Şifre (en az 4 karakter)"
            className="w-full"
          />
          <div className="flex justify-end pt-1">
            <GlassActionButton
              material="tinted"
              size="sm"
              className={theme.accentBtnClass}
              pendingLabel="Kaydediliyor"
              successLabel="Oluşturuldu"
              errorLabel="Hatalı Bilgi"
              resetAfter={2500}
              disabled={!online || denied}
              onAction={handleSetupSubmit}
            >
              Şifreyi Kaydet
            </GlassActionButton>
          </div>
        </GlassPopoverContent>
      </GlassPopover>

      <GlassButton
        size="sm"
        className="text-white"
        icon={<HelpCircle className="size-3.5" />}
        iconPosition="start"
        onClick={() => onOpenGuide("lock_login")}
        title="Kilit ekranından nasıl oturum istenir? (Müziksiz, altyazılı rehber)"
      >
        Nasıl Girilir?
      </GlassButton>

      {feedback && (
        <span
          className="text-xs font-semibold pl-1 max-w-xs truncate"
          style={{ color: theme.accentText }}
        >
          {feedback}
        </span>
      )}
    </GlassCard>
  );
});

function computeNextBell(schedule: BellSchedule): string {
  if (!schedule) return "";
  const now = new Date();
  const params = new URLSearchParams(window.location.search);
  const simDay = params.get("day");
  const simTime = params.get("time");
  const day = simDay !== null && /^[0-6]$/.test(simDay) ? Number(simDay) : now.getDay();
  if (day === 0 || day === 6) return "Hafta sonu";
  const slots: BellSlot[] = Array.isArray(schedule)
    ? schedule
    : day === 5
    ? schedule.friday || schedule.weekdays || []
    : day === 1 || day === 2
    ? schedule.mon_tue || schedule.weekdays || []
    : schedule.weekdays || [];
  if (!slots.length) return "";
  let curMins = now.getHours() * 60 + now.getMinutes();
  if (simTime && /^\d{1,2}:\d{2}$/.test(simTime)) {
    const [sh, sm] = simTime.split(":").map(Number);
    curMins = sh * 60 + sm;
  }
  for (const slot of slots) {
    const [hh, mm] = String(slot.time || "").split(":").map(Number);
    if (!Number.isFinite(hh) || !Number.isFinite(mm)) continue;
    const slotMins = hh * 60 + mm;
    if (slotMins > curMins) {
      const diff = slotMins - curMins;
      if (diff <= 180) {
        return `${slot.label} • ${diff} dk`;
      }
      return `${slot.label} (${slot.time})`;
    }
  }
  return "Ders saatleri tamamlandı";
}

const BellCountdownPill = memo(function BellCountdownPill({
  schedule,
  pillClass,
}: {
  schedule: BellSchedule;
  pillClass: string;
}) {
  const [text, setText] = useState(() => computeNextBell(schedule));
  useEffect(() => {
    setText(computeNextBell(schedule));
    const id = setInterval(() => setText(computeNextBell(schedule)), 30_000);
    return () => clearInterval(id);
  }, [schedule]);
  if (!text) return null;
  return (
    <span className={`inline-flex items-center gap-1.5 rounded-full px-3 py-1 text-[11px] font-bold ${pillClass}`}>
      <Bell className="size-3" />
      {text}
    </span>
  );
});

/* 3. Isolated Memoized Right-Bottom Liquid Glass Tips, Announcements & Rules Card */
const InfoCard = memo(function InfoCard({
  wallpaper,
  rules,
  announcement,
  news,
}: {
  wallpaper: WallpaperKey;
  rules: string[];
  announcement: string;
  news: SchoolNewsItem[];
}) {
  const theme = THEME_CONFIG[wallpaper];
  const [infoTab, setInfoTab] = useState<"tips" | "news" | "rules">(
    announcement || news.length ? "news" : "tips"
  );

  return (
    <GlassCard
      surface="clear"
      tintAmount="tinted"
      tintColor={theme.infoCardTint}
      className="rounded-[28px] p-5 w-full lg:w-[430px] space-y-3 text-white"
    >
      <div className="flex items-center justify-between gap-2">
        <GlassTabs
          aria-label="Bilgi sekmesi"
          size="sm"
          value={infoTab}
          onValueChange={(v) => setInfoTab(v as "tips" | "news" | "rules")}
          options={[
            { value: "tips", label: "İpuçları" },
            { value: "news", label: "Duyurular" },
            { value: "rules", label: "Kurallar" },
          ]}
        />
        <span
          className={`rounded-full px-3 py-1 text-[10.5px] font-bold tracking-wider uppercase whitespace-nowrap ${theme.pillClass}`}
        >
          F-4E • 68-0351
        </span>
      </div>

      {infoTab === "news" ? (
        <div className="space-y-2 text-[13px] text-white leading-relaxed drop-shadow-sm">
          {announcement && (
            <div className="rounded-xl bg-white/10 border border-white/20 px-3 py-2 text-xs font-semibold">
              <span style={{ color: theme.accentText }}>Duyuru: </span>
              {announcement}
            </div>
          )}
          {news.length ? (
            news.slice(0, 4).map((item, idx) => (
              <div key={idx} className="flex items-start justify-between gap-2">
                <div className="flex items-start gap-2 min-w-0">
                  <span style={{ color: theme.accentText }}>▸</span>
                  <span className="truncate">{item.title}</span>
                </div>
                {item.date && (
                  <span className="text-[11px] text-white/65 shrink-0">{item.date}</span>
                )}
              </div>
            ))
          ) : !announcement ? (
            <div className="text-xs text-white/75">
              Aksu Uçak Bakım Teknolojileri MTAL duyuruları otomatik olarak buradan
              gösterilir.
            </div>
          ) : null}
        </div>
      ) : infoTab === "tips" ? (
        <div className="space-y-2.5 text-[13px] text-white leading-relaxed drop-shadow-sm">
          <div className="flex items-start gap-2.5">
            <span style={{ color: theme.accentText }}>✦</span>
            <span>
              <strong>Profil Kasası (50 MB • Şifre Korumalı):</strong> Masaüstü ve
              Belgeleriniz yalnızca kendi şifrenizle girişte açılır; misafir oturumlarda
              kasa güvenlik gereği kapalıdır.
            </span>
          </div>
          <div className="flex items-start gap-2.5">
            <span style={{ color: theme.accentText }}>✦</span>
            <span>
              <strong>İlk Giriş / Şifre Unuttum:</strong> Nöbetçiden 6 haneli tek
              kullanımlık kod alıp <em>Şifre Oluştur</em> butonundan kendi şifrenizi
              belirleyebilirsiniz.
            </span>
          </div>
          <div className="flex items-start gap-2.5">
            <span style={{ color: theme.accentText }}>✦</span>
            <span>
              <strong>USB &amp; Ek Süre:</strong> Bellekler salt okunurdur; yazma izni ve
              ek süre için oturum açıkken sağ üst panelden talep gönderin.
            </span>
          </div>
        </div>
      ) : (
        <div className="space-y-2.5 text-[13px] text-white leading-relaxed drop-shadow-sm">
          {(rules.length
            ? rules
            : [
                "Bilgisayarlar yalnızca ders, araştırma ve ödev amaçlı kullanılır.",
                "Kilit ekranına müdahalede nöbetçiye otomatik alarm gider.",
                "Yalnızca MEB / FATİH ağına izin verilir.",
              ]
          )
            .slice(0, 4)
            .map((rule, idx) => (
              <div key={idx} className="flex items-start gap-2.5">
                <span className="font-bold" style={{ color: theme.accentText }}>
                  {String(idx + 1).padStart(2, "0")}
                </span>
                <span>{rule}</span>
              </div>
            ))}
        </div>
      )}
    </GlassCard>
  );
});

interface LockScreenProps {
  state: AgentState;
  wallpaper: WallpaperKey;
  onRequestSession: (studentNo: string, password: string, minutes: number) => Promise<void>;
  onSetupPassword: (studentNo: string, setupCode: string, newPassword: string) => Promise<void>;
  onOpenAdminPin: () => void;
}

export function LockScreen({
  state,
  wallpaper,
  onRequestSession,
  onSetupPassword,
  onOpenAdminPin,
}: LockScreenProps) {
  const theme = THEME_CONFIG[wallpaper];
  const [activeGuide, setActiveGuide] = useState<StudentGuideId | null>(null);
  const statusText = state.denied
    ? "Erişim Reddedildi"
    : state.mode === "demo"
    ? "Demo"
    : state.online
    ? "Çevrimiçi"
    : "Bağlanıyor…";

  return (
    <div className="relative w-screen h-screen overflow-hidden bg-[#0b0e11]">
      {/* Layer 1: Background F-4 Photo */}
      <img
        src={theme.bg}
        alt="F-4 Phantom"
        className="absolute inset-0 w-full h-full object-cover object-bottom pointer-events-none select-none z-[1]"
      />

      {/* Layer 2: Real SDF Optical Refraction Liquid Glass Clock */}
      <LiquidGlassClock wallpaper={wallpaper} />

      {/* Layer 3: Sky-Masked Foreground F-4 Phantom & Hangars */}
      <img
        src={theme.fg}
        alt="F-4 Foreground"
        className="absolute inset-0 w-full h-full object-cover object-bottom pointer-events-none select-none z-[3]"
      />
      <div
        className="absolute inset-0 pointer-events-none z-[3]"
        style={{
          background:
            "linear-gradient(180deg, rgba(8,12,18,0.20) 0%, transparent 18%, transparent 76%, rgba(6,10,16,0.52) 100%)",
        }}
      />

      {/* Layer 4: Real Liquid Glass HUD (All children isolated with React.memo) */}
      <div className="relative z-[4] w-full h-full p-5 md:p-7 flex flex-col justify-between">
        {/* TOP ROW */}
        <div className="flex items-start justify-between gap-4">
          <GlassCard
            surface="clear"
            tintAmount="clear"
            tintColor={theme.glassTint}
            className="rounded-[24px] px-4 py-2.5 flex items-center gap-3 text-white"
          >
            <img
              src="./assets/aksu-logo.png"
              alt="Aksu MTAL"
              className="w-10 h-10 object-contain drop-shadow"
            />
            <div className="leading-tight pr-1">
              <div
                className="text-[10px] font-bold tracking-[0.15em] uppercase"
                style={{ color: theme.accentText }}
              >
                Aksu Uçak Bakım Teknolojileri MTAL
              </div>
              <div className="flex items-center gap-2 mt-0.5 flex-wrap">
                <span className="text-white font-extrabold text-base tracking-wide">
                  {state.pc_id}
                </span>
                <span
                  className={`rounded-full px-2.5 py-0.5 text-[10px] font-bold tracking-wider uppercase ${theme.pillClass}`}
                >
                  Kütüphane
                </span>
                <BellCountdownPill schedule={state.bell_schedule} pillClass={theme.pillClass} />
              </div>
            </div>
          </GlassCard>

          <div className="flex items-center gap-2.5">
            <GlassCard
              surface="clear"
              tintAmount="clear"
              tintColor={theme.glassTint}
              className="rounded-full h-10 px-4 flex items-center gap-2 text-xs font-semibold text-white"
            >
              <span
                className="w-2 h-2 rounded-full"
                style={{
                  background: state.denied ? "#f87171" : state.online ? "#4ade80" : "#fbbf24",
                  boxShadow: state.online ? "0 0 8px #4ade80" : undefined,
                }}
              />
              <span>{statusText}</span>
            </GlassCard>

            <GlassButton
              size="md"
              material="clear"
              icon={<ShieldCheck className="size-4" />}
              iconPosition="start"
              onClick={onOpenAdminPin}
              className="text-white"
            >
              Yönetici
            </GlassButton>
          </div>
        </div>

        {/* BOTTOM ROW */}
        <div className="flex flex-col lg:flex-row items-end justify-between gap-4">
          {state.status === "paused" ? (
            <GlassCard
              surface="clear"
              tintAmount="clear"
              tintColor={theme.glassTint}
              className="rounded-[24px] px-5 py-3.5 flex items-center gap-4 text-white"
            >
              <Clock className="size-6 shrink-0" style={{ color: theme.accentText }} />
              <div>
                <div
                  className="text-[11px] font-bold uppercase tracking-wider"
                  style={{ color: theme.accentText }}
                >
                  Oturum Duraklatıldı
                </div>
                <div className="text-xl font-extrabold tabular-nums">
                  {state.unlimited ? "SINIRSIZ" : fmtCountdown(state.remaining_seconds)}
                </div>
                <div className="text-xs text-white/80">
                  Devam etmek için nöbetçiye başvurun.
                </div>
              </div>
            </GlassCard>
          ) : (
            <SessionDock
              wallpaper={wallpaper}
              online={state.online}
              denied={state.denied}
              feedback={state.feedback}
              onRequestSession={onRequestSession}
              onSetupPassword={onSetupPassword}
              onOpenGuide={(id) => setActiveGuide(id)}
            />
          )}

          <InfoCard
            wallpaper={wallpaper}
            rules={state.rules}
            announcement={state.school_announcement}
            news={state.school_news}
          />
        </div>
      </div>

      <GuideVideoModal guideId={activeGuide} onClose={() => setActiveGuide(null)} />
    </div>
  );
}
