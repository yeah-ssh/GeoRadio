import React from "react";
import { AbsoluteFill, Audio, interpolate, OffthreadVideo, Sequence, spring, staticFile, useCurrentFrame, useVideoConfig } from "remotion";
import { Bokeh } from "../components/Bokeh";
import { fadeIn, fadeOut, Kinetic } from "../components/Kinetic";
import { Phone } from "../components/Phone";
import { Ribbon } from "../components/Ribbon";
import M from "../data/manifest.json";
import { C, FONT } from "../theme";

const D = M.demo;
export const DEMO_LEN = Math.ceil(D.length * 30);
const fr = (sec: number) => Math.round(sec * 30);

const active = <T extends { at: number }>(list: T[], t: number): T | undefined => {
  let cur: T | undefined;
  for (const x of list) if (x.at <= t) cur = x;
  return cur;
};

const Title: React.FC = () => {
  const f = useCurrentFrame();
  return (
    <AbsoluteFill style={{ alignItems: "center", justifyContent: "center", flexDirection: "column", gap: 24, opacity: fadeOut(f, fr(D.title) - 12, 12) }}>
      <div style={{ display: "flex", alignItems: "center", gap: 18, opacity: fadeIn(f, 0, 8) }}>
        <div style={{ width: 22, height: 22, borderRadius: 11, background: C.red, boxShadow: `0 0 24px ${C.red}`, opacity: 0.5 + 0.5 * Math.round((Math.sin(f / 5) + 1) / 2) }} />
        <div style={{ fontFamily: FONT, fontSize: 40, fontWeight: 700, color: C.white }}>Live demo</div>
      </div>
      <Kinetic text="The real app, start to finish." at={6} size={96} />
      <Kinetic text="Recorded as it ran. Geo's voice is its real voice." at={22} size={40} weight={500} color={C.mute} stagger={1.5} />
    </AbsoluteFill>
  );
};

const StepText: React.FC = () => {
  const f = useCurrentFrame();
  const { fps } = useVideoConfig();
  const t = f / 30;
  const idx = D.steps.findLastIndex((s) => s.at <= t);
  if (idx < 0) return null;
  const st = D.steps[idx];
  const since = f - fr(st.at);
  const p = spring({ frame: since, fps, config: { damping: 20, stiffness: 120 } });
  return (
    <div style={{ position: "absolute", left: 150, top: 250, width: 900 }}>
      <div style={{ fontFamily: FONT, fontSize: 30, fontWeight: 700, color: C.yellow, opacity: p, marginBottom: 6 }}>
        {idx + 1} of {D.steps.length}
      </div>
      <div key={idx}>
        <Kinetic text={st.title} at={0} size={st.title.length > 24 ? 64 : 78} align="left" maxWidth={900} style={{ opacity: 1 }} />
        <div style={{ height: 16 }} />
        <Kinetic text={st.sub} at={8} size={38} weight={500} color={C.mute} align="left" maxWidth={820} stagger={1.2} lineHeight={1.3} />
      </div>
    </div>
  );
};

const Subtitle: React.FC = () => {
  const f = useCurrentFrame();
  const t = f / 30;
  const cur = [...D.subs].reverse().find((s) => s.at <= t && t < s.at + Math.max(s.dur, 2.2) + 0.4);
  if (!cur) return null;
  const since = f - fr(cur.at);
  const o = fadeIn(f, fr(cur.at), 6) * fadeOut(f, fr(cur.at + Math.max(cur.dur, 2.2) + 0.1), 8);
  const geo = cur.who === "Geo";
  // reveal the words at speaking pace, like the app's live caption
  const words = cur.text.split(" ");
  const shown = geo ? Math.ceil(words.length * Math.min(1, (t - cur.at) / Math.max(0.5, cur.dur * 0.92))) : words.length;
  const lvl = geo && t < cur.at + cur.dur ? 0.35 + 0.45 * Math.abs(Math.sin(f / 3.1) * Math.sin(f / 7.3)) : 0.05;
  return (
    <div style={{ position: "absolute", left: 150, top: 640, width: 860, opacity: o, transform: `translateY(${(1 - Math.min(1, since / 8)) * 16}px)` }}>
      <div style={{ display: "flex", alignItems: "center", gap: 18, marginBottom: 14 }}>
        <div
          style={{
            fontFamily: FONT,
            fontSize: 26,
            fontWeight: 800,
            color: geo ? C.night : C.white,
            background: geo ? C.yellow : cur.who === "Tap" ? C.green : "rgba(243,245,247,0.16)",
            borderRadius: 999,
            padding: "6px 20px 2px",
          }}
        >
          {geo ? "Geo" : cur.who === "Tap" ? "You tap" : "You say"}
        </div>
        {geo && <Ribbon width={200} height={44} level={lvl} glow={false} />}
      </div>
      <div style={{ fontFamily: FONT, fontSize: cur.text.length > 160 ? 34 : 42, fontWeight: 600, color: C.white, lineHeight: 1.3 }}>
        {words.map((w, i) => (
          <span key={i} style={{ opacity: i < shown ? 1 : 0.22 }}>
            {w}{" "}
          </span>
        ))}
      </div>
    </div>
  );
};

