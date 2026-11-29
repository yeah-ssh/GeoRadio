// The connection to Geo's server, built for flaky mobile data and tunnels:
// reconnects with backoff, queues what you send while offline, and pings so a dead
// socket is noticed in seconds rather than minutes. The server keeps your session for
// 3 minutes, so a reconnect brings the route, the banner and Geo's open question back.

export class Net {
  constructor({ url, hello, onMessage, onStatus }) {
    this.url = url;
    this.hello = hello;          // () => hello message, sent first on every (re)connect
    this.onMessage = onMessage;
    this.onStatus = onStatus || (() => {});
    this.ws = null;
    this.queue = [];
    this.delay = 500;
    this.status = "connecting";
    this.lastPong = 0;
    this._timer = null;
    this._ping = null;
    window.addEventListener("online", () => this.kick());
    document.addEventListener("visibilitychange", () => { if (document.visibilityState === "visible") this.kick(); });
  }

  get online() { return this.ws && this.ws.readyState === 1; }

  connect() {
    clearTimeout(this._timer);
    if (this.ws && this.ws.readyState <= 1) return;
    let ws;
    try { ws = new WebSocket(this.url); } catch { return this._retry(); }
    this.ws = ws;
    ws.onopen = () => {
      this.delay = 500;
      this.lastPong = Date.now();
      ws.send(JSON.stringify(this.hello()));
      // location updates are only worth sending fresh; keep everything else in order
      const q = this.queue; this.queue = [];
      q.forEach((m) => ws.send(JSON.stringify(m)));
      this._setStatus("online");
      clearInterval(this._ping);
      this._ping = setInterval(() => this._heartbeat(), 15000);
    };
    ws.onmessage = (e) => {
      let m;
      try { m = JSON.parse(e.data); } catch { return; }
      if (m.type === "pong") { this.lastPong = Date.now(); return; }
      this.lastPong = Date.now();
      this.onMessage(m);
    };
    ws.onclose = () => {
      clearInterval(this._ping);
      if (this.ws === ws) { this.ws = null; this._setStatus("offline"); this._retry(); }
    };
    ws.onerror = () => { try { ws.close(); } catch {} };
  }

  _heartbeat() {
    if (!this.online) return;
    if (Date.now() - this.lastPong > 40000) { try { this.ws.close(); } catch {} return; } // half-open socket
    this.ws.send(JSON.stringify({ type: "ping", t: Date.now() }));
  }

  _retry() {
    clearTimeout(this._timer);
    this._timer = setTimeout(() => this.connect(), this.delay);
    this.delay = Math.min(8000, this.delay * 2);
  }

  kick() { if (!this.online) { this.delay = 500; this.connect(); } }

  // For tests and the "Retry" button: drop the socket as if the network blinked
  drop() { if (this.ws) this.ws.close(); }

  send(m) {
    if (this.online) { this.ws.send(JSON.stringify(m)); return true; }
    if (m.type !== "location" && m.type !== "ping") {
      this.queue.push(m);
      if (this.queue.length > 20) this.queue.shift();
    }
    return false;
  }

  _setStatus(s) {
    if (s === this.status) return;
    this.status = s;
    this.onStatus(s);
  }
}
