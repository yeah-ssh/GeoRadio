import React from "react";
import { useCurrentFrame } from "remotion";
import { C } from "../theme";

// Geo's voice ribbon: layered waves inside a capsule envelope, like the app's talk button.
// `level` is 0..1 loudness; `reveal` 0..1 draws it in from the centre.
export const Ribbon: React.FC<{
  width: number;
  height: number;
  level: number;
  reveal?: number;
  color?: string;
  glow?: boolean;
}> = ({ width, height, level, reveal = 1, color = C.yellow, glow = true }) => {
  const f = useCurrentFrame();
  const N = 160;
  const layers = [
    { k: 1.0, sp: 0.11, fr: 2.2, op: 1, w: 5 },
    { k: 0.7, sp: -0.08, fr: 3.1, op: 0.55, w: 3.5 },
    { k: 0.45, sp: 0.15, fr: 4.3, op: 0.35, w: 2.5 },
  ];
  const mid = height / 2;
  const amp = (height / 2) * (0.08 + 0.92 * Math.min(1, level));
  const half = (reveal * width) / 2;
  const paths = layers.map((L) => {
    let d = "";
    for (let i = 0; i <= N; i++) {
      const u = i / N;
      const x = width / 2 - half + u * half * 2;
      const env = Math.pow(Math.sin(Math.PI * u), 1.6);
      const y =
        mid +
        amp * L.k * env * (Math.sin(u * Math.PI * 2 * L.fr + f * L.sp) * 0.7 + Math.sin(u * Math.PI * 2 * L.fr * 2.3 - f * L.sp * 1.7) * 0.3);
      d += `${i ? "L" : "M"}${x.toFixed(1)},${y.toFixed(1)}`;
    }
    return { d, ...L };
  });
  return (
    <svg width={width} height={height} style={{ overflow: "visible", filter: glow ? `drop-shadow(0 0 18px ${color}88)` : undefined }}>
      {paths.map((p, i) => (
        <path key={i} d={p.d} fill="none" stroke={color} strokeOpacity={p.op} strokeWidth={p.w} strokeLinecap="round" />
      ))}
    </svg>
  );
};
