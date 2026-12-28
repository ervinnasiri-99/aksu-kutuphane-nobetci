import { useEffect, useRef, useState } from "react";
import { Clock, GripVertical, HardDrive, HelpCircle, Info, Minus, Plus, Usb, X } from "lucide-react";
import {
  GlassActionButton,
  GlassButton,
  GlassButtonGroup,
  GlassButtonGroupItem,
  GlassButtonGroupSeparator,
  GlassCard,
  GlassTabs,
} from "@/components/liquid-glass";
import { toast } from "@/components/liquid-glass/glass-toast";
import { GlassInput } from "@/components/liquid-glass/glass-input";
import {
  GlassPopover,
  GlassPopoverContent,
  GlassPopoverTrigger,
} from "@/components/liquid-glass/glass-popover";
import { GuideVideoModal, type StudentGuideId } from "@/components/GuideVideoModal";
import type { AgentState } from "@/types";

function playSoftChime(urgent = false) {
  try {
    const AudioCtx = window.AudioContext || (window as unknown as { webkitAudioContext: typeof AudioContext }).webkitAudioContext;
    if (!AudioCtx) return;
    const ctx = new AudioCtx();
    const freqs = urgent ? [880, 660, 880] : [587.33, 783.99];
    freqs.forEach((f, idx) => {
      const osc = ctx.createOscillator();
      const gain = ctx.createGain();
      osc.type = "sine";
      osc.frequency.value = f;
      gain.gain.setValueAtTime(0.08, ctx.currentTime + idx * 0.14);
      gain.gain.exponentialRampToValueAtTime(0.001, ctx.currentTime + idx * 0.14 + 0.18);
      osc.connect(gain);
      gain.connect(ctx.destination);
      osc.start(ctx.currentTime + idx * 0.14);
      osc.stop(ctx.currentTime + idx * 0.14 + 0.2);
    });
  } catch {
    // ignore WebAudio restrictions
  }
}

function fmtTimer(sec: number, unlimited: boolean): string {
  if (unlimited) return "SINIRSIZ";
  const s = Math.max(0, Math.floor(sec));
  const h = String(Math.floor(s / 3600)).padStart(2, "0");
  const m = String(Math.floor((s % 3600) / 60)).padStart(2, "0");
  const r = String(s % 60).padStart(2, "0");
  return `${h}:${m}:${r}`;
}

interface MiniWidgetProps {
  state: AgentState;
  onExtend: (minutes: number, reason: string) => Promise<void>;
  onUsbRequest: (drive: string, reason: string) => Promise<void>;
  onHelpRequest: (category: string, detail: string) => Promise<void>;
  onDemoEnd: () => void;
}