const SceneLabel: React.FC = () => {
  const f = useCurrentFrame();
  const t = f / 30;
  const cur = active(D.labels, t);
  if (!cur) return null;
  return (
    <div style={{ position: "absolute", left: 150, top: 150, display: "flex", alignItems: "center", gap: 14, opacity: fadeIn(f, fr(cur.at), 10) }}>
      <div style={{ width: 14, height: 14, borderRadius: 7, background: C.red, boxShadow: `0 0 14px ${C.red}` }} />
      <div style={{ fontFamily: FONT, fontSize: 28, fontWeight: 600, color: C.mute }}>{cur.text}</div>
    </div>
  );
};

const SpeedBadge: React.FC = () => {
  const f = useCurrentFrame();
  const t = f / 30;
  const seg = D.segments.find((s) => s.at <= t && t < s.at + s.dur);
  if (!seg || seg.rate === 1) return null;
  const o = fadeIn(f, fr(seg.at), 5);
  return (
    <div
      style={{
        position: "absolute",
        left: 1100,
        top: 66,
        fontFamily: FONT,
        fontSize: 26,
        fontWeight: 800,
        color: C.night,
        background: C.white,
        borderRadius: 999,
        padding: "6px 18px 2px",
        opacity: o,
        zIndex: 5,
      }}
    >
      {seg.rate}× speed
    </div>
  );
};

const PhoneFeed: React.FC = () => {
  const f = useCurrentFrame();
  const { fps } = useVideoConfig();
  const enter = spring({ frame: f - fr(D.title) + 10, fps, config: { damping: 22, stiffness: 80 } });
  const float = Math.sin(f / 70) * 2.5;
  // small punch-in at every cut so a jump in the recording reads as an edit
  const cut = D.segments.reduce((acc, s) => (fr(s.at) <= f ? fr(s.at) : acc), 0);
  const punch = 1 + 0.018 * Math.exp(-(f - cut) / 6);
  return (
    <div
      style={{
        position: "absolute",
        left: 1130,
        top: 44,
        transform: `perspective(1800px) rotateY(${-7 + float}deg) translateY(${(1 - enter) * 160}px) scale(${punch})`,
        opacity: enter,
      }}
    >
      <Phone height={992}>
        {D.segments.map((s, i) => (
          <Sequence key={i} from={fr(s.at)} durationInFrames={Math.max(1, fr(s.at + s.dur) - fr(s.at))} layout="none">
            <OffthreadVideo
              src={staticFile(`media/${s.scene}.mp4`)}
              startFrom={fr(s.from)}
              playbackRate={s.rate}
              muted
              style={{ width: "100%", height: "100%", objectFit: "cover", position: "absolute", inset: 0 }}
            />
          </Sequence>
        ))}
      </Phone>
    </div>
  );
};

export const Demo: React.FC = () => {
  const f = useCurrentFrame();
  const bg = interpolate(f, [0, 30], [0, 1], { extrapolateRight: "clamp" }) * fadeOut(f, DEMO_LEN - 18, 18);
  return (
    <AbsoluteFill style={{ background: C.night }}>
      <AbsoluteFill style={{ opacity: bg }}>
        <Bokeh intensity={0.35} drift={0.3} tint="radial-gradient(60% 70% at 70% 50%, rgba(10,107,75,0.20), rgba(0,0,0,0) 70%)" />
      </AbsoluteFill>
      <Sequence durationInFrames={fr(D.title)}>
        <Title />
      </Sequence>
      {f >= fr(D.title) - 10 && (
        <AbsoluteFill style={{ opacity: fadeOut(f, DEMO_LEN - 18, 18) }}>
          <PhoneFeed />
          <SpeedBadge />
          <SceneLabel />
          <StepText />
          <Subtitle />
        </AbsoluteFill>
      )}
      {D.audio.map((a, i) => (
        <Sequence key={i} from={fr(a.at)} durationInFrames={Math.max(1, fr(a.dur) + 1)} layout="none">
          <Audio src={staticFile(a.src)} volume={a.vol} />
        </Sequence>
      ))}
    </AbsoluteFill>
  );
};
