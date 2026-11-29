"""Original music bed + sound design for the launch video, synthesised with numpy (no samples, no licences).

Reads section times from remotion/src/data/manifest.json and writes remotion/public/sfx/score.wav.
Bm - G - D - A at 96 BPM: a low city drone for the problem, a hit on the logo, a warm pad + plucks for the
reveal, a soft pulse under the demo (ducked whenever Geo or the driver speaks), lift for the stack, resolve.
"""
from __future__ import annotations

import json
import wave
from pathlib import Path

import numpy as np

SR = 44100
HERE = Path(__file__).parent
REM = HERE.parent / "remotion"
M = json.loads((REM / "src/data/manifest.json").read_text())
SEC = M["sections"]  # name -> [start, end] seconds
TOTAL = M["total"]
N = int(TOTAL * SR) + SR
rng = np.random.default_rng(7)
BPM = 96
BEAT = 60 / BPM
BAR = BEAT * 4


def hz(note: str) -> float:
    names = {"C": -9, "C#": -8, "D": -7, "D#": -6, "E": -5, "F": -4, "F#": -3, "G": -2, "G#": -1, "A": 0, "A#": 1, "B": 2}
    n, o = note[:-1], int(note[-1])
    return 440.0 * 2 ** ((names[n] + (o - 4) * 12) / 12)


CHORDS = [  # Bm, G, D, A (voiced warm, around the middle)
    ["B2", "F#3", "B3", "D4", "F#4"],
    ["G2", "D3", "G3", "B3", "D4"],
    ["D3", "A3", "D4", "F#4", "A4"],
    ["A2", "E3", "A3", "C#4", "E4"],
]


def onepole(x: np.ndarray, cutoff: float) -> np.ndarray:
    """Cheap low-pass in the frequency domain (smooth roll-off)."""
    X = np.fft.rfft(x)
    f = np.fft.rfftfreq(len(x), 1 / SR)
    X *= 1 / np.sqrt(1 + (f / cutoff) ** 4)
    return np.fft.irfft(X, len(x))


def band(x: np.ndarray, lo: float, hi: float) -> np.ndarray:
    X = np.fft.rfft(x)
    f = np.fft.rfftfreq(len(x), 1 / SR)
    X *= np.exp(-((np.log2(np.maximum(f, 1) / np.sqrt(lo * hi))) ** 2) / (2 * (np.log2(hi / lo) / 2) ** 2))
    return np.fft.irfft(X, len(x))


def env_adsr(n: int, a: float, r: float) -> np.ndarray:
    e = np.ones(n)
    na, nr = int(a * SR), int(r * SR)
    if na:
        e[:na] = np.linspace(0, 1, na) ** 1.5
    if nr:
        e[-nr:] *= np.linspace(1, 0, nr) ** 1.5
    return e


def pad_note(freq: float, dur: float) -> np.ndarray:
    n = int(dur * SR)
    t = np.arange(n) / SR
    out = np.zeros(n)
    for det in (-0.12, 0.0, 0.11):  # detuned in cents-ish * 10 for a chorus
        f = freq * 2 ** (det / 12)
        for h in range(1, 7):
            out += np.sin(2 * np.pi * f * h * t + rng.uniform(0, 6.28)) / h ** 1.3
    return out / 9


def pluck(freq: float, dur: float = 1.2) -> np.ndarray:
    n = int(dur * SR)
    t = np.arange(n) / SR
    x = sum(np.sin(2 * np.pi * freq * h * t) * np.exp(-t * (3 + h * 2.2)) / h for h in range(1, 6))
    return x * np.minimum(1, t * 400)


def kick(dur=0.5) -> np.ndarray:
    n = int(dur * SR)
    t = np.arange(n) / SR
    f = 45 + 90 * np.exp(-t * 28)
    return np.sin(2 * np.pi * np.cumsum(f) / SR) * np.exp(-t * 7)


def noise(dur: float) -> np.ndarray:
    return rng.standard_normal(int(dur * SR))


def add(buf: np.ndarray, x: np.ndarray, at: float, gain: float = 1.0) -> None:
    i = int(at * SR)
    if i >= len(buf) or i + len(x) <= 0:
        return
    x = x[: len(buf) - i]
    buf[i : i + len(x)] += x * gain


def reverb(x: np.ndarray, secs=2.6, mix=0.28) -> np.ndarray:
    n = int(secs * SR)
    ir = rng.standard_normal(n) * np.exp(-np.arange(n) / SR * (6.9 / secs))
    ir = onepole(ir, 5000)
    ir /= np.sqrt((ir ** 2).sum())
    L = len(x) + n
    nfft = 1 << (L - 1).bit_length()
    wet = np.fft.irfft(np.fft.rfft(x, nfft) * np.fft.rfft(ir, nfft), nfft)[: len(x)]
    return x * (1 - mix) + wet * mix * 3


# ------------------------------------------------------------------ build
music = np.zeros(N)
sfx = np.zeros(N)
p0, p1 = SEC["problem"]
r0, r1 = SEC["reveal"]
d0, d1 = SEC["demo"]
s0, s1 = SEC["stack"]
o0, o1 = SEC["outro"]

# Problem: low drone on B + city rumble, a heartbeat thump that speeds up, a riser into the reveal.
dur = r0 - p0 + 1
drone = (pad_note(hz("B1"), dur) * 0.8 + pad_note(hz("F#2"), dur) * 0.5)
drone = onepole(drone, 260) * env_adsr(len(drone), 3.5, 1.2)
add(music, drone, p0, 0.5)
rumble = onepole(noise(dur), 180) * env_adsr(int(dur * SR), 2.0, 1.0)
add(music, rumble, p0, 0.10)
t, gap = p0 + 3.0, 2.4
while t < r0 - 1.5:
    add(music, kick(0.6), t, 0.42)
    t += gap
    gap = max(0.9, gap * 0.93)
