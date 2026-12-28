export type WallpaperKey = "twilight" | "day";

export interface WatchBannerData {
  banner_text: string;
  operator: string;
}

export interface TamperData {
  event?: string;
  student_name: string;
  detail: string;
}

export interface AnnounceMessage {
  title?: string;
  body?: string;
  level?: "info" | "warning" | "urgent";
  sound?: boolean;
}

export interface SchoolNewsItem {
  title: string;
  date?: string;
  url?: string;
}

export interface BellSlot {
  label: string;
  time: string; // "HH:MM"
}

export interface AgentState {
  mode: "setup" | "demo" | "live";
  pc_id: string;
  server_hint: string;
  online: boolean;
  denied: boolean;
  status: "locked" | "active" | "paused";
  student_name: string;
  remaining_seconds: number;
  unlimited: boolean;
  usb_approved: boolean;
  usb_clock: string;
  rules: string[];
  feedback: string;
  watch_banner: WatchBannerData | null;
  tamper: TamperData | null;
  drives: string[];
  school_announcement: string;
  school_news: SchoolNewsItem[];
  bell_schedule: BellSlot[];
  vault_used_bytes: number;
  vault_quota_bytes: number;
}

export const DEFAULT_BELL_SCHEDULE: BellSlot[] = [
  { label: "1. Ders", time: "08:30" },
  { label: "1. Teneffüs", time: "09:10" },
  { label: "2. Ders", time: "09:20" },
  { label: "2. Teneffüs", time: "10:00" },
  { label: "3. Ders", time: "10:10" },
  { label: "3. Teneffüs", time: "10:50" },
  { label: "4. Ders", time: "11:00" },
  { label: "4. Teneffüs", time: "11:40" },
  { label: "5. Ders", time: "11:50" },
  { label: "Öğle Arası", time: "12:30" },
  { label: "6. Ders", time: "13:15" },
  { label: "6. Teneffüs", time: "13:55" },
  { label: "7. Ders", time: "14:05" },
  { label: "7. Teneffüs", time: "14:45" },
  { label: "8. Ders", time: "14:55" },
  { label: "Çıkış Zili", time: "15:35" },
];

export const INITIAL_STATE: AgentState = {
  mode: "demo",
  pc_id: "PC-01",
  server_hint: "",
  online: true,
  denied: false,
  status: "locked",
  student_name: "",
  remaining_seconds: 0,
  unlimited: false,
  usb_approved: false,
  usb_clock: "",
  rules: [
    "Bilgisayarlar yalnızca ders, araştırma ve ödev amaçlı kullanılabilir.",
    "USB bellekler varsayılan olarak salt okunurdur; dosya yazmak için nöbetçiden izin isteyin.",
    "Kilit ekranına veya sistem dosyalarına müdahalede nöbetçiye otomatik alarm gider.",
    "Süreniz dolduğunda açık uygulamalar korunarak ekran kilitlenir; uzatma isteyebilirsiniz.",
  ],
  feedback: "",
  watch_banner: null,
  tamper: null,
  drives: [],
  school_announcement: "",
  school_news: [],
  bell_schedule: DEFAULT_BELL_SCHEDULE,
  vault_used_bytes: 12 * 1024 * 1024,
  vault_quota_bytes: 50 * 1024 * 1024,
};

declare global {
  interface Window {
    aksuClient?: {
      getEnv: () => Promise<{ bridgeUrl: string; kioskMode: boolean }>;
      setMode: (mode: "lock" | "widget" | "setup" | "tamper", bounds?: { width: number; height: number }) => void;
      resizeWidget: (width: number, height: number) => void;
      setWatchBanner: (banner: WatchBannerData | null) => void;
      quit: () => void;
      onOpenAdminPin: (cb: () => void) => void;
      onWatchBannerData: (cb: (data: WatchBannerData) => void) => void;
    };
  }
}
