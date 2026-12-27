/* Copyright (c) 2026 Sayan. All Rights Reserved. */
import { useEffect, useRef } from 'react';

export type OrbMode = 'idle' | 'listening' | 'thinking' | 'speaking' | 'error';

type Dot = {
  theta: number;
  phi: number;
  radius: number;
  speed: number;
  size: number;
};

const COUNT = 420;

function makeDots(): Dot[] {
  const dots: Dot[] = [];
  for (let i = 0; i < COUNT; i++) {
    const phi = Math.acos(1 - (2 * (i + 0.5)) / COUNT);
    const theta = Math.PI * (1 + Math.sqrt(5)) * i;
    dots.push({
      theta,
      phi,
      radius: 0.85 + Math.random() * 0.25,
      speed: 0.4 + Math.random() * 0.9,
      size: 1.0 + Math.random() * 1.9,
    });
  }
  return dots;
}

export function NeuralOrb({ mode, color }: { mode: OrbMode; color: string }) {
  const canvasRef = useRef<HTMLCanvasElement | null>(null);
  const modeRef = useRef(mode);
  const colorRef = useRef(color);

  useEffect(() => {
    modeRef.current = mode;
    colorRef.current = color;
  }, [mode, color]);

  useEffect(() => {
    const canvas = canvasRef.current;
    if (!canvas) return;
    const ctx = canvas.getContext('2d');
    if (!ctx) return;

    const dots = makeDots();
    let raf = 0;
    let t = 0;

    const render = () => {
      const m = modeRef.current;
      const c = colorRef.current;
      const speed = m === 'thinking' ? 0.032 : m === 'listening' ? 0.024 : m === 'speaking' ? 0.028 : 0.011;
      t += speed;

      const w = canvas.width;
      const h = canvas.height;
      const cx = w / 2;
      const cy = h / 2;
      ctx.clearRect(0, 0, w, h);

      const pulse =
        m === 'speaking'
          ? 1 + Math.sin(t * 7) * 0.1
          : m === 'listening'
            ? 1 + Math.sin(t * 5) * 0.06
            : m === 'thinking'
              ? 0.92 + Math.sin(t * 4) * 0.07
              : 1 + Math.sin(t * 2) * 0.025;
      const baseR = Math.min(w, h) * 0.28 * pulse;

      // Ambient glow
      const glow = ctx.createRadialGradient(cx, cy, baseR * 0.1, cx, cy, baseR * 1.65);
      glow.addColorStop(0, `${c}55`);
      glow.addColorStop(0.55, `${c}1f`);
      glow.addColorStop(1, 'transparent');
      ctx.fillStyle = glow;
      ctx.beginPath();
      ctx.arc(cx, cy, baseR * 1.65, 0, Math.PI * 2);
      ctx.fill();

      // Rotating rings
      ctx.save();
      ctx.translate(cx, cy);
      ctx.strokeStyle = `${c}44`;
      ctx.lineWidth = 1.25;
      ctx.rotate(t * 0.8);
      ctx.beginPath();
      ctx.ellipse(0, 0, baseR * 1.32, baseR * 0.48, 0.35, 0, Math.PI * 2);
      ctx.stroke();
      ctx.rotate(-t * 1.5);
      ctx.strokeStyle = `${c}33`;
      ctx.beginPath();
      ctx.ellipse(0, 0, baseR * 1.44, baseR * 0.4, -0.5, 0, Math.PI * 2);
      ctx.stroke();
      ctx.restore();

      // 3D Fibonacci particle sphere
      const proj = dots.map((d) => {
        const wobble = Math.sin(t * d.speed * 2 + d.phi * 4) * (m === 'speaking' ? 0.12 : 0.045);
        const r = baseR * (d.radius + wobble);
        const th = d.theta + t * 0.9;
        const x = r * Math.sin(d.phi) * Math.cos(th);
        const y = r * Math.cos(d.phi);
        const z = r * Math.sin(d.phi) * Math.sin(th);
        const scale = 2.6 / (3.4 - z / baseR);
        return { x: cx + x * scale, y: cy + y * scale, z, scale, size: d.size };
      });
      proj.sort((a, b) => a.z - b.z);

      for (const p of proj) {
        const alpha = Math.max(0.15, Math.min(0.95, 0.45 + p.z / (baseR * 1.6)));
        ctx.fillStyle = c;
        ctx.globalAlpha = alpha;
        ctx.beginPath();
        ctx.arc(p.x, p.y, p.size * p.scale * 0.78, 0, Math.PI * 2);
        ctx.fill();
      }
      ctx.globalAlpha = 1;

      raf = requestAnimationFrame(render);
    };

    raf = requestAnimationFrame(render);
    return () => cancelAnimationFrame(raf);
  }, []);

  return <canvas ref={canvasRef} width={340} height={340} style={{ width: 320, height: 320 }} />;
}
