// Geo's voice: plays Sarvam Bulbul clips (base64 WAV) or falls back to the browser's speechSynthesis.
// No music, no beds: just Geo, plus two tiny earcons ("I'm listening" / "got it").

const BCP = { en: "en-IN", hi: "hi-IN", kn: "kn-IN", ta: "ta-IN" };

export class Speaker {
  constructor() {
    this.ctx = null;
    this.current = null;
    this.sources = [];
    this.onState = () => {};
  }

  unlock() {
    if (!this.ctx) this.ctx = new (window.AudioContext || window.webkitAudioContext)();
    if (this.ctx.state === "suspended") this.ctx.resume();
    // iOS/Android: speechSynthesis also needs a user-gesture "prime"
    try { window.speechSynthesis && window.speechSynthesis.speak(new SpeechSynthesisUtterance(" ")); } catch {}
  }

  get speaking() { return !!this.current; }

  earcon(kind = "listen") {
    if (!this.ctx) return;
    const c = this.ctx, now = c.currentTime;
    const notes = kind === "listen" ? [660, 990] : kind === "done" ? [880, 660] : [520];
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

  // Resolves {completed: bool}
  say(msg) {
    this.stop();
    const token = { id: msg.id, cancelled: false };
    this.current = token;
    this.onState(true);
    const done = (completed) => {
      if (this.current === token) { this.current = null; this.onState(false); }
      return { completed: completed && !token.cancelled };
    };
    const p = (msg.audio && msg.audio.length && this.ctx) ? this._clips(msg.audio, token) : this._speak(msg.text, msg.lang, token);
    return p.then(() => done(true)).catch(() => done(false));
  }

  async _clips(clips, token) {
    for (const b64 of clips) {
      if (token.cancelled) throw new Error("cancelled");
      const bytes = Uint8Array.from(atob(b64), (ch) => ch.charCodeAt(0));
      const buf = await this.ctx.decodeAudioData(bytes.buffer);
      await new Promise((resolve) => {
        const src = this.ctx.createBufferSource();
        src.buffer = buf; src.connect(this.ctx.destination); src.onended = resolve;
        this.sources.push(src); src.start();
      });
    }
    if (token.cancelled) throw new Error("cancelled");
  }

  _speak(text, lang, token) {
    const synth = window.speechSynthesis;
    if (!synth) return new Promise((r) => setTimeout(r, Math.min(9000, text.length * 60)));
    const bcp = BCP[lang] || "en-IN";
    const voices = synth.getVoices();
    const voice = voices.find((v) => v.lang === bcp) || voices.find((v) => v.lang.startsWith(lang)) ||
                  (lang === "en" ? voices.find((v) => v.lang.startsWith("en")) : null);
    const parts = text.match(/[^.!?।]+[.!?।]?/g) || [text]; // Chrome cuts very long utterances
    return parts.reduce((p, part) => p.then(() => new Promise((resolve, reject) => {
      if (token.cancelled) return reject(new Error("cancelled"));
      const u = new SpeechSynthesisUtterance(part.trim());
      u.lang = bcp; if (voice) u.voice = voice; u.rate = 1.03;
      const guard = setTimeout(resolve, 2500 + part.length * 90); // some browsers never fire onend
      u.onend = u.onerror = () => { clearTimeout(guard); resolve(); };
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
    this.onState(false);
  }
}