export function MiniWidget({
  state,
  onExtend,
  onUsbRequest,
  onHelpRequest,
  onDemoEnd,
}: MiniWidgetProps) {
  const isElectron = Boolean(window.aksuClient);
  const [mini, setMini] = useState(false);
  const [form, setForm] = useState<null | "extend" | "usb" | "help">(null);
  const [guideId, setGuideId] = useState<StudentGuideId | null>(null);
  const [mins, setMins] = useState<"10" | "40" | "80">("40");
  const [helpCat, setHelpCat] = useState("Klavye/Fare");
  const driveRef = useRef<HTMLInputElement>(null);
  const reasonRef = useRef<HTMLInputElement>(null);
  const warnedRef = useRef<{ m5: boolean; m1: boolean }>({ m5: false, m1: false });

  // Automatic gentle 5-minute and 1-minute countdown alerts for students
  useEffect(() => {
    if (state.unlimited) return;
    const rem = state.remaining_seconds;
    if (rem > 310) {
      warnedRef.current = { m5: false, m1: false };
      return;
    }
    if (rem <= 300 && rem > 60 && !warnedRef.current.m5) {
      warnedRef.current.m5 = true;
      playSoftChime(false);
      toast.warning("Sürenizin bitmesine 5 dakika kaldı! Çalışmalarınızı kaydedin veya Süre İste'ye basın.");
    } else if (rem <= 60 && rem > 0 && !warnedRef.current.m1) {
      warnedRef.current.m1 = true;
      playSoftChime(true);
      toast.error("Son 1 dakika! Süreniz dolduğunda ekran kilitlenecektir.");
    }
  }, [state.remaining_seconds, state.unlimited]);

  const usedMb = ((state.vault_used_bytes || 0) / (1024 * 1024)).toFixed(1);
  const quotaMb = Math.max(1, Math.round((state.vault_quota_bytes || 50 * 1024 * 1024) / (1024 * 1024)));
  const vaultPct = Math.min(100, Math.round(((state.vault_used_bytes || 0) / (state.vault_quota_bytes || 50 * 1024 * 1024)) * 100));

  // Browser-mode dragging (Electron uses native -webkit-app-region: drag)
  const [pos, setPos] = useState(() => ({
    x: Math.max(16, (typeof window !== "undefined" ? window.innerWidth : 1280) - 364),
    y: 16,
  }));
  const dragOffset = useRef<{ dx: number; dy: number } | null>(null);

  useEffect(() => {
    const extraInfo = state.last_session_info ? 18 : 0;
    const guideHeight = guideId ? 290 : 0;
    const height = mini ? 62 : (form ? 345 : state.mode === "demo" ? 204 : 164) + extraInfo + guideHeight;
    window.aksuClient?.resizeWidget(360, height);
  }, [mini, form, guideId, state.mode, state.last_session_info]);

  const onDragStart = (e: React.PointerEvent) => {
    if (isElectron) return;
    (e.currentTarget as HTMLElement).setPointerCapture(e.pointerId);
    dragOffset.current = { dx: e.clientX - pos.x, dy: e.clientY - pos.y };
  };

  const onDragMove = (e: React.PointerEvent) => {
    if (isElectron || !dragOffset.current) return;
    const nx = Math.max(8, Math.min(window.innerWidth - 356, e.clientX - dragOffset.current.dx));
    const ny = Math.max(8, Math.min(window.innerHeight - 64, e.clientY - dragOffset.current.dy));
    setPos({ x: nx, y: ny });
  };

  const onDragEnd = () => {
    dragOffset.current = null;
  };

  const timerColor =
    state.unlimited || state.remaining_seconds > 300
      ? "text-white"
      : state.remaining_seconds > 60
      ? "text-amber-300 animate-pulse"
      : "text-rose-400 animate-pulse";

  const handleSubmit = async () => {
    const reason = (reasonRef.current?.value || "").trim();
    const drive = (driveRef.current?.value || "").trim() || (state.drives.join(", ") || "TÜM USB");
    if (form === "extend") {
      await onExtend(Number(mins), reason);
    } else if (form === "usb") {
      await onUsbRequest(drive, reason);
    } else if (form === "help") {
      await onHelpRequest(helpCat, reason);
    }
    if (reasonRef.current) reasonRef.current.value = "";
    setForm(null);
  };

  return (
    <div
      className={isElectron ? "p-2 w-[348px]" : "fixed z-40 w-[348px]"}
      style={isElectron ? undefined : { left: pos.x, top: pos.y }}
    >
      <GlassCard
        surface="clear"
        tintAmount="tinted"
        tintColor="#0c131ecc"
        className="rounded-[24px] p-3 text-white space-y-2.5 w-[348px]"
      >
        {/* Top Draggable Bar */}
        <div className="flex items-center justify-between gap-2">
          <div
            onPointerDown={onDragStart}
            onPointerMove={onDragMove}
            onPointerUp={onDragEnd}
            className={`${isElectron ? "electron-drag" : ""} flex items-center gap-1.5 cursor-grab active:cursor-grabbing py-1 pr-2`}
            title="Sürükleyip taşıyabilirsiniz"
          >
            <GripVertical className="size-3.5 text-cyan-300" />
            <span className="text-xs font-extrabold tracking-wide text-cyan-300">
              {state.pc_id}
            </span>
          </div>

          <div className={`text-lg font-extrabold tabular-nums tracking-tight ${timerColor}`}>
            {fmtTimer(state.remaining_seconds, state.unlimited)}
          </div>

          <div className="electron-no-drag">
            <GlassButtonGroup aria-label="Pencere kontrolleri" size="sm">
              <GlassButtonGroupItem
                aria-label="Nasıl kullanılır rehberi"
                title="Süre, USB, Yardım & Profil Kasası rehber videosu"
                onClick={() => {
                  setMini(false);
                  setForm(null);
                  setGuideId((g) => (g === "widget_help" ? null : "widget_help"));
                }}
              >
                <HelpCircle className="size-3.5" />
              </GlassButtonGroupItem>
              <GlassButtonGroupSeparator />
              <GlassButtonGroupItem
                aria-label={mini ? "Genişlet" : "Küçült"}
                onClick={() => {
                  setMini((v) => !v);
                  setForm(null);
                  setGuideId(null);
                }}
              >
                {mini ? <Plus className="size-3.5" /> : <Minus className="size-3.5" />}
              </GlassButtonGroupItem>
              {state.mode === "demo" && (
                <>
                  <GlassButtonGroupSeparator />
                  <GlassButtonGroupItem aria-label="Demoyu bitir" onClick={onDemoEnd}>
                    <X className="size-3.5" />
                  </GlassButtonGroupItem>
                </>
              )}
            </GlassButtonGroup>
          </div>
        </div>

        {!mini && (
          <>
            <div className="space-y-1">
              <div className="flex items-center justify-between gap-2 text-xs text-white/85 font-medium">
                <span className="truncate">{state.student_name || "Aktif oturum"}</span>
                {state.vault_enabled ? (
                  <button
                    type="button"
                    onClick={() => {
                      setForm(null);
                      setGuideId((g) => (g === "vault_guest" ? null : "vault_guest"));
                    }}
                    className="electron-no-drag inline-flex items-center gap-1 text-[10.5px] text-cyan-200/90 hover:text-cyan-100 shrink-0 tabular-nums cursor-pointer"
                    title="Profil Kasası (50 MB) rehber videosunu açmak için tıklayın"
                  >
                    <HardDrive className="size-3" />
                    {usedMb} / {quotaMb} MB
                  </button>
                ) : (
                  <div className="electron-no-drag flex items-center gap-1 shrink-0">
                    <span className="rounded-full px-2 py-0.5 text-[10px] font-bold bg-amber-400/20 text-amber-200 border border-amber-300/40">
                      Misafir • Kasa Kapalı
                    </span>
                    <GlassPopover from="top">
                      <GlassPopoverTrigger
                        aria-label="Misafir oturum bilgisi"
                        className="!h-5 !w-5 !p-0 text-amber-200"
                      >
                        <Info className="size-3" />
                      </GlassPopoverTrigger>
                      <GlassPopoverContent over="edge" side="top" className="text-xs w-64">
                        Bu oturum şifresiz (Misafir / Yönetici) açıldığı için kişisel Profil
                        Kasası güvenlik gereği kapalıdır. Dosyalarınız yedeklenmez; kasanızı
                        kullanmak için kilit ekranından kendi şifrenizle giriş yapın.
                      </GlassPopoverContent>
                    </GlassPopover>
                  </div>
                )}
              </div>
              {state.last_session_info && (
                <div
                  className="text-[10.5px] text-white/60 truncate"
                  title="Hesabınızın bir önceki kütüphane oturumu — size ait değilse nöbetçiye bildirin."
                >
                  {state.last_session_info}
                </div>
              )}
            </div>
            {state.vault_enabled && (
              <div className="h-1.5 w-full rounded-full bg-white/15 overflow-hidden">
                <div
                  className="h-full rounded-full bg-gradient-to-r from-cyan-400 to-sky-300 transition-all duration-300"
                  style={{ width: `${vaultPct}%` }}
                />
              </div>
            )}

            <div className="electron-no-drag flex items-center justify-between gap-1.5 flex-wrap">
              {!state.unlimited && (
                <GlassButton
                  size="sm"
                  material="tinted"
                  className="bg-cyan-400 text-slate-950"
                  icon={<Clock className="size-3.5" />}
                  iconPosition="start"
                  onClick={() => setForm(form === "extend" ? null : "extend")}
                >
                  Süre İste
                </GlassButton>
              )}

              <GlassButton
                size="sm"
                icon={<HelpCircle className="size-3.5" />}
                iconPosition="start"
                className="text-white"
                onClick={() => setForm(form === "help" ? null : "help")}
              >
                Yardım
              </GlassButton>

              {state.usb_approved ? (
                <span className="rounded-full px-3 py-1 text-[11px] font-bold bg-cyan-400/25 text-cyan-200 border border-cyan-300/40 tabular-nums">
                  {`USB Açık • ${state.usb_clock}`}
                </span>
              ) : (
                <div className="flex items-center gap-1.5">
                  <GlassButton
                    size="sm"
                    icon={<Usb className="size-3.5" />}
                    iconPosition="start"
                    className="text-white"
                    onClick={() => setForm(form === "usb" ? null : "usb")}
                  >
                    USB İzni
                  </GlassButton>
                  <GlassPopover from="top">
                    <GlassPopoverTrigger
                      aria-label="USB politikası bilgisi"
                      className="!h-8 !px-2.5 text-white"
                    >
                      <Info className="size-3.5" />
                    </GlassPopoverTrigger>
                    <GlassPopoverContent over="edge" side="top" className="text-xs">
                      USB bellekler varsayılan olarak salt okunurdur. Dosya yazmak için
                      nöbetçiden geçici yazma izni istemelisiniz.
                    </GlassPopoverContent>
                  </GlassPopover>
                </div>
              )}
            </div>

            {form && (
              <div className="electron-no-drag space-y-2 pt-2 border-t border-white/15">
                {form === "extend" ? (
                  <GlassTabs
                    aria-label="Ek süre"
                    size="sm"
                    value={mins}
                    onValueChange={(v) => setMins(v as "10" | "40" | "80")}
                    options={[
                      { value: "10", label: "+10 dk" },
                      { value: "40", label: "+40 dk" },
                      { value: "80", label: "+80 dk" },
                    ]}
                  />
                ) : form === "help" ? (
                  <GlassTabs
                    aria-label="Yardım kategorisi"
                    size="sm"
                    value={helpCat}
                    onValueChange={setHelpCat}
                    options={[
                      { value: "Klavye/Fare", label: "Donanım" },
                      { value: "İnternet", label: "Ağ" },
                      { value: "Ödev Yardımı", label: "Yardım" },
                    ]}
                  />
                ) : (
                  <GlassInput
                    ref={driveRef}
                    size="sm"
                    clearable={false}
                    defaultValue={state.drives.length ? state.drives.join(", ") : "TÜM USB"}
                    placeholder="USB Sürücü (örn: E:)"
                    className="w-full"
                  />
                )}

                <GlassInput
                  ref={reasonRef}
                  size="sm"
                  clearable={false}
                  placeholder="Gerekçe (isteğe bağlı)"
                  className="w-full"
                />

                <div className="flex justify-end">
                  <GlassActionButton
                    material="tinted"
                    className="bg-cyan-400 text-slate-950"
                    pendingLabel="Gönderiliyor"
                    successLabel="İletildi"
                    resetAfter={2000}
                    onAction={handleSubmit}
                  >
                    Gönder
                  </GlassActionButton>
                </div>
              </div>
            )}

            {guideId && (
              <GuideVideoModal
                guideId={guideId}
                compact
                onClose={() => setGuideId(null)}
              />
            )}

            {state.feedback && (
              <div className="text-[11px] text-amber-300 font-medium leading-snug">
                {state.feedback}
              </div>
            )}

            {state.mode === "demo" && (
              <GlassButton size="sm" className="w-full text-white" onClick={onDemoEnd}>
                Demoyu Bitir (Kilit Ekranına Dön)
              </GlassButton>
            )}
          </>
        )}
      </GlassCard>
    </div>
  );
}
