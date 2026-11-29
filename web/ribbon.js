// Geo's voice ribbon: a capsule of bars that moves with Geo's real voice while it speaks and with
// your voice while it listens. Colour tells the state at a glance; it's the one animated thing on screen.

const COLORS = {
  idle: [140, 150, 165], waiting: [140, 150, 165], listening: [245, 197, 24],
  thinking: [47, 107, 255], speaking: [10, 107, 75],
};

export class Ribbon {
  constructor(canvas, levelFn) {
    this.c = canvas;
    this.g = canvas.getContext("2d");
    this.levelFn = levelFn;       // () => {state, level}
    this.n = 15;
    this.bars = new Array(this.n).fill(0.08);
    this.t = 0;
    this.reduced = window.matchMedia && window.matchMedia("(prefers-reduced-motion: reduce)").matches;
    this.col = COLORS.idle.slice();
    this._frame = this._frame.bind(this);
    new ResizeObserver(() => this._size()).observe(canvas);
    this._size();
    requestAnimationFrame(this._frame);
  }

  _size() {
    const r = window.devicePixelRatio || 1;
    this.w = this.c.clientWidth; this.h = this.c.clientHeight;
    this.c.width = Math.max(1, this.w * r); this.c.height = Math.max(1, this.h * r);
    this.g.setTransform(r, 0, 0, r, 0, 0);
  }

  _frame(now) {
    requestAnimationFrame(this._frame);
    if (document.hidden || !this.w) return;
    const { state, level } = this.levelFn();
    this.t = now / 1000;
    const target = COLORS[state] || COLORS.idle;
    this.col = this.col.map((v, i) => v + (target[i] - v) * 0.12);
    const mid = (this.n - 1) / 2;
    for (let i = 0; i < this.n; i++) {
      const shape = 1 - Math.abs(i - mid) / (mid + 1.5);          // taller in the middle
      let want;
      if (state === "speaking" || state === "listening") {
        const wob = 0.55 + 0.45 * Math.sin(this.t * 9 + i * 1.7) * Math.sin(this.t * 5.3 + i * 0.6);
        want = 0.1 + Math.min(1, level * 1.4) * shape * (0.6 + 0.4 * wob);
      } else if (state === "thinking") {
        want = 0.12 + 0.35 * Math.max(0, Math.sin(this.t * 6 - i * 0.55)) * shape;  // a travelling wave
      } else if (state === "waiting") {
        want = 0.09 + 0.05 * (0.5 + 0.5 * Math.sin(this.t * 1.6)) * shape;          // slow breath
      } else want = 0.08;
      if (this.reduced) want = state === "idle" || state === "waiting" ? 0.1 : 0.1 + 0.4 * shape;
      this.bars[i] += (want - this.bars[i]) * 0.35;
    }
    const g = this.g, w = this.w, h = this.h;
    g.clearRect(0, 0, w, h);
    const gap = 3, bw = (w - gap * (this.n - 1)) / this.n;
    g.fillStyle = `rgb(${this.col.map(Math.round).join(",")})`;
    for (let i = 0; i < this.n; i++) {
      const bh = Math.max(bw, this.bars[i] * h);
      const x = i * (bw + gap), y = (h - bh) / 2;
      g.beginPath();
      g.roundRect ? g.roundRect(x, y, bw, bh, bw / 2) : g.rect(x, y, bw, bh);
      g.fill();
    }
  }
}
