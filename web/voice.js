// "Hey Geo" wake word, using Chrome's continuous SpeechRecognition (free, on-device on recent Android).
//
// - Always listening while the app is open (and the screen is on), except while Geo itself speaks.
// - "Hey Geo, nearest petrol pump" -> the command comes along in the same breath and is used directly.
// - "Hey Geo" alone -> onWake() so the app records the command (Sarvam STT, better for Indic languages).
// Accepts the ways Chrome actually transcribes it: hey/hi/hay/ok + geo/jio/gio/zeo/joe..., also in
// Devanagari, Kannada and Tamil script, and "Hey GeoRadio".

const BCP = { en: "en-IN", hi: "hi-IN", kn: "kn-IN", ta: "ta-IN" };
const LATIN = /\b(?:hey|hay|hai|hi|he|ok|okay|hello|a)[\s,.!]*(?:geo|jio|gio|zeo|geeo|jeo|g\.?o|joe|geo\s?radio|jio\s?radio)\b[\s,.!?]*/i;
const INDIC = /(?:हे|हाय|है|ओके|हेलो|ಹೇ|ಹಾಯ್|ಹಾಯ|ஹே|ஹாய்)[\s,.!]*(?:जियो|जिओ|ज्यो|ಜಿಯೋ|ಜಿಯೊ|ஜியோ|ஜியொ)[\s,.!?]*/;

export function matchWake(text) {
  const t = (text || "").trim();
  const m = t.match(LATIN) || t.match(INDIC);
  if (!m) return null;
  return { command: t.slice(m.index + m[0].length).trim() };
}

export class WakeListener {
  constructor({ onWake, onCommand, onState }) {
    this.onWake = onWake;          // () => void           bare "Hey Geo"
    this.onCommand = onCommand;    // (text, lang) => void "Hey Geo <command>"
    this.onState = onState || (() => {});
    this.lang = "en";
    this.enabled = false;
    this.paused = false;
    this.rec = null;
    this.SR = window.SpeechRecognition || window.webkitSpeechRecognition || null;
    this._pendingWake = null;
  }

  get supported() { return !!this.SR; }

  start(lang) {
    if (lang) this.lang = lang;
    this.enabled = true;
    this._run();
  }

  setLang(lang) {
    this.lang = lang;
    if (this.rec) this.rec.abort(); // restarts with the new language
  }

  pause() {
    this.paused = true;
    if (this.rec) { try { this.rec.abort(); } catch {} }
    this.onState("paused");
  }

  resume() {
    if (!this.enabled) return;
    this.paused = false;
    this._run();
  }

  stop() {
    this.enabled = false;
    if (this.rec) { try { this.rec.abort(); } catch {} }
  }

  _run() {
    if (!this.SR || !this.enabled || this.paused || this.rec) return;
    const rec = new this.SR();
    rec.lang = BCP[this.lang] || "en-IN";
    rec.continuous = true;
    rec.interimResults = true;
    rec.maxAlternatives = 3;
    this.rec = rec;
    rec.onstart = () => this.onState("waiting");
    rec.onresult = (e) => this._onResult(e);
    rec.onerror = (e) => {
      if (e.error === "not-allowed" || e.error === "service-not-allowed") { this.enabled = false; this.onState("denied"); }
    };
    rec.onend = () => {
      this.rec = null;
      // Chrome ends continuous sessions every ~minute or after silence: just start again
      if (this.enabled && !this.paused) setTimeout(() => this._run(), 250);
    };
    try { rec.start(); } catch { this.rec = null; }
  }

  _onResult(e) {
    for (let i = e.resultIndex; i < e.results.length; i++) {
      const res = e.results[i];
      let hit = null;
      for (let a = 0; a < res.length && !hit; a++) hit = matchWake(res[a].transcript);
      if (!hit) continue;
      if (!res.isFinal) {
        // heard the wake word; wait a moment for the rest of the sentence to come in
        clearTimeout(this._pendingWake);
        this._pendingWake = setTimeout(() => this._fire(""), 1400);
        this.onState("heard");
        continue;
      }
      clearTimeout(this._pendingWake);
      this._fire(hit.command);
    }
  }

  _fire(command) {
    clearTimeout(this._pendingWake);
    this._pendingWake = null;
    if (this.paused) return;
    this.pause(); // the app takes the mic from here; it calls resume() when the turn is over
    if (command && command.length > 2) this.onCommand(command, this.lang);
    else this.onWake();
  }
}
