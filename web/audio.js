// GeoRadio audio engine: generative lo-fi music bed + host voice with ducking.
// Music is synthesised live in the browser (Web Audio), so it is free and licence-safe.

const TRACK_NAMES = [
  "Silk Board Sunset", "Filter Coffee Morning", "Cubbon Park Drizzle", "Lalbagh Breeze",
  "Indiranagar Nights", "Outer Ring Road Lo-fi", "Koramangala Chai Break", "Monsoon on MG Road",
  "HSR Rooftop", "Jayanagar Jasmine", "Namma Metro Hum", "Ulsoor Lake Ripples",
];
const MOODS = {
  chill:   { bpm: 80,  drums: "soft", arp: 0.35, cutoff: 1400, label: "Chill" },
  lighter: { bpm: 70,  drums: "none", arp: 0.25, cutoff: 1100, label: "Lighter" },
  upbeat:  { bpm: 112, drums: "full", arp: 0.6,  cutoff: 2400, label: "Upbeat" },
};
const PROGRESSIONS = [[0, 5, 3, 4], [0, 3, 5, 4], [5, 3, 0, 4], [0, 4, 5, 3], [1, 4, 0, 5]];
const MAJOR = [0, 2, 4, 5, 7, 9, 11];
const PENTA = [0, 2, 4, 7, 9];
const midi = (n) => 440 * Math.pow(2, (n - 69) / 12);

export class RadioAudio {
  constructor() {
    this.ctx = null;
    this.mood = "chill";
    this.volume = 0.8;
    this.ducked = false;
    this.voiceSources = [];
    this.currentSay = null;
    this.onTrack = () => {};
    this.useMediaElement = false;
  }

  async unlock({ mediaElement = false } = {}) {
    if (this.ctx) { await this.ctx.resume(); return; }
    this.ctx = new (window.AudioContext || window.webkitAudioContext)();
    const c = this.ctx;
    this.master = c.createGain();
    this.master.gain.value = this.volume;
    this.music = c.createGain();
    this.music.gain.value = 0.55;
    this.voice = c.createGain();
    this.voice.gain.value = 1.0;
    this.filter = c.createBiquadFilter();
    this.filter.type = "lowpass";
    this.filter.frequency.value = 1400;
    this.music.connect(this.filter).connect(this.master);
    this.voice.connect(this.master);
    if (mediaElement) {
      // Route through an <audio> element so the OS media session (headset / helmet buttons) targets us.
      const dest = c.createMediaStreamDestination();
      this.master.connect(dest);
      this.el = document.getElementById("media-el");
      this.el.srcObject = dest.stream;
      try { await this.el.play(); this.useMediaElement = true; }
      catch { this.master.disconnect(); this.master.connect(c.destination); }
    } else {
      this.master.connect(c.destination);
    }
    this.noise = this._noiseBuffer();
    await c.resume();
  }

  _noiseBuffer() {
    const b = this.ctx.createBuffer(1, this.ctx.sampleRate, this.ctx.sampleRate);
    const d = b.getChannelData(0);
    for (let i = 0; i < d.length; i++) d[i] = Math.random() * 2 - 1;
    return b;
  }

  // ---------------------------------------------------------------- music
  playMusic(mood) {
    if (mood && MOODS[mood]) this.mood = mood;
    this.newTrack();
    if (!this.timer) this.timer = setInterval(() => this._schedule(), 80);
  }

  stopMusic() { clearInterval(this.timer); this.timer = null; }

  setMood(mood) { if (MOODS[mood]) { this.mood = mood; this.newTrack(); } }

  newTrack() {
    const m = MOODS[this.mood];
    this.track = {
      name: TRACK_NAMES[Math.floor(Math.random() * TRACK_NAMES.length)],
      root: [55, 57, 60, 62, 64][Math.floor(Math.random() * 5)],
      prog: PROGRESSIONS[Math.floor(Math.random() * PROGRESSIONS.length)],
      bar: 0, bars: 48 + Math.floor(Math.random() * 16),
      next: this.ctx.currentTime + 0.1, mood: this.mood,
    };
    this.filter.frequency.setTargetAtTime(m.cutoff, this.ctx.currentTime, 0.5);
    this.onTrack({ name: this.track.name, mood: m.label });
  }

