import { loadFont as loadMukta } from "@remotion/google-fonts/Mukta";
import { loadFont as loadKannada } from "@remotion/google-fonts/NotoSansKannada";
import { loadFont as loadTamil } from "@remotion/google-fonts/NotoSansTamil";

const mukta = loadMukta("normal", { weights: ["400", "500", "600", "700", "800"], subsets: ["latin", "devanagari"] });
loadKannada("normal", { weights: ["600", "700"], subsets: ["kannada"] });
loadTamil("normal", { weights: ["600", "700"], subsets: ["tamil"] });

export const FONT = `${mukta.fontFamily}, "Noto Sans Kannada", "Noto Sans Tamil", sans-serif`;
export const FPS = 30;

export const C = {
  green: "#0A6B4B",
  greenHi: "#12895F",
  yellow: "#F5C518",
  asphalt: "#22272E",
  night: "#090B0E",
  red: "#D62828",
  blue: "#2F6BFF",
  white: "#F3F5F7",
  mute: "rgba(243,245,247,0.62)",
  faint: "rgba(243,245,247,0.14)",
};

export const s = (sec: number) => Math.round(sec * FPS);
