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

export type BellSchedule =
  | BellSlot[]
  | {
      mon_tue?: BellSlot[];
      weekdays: BellSlot[];
      friday: BellSlot[];
    };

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
  bell_schedule: BellSchedule;
  vault_used_bytes: number;
  vault_quota_bytes: number;
  vault_enabled: boolean;
  auth_method: string;
  last_session_info: string;
}

export const DEFAULT_BELL_SCHEDULE: {
  mon_tue: BellSlot[];
  weekdays: BellSlot[];
  friday: BellSlot[];
} = {
  mon_tue: [
    { label: "1. Ders", time: "08:15" },
    { label: "1. Teneffüs", time: "08:55" },
    { label: "2. Ders", time: "09:05" },
    { label: "2. Teneffüs", time: "09:45" },
    { label: "3. Ders", time: "09:55" },
    { label: "3. Teneffüs", time: "10:35" },
    { label: "4. Ders", time: "10:45" },
    { label: "4. Teneffüs", time: "11:25" },
    { label: "5. Ders", time: "11:35" },
    { label: "Öğle Arası", time: "12:15" },
    { label: "6. Ders", time: "13:00" },
    { label: "6. Teneffüs", time: "13:40" },
    { label: "7. Ders", time: "13:50" },
    { label: "7. Teneffüs", time: "14:30" },
    { label: "8. Ders", time: "14:40" },
    { label: "8. Teneffüs", time: "15:20" },
    { label: "9. Ders", time: "15:30" },
    { label: "9. Teneffüs", time: "16:10" },
    { label: "10. Ders", time: "16:20" },
    { label: "Çıkış Zili", time: "17:00" },
  ],
  weekdays: [
    { label: "1. Ders", time: "08:15" },
    { label: "1. Teneffüs", time: "08:55" },
    { label: "2. Ders", time: "09:05" },
    { label: "2. Teneffüs", time: "09:45" },
    { label: "3. Ders", time: "09:55" },
    { label: "3. Teneffüs", time: "10:35" },
    { label: "4. Ders", time: "10:45" },
    { label: "4. Teneffüs", time: "11:25" },
    { label: "5. Ders", time: "11:35" },
    { label: "Öğle Arası", time: "12:15" },
    { label: "6. Ders", time: "13:00" },
    { label: "6. Teneffüs", time: "13:40" },
    { label: "7. Ders", time: "13:50" },
    { label: "7. Teneffüs", time: "14:30" },
    { label: "8. Ders", time: "14:40" },
    { label: "8. Teneffüs", time: "15:20" },
    { label: "9. Ders", time: "15:30" },
    { label: "Çıkış Zili", time: "16:10" },
  ],
  friday: [
    { label: "1. Ders", time: "08:15" },
    { label: "1. Teneffüs", time: "08:55" },
    { label: "2. Ders", time: "09:05" },
    { label: "2. Teneffüs", time: "09:45" },
    { label: "3. Ders", time: "09:50" },
    { label: "3. Teneffüs", time: "10:30" },
    { label: "4. Ders", time: "10:35" },
    { label: "4. Teneffüs", time: "11:15" },
    { label: "5. Ders", time: "11:20" },
    { label: "5. Teneffüs", time: "12:00" },
    { label: "6. Ders", time: "12:05" },
    { label: "Öğle Arası (Cuma)", time: "12:45" },
    { label: "7. Ders", time: "13:50" },
    { label: "7. Teneffüs", time: "14:30" },
    { label: "8. Ders", time: "14:40" },
    { label: "8. Teneffüs", time: "15:20" },
    { label: "9. Ders", time: "15:30" },
    { label: "Çıkış Zili", time: "16:10" },
  ],
};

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
  school_announcement: "Kütüphane bilgisayarları ders, araştırma ve ödev amaçlıdır. Çalışmalarınız Profil Kasanıza otomatik yedeklenir.",
  school_news: [
    { title: "Cop 31 Sebebiyle Ertelenen Ortak Sınavlar Programı", date: "20.11.2026" },
    { title: "2026-2027 Eğitim Öğretim Yılı I. Dönem I. Ortak Yazılı Sınav Programı", date: "27.10.2026" },
    { title: "Okul Güvenliği Yönetim Ekibi Toplantı Kararları", date: "20.10.2026" },
    { title: "Hazırlık Sınıfları Yeterlilik Sınavı Duyurusu", date: "14.09.2026" },
  ],
  bell_schedule: DEFAULT_BELL_SCHEDULE,
  vault_used_bytes: 12 * 1024 * 1024,
  vault_quota_bytes: 50 * 1024 * 1024,
  vault_enabled: true,
  auth_method: "password",
  last_session_info: "Son kullanım: 2026-12-28 14:10 • PC-03",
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
