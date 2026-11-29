"""The driver's lines, spoken by a different Bulbul voice than Geo, padded for Chrome's fake mic."""
from pathlib import Path
from tts import tts, join_wavs

OUT = Path(__file__).parents[1] / "capture" / "voices"
OUT.mkdir(exist_ok=True)
LINES = {"koramangala": ("Take me to Koramangala.", "en-IN"),
         "hindi": ("आज बारिश होगी क्या?", "hi-IN")}
for name, (text, lang) in LINES.items():
    wav = tts(text, "rahul", lang)
    (OUT / f"{name}.wav").write_bytes(join_wavs([wav], (0.6, 2.4)))
    print(name, "ok")
