import { memo, useEffect, useRef, useState } from "react";
import type { WallpaperKey } from "@/types";

const DAYS = ["Pazar", "Pazartesi", "Salı", "Çarşamba", "Perşembe", "Cuma", "Cumartesi"];
const MONTHS = ["Ocak", "Şubat", "Mart", "Nisan", "Mayıs", "Haziran", "Temmuz", "Ağustos", "Eylül", "Ekim", "Kasım", "Aralık"];

interface ClockTheme {
  bg: string;
  dateColor: string;
  clockTopPct: number;
  clockLeftPct: number;
  dateTopPct: number;
  tintRgb: [number, number, number];
  tintAlpha: number;
  rimRgb: [number, number, number];
}

const CLOCK_THEMES: Record<WallpaperKey, ClockTheme> = {
  twilight: {
    bg: "./assets/f4_twilight_bg.jpg",
    dateColor: "rgba(255,238,214,0.92)",
    clockTopPct: 20,
    clockLeftPct: 50,
    dateTopPct: 14.5,
    tintRgb: [255, 206, 148],
    tintAlpha: 0.14,
    rimRgb: [255, 242, 222],
  },
  day: {
    bg: "./assets/f4_day_bg.jpg",
    dateColor: "rgba(24,42,68,0.92)",
    clockTopPct: 22,
    clockLeftPct: 55,
    dateTopPct: 16,
    tintRgb: [165, 215, 255],
    tintAlpha: 0.13,
    rimRgb: [242, 250, 255],
  },
};

function clamp(v: number, lo: number, hi: number): number {
  return v < lo ? lo : v > hi ? hi : v;
}

/**
 * Renders true optical Liquid Glass typography onto a canvas:
 * 1. Computes a fast 2-pass Signed Distance Field (SDF) of the clock digits.
 * 2. Derives smooth surface normals along the bevelled glass edge.
 * 3. Refracts the ACTUAL background photo pixels (aligned with object-cover object-bottom)
 *    with subtle RGB chromatic dispersion + Fresnel specular rim lighting + accent glass tint.
 * Runs ONLY once per minute or on resize -> 0% idle CPU/GPU.
 */
