import React from "react";
import { interpolate, spring, useCurrentFrame, useVideoConfig } from "remotion";
import { C, FONT } from "../theme";

// Words arrive one after another: rise, unblur, settle. `out` fades the whole line.
export const Kinetic: React.FC<{
  text: string;
  at?: number;
  stagger?: number;
  size?: number;
  weight?: number;
  color?: string;
  out?: number;
  align?: "left" | "center";
  maxWidth?: number;
  lineHeight?: number;
  style?: React.CSSProperties;
}> = ({ text, at = 0, stagger = 3, size = 96, weight = 800, color = C.white, out, align = "center", maxWidth = 1500, lineHeight = 1.04, style }) => {
  const f = useCurrentFrame();
  const { fps } = useVideoConfig();
  const words = text.split(" ");
  const fade = out === undefined ? 1 : interpolate(f, [out, out + 10], [1, 0], { extrapolateLeft: "clamp", extrapolateRight: "clamp" });
  return (
    <div
      style={{
        fontFamily: FONT,
        fontSize: size,
        fontWeight: weight,
        color,
        lineHeight,
        letterSpacing: size > 70 ? "-0.02em" : "-0.005em",
        textAlign: align,
        maxWidth,
        opacity: fade,
        ...style,
      }}
    >
      {words.map((w, i) => {
        const p = spring({ frame: f - at - i * stagger, fps, config: { damping: 18, stiffness: 140, mass: 0.7 } });
        return (
          <span
            key={i}
            style={{
              display: "inline-block",
              whiteSpace: "pre",
              opacity: p,
              transform: `translateY(${(1 - p) * size * 0.35}px)`,
              filter: `blur(${(1 - p) * 10}px)`,
            }}
          >
            {w + (i < words.length - 1 ? " " : "")}
          </span>
        );
      })}
    </div>
  );
};

export const fadeIn = (f: number, at: number, len = 12) =>
  interpolate(f, [at, at + len], [0, 1], { extrapolateLeft: "clamp", extrapolateRight: "clamp" });
export const fadeOut = (f: number, at: number, len = 12) =>
  interpolate(f, [at, at + len], [1, 0], { extrapolateLeft: "clamp", extrapolateRight: "clamp" });