  _schedule() {
    const tr = this.track; if (!tr) return;
    const c = this.ctx, m = MOODS[tr.mood];
    const beat = 60 / m.bpm, barLen = beat * 4;
    while (tr.next < c.currentTime + 0.3) {
      this._bar(tr, tr.next, beat, m);
      tr.next += barLen; tr.bar++;
      if (tr.bar >= tr.bars) { this.newTrack(); return; }
    }
  }

  _bar(tr, t0, beat, m) {
    const deg = tr.prog[tr.bar % tr.prog.length];
    const chord = [0, 2, 4, 6].map((i) => tr.root + MAJOR[(deg + i) % 7] + 12 * Math.floor((deg + i) / 7));
    chord.forEach((n, i) => this._pad(midi(n), t0, beat * 4, i === 3 ? 0.03 : 0.05));
    this._bass(midi(chord[0] - 24), t0, beat * 2);
    this._bass(midi(chord[0] - 24), t0 + beat * 2, beat * 2);
    for (let s = 0; s < 8; s++) {
      if (Math.random() < m.arp) {
        const n = tr.root + 12 + PENTA[Math.floor(Math.random() * PENTA.length)] + (Math.random() < 0.3 ? 12 : 0);
        this._pluck(midi(n), t0 + s * beat / 2, beat * 0.9);
      }
    }
    if (m.drums !== "none") {
      for (let b = 0; b < 4; b++) {
        if (m.drums === "full" || b % 2 === 0) this._kick(t0 + b * beat, m.drums === "full" ? 0.5 : 0.3);
        if (b % 2 === 1) this._snare(t0 + b * beat, m.drums === "full" ? 0.18 : 0.08);
      }
      const hats = m.drums === "full" ? 16 : 8;
      for (let h = 0; h < hats; h++) this._hat(t0 + h * (beat * 4 / hats), (h % 2 ? 0.03 : 0.05));
    } else {
      for (let h = 0; h < 4; h++) this._hat(t0 + h * beat + beat / 2, 0.02);
    }
  }

  _env(g, t, a, peak, d) {
    g.gain.setValueAtTime(0.0001, t);
    g.gain.exponentialRampToValueAtTime(peak, t + a);
    g.gain.exponentialRampToValueAtTime(0.0001, t + a + d);
  }

  _pad(f, t, len, vol) {
    const c = this.ctx, g = c.createGain();
    [-6, 6].forEach((det) => {
      const o = c.createOscillator(); o.type = "triangle"; o.frequency.value = f; o.detune.value = det;
      o.connect(g); o.start(t); o.stop(t + len + 0.2);
    });
    g.connect(this.music);
    g.gain.setValueAtTime(0.0001, t);
    g.gain.exponentialRampToValueAtTime(vol, t + 0.4);
    g.gain.setValueAtTime(vol, t + len - 0.3);
    g.gain.exponentialRampToValueAtTime(0.0001, t + len + 0.1);
  }

  _bass(f, t, len) {
    const c = this.ctx, o = c.createOscillator(), g = c.createGain();
    o.type = "sine"; o.frequency.value = f; o.connect(g).connect(this.music);
    this._env(g, t, 0.02, 0.22, len * 0.9); o.start(t); o.stop(t + len);
  }

  _pluck(f, t, len) {
    const c = this.ctx, o = c.createOscillator(), g = c.createGain();
    o.type = "sine"; o.frequency.value = f; o.connect(g).connect(this.music);
    this._env(g, t, 0.005, 0.07, len); o.start(t); o.stop(t + len + 0.05);
  }

  _kick(t, vol) {
    const c = this.ctx, o = c.createOscillator(), g = c.createGain();
    o.frequency.setValueAtTime(140, t); o.frequency.exponentialRampToValueAtTime(45, t + 0.15);
    o.connect(g).connect(this.music); this._env(g, t, 0.003, vol, 0.25); o.start(t); o.stop(t + 0.3);
  }

