import React from "react";
import { AbsoluteFill, interpolate, Sequence, spring, useCurrentFrame, useVideoConfig } from "remotion";
import { Bokeh } from "../components/Bokeh";
import { fadeIn, fadeOut, Kinetic } from "../components/Kinetic";
import { C, FONT } from "../theme";

export const PROBLEM_LEN = 810;

const Center: React.FC<{ children: React.ReactNode; style?: React.CSSProperties }> = ({ children, style }) => (
  <AbsoluteFill style={{ alignItems: "center", justifyContent: "center", flexDirection: "column", gap: 26, ...style }}>{children}</AbsoluteFill>
);

const Source: React.FC<{ at: number; text: string }> = ({ at, text }) => {
  const f = useCurrentFrame();
  return (
    <div style={{ position: "absolute", bottom: 70, left: 0, right: 0, textAlign: "center", fontFamily: FONT, fontSize: 22, color: C.mute, opacity: fadeIn(f, at, 15) * 0.8 }}>
      {text}
    </div>
  );
};

const Clock: React.FC = () => {
  const f = useCurrentFrame();
  const minute = Math.min(42, 38 + Math.floor(f / 14));
  const o = fadeIn(f, 6, 18) * fadeOut(f, 100);
  return (
    <Center style={{ opacity: o }}>
      <div style={{ fontFamily: FONT, fontWeight: 800, fontSize: 210, color: C.white, letterSpacing: "-0.03em", fontVariantNumeric: "tabular-nums", lineHeight: 1 }}>
        7:{minute} <span style={{ fontSize: 90, fontWeight: 600, color: C.mute }}>pm</span>
      </div>
      <Kinetic text="Silk Board Junction, Bengaluru." at={22} size={46} weight={500} color={C.mute} />
    </Center>
  );
};

const Minutes: React.FC = () => {
  const f = useCurrentFrame();
  const { fps } = useVideoConfig();
  const p = spring({ frame: f - 4, fps, config: { damping: 30, stiffness: 40 } });
  const n = Math.round(36 * p);
  const o = fadeOut(f, 128);
  return (
    <Center style={{ opacity: o }}>
      <div style={{ fontFamily: FONT, fontWeight: 800, fontSize: 300, color: C.red, lineHeight: 0.9, fontVariantNumeric: "tabular-nums", textShadow: "0 0 80px rgba(214,40,40,0.45)" }}>
        {n}<span style={{ fontSize: 120, fontWeight: 700 }}> min</span>
      </div>
      <Kinetic text="to drive just 10 km in Bengaluru." at={16} size={64} weight={600} />
      <Source at={30} text="Source: TomTom Traffic Index 2025" />
    </Center>
  );
};

const Days: React.FC = () => {
  const f = useCurrentFrame();
  return (
    <Center style={{ opacity: fadeOut(f, 118) }}>
      <Kinetic text="The world's second most congested city." at={0} size={84} />
      <Kinetic text="About seven days a year, lost sitting on the road." at={26} size={52} weight={500} color={C.mute} />
      <Source at={30} text="Source: TomTom Traffic Index 2025" />
    </Center>
  );
};

