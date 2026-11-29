import React from "react";
import { AbsoluteFill, interpolate, spring, useCurrentFrame, useVideoConfig } from "remotion";
import { Bokeh } from "../components/Bokeh";
import { fadeIn, Kinetic } from "../components/Kinetic";
import { SignPanel } from "../components/Phone";
import { Ribbon } from "../components/Ribbon";
import { C, FONT } from "../theme";

export const OUTRO_LEN = 255;

export const Outro: React.FC = () => {
  const f = useCurrentFrame();
  const { fps } = useVideoConfig();
  const sign = spring({ frame: f - 6, fps, config: { damping: 16, stiffness: 110 } });
  const lvl = 0.2 + 0.5 * Math.abs(Math.sin(f / 10)) * interpolate(f, [0, 200, 300], [1, 0.6, 0.1], { extrapolateRight: "clamp" });
  const end = interpolate(f, [OUTRO_LEN - 30, OUTRO_LEN], [1, 0], { extrapolateLeft: "clamp" });
  return (
    <AbsoluteFill style={{ background: C.night, opacity: end }}>
      <Bokeh intensity={0.45} drift={0.3} />
      <AbsoluteFill style={{ alignItems: "center", justifyContent: "center", flexDirection: "column" }}>
        <div style={{ transform: `scale(${0.7 + 0.3 * sign})`, opacity: sign, marginTop: -80 }}>
          <SignPanel pad={30}>
            <div style={{ fontFamily: FONT, fontWeight: 800, fontSize: 130, color: C.white, lineHeight: 1, padding: "6px 24px 0" }}>Geo</div>
          </SignPanel>
        </div>
        <div style={{ marginTop: 26 }}>
          <Ribbon width={900} height={110} level={lvl} reveal={fadeIn(f, 10, 30)} />
        </div>
        <div style={{ marginTop: 20 }}>
          <Kinetic text="Eyes on the road. Ears on Geo." at={34} size={80} />
        </div>
        <div style={{ marginTop: 60, display: "flex", flexDirection: "column", alignItems: "center", gap: 10, opacity: fadeIn(f, 90, 20) }}>
          <div style={{ fontFamily: FONT, fontSize: 40, fontWeight: 700, color: C.yellow }}>github.com/yeah-ssh/GeoRadio</div>
          <div style={{ fontFamily: FONT, fontSize: 28, fontWeight: 500, color: C.mute }}>Built for the Scalar × Wispr Flow Hackathon</div>
        </div>
      </AbsoluteFill>
    </AbsoluteFill>
  );
};
