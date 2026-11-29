// Geo's voice: plays Sarvam Bulbul clips (base64 WAV) or falls back to the browser's speechSynthesis.
// Clips go through an AnalyserNode so the voice ribbon can move with Geo's real voice.

const BCP = { en: "en-IN", hi: "hi-IN", kn: "kn-IN", ta: "ta-IN" };

export class Speaker {
  constructor() {
    this.ctx = null;
    this.analyser = null;
    this.current = null;
    this.sources = [];
    this.muted = false;
    this.synthLevel = 0; // speechSynthesis gives no audio to analyse: fake a gentle level
    this.onState = () => {};
  }

  unlock() {
    if (!this.ctx) {
      this.ctx = new (window.AudioContext || window.webkitAudioContext)();
      this.analyser = this.ctx.createAnalyser();
      this.analyser.fftSize = 256;
      this.analyser.connect(this.ctx.destination);
      this._buf = new Uint8Array(this.analyser.fftSize);
    }
    if (this.ctx.state === "suspended") this.ctx.resume();
    // Android/iOS: speechSynthesis also needs a user-gesture "prime"
    try { window.speechSynthesis && window.speechSynthesis.speak(new SpeechSynthesisUtterance(" ")); } catch {}
  }

  get unlocked() { return !!this.ctx && this.ctx.state === "running"; }
  get speaking() { return !!this.current; }

  // 0..1 loudness of what Geo is saying right now
  level() {
    if (!this.current) return 0;
    if (this.sources.length && this.analyser) {
      this.analyser.getByteTimeDomainData(this._buf);
      let s = 0;
      for (let i = 0; i < this._buf.length; i++) { const v = (this._buf[i] - 128) / 128; s += v * v; }
      return Math.min(1, Math.sqrt(s / this._buf.length) * 4);
    }
    return this.synthLevel;
  }

  earcon(kind = "listen") {
    if (!this.ctx || this.muted) return;
    const c = this.ctx, now = c.currentTime;
    const notes = kind === "listen" ? [660, 990] : kind === "done" ? [880, 660] : kind === "alert" ? [740, 740] : [520];
    notes.forEach((f, i) => {
      const o = c.createOscillator(), g = c.createGain();
      o.type = "sine"; o.frequency.value = f;
      o.connect(g).connect(c.destination);
      const t = now + i * 0.09;
      g.gain.setValueAtTime(0, t); g.gain.linearRampToValueAtTime(0.18, t + 0.01);
      g.gain.exponentialRampToValueAtTime(0.001, t + 0.16);
      o.start(t); o.stop(t + 0.2);
    });
  }

  // Resolves {completed: bool}. onProgress(fraction) drives the live caption.
  say(msg, onProgress = () => {}) {
    this.stop();
    const token = { id: msg.id, cancelled: false };
    this.current = token;
    this.onState(true);
    const done = (completed) => {
      if (this.current === token) { this.current = null; this.onState(false); }
      this.synthLevel = 0;
      onProgress(1);
      return { completed: completed && !token.cancelled };
    };
    let p;
    if (this.muted) p = this._silent(msg.text, token, onProgress);
    else if (msg.audio && msg.audio.length && this.ctx) {
      p = this._clips(msg.audio, token, onProgress).catch((e) => {
        if (token.cancelled) throw e;
        return this._speak(msg.text, msg.lang, token, onProgress); // bad clip: still say it
      });
    } else p = this._speak(msg.text, msg.lang, token, onProgress);
    return p.then(() => done(true)).catch(() => done(false));
  }

  async _clips(clips, token, onProgress) {
    if (this.ctx.state === "suspended") await this.ctx.resume();
    const bufs = [];
    for (const b64 of clips) {
      const bytes = Uint8Array.from(atob(b64), (ch) => ch.charCodeAt(0));
      bufs.push(await this.ctx.decodeAudioData(bytes.buffer));
    }
    const total = bufs.reduce((n, b) => n + b.duration, 0) || 1;
    let before = 0;
    for (const buf of bufs) {
      if (token.cancelled) throw new Error("cancelled");
      const start = this.ctx.currentTime;
      const tick = setInterval(() => onProgress(Math.min(1, (before + this.ctx.currentTime - start) / total)), 80);
      await new Promise((resolve) => {
        const src = this.ctx.createBufferSource();
        src.buffer = buf; src.connect(this.analyser); src.onended = resolve;
        this.sources.push(src); src.start();
        setTimeout(resolve, buf.duration * 1000 + 1500); // never hang on a lost onended
      });
      clearInterval(tick);
      this.sources = this.sources.filter((s) => s.buffer !== buf);
      before += buf.duration;
    }
    if (token.cancelled) throw new Error("cancelled");
  }

  _silent(text, token, onProgress) {
    const ms = Math.min(8000, 900 + text.length * 45);
    const t0 = performance.now();
    return new Promise((resolve, reject) => {
      const iv = setInterval(() => {
        if (token.cancelled) { clearInterval(iv); return reject(new Error("cancelled")); }
        const f = (performance.now() - t0) / ms;
        onProgress(Math.min(1, f));
        if (f >= 1) { clearInterval(iv); resolve(); }
      }, 80);
    });
  }

  _speak(text, lang, token, onProgress) {
    const synth = window.speechSynthesis;
    if (!synth) return this._silent(text, token, onProgress);
    const bcp = BCP[lang] || "en-IN";
    const voices = synth.getVoices();
    const voice = voices.find((v) => v.lang === bcp) || voices.find((v) => v.lang.startsWith(lang)) ||
                  (lang === "en" ? voices.find((v) => v.lang.startsWith("en")) : null);
    const parts = text.match(/[^.!?।]+[.!?।]?/g) || [text]; // Chrome cuts very long utterances
    let said = 0;
    return parts.reduce((p, part) => p.then(() => new Promise((resolve, reject) => {
      if (token.cancelled) return reject(new Error("cancelled"));
      const u = new SpeechSynthesisUtterance(part.trim());
      u.lang = bcp; if (voice) u.voice = voice; u.rate = 1.03;
      const wob = setInterval(() => { this.synthLevel = 0.25 + Math.random() * 0.45; }, 90);
      let guard;
      const end = () => {
        clearTimeout(guard); clearInterval(wob); this.synthLevel = 0;
        said += part.length; onProgress(said / text.length); resolve();
      };
      guard = setTimeout(end, 2500 + part.length * 90); // some browsers never fire onend
      u.onend = u.onerror = end;
      synth.speak(u);
    })), Promise.resolve());
  }

  stop(id) {
    if (!this.current || (id && this.current.id !== id)) return;
    this.current.cancelled = true;
    this.current = null;
    window.speechSynthesis && window.speechSynthesis.cancel();
    this.sources.forEach((s) => { try { s.stop(); } catch {} });
    this.sources = [];
    this.synthLevel = 0;
    this.onState(false);
  }
}
