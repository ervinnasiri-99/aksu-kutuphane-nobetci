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
      "linear-gradient(180deg, rgba(255, 236, 204, 0.90) 0%, rgba(255, 198, 136, 0.80) 58%, rgba(235, 146, 82, 0.66) 100%)",
    clockShadow: "drop-shadow(0 10px 30px rgba(32, 18, 12, 0.34))",
    dateColor: "rgba(255, 232, 196, 0.90)",
    clockTop: "18.5%",
    clockLeft: "50%",
    clockSize: "clamp(120px, 20.5vw, 285px)",
    dateTop: "13%",
  },
  day: {
    clockGrad:
      "linear-gradient(180deg, rgba(26, 44, 70, 0.78) 0%, rgba(52, 78, 112, 0.68) 58%, rgba(76, 102, 134, 0.54) 100%)",
    clockShadow: "drop-shadow(0 8px 26px rgba(255, 255, 255, 0.28))",
    dateColor: "rgba(24, 42, 68, 0.88)",
    clockTop: "17.5%",
    clockLeft: "55%",
    clockSize: "clamp(128px, 22.5vw, 310px)",
    dateTop: "12%",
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
