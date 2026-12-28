import { memo, useEffect, useState } from "react";
import type { WallpaperKey } from "@/types";

const DAYS = ["Pazar", "Pazartesi", "Salı", "Çarşamba", "Perşembe", "Cuma", "Cumartesi"];
const MONTHS = ["Ocak", "Şubat", "Mart", "Nisan", "Mayıs", "Haziran", "Temmuz", "Ağustos", "Eylül", "Ekim", "Kasım", "Aralık"];

const CLOCK_THEMES: Record<
  WallpaperKey,
  {
    clockGrad: string;
    clockShadow: string;
    dateColor: string;
    clockTop: string;
    clockLeft: string;
    clockSize: string;
    dateTop: string;
  }
> = {
  twilight: {
    clockGrad:
      "linear-gradient(180deg, rgba(255, 208, 148, 0.62) 0%, rgba(232, 152, 84, 0.50) 58%, rgba(188, 108, 52, 0.36) 100%)",
    clockShadow: "drop-shadow(0 8px 26px rgba(28, 16, 10, 0.24))",
    dateColor: "rgba(255, 226, 186, 0.88)",
    clockTop: "25%",
    clockLeft: "50%",
    clockSize: "clamp(124px, 21.5vw, 298px)",
    dateTop: "19.5%",
  },
  day: {
    clockGrad:
      "linear-gradient(180deg, rgba(26, 44, 70, 0.76) 0%, rgba(52, 78, 112, 0.64) 58%, rgba(76, 102, 134, 0.48) 100%)",
    clockShadow: "drop-shadow(0 8px 26px rgba(255, 255, 255, 0.28))",
    dateColor: "rgba(24, 42, 68, 0.88)",
    clockTop: "24%",
    clockLeft: "55%",
    clockSize: "clamp(128px, 22.5vw, 310px)",
    dateTop: "18.5%",
  },
};

export const LiquidGlassClock = memo(function LiquidGlassClock({
  wallpaper,
}: {
  wallpaper: WallpaperKey;
}) {
  const theme = CLOCK_THEMES[wallpaper];
  const [timeState, setTimeState] = useState(() => {
    const now = new Date();
    return {
      clock: `${String(now.getHours()).padStart(2, "0")}:${String(now.getMinutes()).padStart(2, "0")}`,
      date: `${DAYS[now.getDay()].toUpperCase()} • ${now.getDate()} ${MONTHS[now.getMonth()].toUpperCase()} ${now.getFullYear()}`,
    };
  });

  useEffect(() => {
    const id = setInterval(() => {
      const now = new Date();
      const nextClock = `${String(now.getHours()).padStart(2, "0")}:${String(now.getMinutes()).padStart(2, "0")}`;
      const nextDate = `${DAYS[now.getDay()].toUpperCase()} • ${now.getDate()} ${MONTHS[now.getMonth()].toUpperCase()} ${now.getFullYear()}`;
      setTimeState((prev) =>
        prev.clock === nextClock && prev.date === nextDate
          ? prev
          : { clock: nextClock, date: nextDate }
      );
    }, 5000);
    return () => clearInterval(id);
  }, []);

  return (
    <>
      <div
        className="absolute -translate-x-1/2 pointer-events-none whitespace-nowrap z-[2]"
        style={{ left: theme.clockLeft, top: theme.dateTop }}
      >
        <span
          className="text-xs font-extrabold tracking-[0.34em] uppercase"
          style={{ color: theme.dateColor, textShadow: "0 1px 10px rgba(0,0,0,0.22)" }}
        >
          {timeState.date}
        </span>
      </div>
      <div
        className="absolute -translate-x-1/2 pointer-events-none whitespace-nowrap select-none z-[2]"
        style={{ left: theme.clockLeft, top: theme.clockTop }}
      >
        <div
          className="depth-clock-font"
          style={{
            fontSize: theme.clockSize,
            background: theme.clockGrad,
            WebkitBackgroundClip: "text",
            backgroundClip: "text",
            color: "transparent",
            filter: theme.clockShadow,
          }}
        >
          {timeState.clock}
        </div>
      </div>
    </>
  );
});
