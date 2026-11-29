import React from "react";
import { C } from "../theme";

// A plain modern phone body around real screen footage (412x915 CSS px, recorded at 2x).
export const Phone: React.FC<{ height: number; children: React.ReactNode; glow?: string; style?: React.CSSProperties }> = ({
  height,
  children,
  glow = C.green,
  style,
}) => {
  const screenH = height - 28;
  const screenW = (screenH * 412) / 915;
  const w = screenW + 28;
  return (
    <div
      style={{
        width: w,
        height,
        borderRadius: height * 0.072,
        padding: 14,
        background: "linear-gradient(145deg, #3a3f47 0%, #15181c 40%, #2b3037 100%)",
        boxShadow: `0 0 0 2px #4a505a inset, 0 50px 120px rgba(0,0,0,0.65), 0 0 140px ${glow}44`,
        boxSizing: "border-box",
        position: "relative",
        ...style,
      }}
    >
      <div
        style={{
          width: screenW,
          height: screenH,
          borderRadius: height * 0.058,
          overflow: "hidden",
          position: "relative",
          background: "#000",
        }}
      >
        {children}
        <div
          style={{
            position: "absolute",
            top: 10,
            left: "50%",
            width: 22,
            height: 22,
            marginLeft: -11,
            borderRadius: 11,
            background: "#050607",
            boxShadow: "0 0 0 2px #111",
          }}
        />
      </div>
    </div>
  );
};

export const SignPanel: React.FC<{ children: React.ReactNode; style?: React.CSSProperties; pad?: number }> = ({ children, style, pad = 28 }) => (
  <div
    style={{
      background: C.green,
      borderRadius: 22,
      padding: 8,
      boxShadow: "0 30px 80px rgba(0,0,0,0.5)",
      ...style,
    }}
  >
    <div style={{ border: "4px solid rgba(255,255,255,0.92)", borderRadius: 16, padding: `${pad * 0.55}px ${pad * 1.4}px` }}>{children}</div>
  </div>
);
