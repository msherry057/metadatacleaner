"use client";

import { useEffect, useRef } from "react";

interface DotFieldCanvasProps {
  className?: string;
}

const MAX_DPR = 2;
const INFLUENCE_RADIUS_DESKTOP = 185;
const INFLUENCE_RADIUS_MOBILE = 130;
const SPRING_STIFFNESS = 0.075;
const SPRING_DAMPING = 0.84;
const SETTLE_EPSILON = 0.025;

interface FieldPalette {
  baseR: number;
  baseG: number;
  baseB: number;
  accentR: number;
  accentG: number;
  accentB: number;
  alphaLift: number;
}

function getFieldPalette(): FieldPalette {
  const isDark =
    typeof document !== "undefined" &&
    document.documentElement.dataset.theme === "dark";

  if (isDark) {
    // Rich cobalt/royal blue dots concentrated softly over pure #000000 black
    return {
      baseR: 56,
      baseG: 130,
      baseB: 242,
      accentR: 120,
      accentG: 186,
      accentB: 255,
      alphaLift: 0.14,
    };
  }

  return {
    baseR: 37,
    baseG: 99,
    baseB: 235,
    accentR: 59,
    accentG: 130,
    accentB: 246,
    alphaLift: 0.08,
  };
}

function hashUnit(x: number, y: number): number {
  const n = Math.sin(x * 12.9898 + y * 78.233) * 43758.5453;
  return n - Math.floor(n);
}

