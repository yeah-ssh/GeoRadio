import React from "react";
import { AbsoluteFill, Audio, Composition, Series, staticFile } from "remotion";
import { Demo, DEMO_LEN } from "./scenes/Demo";
import { Outro, OUTRO_LEN } from "./scenes/Outro";
import { Problem, PROBLEM_LEN } from "./scenes/Problem";
import { Reveal, REVEAL_LEN } from "./scenes/Reveal";
import { Stack, STACK_LEN } from "./scenes/Stack";
import { C } from "./theme";

export const TOTAL = PROBLEM_LEN + REVEAL_LEN + DEMO_LEN + STACK_LEN + OUTRO_LEN;

const GeoLaunch: React.FC<{ music: boolean }> = ({ music }) => (
  <AbsoluteFill style={{ background: C.night }}>
    <Series>
      <Series.Sequence durationInFrames={PROBLEM_LEN}><Problem /></Series.Sequence>
      <Series.Sequence durationInFrames={REVEAL_LEN}><Reveal /></Series.Sequence>
      <Series.Sequence durationInFrames={DEMO_LEN}><Demo /></Series.Sequence>
      <Series.Sequence durationInFrames={STACK_LEN}><Stack /></Series.Sequence>
      <Series.Sequence durationInFrames={OUTRO_LEN}><Outro /></Series.Sequence>
    </Series>
    {music && <Audio src={staticFile("sfx/score.wav")} volume={0.55} />}
  </AbsoluteFill>
);

export const Root: React.FC = () => (
  <>
    <Composition id="GeoLaunch" component={GeoLaunch} durationInFrames={TOTAL} fps={30} width={1920} height={1080} defaultProps={{ music: true }} />
  </>
);
