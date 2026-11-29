import React from "react";
import { AbsoluteFill, interpolate, OffthreadVideo, Sequence, spring, staticFile, useCurrentFrame, useVideoConfig } from "remotion";
import { Bokeh } from "../components/Bokeh";
import { fadeIn, fadeOut, Kinetic } from "../components/Kinetic";
import { Phone, SignPanel } from "../components/Phone";
import { Ribbon } from "../components/Ribbon";
import M from "../data/manifest.json";
import { C, FONT, s } from "../theme";

export const REVEAL_LEN = 597;

const Logo: React.FC = () => {
  const f = useCurrentFrame();
  const { fps } = useVideoConfig();
  const draw = interpolate(f, [0, 50], [0, 1], { extrapolateLeft: "clamp", extrapolateRight: "clamp" });
  const lvl = 0.25 + 0.55 * Math.abs(Math.sin(f / 9)) * interpolate(f, [0, 40, 60], [0.3, 1, 0.5], { extrapolateRight: "clamp" });
  const sign = spring({ frame: f - 52, fps, config: { damping: 14, stiffness: 120 } });
  const rise = interpolate(f, [52, 80], [0, -150], { extrapolateLeft: "clamp", extrapolateRight: "clamp" });
  const out = fadeOut(f, 200, 16);
  return (
    <AbsoluteFill style={{ alignItems: "center", justifyContent: "center", opacity: out }}>
      <div style={{ position: "absolute", top: 450 + rise * 0.0 + 0 }}>
        <Ribbon width={1300} height={180} level={lvl} reveal={draw} />
      </div>
      <div style={{ transform: `scale(${0.6 + 0.4 * sign}) translateY(${-40}px)`, opacity: sign, zIndex: 2 }}>
        <SignPanel pad={40}>
          <div style={{ fontFamily: FONT, fontWeight: 800, fontSize: 190, color: C.white, lineHeight: 1, letterSpacing: "-0.03em", padding: "6px 30px 0" }}>Geo</div>
        </SignPanel>
      </div>
      <div style={{ position: "absolute", top: 690 }}>
        <Kinetic text="A co-passenger that talks." at={84} size={70} weight={700} />
      </div>
    </AbsoluteFill>
  );
};

const Pillars: React.FC = () => {
  const f = useCurrentFrame();
  const langs = ["English", "हिन्दी", "ಕನ್ನಡ", "தமிழ்"];
  return (
    <AbsoluteFill style={{ alignItems: "center", justifyContent: "center", flexDirection: "column", gap: 60, opacity: fadeOut(f, 112) }}>
      <Kinetic text="Voice first. Hands free. Made for Indian roads." at={0} size={80} maxWidth={1800} />
      <div style={{ display: "flex", gap: 34 }}>
        {langs.map((l, i) => (
          <div
            key={l}
            style={{
              fontFamily: FONT,
              fontWeight: 700,
              fontSize: 54,
              color: C.night,
              background: C.yellow,
              borderRadius: 999,
              padding: "10px 40px 4px",
              opacity: fadeIn(f, 34 + i * 7, 8),
              transform: `translateY(${(1 - fadeIn(f, 34 + i * 7, 8)) * 30}px)`,
            }}
          >
            {l}
          </div>
        ))}
      </div>
    </AbsoluteFill>
  );
};

type Mk = Record<string, number>;
const marks = (scene: string): Mk => (M.scenes as unknown as Record<string, { marks: Mk }>)[scene].marks;

const Feature: React.FC<{ scene: string; from: number; title: string; sub: string; flip?: boolean }> = ({ scene, from, title, sub, flip }) => {
  const f = useCurrentFrame();
  const { fps } = useVideoConfig();
  const p = spring({ frame: f, fps, config: { damping: 22, stiffness: 90 } });
  const o = fadeOut(f, 116, 12);
  const tilt = interpolate(f, [0, 135], [flip ? -10 : 10, flip ? -4 : 4]);
  return (
    <AbsoluteFill style={{ opacity: o }}>
      <div
        style={{
          position: "absolute",
          [flip ? "left" : "right"]: 230,
          top: 70,
          transform: `perspective(1600px) rotateY(${tilt}deg) translateY(${(1 - p) * 140}px)`,
          opacity: p,
        }}
      >
        <Phone height={940}>
          <OffthreadVideo src={staticFile(`media/${scene}.mp4`)} startFrom={s(from)} muted style={{ width: "100%", height: "100%", objectFit: "cover" }} />
        </Phone>
      </div>
      <div style={{ position: "absolute", [flip ? "right" : "left"]: 200, top: 360, width: 760 }}>
        <Kinetic text={title} at={6} size={86} align="left" maxWidth={760} />
        <div style={{ height: 26 }} />
        <Kinetic text={sub} at={22} size={42} weight={500} color={C.mute} align="left" maxWidth={720} stagger={1.5} lineHeight={1.25} />
      </div>
    </AbsoluteFill>
  );
};

export const Reveal: React.FC = () => {
  const f = useCurrentFrame();
  return (
    <AbsoluteFill style={{ background: C.night }}>
      <AbsoluteFill style={{ opacity: interpolate(f, [200, 260], [0, 0.7], { extrapolateLeft: "clamp", extrapolateRight: "clamp" }) }}>
        <Bokeh intensity={0.5} drift={0.4} />
      </AbsoluteFill>
      <Sequence durationInFrames={216}>
        <Logo />
      </Sequence>
      <Sequence from={216} durationInFrames={125}>
        <Pillars />
      </Sequence>
      <Sequence from={341} durationInFrames={128}>
        <Feature scene="drive" from={marks("drive").preview - 0.3} title="Say where you're going." sub="No typing. Geo hears you, finds the place and picks the fastest route in live traffic." />
      </Sequence>
      <Sequence from={469} durationInFrames={128}>
        <Feature scene="demo" flip from={marks("demo").companion_question - 0.3} title="Stuck? Geo keeps you company." sub="Companies around you, food on the way, local news. Just ask." />
      </Sequence>
    </AbsoluteFill>
  );
};