  _noiseHit(t, vol, type, freq, len) {
    const c = this.ctx, s = c.createBufferSource(), f = c.createBiquadFilter(), g = c.createGain();
    s.buffer = this.noise; f.type = type; f.frequency.value = freq;
    s.connect(f).connect(g).connect(this.music); this._env(g, t, 0.002, vol, len);
    s.start(t, Math.random() * 0.5); s.stop(t + len + 0.05);
  }
  _snare(t, vol) { this._noiseHit(t, vol, "bandpass", 1800, 0.18); }
  _hat(t, vol) { this._noiseHit(t, vol, "highpass", 7000, 0.04); }

  setVolume(v) {
    this.volume = Math.max(0.1, Math.min(1, v));
    if (this.master) this.master.gain.setTargetAtTime(this.volume, this.ctx.currentTime, 0.1);
  }

  duck(on) {
    if (!this.ctx || this.ducked === on) return;
    this.ducked = on;
    this.music.gain.setTargetAtTime(on ? 0.1 : 0.55, this.ctx.currentTime, on ? 0.08 : 0.6);
  }

  beep(freq = 880, len = 0.09) {
    if (!this.ctx) return;
    const c = this.ctx, o = c.createOscillator(), g = c.createGain();
    o.frequency.value = freq; o.connect(g).connect(this.voice);
    this._env(g, c.currentTime, 0.005, 0.25, len); o.start(); o.stop(c.currentTime + len + 0.05);
  }

  // ---------------------------------------------------------------- host voice
  // Plays Sarvam audio clips if present, else the browser's speechSynthesis. Resolves {completed}.
  say(msg) {
    this.stopSay();
    const token = { id: msg.id, cancelled: false };
    this.currentSay = token;
    this.duck(true);
    const finish = (completed) => {
      if (this.currentSay === token) { this.currentSay = null; setTimeout(() => !this.currentSay && this.duck(false), 350); }
      return { completed: completed && !token.cancelled };
    };
    const p = (msg.audio && msg.audio.length) ? this._playClips(msg.audio, token) : this._speak(msg.text, msg.lang, token);
    return p.then(() => finish(true)).catch(() => finish(false));
  }

  async _playClips(clips, token) {
    await new Promise((r) => setTimeout(r, 250)); // let the duck settle
    for (const b64 of clips) {
      if (token.cancelled) throw new Error("cancelled");
      const bytes = Uint8Array.from(atob(b64), (ch) => ch.charCodeAt(0));
      const buf = await this.ctx.decodeAudioData(bytes.buffer);
      await new Promise((resolve) => {
        const src = this.ctx.createBufferSource();
        src.buffer = buf; src.connect(this.voice); src.onended = resolve;
        this.voiceSources.push(src); src.start();
      });
    }
    if (token.cancelled) throw new Error("cancelled");
  }

  _speak(text, lang, token) {
    const synth = window.speechSynthesis;
    if (!synth) return new Promise((r) => setTimeout(r, Math.min(9000, text.length * 60)));
    const bcp = { en: "en-IN", hi: "hi-IN", kn: "kn-IN", ta: "ta-IN" }[lang] || "en-IN";
    const voices = synth.getVoices();
    const voice = voices.find((v) => v.lang === bcp) || voices.find((v) => v.lang.startsWith(lang)) ||
                  (lang === "en" ? voices.find((v) => v.lang.startsWith("en")) : null);
    const parts = text.match(/[^.!?।]+[.!?।]?/g) || [text]; // Chrome cuts very long utterances
    return parts.reduce((p, part) => p.then(() => new Promise((resolve, reject) => {
      if (token.cancelled) return reject(new Error("cancelled"));
      const u = new SpeechSynthesisUtterance(part.trim());
      u.lang = bcp; if (voice) u.voice = voice; u.rate = 1.02;
      // some browsers never fire onend (no voice installed / headless): don't wedge the radio
      const guard = setTimeout(resolve, 2500 + part.length * 90);
      u.onend = u.onerror = () => { clearTimeout(guard); resolve(); };
      synth.speak(u);
    })), new Promise((r) => setTimeout(r, 250)));
  }

  stopSay(id) {
    if (!this.currentSay || (id && this.currentSay.id !== id)) return;
    this.currentSay.cancelled = true;
    this.currentSay = null;
    window.speechSynthesis && window.speechSynthesis.cancel();
    this.voiceSources.forEach((s) => { try { s.stop(); } catch {} });
    this.voiceSources = [];
    setTimeout(() => !this.currentSay && this.duck(false), 300);
  }
}
