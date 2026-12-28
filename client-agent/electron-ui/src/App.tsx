import { useCallback, useEffect, useRef, useState } from "react";
import { GlassSurfaceProvider } from "@/components/liquid-glass";
import { GlassToaster, toast } from "@/components/liquid-glass/glass-toast";
import { LockScreen } from "@/components/LockScreen";
import { MiniWidget } from "@/components/MiniWidget";
import {
  AdminPinDialog,
  AnnounceDialog,
  TamperOverlay,
  WatchBanner,
} from "@/components/Modals";
import { SetupView } from "@/components/SetupView";
import {
  INITIAL_STATE,
  type AgentState,
  type AnnounceMessage,
  type WallpaperKey,
  type WatchBannerData,
} from "@/types";

function pickRandomWallpaper(): WallpaperKey {
  return Math.random() < 0.5 ? "twilight" : "day";
}

export function App() {
  const isWatchWindow = window.location.hash === "#watch-banner";
  const [watchOnlyData, setWatchOnlyData] = useState<WatchBannerData>({
    banner_text: "EKRANINIZ NÖBETÇİ TARAFINDAN İZLENİYOR",
    operator: "Nöbetçi",
  });

  const [state, setState] = useState<AgentState>(() => {
    const params = new URLSearchParams(window.location.search);
    if (params.get("preview") === "tamper") {
      return {
        ...INITIAL_STATE,
        tamper: {
          event: "tamper_tool",
          student_name: "Demo Öğrenci",
          detail: "Yetkisiz sistem aracı tespit edildi ve kapatıldı: taskmgr.exe",
        },
      };
    }
    return INITIAL_STATE;
  });
  const [wallpaper, setWallpaper] = useState<WallpaperKey>(pickRandomWallpaper);
  const [adminOpen, setAdminOpen] = useState(false);
  const [announce, setAnnounce] = useState<AnnounceMessage | null>(null);

  const wsRef = useRef<WebSocket | null>(null);
  const prevStatusRef = useRef<string>("locked");
  const pendingPinResolve = useRef<((ok: boolean) => void) | null>(null);
  const pendingDiscoverResolve = useRef<((servers: string[]) => void) | null>(null);

  // Secondary click-through Watch Banner Electron window
  useEffect(() => {
    if (!isWatchWindow) return;
    window.aksuClient?.onWatchBannerData((d) => setWatchOnlyData(d));
  }, [isWatchWindow]);

  // Connect to Python local authenticated bridge
  useEffect(() => {
    if (isWatchWindow) return;
    let alive = true;
    let ws: WebSocket | null = null;

    const connect = async () => {
      const env = await window.aksuClient?.getEnv();
      const url = env?.bridgeUrl || "";
      if (!url || !alive) return;

      ws = new WebSocket(url);
      wsRef.current = ws;

      ws.onmessage = (ev) => {
        try {
          const msg = JSON.parse(ev.data);
          if (msg.type === "state") {
            setState((prev) => {
              // Pick a fresh random F-4 wallpaper whenever returning to locked state
              if (prevStatusRef.current === "active" && msg.status !== "active") {
                setWallpaper(pickRandomWallpaper());
              }
              prevStatusRef.current = msg.status;
              return { ...prev, ...msg };
            });
          } else if (msg.type === "announce") {
            setAnnounce(msg.message || null);
          } else if (msg.type === "open_admin_pin") {
            setAdminOpen(true);
          } else if (msg.type === "toast" && msg.message) {
            toast.info(String(msg.message));
          } else if (msg.type === "pin_result") {
            pendingPinResolve.current?.(Boolean(msg.ok));
            pendingPinResolve.current = null;
          } else if (msg.type === "discover_result") {
            pendingDiscoverResolve.current?.(msg.servers || []);
            pendingDiscoverResolve.current = null;
          } else if (msg.type === "setup_error") {
            toast.error(String(msg.message || "Bağlantı hatası"));
          }
        } catch {
          // ignore malformed frames
        }
      };

      ws.onclose = () => {
        if (alive) setTimeout(connect, 1000);
      };
    };

    connect();
    window.aksuClient?.onOpenAdminPin(() => setAdminOpen(true));

    return () => {
      alive = false;
      ws?.close();
    };
  }, [isWatchWindow]);

  // Sync Electron window mode & click-through watch banner
  useEffect(() => {
    if (isWatchWindow) return;
    if (state.tamper) {
      window.aksuClient?.setMode("tamper");
    } else if (state.mode === "setup") {
      window.aksuClient?.setMode("setup");
    } else if (state.status === "active") {
      window.aksuClient?.setMode("widget");
    } else {
      window.aksuClient?.setMode("lock");
    }
    window.aksuClient?.setWatchBanner(state.watch_banner);
  }, [isWatchWindow, state.mode, state.status, state.tamper, state.watch_banner]);

  // Smooth 1s client-side countdown interpolation while active
  useEffect(() => {
    if (isWatchWindow || state.status !== "active" || state.unlimited) return;
    const id = setInterval(() => {
      setState((prev) =>
        prev.status === "active" && !prev.unlimited && prev.remaining_seconds > 0
          ? { ...prev, remaining_seconds: prev.remaining_seconds - 1 }
          : prev
      );
    }, 1000);
    return () => clearInterval(id);
  }, [isWatchWindow, state.status, state.unlimited]);

  const sendBridge = useCallback((payload: Record<string, unknown>) => {
    if (wsRef.current && wsRef.current.readyState === WebSocket.OPEN) {
      wsRef.current.send(JSON.stringify(payload));
    }
  }, []);

  const verifyPin = useCallback(
    (pin: string, target: "admin" | "tamper" = "admin") =>
      new Promise<boolean>((resolve) => {
        if (!wsRef.current || wsRef.current.readyState !== WebSocket.OPEN) {
          const ok = pin === "2026";
          if (ok && target === "tamper") {
            setState((p) => ({ ...p, tamper: null }));
          }
          resolve(ok);
          return;
        }
        pendingPinResolve.current = resolve;
        sendBridge({ type: "verify_pin", pin, target });
        setTimeout(() => {
          if (pendingPinResolve.current === resolve) {
            pendingPinResolve.current = null;
            resolve(false);
          }
        }, 3000);
      }),
    [sendBridge]
  );

  if (isWatchWindow) {
    return (
      <GlassSurfaceProvider surface="liquid">
        <WatchBanner data={watchOnlyData} />
      </GlassSurfaceProvider>
    );
  }

  return (
    <GlassSurfaceProvider surface="liquid">
      {state.tamper ? (
        <TamperOverlay
          tamper={state.tamper}
          onVerifyPin={(pin) => verifyPin(pin, "tamper")}
        />
      ) : state.mode === "setup" ? (
        <SetupView
          initialPc={state.pc_id}
          initialServer={state.server_hint}
          onDiscover={(pcId) =>
            new Promise<string[]>((resolve) => {
              pendingDiscoverResolve.current = resolve;
              sendBridge({ type: "discover", pc_id: pcId });
              setTimeout(() => {
                if (pendingDiscoverResolve.current === resolve) {
                  pendingDiscoverResolve.current = null;
                  resolve([]);
                }
              }, 3500);
            })
          }
          onConnect={async (pcId, server, secret, allowInsecure) => {
            sendBridge({
              type: "setup_connect",
              pc_id: pcId,
              server,
              secret,
              allow_insecure: allowInsecure,
            });
          }}
          onDemo={(pcId) => sendBridge({ type: "setup_demo", pc_id: pcId })}
        />
      ) : state.status === "active" ? (
        <MiniWidget
          state={state}
          onExtend={async (minutes, reason) => {
            sendBridge({ type: "extend_request", minutes, reason });
          }}
          onUsbRequest={async (drive, reason) => {
            sendBridge({ type: "usb_write_request", drive, reason });
          }}
          onHelpRequest={async (category, detail) => {
            if (wsRef.current?.readyState === WebSocket.OPEN) {
              sendBridge({ type: "help_request", category, detail });
            } else {
              toast.info(`Yardım talebi iletildi (${category})`);
            }
          }}
          onDemoEnd={() => {
            if (wsRef.current?.readyState === WebSocket.OPEN) {
              sendBridge({ type: "demo_end" });
            } else {
              setWallpaper(pickRandomWallpaper());
              setState((p) => ({ ...p, status: "locked" }));
            }
          }}
        />
      ) : (
        <LockScreen
          state={state}
          wallpaper={wallpaper}
          onRequestSession={async (studentNo, password, minutes) => {
            if (wsRef.current?.readyState === WebSocket.OPEN) {
              sendBridge({
                type: "session_request",
                student_no: studentNo,
                password,
                minutes,
              });
            } else {
              // Standalone browser preview fallback
              setState((p) => ({
                ...p,
                status: "active",
                student_name: `Öğrenci #${studentNo}`,
                remaining_seconds: minutes * 60,
                vault_enabled: true,
                auth_method: "password",
              }));
            }
          }}
          onSetupPassword={async (studentNo, setupCode, newPassword) => {
            if (wsRef.current?.readyState === WebSocket.OPEN) {
              sendBridge({
                type: "setup_password",
                student_no: studentNo,
                setup_code: setupCode,
                new_password: newPassword,
              });
            } else {
              toast.success(`Demo: #${studentNo} için şifre oluşturuldu. Şimdi giriş yapabilirsiniz.`);
            }
          }}
          onOpenAdminPin={() => setAdminOpen(true)}
        />
      )}

      <AdminPinDialog
        open={adminOpen}
        onOpenChange={setAdminOpen}
        onVerifyPin={(pin) => verifyPin(pin, "admin")}
        onAdminAction={(pin, action) => {
          sendBridge({ type: "admin_action", pin, action });
          if (action === "exit_kiosk") {
            window.aksuClient?.quit();
          }
        }}
      />

      <AnnounceDialog message={announce} onClose={() => setAnnounce(null)} />
      <GlassToaster side="top" align="end" />
    </GlassSurfaceProvider>
  );
}

export default App;
