import React from "react";
import { AbsoluteFill, interpolate, spring, useCurrentFrame, useVideoConfig } from "remotion";
import { Bokeh } from "../components/Bokeh";
import { fadeIn, fadeOut, Kinetic } from "../components/Kinetic";
import { C, FONT } from "../theme";

export const STACK_LEN = 570;

type Node = { id: string; x: number; y: number; w: number; h: number; title: string; lines: string[]; color: string; at: number };

const NODES: Node[] = [
  { id: "phone", x: 100, y: 330, w: 470, h: 330, title: "Your phone", color: C.yellow, at: 30,
    lines: ["Android Chrome, nothing to install", "“Hey Geo” wake word, Web Speech", "MapLibre + OpenFreeMap 3D map", "Live GPS, mic and Web Audio"] },
  { id: "server", x: 760, y: 330, w: 450, h: 330, title: "Geo server", color: C.white, at: 70,
    lines: ["Python, FastAPI, WebSockets", "Director: who speaks, and when", "Intents in 4 languages", "Resumable sessions, SQLite memory"] },
  { id: "sarvam", x: 1330, y: 150, w: 480, h: 220, title: "Sarvam AI", color: C.yellow, at: 115,
    lines: ["Saaras v3: speech to text", "Sarvam-105B: conversation, 13 tools", "Bulbul v3: Geo's voice"] },
  { id: "tomtom", x: 1330, y: 420, w: 480, h: 180, title: "TomTom", color: C.red, at: 150,
    lines: ["Live traffic, routing, search", "OSRM fallback when it's down"] },
  { id: "data", x: 1330, y: 650, w: 480, h: 180, title: "Open data", color: C.blue, at: 185,
    lines: ["OpenStreetMap: 1,818 offices", "Wikipedia, Google News, Open-Meteo"] },
];

const Box: React.FC<{ n: Node }> = ({ n }) => {
  const f = useCurrentFrame();
  const { fps } = useVideoConfig();
  const p = spring({ frame: f - n.at, fps, config: { damping: 20, stiffness: 120 } });
  return (
    <div
      style={{
        position: "absolute",
        left: n.x,
        top: n.y,
        width: n.w,
        height: n.h,
        borderRadius: 22,
        background: "rgba(34,39,46,0.82)",
        border: `2px solid ${n.color}55`,
        boxShadow: `0 20px 60px rgba(0,0,0,.45), 0 0 40px ${n.color}18`,
        padding: "24px 30px",
        boxSizing: "border-box",
        opacity: p,
        transform: `translateY(${(1 - p) * 40}px) scale(${0.94 + 0.06 * p})`,
        fontFamily: FONT,
      }}
    >
      <div style={{ fontSize: 38, fontWeight: 800, color: n.color, marginBottom: 10 }}>{n.title}</div>
      {n.lines.map((l, i) => (
        <div key={i} style={{ fontSize: 25, fontWeight: 500, color: C.white, opacity: 0.86 * fadeIn(f, n.at + 8 + i * 5, 10), lineHeight: 1.5 }}>
          {l}
        </div>
      ))}
    </div>
  );
};

const mid = (n: Node, side: "l" | "r") => ({ x: side === "l" ? n.x : n.x + n.w, y: n.y + n.h / 2 });
const by = (id: string) => NODES.find((n) => n.id === id)!;

const Wire: React.FC<{ a: string; b: string; at: number; label?: string; color?: string }> = ({ a, b, at, label, color = C.yellow }) => {
  const f = useCurrentFrame();
  const A = mid(by(a), "r");
  const B = mid(by(b), "l");
  const cx = (A.x + B.x) / 2;
  const d = `M${A.x},${A.y} C${cx},${A.y} ${cx},${B.y} ${B.x},${B.y}`;
  const draw = interpolate(f, [at, at + 22], [0, 1], { extrapolateLeft: "clamp", extrapolateRight: "clamp" });
  const len = 900;
  return (
    <g>
      <path d={d} stroke={`${color}44`} strokeWidth={4} fill="none" strokeDasharray={len} strokeDashoffset={len * (1 - draw)} />
      {draw >= 1 && (
        <path d={d} stroke={color} strokeWidth={4} fill="none" strokeDasharray="10 28" strokeDashoffset={-f * 2.4} strokeLinecap="round" />
      )}
      {label && (
        <text x={cx} y={(A.y + B.y) / 2 - 18} fill={C.mute} fontSize={24} fontFamily={FONT} fontWeight={600} textAnchor="middle" opacity={draw}>
          {label}
        </text>
      )}
    </g>
  );
};

const Chips: React.FC = () => {
  const f = useCurrentFrame();
  const chips = [
    { t: "Python", c: C.yellow },
    { t: "JavaScript", c: C.yellow },
    { t: "HTML + CSS", c: C.yellow },
    { t: "SQLite", c: C.yellow },
    { t: "71 unit tests", c: C.white },
    { t: "7 real-browser tests", c: C.white },
    { t: "₹0 on free tiers", c: C.white },
  ];
  return (
    <div style={{ position: "absolute", left: 120, right: 110, top: 900, display: "flex", gap: 18, flexWrap: "wrap" }}>
      {chips.map((c, i) => {
        const o = fadeIn(f, 250 + i * 9, 10);
        return (
          <div
            key={c.t}
            style={{
              fontFamily: FONT,
              fontSize: 30,
              fontWeight: 700,
              color: c.c,
              border: `2px solid ${c.c}66`,
              borderRadius: 999,
              padding: "10px 28px 5px",
              opacity: o,
              transform: `translateY(${(1 - o) * 20}px)`,
            }}
          >
            {c.t}
          </div>
        );
      })}
    </div>
  );
};

export const Stack: React.FC = () => {
  const f = useCurrentFrame();
  const out = fadeOut(f, STACK_LEN - 24, 24);
  return (
    <AbsoluteFill style={{ background: C.night, opacity: out }}>
      <Bokeh intensity={0.25} drift={0.3} />
      <div style={{ position: "absolute", left: 120, top: 70 }}>
        <Kinetic text="How it's built" at={0} size={78} align="left" />
        <div style={{ height: 6 }} />
        <Kinetic text="Real-time voice over one WebSocket. Every service on a free tier." at={14} size={34} weight={500} color={C.mute} align="left" maxWidth={1200} stagger={1.5} />
      </div>
      <svg width={1920} height={1080} style={{ position: "absolute", inset: 0 }}>
        <Wire a="phone" b="server" at={55} label="WebSocket" />
        <Wire a="server" b="sarvam" at={105} />
        <Wire a="server" b="tomtom" at={140} color={C.red} />
        <Wire a="server" b="data" at={175} color={C.blue} />
      </svg>
      {NODES.map((n) => (
        <Box key={n.id} n={n} />
      ))}
      <Chips />
    </AbsoluteFill>
  );
};
