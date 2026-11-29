// Microphone: records a short utterance (push-to-talk or auto end-of-speech) and returns
// 16 kHz mono WAV for Sarvam STT. Falls back to the browser's SpeechRecognition.

const BCP = { en: "en-IN", hi: "hi-IN", kn: "kn-IN", ta: "ta-IN" };

export class Mic {
  constructor() {
    this.stream = null;
    this.active = null;
    this.mode = "sarvam"; // "sarvam" | "browser" | "none"
    this.level = 0;       // live input loudness, for the voice ribbon
  }

  static browserSTT() { return window.SpeechRecognition || window.webkitSpeechRecognition || null; }

  setMode(sarvamAvailable) {
    this.mode = sarvamAvailable ? "sarvam" : (Mic.browserSTT() ? "browser" : "none");
    return this.mode;
  }

  get listening() { return !!this.active; }

  // opts: {lang, auto: bool (end on silence), maxMs, noSpeechMs, onLevel}
  // resolves {wav: base64} | {text, lang} | null
  async listen(opts) {
    if (this.active) return null;
    if (this.mode === "browser") return this._browser(opts);
    if (this.mode === "none") return null;
    return this._record(opts);
  }

  stop() { this.active && this.active.stop(); }

  // Hand the microphone back (so the "Hey Geo" listener can use it again)
  release() {
    if (this.stream) { this.stream.getTracks().forEach((t) => t.stop()); this.stream = null; }
  }
  cancel() { this.active && this.active.cancel(); }

  async _record({ auto = true, maxMs = 9000, noSpeechMs = 5000, onLevel = () => {} }) {
    if (this.stream && this.stream.getTracks().some((t) => t.readyState === "ended")) this.stream = null;
    if (!this.stream) {
      this.stream = await navigator.mediaDevices.getUserMedia({
        audio: { echoCancellation: true, noiseSuppression: true, autoGainControl: true, channelCount: 1 } });
    }
    const ctx = new (window.AudioContext || window.webkitAudioContext)();
    const src = ctx.createMediaStreamSource(this.stream);
    const proc = ctx.createScriptProcessor(4096, 1, 1);
    const chunks = [];
    let spoke = false, lastVoice = performance.now();
    const t0 = performance.now();
    return new Promise((resolve) => {
      let done = false;
      const finish = (keep) => {
        if (done) return; done = true;
        proc.disconnect(); src.disconnect(); ctx.close();
        this.active = null; this.level = 0;
        if (!keep || !spoke) return resolve(null);
        resolve({ wav: encodeWav(chunks, ctx.sampleRate, 16000) });
      };
      this.active = { stop: () => finish(true), cancel: () => finish(false) };
      proc.onaudioprocess = (e) => {
        const d = e.inputBuffer.getChannelData(0);
        chunks.push(new Float32Array(d));
        let s = 0; for (let i = 0; i < d.length; i++) s += d[i] * d[i];
        const rms = Math.sqrt(s / d.length);
        this.level = Math.min(1, rms * 9);
        onLevel(rms);
        const now = performance.now();
        if (rms > 0.025) { spoke = true; lastVoice = now; }
        if (now - t0 > maxMs) finish(true);
        else if (auto && spoke && now - lastVoice > 1100) finish(true);
        else if (auto && !spoke && now - t0 > noSpeechMs) finish(false);
      };
      src.connect(proc); proc.connect(ctx.destination);
    });
  }

  _browser({ lang = "en", maxMs = 9000 }) {
    const SR = Mic.browserSTT();
    const rec = new SR();
    rec.lang = BCP[lang] || "en-IN";
    rec.interimResults = false;
    rec.maxAlternatives = 1;
    return new Promise((resolve) => {
      let result = null;
      const timer = setTimeout(() => rec.stop(), maxMs);
      this.active = { stop: () => rec.stop(), cancel: () => { result = null; rec.abort(); } };
      rec.onresult = (e) => { result = { text: e.results[0][0].transcript, lang }; };
      rec.onerror = () => {};
      rec.onend = () => { clearTimeout(timer); this.active = null; resolve(result); };
      try { rec.start(); } catch { clearTimeout(timer); this.active = null; resolve(null); }
    });
  }
}

function encodeWav(chunks, inRate, outRate) {
  const len = chunks.reduce((n, c) => n + c.length, 0);
  const all = new Float32Array(len);
  let o = 0; for (const c of chunks) { all.set(c, o); o += c.length; }
  const ratio = inRate / outRate, outLen = Math.floor(len / ratio);
  const pcm = new Int16Array(outLen);
  for (let i = 0; i < outLen; i++) {
    const a = Math.floor(i * ratio), b = Math.min(len, Math.floor((i + 1) * ratio));
    let s = 0; for (let j = a; j < b; j++) s += all[j];
    const v = Math.max(-1, Math.min(1, s / Math.max(1, b - a)));
    pcm[i] = v < 0 ? v * 0x8000 : v * 0x7fff;
  }
  const buf = new ArrayBuffer(44 + pcm.length * 2), v = new DataView(buf);
  const str = (off, s) => [...s].forEach((ch, i) => v.setUint8(off + i, ch.charCodeAt(0)));
  str(0, "RIFF"); v.setUint32(4, 36 + pcm.length * 2, true); str(8, "WAVE"); str(12, "fmt ");
  v.setUint32(16, 16, true); v.setUint16(20, 1, true); v.setUint16(22, 1, true);
  v.setUint32(24, outRate, true); v.setUint32(28, outRate * 2, true); v.setUint16(32, 2, true);
  v.setUint16(34, 16, true); str(36, "data"); v.setUint32(40, pcm.length * 2, true);
  new Int16Array(buf, 44).set(pcm);
  let bin = ""; const bytes = new Uint8Array(buf);
  for (let i = 0; i < bytes.length; i += 0x8000) bin += String.fromCharCode.apply(null, bytes.subarray(i, i + 0x8000));
  return btoa(bin);
}
