import React from "react";
import { AbsoluteFill, interpolate, Sequence, spring, useCurrentFrame, useVideoConfig } from "remotion";
import { Bokeh } from "../components/Bokeh";
import { fadeIn, fadeOut, Kinetic } from "../components/Kinetic";
import { C, FONT } from "../theme";

export const PROBLEM_LEN = 330;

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
  const minute = Math.min(42, 38 + Math.floor(f / 11));
  const o = fadeIn(f, 6, 18) * fadeOut(f, 74);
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
  const o = fadeOut(f, 122);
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
        <Bokeh intensity={interpolate(f, [0, 150, 260, 330], [0.6, 1.2, 0.7, 0.3])} />
      </AbsoluteFill>
      <Sequence from={0} durationInFrames={85}>
        <Clock />
      </Sequence>
      <Sequence from={85} durationInFrames={135}>
        <Minutes />
      </Sequence>
      <Sequence from={220} durationInFrames={110}>
        <Thesis />
      </Sequence>
    </AbsoluteFill>
  );
};