// A busy map app: tiny text, little buttons, a keyboard. Taps land on it, then it gets struck out.
const BusyPhone: React.FC = () => {
  const f = useCurrentFrame();
  const { fps } = useVideoConfig();
  const enter = spring({ frame: f, fps, config: { damping: 20, stiffness: 90 } });
  const taps = [
    { at: 40, x: 120, y: 70 },
    { at: 70, x: 230, y: 400 },
    { at: 100, x: 90, y: 560 },
    { at: 118, x: 260, y: 610 },
  ];
  const strike = interpolate(f, [150, 168], [0, 1], { extrapolateLeft: "clamp", extrapolateRight: "clamp" });
  return (
    <div style={{ position: "relative", transform: `translateY(${(1 - enter) * 120}px) rotate(-6deg)`, opacity: enter }}>
      <div style={{ width: 340, height: 700, borderRadius: 48, padding: 12, background: "linear-gradient(145deg,#3a3f47,#15181c)", boxShadow: "0 40px 100px rgba(0,0,0,.6)" }}>
        <div style={{ width: "100%", height: "100%", borderRadius: 38, overflow: "hidden", background: "#dfe4ea", position: "relative" }}>
          <svg width="316" height="676" style={{ position: "absolute", inset: 0 }}>
            {Array.from({ length: 14 }, (_, i) => (
              <line key={i} x1={0} y1={i * 52} x2={316} y2={i * 52 + 80} stroke="#fff" strokeWidth={i % 3 ? 4 : 10} />
            ))}
            {Array.from({ length: 8 }, (_, i) => (
              <line key={`v${i}`} x1={i * 46} y1={0} x2={i * 46 - 60} y2={676} stroke="#fff" strokeWidth={i % 2 ? 4 : 9} />
            ))}
            <path d="M40,640 C90,520 200,500 180,360 S260,160 250,40" stroke="#4a7cff" strokeWidth={9} fill="none" />
          </svg>
          <div style={{ position: "absolute", top: 14, left: 12, right: 12, height: 40, borderRadius: 10, background: "#fff", boxShadow: "0 2px 6px rgba(0,0,0,.2)" }} />
          {[0, 1, 2].map((i) => (
            <div key={i} style={{ position: "absolute", top: 64, left: 12 + i * 98, width: 90, height: 26, borderRadius: 13, background: "#fff" }} />
          ))}
          <div style={{ position: "absolute", left: 0, right: 0, bottom: 0, height: 250, background: "#f7f8fa", padding: 14 }}>
            {[0, 1, 2, 3, 4, 5].map((i) => (
              <div key={i} style={{ height: 9, width: `${90 - (i % 3) * 22}%`, background: "#b6bcc6", borderRadius: 4, margin: "9px 0" }} />
            ))}
            <div style={{ display: "grid", gridTemplateColumns: "repeat(10, 1fr)", gap: 4, marginTop: 14 }}>
              {Array.from({ length: 30 }, (_, i) => (
                <div key={i} style={{ height: 22, background: "#d3d8df", borderRadius: 4 }} />
              ))}
            </div>
          </div>
          {taps.map((t, i) => {
            const k = interpolate(f, [t.at, t.at + 18], [0, 1], { extrapolateLeft: "clamp", extrapolateRight: "clamp" });
            if (k <= 0 || k >= 1) return null;
            return (
              <div key={i} style={{ position: "absolute", left: t.x - 30, top: t.y - 30, width: 60, height: 60, borderRadius: 30, border: `5px solid ${C.yellow}`, transform: `scale(${0.4 + k})`, opacity: 1 - k }} />
            );
          })}
        </div>
      </div>
      <svg width={460} height={820} style={{ position: "absolute", left: -60, top: -60, overflow: "visible" }}>
        <line x1={20} y1={780} x2={20 + 420 * strike} y2={780 - 740 * strike} stroke={C.red} strokeWidth={22} strokeLinecap="round" />
      </svg>
    </div>
  );
};

const Eyes: React.FC = () => {
  const f = useCurrentFrame();
  const words = [
    { t: "Tap.", at: 40 },
    { t: "Scroll.", at: 70 },
    { t: "Type.", at: 100 },
  ];
  return (
    <AbsoluteFill style={{ opacity: fadeOut(f, 225) }}>
      <div style={{ position: "absolute", left: 200, top: 190 }}>
        <Kinetic text="And the map still wants your eyes and hands." at={0} size={76} align="left" maxWidth={900} />
        <div style={{ marginTop: 50, display: "flex", gap: 30 }}>
          {words.map((w) => (
            <div key={w.t} style={{ fontFamily: FONT, fontWeight: 800, fontSize: 64, color: C.yellow, opacity: fadeIn(f, w.at, 6) }}>
              {w.t}
            </div>
          ))}
        </div>
        <div style={{ marginTop: 30, fontFamily: FONT, fontSize: 44, fontWeight: 600, color: C.red, opacity: fadeIn(f, 150, 10) }}>
          At 40 km/h, in a crowd of autos and buses.
        </div>
      </div>
      <div style={{ position: "absolute", right: 260, top: 170 }}>
        <BusyPhone />
      </div>
    </AbsoluteFill>
  );
};

const Thesis: React.FC = () => {
  const f = useCurrentFrame();
  return (
    <Center style={{ gap: 18 }}>
      <Kinetic text="Maps were built for screens." at={0} size={104} color={C.mute} />
      <Kinetic text="Driving needs a voice." at={34} size={124} />
      <div style={{ opacity: fadeIn(f, 70) * fadeOut(f, 130, 20), height: 0 }} />
    </Center>
  );
};

export const Problem: React.FC = () => {
  const f = useCurrentFrame();
  const fadeBg = interpolate(f, [0, 40, PROBLEM_LEN - 30, PROBLEM_LEN], [0, 1, 1, 0], { extrapolateRight: "clamp" });
  return (
    <AbsoluteFill style={{ background: C.night }}>
      <AbsoluteFill style={{ opacity: fadeBg }}>
        <Bokeh intensity={interpolate(f, [0, 300, 650, 810], [0.6, 1.2, 0.6, 0.2])} />
      </AbsoluteFill>
      <Sequence from={0} durationInFrames={115}>
        <Clock />
      </Sequence>
      <Sequence from={115} durationInFrames={142}>
        <Minutes />
      </Sequence>
      <Sequence from={257} durationInFrames={132}>
        <Days />
      </Sequence>
      <Sequence from={389} durationInFrames={238}>
        <Eyes />
      </Sequence>
      <Sequence from={627} durationInFrames={183}>
        <Thesis />
      </Sequence>
    </AbsoluteFill>
  );
};