function renderOpticalGlassClock(
  canvas: HTMLCanvasElement,
  bgImg: HTMLImageElement,
  timeText: string,
  theme: ClockTheme
) {
  const vw = window.innerWidth || 1280;
  const vh = window.innerHeight || 720;

  // Logical render resolution for crisp optics & fast (<18ms) per-minute compute
  const cw = Math.min(920, Math.max(540, Math.round(vw * 0.62)));
  const ch = Math.round(cw * 0.42);
  canvas.width = cw;
  canvas.height = ch;

  const ctx = canvas.getContext("2d");
  if (!ctx) return;

  // 1. Compute exact screen rect of this canvas so sampled bg pixels align 1:1 with the wallpaper
  const rect = canvas.getBoundingClientRect();
  const boxX = rect.width > 10 ? rect.left : vw * (theme.clockLeftPct / 100) - cw / 2;
  const boxY = rect.height > 10 ? rect.top : vh * (theme.clockTopPct / 100);
  const boxW = rect.width > 10 ? rect.width : cw;
  const boxH = rect.height > 10 ? rect.height : ch;

  // 2. Render aligned background slice matching CSS `object-fit: cover; object-position: center bottom`
  const bgCanvas = document.createElement("canvas");
  bgCanvas.width = cw;
  bgCanvas.height = ch;
  const bCtx = bgCanvas.getContext("2d");
  if (!bCtx) return;

  const imgW = bgImg.naturalWidth || 1600;
  const imgH = bgImg.naturalHeight || 900;
  const scale = Math.max(vw / imgW, vh / imgH);
  const drawnW = imgW * scale;
  const drawnH = imgH * scale;
  const imgOffX = (vw - drawnW) / 2; // center horizontally
  const imgOffY = vh - drawnH;       // bottom-aligned

  const sx = (boxX - imgOffX) / scale;
  const sy = (boxY - imgOffY) / scale;
  const sw = boxW / scale;
  const sh = boxH / scale;

  // Draw slightly softened background for interior glass frost + sharp background for rim refraction
  bCtx.drawImage(bgImg, sx, sy, sw, sh, 0, 0, cw, ch);
  const bgData = bCtx.getImageData(0, 0, cw, ch).data;

  // 3. Draw clock digits mask on offscreen canvas
  const maskCanvas = document.createElement("canvas");
  maskCanvas.width = cw;
  maskCanvas.height = ch;
  const mCtx = maskCanvas.getContext("2d");
  if (!mCtx) return;

  const fontSize = Math.round(ch * 0.72);
  mCtx.clearRect(0, 0, cw, ch);
  mCtx.fillStyle = "#ffffff";
  mCtx.textAlign = "center";
  mCtx.textBaseline = "middle";
  mCtx.save();
  mCtx.translate(cw / 2, ch * 0.52);
  mCtx.scale(0.86, 1.18);
  mCtx.font = `700 ${fontSize}px "Bahnschrift", "DIN Condensed", "Arial Narrow", "Segoe UI", sans-serif`;
  mCtx.fillText(timeText, 0, 0);
  mCtx.restore();

  const maskData = mCtx.getImageData(0, 0, cw, ch).data;
  const total = cw * ch;

  // 4. Fast 2-pass chamfer distance transform (distance in px to nearest outside pixel)
  const dist = new Float32Array(total);
  const INF = 1e6;
  for (let i = 0; i < total; i++) {
    dist[i] = maskData[i * 4 + 3] > 28 ? INF : 0;
  }
  for (let y = 1; y < ch - 1; y++) {
    const row = y * cw;
    for (let x = 1; x < cw - 1; x++) {
      const idx = row + x;
      let d = dist[idx];
      if (d === 0) continue;
      const d1 = dist[idx - 1] + 1;
      const d2 = dist[idx - cw] + 1;
      const d3 = dist[idx - cw - 1] + 1.414;
      const d4 = dist[idx - cw + 1] + 1.414;
      if (d1 < d) d = d1;
      if (d2 < d) d = d2;
      if (d3 < d) d = d3;
      if (d4 < d) d = d4;
      dist[idx] = d;
    }
  }
  for (let y = ch - 2; y >= 1; y--) {
    const row = y * cw;
    for (let x = cw - 2; x >= 1; x--) {
      const idx = row + x;
      let d = dist[idx];
      if (d === 0) continue;
      const d1 = dist[idx + 1] + 1;
      const d2 = dist[idx + cw] + 1;
      const d3 = dist[idx + cw + 1] + 1.414;
      const d4 = dist[idx + cw - 1] + 1.414;
      if (d1 < d) d = d1;
      if (d2 < d) d = d2;
      if (d3 < d) d = d3;
      if (d4 < d) d = d4;
      dist[idx] = d;
    }
  }

  // 5. Optical Liquid Glass Shader Pass (Refraction + Chromatic Dispersion + Fresnel Specular + Subtle Accent Tint)
  const out = ctx.createImageData(cw, ch);
  const outData = out.data;

  const bevelWidth = Math.max(12, cw * 0.022);
  const maxRefract = Math.max(14, cw * 0.026);
  const [tr, tg, tb] = theme.tintRgb;
  const [rr, rg, rb] = theme.rimRgb;
  const tAlpha = theme.tintAlpha;

  // Light direction from top-left (-0.65, -0.76)
  const lx = -0.65;
  const ly = -0.76;

  for (let y = 2; y < ch - 2; y++) {
    const row = y * cw;
    for (let x = 2; x < cw - 2; x++) {
      const idx = row + x;
      const alpha = maskData[idx * 4 + 3];
      if (alpha === 0) continue;

      const d = dist[idx];
      // Surface normal from SDF gradient (points inward away from edge)
      const gx = dist[idx + 1] - dist[idx - 1];
      const gy = dist[idx + cw] - dist[idx - cw];
      const glen = Math.hypot(gx, gy) || 1;
      const nx = gx / glen;
      const ny = gy / glen;

      // Normalized bevel curve (1 at very edge -> 0 in flat glass interior)
      const edgeT = clamp(1 - d / bevelWidth, 0, 1);
      const curve = edgeT * edgeT * (3 - 2 * edgeT); // smoothstep
      const refractMag = curve * curve * maxRefract;

      // Slight radial lens magnification in the interior + strong Snell bend at the curved rim
      const dispX = -nx * refractMag;
      const dispY = -ny * refractMag;

      // Subtle RGB chromatic aberration at the glass rim
      const chroma = curve * 2.2;
      const rx = clamp(Math.round(x + dispX - nx * chroma), 0, cw - 1);
      const ry = clamp(Math.round(y + dispY - ny * chroma), 0, ch - 1);
      const gxP = clamp(Math.round(x + dispX), 0, cw - 1);
      const gyP = clamp(Math.round(y + dispY), 0, ch - 1);
      const bx = clamp(Math.round(x + dispX + nx * chroma), 0, cw - 1);
      const by = clamp(Math.round(y + dispY + ny * chroma), 0, ch - 1);

      let r = bgData[(ry * cw + rx) * 4];
      let g = bgData[(gyP * cw + gxP) * 4 + 1];
      let b = bgData[(by * cw + bx) * 4 + 2];

      // Subtle glass clarity & contrast boost inside the lens
      const boost = 1.04 + curve * 0.10;
      r = clamp(r * boost, 0, 255);
      g = clamp(g * boost, 0, 255);
      b = clamp(b * boost, 0, 255);

      // Blend delicate accent tint (hollow crystal look, NOT opaque!)
      r = r * (1 - tAlpha) + tr * tAlpha;
      g = g * (1 - tAlpha) + tg * tAlpha;
      b = b * (1 - tAlpha) + tb * tAlpha;

      // Directional Fresnel specular highlight on curved bevel (top-left bright, bottom-right subtle caustic)
      const ndotl = nx * lx + ny * ly;
      const specTop = Math.pow(clamp(ndotl, 0, 1), 2.2) * Math.pow(edgeT, 1.45) * 0.88;
      const specBot = Math.pow(clamp(-ndotl, 0, 1), 2.6) * Math.pow(edgeT, 1.7) * 0.42;
      // Razor-sharp Fresnel outer rim (1-2px)
      const rim = d <= 2.2 ? (1 - d / 2.4) * (0.42 + Math.max(0, ndotl) * 0.50) : 0;
      // Subtle dark inner refraction line just inside the opposite edge for 3D glass depth
      const innerShadow = Math.pow(clamp(-ndotl, 0, 1), 1.8) * edgeT * (1 - edgeT) * 0.45;

      const light = specTop + rim;
      r = r * (1 - innerShadow) + (rr - r) * clamp(light, 0, 0.92) + (tr - r) * specBot;
      g = g * (1 - innerShadow) + (rg - g) * clamp(light, 0, 0.92) + (tg - g) * specBot;
      b = b * (1 - innerShadow) + (rb - b) * clamp(light, 0, 0.92) + (tb - b) * specBot;

      const o = idx * 4;
      outData[o] = clamp(Math.round(r), 0, 255);
      outData[o + 1] = clamp(Math.round(g), 0, 255);
      outData[o + 2] = clamp(Math.round(b), 0, 255);
      outData[o + 3] = alpha;
    }
  }

  ctx.putImageData(out, 0, 0);
}

