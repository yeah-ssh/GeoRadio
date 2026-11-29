import React from "react";
import { AbsoluteFill, random, useCurrentFrame, useVideoConfig } from "remotion";
import { C } from "../theme";

// Out-of-focus evening traffic: brake lights (red/amber) and a few headlights, drifting slowly.
const LIGHTS = Array.from({ length: 46 }, (_, i) => {
  const r = random(`b${i}`);
  const kind = r < 0.62 ? "brake" : r < 0.85 ? "amber" : "head";
  return {
    x: random(`x${i}`) * 1.2 - 0.1,
    y: 0.42 + random(`y${i}`) * 0.5,
    size: 40 + random(`s${i}`) * 170,
    speed: (random(`v${i}`) - 0.3) * 0.012,
    phase: random(`p${i}`) * Math.PI * 2,
    color: kind === "brake" ? "214,40,40" : kind === "amber" ? "245,160,24" : "235,240,255",
    alpha: 0.18 + random(`a${i}`) * 0.4,
  };
});

export const Bokeh: React.FC<{ intensity?: number; tint?: string; drift?: number }> = ({
  intensity = 1,
  tint,
  drift = 1,
}) => {
  const f = useCurrentFrame();
  const { width, height } = useVideoConfig();
  return (
    <AbsoluteFill style={{ background: `radial-gradient(120% 90% at 50% 110%, #1a1215 0%, ${C.night} 60%)` }}>
      {LIGHTS.map((l, i) => {
        const x = ((l.x + l.speed * f * 0.05 * drift) % 1.3) * width;
        const pulse = 0.75 + 0.25 * Math.sin(f / 22 + l.phase);
        return (
          <div
            key={i}
            style={{
              position: "absolute",
              left: x - l.size / 2,
              top: l.y * height - l.size / 2,
              width: l.size,
              height: l.size,
              borderRadius: "50%",
              background: `radial-gradient(circle, rgba(${l.color},${l.alpha * pulse * intensity}) 0%, rgba(${l.color},${
                l.alpha * 0.35 * pulse * intensity
              }) 45%, rgba(${l.color},0) 70%)`,
              filter: "blur(6px)",
            }}
          />
        );
      })}
      {tint ? <AbsoluteFill style={{ background: tint }} /> : null}
      <AbsoluteFill
        style={{ background: "linear-gradient(180deg, rgba(9,11,14,0.92) 0%, rgba(9,11,14,0.35) 45%, rgba(9,11,14,0.75) 100%)" }}
      />
    </AbsoluteFill>
  );
};