export function DotFieldCanvas({ className = "" }: DotFieldCanvasProps) {
  const canvasRef = useRef<HTMLCanvasElement | null>(null);

  useEffect(() => {
    const canvas = canvasRef.current;
    if (!canvas) return;
    const ctx = canvas.getContext("2d", { alpha: true });
    if (!ctx) return;

    const motionQuery = window.matchMedia("(prefers-reduced-motion: reduce)");
    let reducedMotion = motionQuery.matches;
    let palette = getFieldPalette();

    let width = 0;
    let height = 0;
    let dpr = 1;
    let count = 0;
    let isMobile = false;

    let baseX = new Float32Array(0);
    let baseY = new Float32Array(0);
    let curX = new Float32Array(0);
    let curY = new Float32Array(0);
    let velX = new Float32Array(0);
    let velY = new Float32Array(0);
    let baseRadius = new Float32Array(0);
    let baseAlpha = new Float32Array(0);
    let phaseArr = new Float32Array(0);

    let rafId: number | null = null;
    let pointerActive = false;
    let targetPx = -9999;
    let targetPy = -9999;
    let smoothPx = -9999;
    let smoothPy = -9999;
    let prevPx = -9999;
    let prevPy = -9999;
    let wakeVx = 0;
    let wakeVy = 0;
    let lastMoveTime = 0;

    const buildGrid = () => {
      const rect = canvas.getBoundingClientRect();
      width = Math.max(1, Math.floor(rect.width));
      height = Math.max(1, Math.floor(rect.height));
      dpr = Math.min(window.devicePixelRatio || 1, MAX_DPR);

      canvas.width = Math.floor(width * dpr);
      canvas.height = Math.floor(height * dpr);
      ctx.setTransform(dpr, 0, 0, dpr, 0, 0);

      isMobile = width < 640;
      const spacing = isMobile ? 25 : width < 1024 ? 22 : 20;
      const cols = Math.ceil(width / spacing) + 1;
      const rows = Math.ceil(height / spacing) + 1;
      const offsetX = (width - (cols - 1) * spacing) / 2;
      const offsetY = (height - (rows - 1) * spacing) / 2;

      const cx = width * 0.5;
      const cy = height * 0.45;
      const rx = Math.max(160, Math.min(width * 0.44, 520));
      const ry = Math.max(120, Math.min(height * 0.4, 300));

      const ptsX: number[] = [];
      const ptsY: number[] = [];
      const ptsRadius: number[] = [];
      const ptsAlpha: number[] = [];
      const ptsPhase: number[] = [];

      for (let r = 0; r < rows; r += 1) {
        for (let c = 0; c < cols; c += 1) {
          const jitter = hashUnit(c + 1, r + 1);
          const x = offsetX + c * spacing + (jitter - 0.5) * 1.8;
          const y =
            offsetY + r * spacing + (hashUnit(r + 7, c + 3) - 0.5) * 1.8;

          const nx = (x - cx) / rx;
          const ny = (y - cy) / ry;
          const radialSq = nx * nx + ny * ny;
          const falloff = Math.exp(-radialSq * 1.75);

          if (falloff < 0.045) {
            continue;
          }

          ptsX.push(x);
          ptsY.push(y);
          ptsRadius.push(0.85 + falloff * 0.8 + jitter * 0.25);
          ptsAlpha.push(falloff * (0.28 + jitter * 0.14));
          ptsPhase.push(jitter * Math.PI * 2);
        }
      }

      count = ptsX.length;
      baseX = new Float32Array(ptsX);
      baseY = new Float32Array(ptsY);
      curX = new Float32Array(ptsX);
      curY = new Float32Array(ptsY);
      velX = new Float32Array(count);
      velY = new Float32Array(count);
      baseRadius = new Float32Array(ptsRadius);
      baseAlpha = new Float32Array(ptsAlpha);
      phaseArr = new Float32Array(ptsPhase);
    };

    const drawStatic = () => {
      ctx.clearRect(0, 0, width, height);
      for (let i = 0; i < count; i += 1) {
        const a = Math.min(0.46, baseAlpha[i] + palette.alphaLift * 0.65);
        ctx.fillStyle = `rgba(${palette.baseR}, ${palette.baseG}, ${palette.baseB}, ${a.toFixed(3)})`;
        ctx.beginPath();
        ctx.arc(baseX[i], baseY[i], baseRadius[i], 0, Math.PI * 2);
        ctx.fill();
      }
    };

    const stepFrame = (now: number) => {
      rafId = null;
      if (document.hidden) return;
      if (reducedMotion) {
        drawStatic();
        return;
      }

      const pointerFresh = pointerActive && now - lastMoveTime < 1400;

      if (pointerActive) {
        if (smoothPx < -1000) {
          smoothPx = targetPx;
          smoothPy = targetPy;
        } else {
          smoothPx += (targetPx - smoothPx) * 0.35;
          smoothPy += (targetPy - smoothPy) * 0.35;
        }
      }
      wakeVx *= 0.86;
      wakeVy *= 0.86;

      const influenceRadius = isMobile
        ? INFLUENCE_RADIUS_MOBILE
        : INFLUENCE_RADIUS_DESKTOP;
      const influenceSq = influenceRadius * influenceRadius;
      const timeSec = now * 0.0014;

      ctx.clearRect(0, 0, width, height);

      let maxEnergy = 0;

      for (let i = 0; i < count; i += 1) {
        const bx = baseX[i];
        const by = baseY[i];
        let ox = bx;
        let oy = by;
        let proximity = 0;

        if (pointerActive) {
          const dx = bx - smoothPx;
          const dy = by - smoothPy;
          const distSq = dx * dx + dy * dy;

          if (distSq < influenceSq && distSq > 0.001) {
            const dist = Math.sqrt(distSq);
            const t = 1 - dist / influenceRadius;
            const falloff = t * t * (3 - 2 * t);
            const wave = Math.sin(phaseArr[i] + timeSec) * 1.4;
            const push = falloff * (isMobile ? 14 : 21) + wave * falloff;

            ox += (dx / dist) * push + wakeVx * falloff * 0.45;
            oy += (dy / dist) * push + wakeVy * falloff * 0.45;
            proximity = falloff;
          }
        }

        const ax = (ox - curX[i]) * SPRING_STIFFNESS;
        const ay = (oy - curY[i]) * SPRING_STIFFNESS;
        velX[i] = (velX[i] + ax) * SPRING_DAMPING;
        velY[i] = (velY[i] + ay) * SPRING_DAMPING;
        curX[i] += velX[i];
        curY[i] += velY[i];

        const energy =
          Math.abs(ox - curX[i]) +
          Math.abs(oy - curY[i]) +
          Math.abs(velX[i]) +
          Math.abs(velY[i]);
        if (energy > maxEnergy) {
          maxEnergy = energy;
        }

        const radius = baseRadius[i] + proximity * 0.95;
        const alpha = Math.min(
          0.74,
          baseAlpha[i] + palette.alphaLift + proximity * 0.34
        );

        if (proximity > 0.03) {
          const blend = Math.min(0.68, proximity * 0.85);
          const r = Math.round(
            palette.baseR + (palette.accentR - palette.baseR) * blend
          );
          const g = Math.round(
            palette.baseG + (palette.accentG - palette.baseG) * blend
          );
          const b = Math.round(
            palette.baseB + (palette.accentB - palette.baseB) * blend
          );
          ctx.fillStyle = `rgba(${r}, ${g}, ${b}, ${alpha.toFixed(3)})`;
        } else {
          ctx.fillStyle = `rgba(${palette.baseR}, ${palette.baseG}, ${palette.baseB}, ${alpha.toFixed(3)})`;
        }

        ctx.beginPath();
        ctx.arc(curX[i], curY[i], radius, 0, Math.PI * 2);
        ctx.fill();
      }

      if (
        pointerFresh ||
        maxEnergy > SETTLE_EPSILON ||
        Math.abs(wakeVx) > 0.05 ||
        Math.abs(wakeVy) > 0.05
      ) {
        rafId = window.requestAnimationFrame(stepFrame);
      }
    };

    const startLoop = () => {
      if (reducedMotion || document.hidden || rafId !== null) return;
      rafId = window.requestAnimationFrame(stepFrame);
    };

    const handlePointerMove = (event: PointerEvent) => {
      if (reducedMotion) return;
      const rect = canvas.getBoundingClientRect();
      const nx = event.clientX - rect.left;
      const ny = event.clientY - rect.top;
      const inside =
        nx >= -80 &&
        nx <= rect.width + 80 &&
        ny >= -80 &&
        ny <= rect.height + 80;

      if (!inside) {
        pointerActive = false;
        return;
      }

      if (prevPx > -1000) {
        wakeVx = Math.max(-18, Math.min(18, nx - prevPx));
        wakeVy = Math.max(-18, Math.min(18, ny - prevPy));
      }
      prevPx = nx;
      prevPy = ny;
      targetPx = nx;
      targetPy = ny;
      pointerActive = true;
      lastMoveTime = performance.now();
      startLoop();
    };

    const handlePointerLeave = () => {
      pointerActive = false;
      prevPx = -9999;
      prevPy = -9999;
      startLoop();
    };

    const handleResize = () => {
      buildGrid();
      drawStatic();
      if (pointerActive) startLoop();
    };

    const handleThemeChange = () => {
      palette = getFieldPalette();
      if (reducedMotion || rafId === null) {
        drawStatic();
      }
    };

    const handleMotionChange = (event: MediaQueryListEvent) => {
      reducedMotion = event.matches;
      if (reducedMotion && rafId !== null) {
        window.cancelAnimationFrame(rafId);
        rafId = null;
      }
      drawStatic();
    };

    const handleVisibility = () => {
      if (document.hidden && rafId !== null) {
        window.cancelAnimationFrame(rafId);
        rafId = null;
      } else if (!document.hidden && !reducedMotion) {
        startLoop();
      }
    };

    buildGrid();
    drawStatic();

    const resizeObserver =
      typeof ResizeObserver !== "undefined"
        ? new ResizeObserver(handleResize)
        : null;
    resizeObserver?.observe(canvas);

    window.addEventListener("pointermove", handlePointerMove, { passive: true });
    window.addEventListener("pointerleave", handlePointerLeave);
    window.addEventListener("blur", handlePointerLeave);
    window.addEventListener("mrl-theme-change", handleThemeChange);
    document.addEventListener("visibilitychange", handleVisibility);
    motionQuery.addEventListener("change", handleMotionChange);

    return () => {
      if (rafId !== null) {
        window.cancelAnimationFrame(rafId);
      }
      resizeObserver?.disconnect();
      window.removeEventListener("pointermove", handlePointerMove);
      window.removeEventListener("pointerleave", handlePointerLeave);
      window.removeEventListener("blur", handlePointerLeave);
      window.removeEventListener("mrl-theme-change", handleThemeChange);
      document.removeEventListener("visibilitychange", handleVisibility);
      motionQuery.removeEventListener("change", handleMotionChange);
    };
  }, []);

  return (
    <canvas
      ref={canvasRef}
      aria-hidden="true"
      data-testid="dot-field-canvas"
      className={`pointer-events-none block h-full w-full ${className}`}
    />
  );
}