rise_len = 6.0
rz = band(noise(rise_len), 300, 6000) * np.linspace(0, 1, int(rise_len * SR)) ** 3
add(sfx, rz, r0 - rise_len + 0.05, 0.14)

# Reveal: silence, then the logo hit; pad comes in, plucks from the pillars.
hit_t = r0 + 52 / 30
add(sfx, kick(1.6) * 1.0 + onepole(noise(1.6), 900) * np.exp(-np.arange(int(1.6 * SR)) / SR * 4) * 0.5, hit_t, 0.9)
add(sfx, pad_note(hz("B0") * 2, 3.0) * np.exp(-np.arange(int(3.0 * SR)) / SR * 1.2), hit_t, 0.6)


def chords(start: float, end: float, gain: float, fade_in=1.5, fade_out=1.5, bright=2400.0, offset=0):
    t, i = start, offset
    while t < end:
        d = min(BAR, end - t) + 0.6
        ch = sum(pad_note(hz(n), d) for n in CHORDS[i % 4])
        ch = onepole(ch, bright) * env_adsr(len(ch), 0.5, 0.6)
        add(music, ch, t, gain)
        t += BAR
        i += 1
    seg = slice(int(start * SR), int(end * SR))
    n = seg.stop - seg.start
    e = np.ones(n)
    fi, fo = int(fade_in * SR), int(fade_out * SR)
    e[:fi] = np.linspace(0, 1, fi)
    e[-fo:] *= np.linspace(1, 0, fo)
    return e


def plucks(start, end, gain, every=0.5, offset=0):
    t, k = start, 0
    while t < end:
        ci = (offset + int((t - start) // BAR)) % 4
        notes = CHORDS[ci][2:]
        f = hz(notes[k % len(notes)]) * 2
        add(music, onepole(pluck(f), 4000), t, gain * (0.8 + 0.2 * (k % 2 == 0)))
        t += every
        k += 1


chords(hit_t + 0.2, r1 + 0.5, 0.20, bright=1800)
plucks(r0 + 216 / 30, r1, 0.08, every=BEAT / 2)

# Feature-card whooshes in the reveal (each card enters)
for fr in (216, 341, 469, 597):
    w = band(noise(0.9), 500, 5000) * np.hanning(int(0.9 * SR))
    add(sfx, w, r0 + fr / 30 - 0.35, 0.10)

# Demo: soft pad + low pulse on the beat, kept well under Geo's voice.
chords(d0, d1, 0.10, bright=1300)
t = d0 + 1.0
while t < d1 - 1:
    add(music, kick(0.4), t, 0.16)
    t += BEAT * 2
plucks(d0 + 2.0, d1 - 1, 0.035, every=BEAT)
for at in M["demo"]["cuts"]:
    w = band(noise(0.6), 800, 6000) * np.hanning(int(0.6 * SR))
    add(sfx, w, d0 + at - 0.3, 0.05)

# Stack: lift.
chords(s0, s1 + 0.6, 0.17, bright=2600)
plucks(s0 + 0.5, s1, 0.07, every=BEAT / 2)
t = s0 + 0.5
while t < s1 - 0.5:
    add(music, kick(0.45), t, 0.28)
    hh = band(noise(0.08), 6000, 14000) * np.exp(-np.arange(int(0.08 * SR)) / SR * 60)
    add(music, hh, t + BEAT / 2, 0.06)
    t += BEAT

# Outro: resolve on D major, long tail.
end_len = o1 - o0 + 1
res = sum(pad_note(hz(n), end_len) for n in ["D3", "A3", "D4", "F#4", "A4", "D5"])
res = onepole(res, 2200) * env_adsr(len(res), 0.8, 4.0)
add(music, res, o0, 0.20)
add(sfx, kick(1.6) + onepole(noise(1.6), 700) * np.exp(-np.arange(int(1.6 * SR)) / SR * 4) * 0.4, o0 + 0.2, 0.6)

# Duck the music under every spoken line in the demo (Geo + driver)
gain = np.ones(N)
for a, b in M["demo"]["speech"]:
    i, j = int((d0 + a - 0.15) * SR), int((d0 + b + 0.3) * SR)
    gain[max(0, i) : j] = np.minimum(gain[max(0, i) : j], 0.45)
k = int(0.25 * SR)
gain = np.convolve(gain, np.ones(k) / k, mode="same")

mix = reverb(music) * gain + reverb(sfx, 1.8, 0.2)
mix = mix[: int(TOTAL * SR)]
fade = int(1.5 * SR)
mix[-fade:] *= np.linspace(1, 0, fade)
mix /= np.max(np.abs(mix)) + 1e-9
mix *= 0.89
# A little stereo width: delay one side by 9 ms on a high-passed copy
side = mix - onepole(mix, 700)
d = int(0.009 * SR)
L = mix.copy()
R = mix.copy()
R[d:] = mix[d:] - side[d:] * 0.35 + side[:-d] * 0.35
st = np.stack([L, R], axis=1)
st = (np.clip(st, -1, 1) * 32767).astype("<i2")
out = REM / "public/sfx/score.wav"
with wave.open(str(out), "wb") as w:
    w.setnchannels(2)
    w.setsampwidth(2)
    w.setframerate(SR)
    w.writeframes(st.tobytes())
print("score:", out, f"{TOTAL:.1f}s")