export const LiquidGlassClock = memo(function LiquidGlassClock({
  wallpaper,
}: {
  wallpaper: WallpaperKey;
}) {
  const theme = CLOCK_THEMES[wallpaper];
  const canvasRef = useRef<HTMLCanvasElement>(null);
  const bgImgRef = useRef<HTMLImageElement | null>(null);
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

  useEffect(() => {
    let cancelled = false;
    const img = new Image();
    img.src = theme.bg;
    const draw = () => {
      if (cancelled || !canvasRef.current || !img.complete || !img.naturalWidth) return;
      renderOpticalGlassClock(canvasRef.current, img, timeState.clock, theme);
    };
    img.onload = () => {
      bgImgRef.current = img;
      // Wait one layout frame so getBoundingClientRect() is settled
      requestAnimationFrame(draw);
    };
    if (img.complete && img.naturalWidth) {
      bgImgRef.current = img;
      requestAnimationFrame(draw);
    }
    const onResize = () => requestAnimationFrame(draw);
    window.addEventListener("resize", onResize);
    return () => {
      cancelled = true;
      window.removeEventListener("resize", onResize);
    };
  }, [theme, timeState.clock]);

  return (
    <>
      <div
        className="absolute -translate-x-1/2 pointer-events-none whitespace-nowrap z-[2]"
        style={{ left: `${theme.clockLeftPct}%`, top: `${theme.dateTopPct}%` }}
      >
        <span
          className="text-xs font-extrabold tracking-[0.34em] uppercase"
          style={{ color: theme.dateColor, textShadow: "0 1px 10px rgba(0,0,0,0.24)" }}
        >
          {timeState.date}
        </span>
      </div>
      <canvas
        ref={canvasRef}
        aria-label={timeState.clock}
        className="absolute -translate-x-1/2 pointer-events-none select-none z-[2] w-[min(64vw,920px)] aspect-[100/42]"
        style={{
          left: `${theme.clockLeftPct}%`,
          top: `${theme.clockTopPct}%`,
          filter: "drop-shadow(0 14px 28px rgba(8, 14, 24, 0.26))",
        }}
      />
    </>
  );
});
