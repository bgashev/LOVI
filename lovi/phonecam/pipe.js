/* Прямая дорога телефон ↔ компьютер. Страница открыта с настоящего сайта, поэтому телефон не ругается, а снимки идут
   по своей сети напрямую (WebRTC). Через чужой сервер проходит только рукопожатие, и оно закрыто ключом из QR-кода:
   ключ стоит после «#», такую часть адреса браузер никому не отправляет. */
"use strict";
const LoviPipe = (() => {
  const bytes = s => new TextEncoder().encode(s), hash = async s => new Uint8Array(await crypto.subtle.digest("SHA-256", bytes(s)));
  const b64 = a => { let s = ""; for (const c of a) s += String.fromCharCode(c); return btoa(s); }, un64 = s => Uint8Array.from(atob(s), c => c.charCodeAt(0));
  async function seal(secret) {
    const key = await crypto.subtle.importKey("raw", await hash("lovi phone key:" + secret), "AES-GCM", false, ["encrypt", "decrypt"]);
    const room = "lovi-p-" + [...await hash("lovi phone room:" + secret)].map(b => b.toString(16).padStart(2, "0")).join("").slice(0, 40);
    return {room,
      close: async said => { const iv = crypto.getRandomValues(new Uint8Array(12)), c = new Uint8Array(await crypto.subtle.encrypt({name:"AES-GCM", iv}, key, bytes(JSON.stringify(said)))); return b64(iv) + "." + b64(c); },
      open: async s => { try { const [iv, c] = s.split("."); return JSON.parse(new TextDecoder().decode(await crypto.subtle.decrypt({name:"AES-GCM", iv:un64(iv)}, key, un64(c)))); } catch (e) { return null; } }};
  }
  /* комната, где двое находят друг друга */
  function line(url, room, heard, up) {
    let ws, ref = 0, beat, off = false, late = 700, live = false;
    const post = (topic, event, payload) => ws && ws.readyState === 1 && ws.send(JSON.stringify({topic, event, payload, ref:String(++ref), join_ref:"1"}));
    const dial = () => {
      if (off) return;
      ref = 0; ws = new WebSocket(url);
      ws.onopen = () => { post("realtime:" + room, "phx_join", {config:{broadcast:{ack:false, self:false}, presence:{key:""}, postgres_changes:[], private:false}}); beat = setInterval(() => post("phoenix", "heartbeat", {}), 25000); };
      ws.onmessage = e => {
        let m; try { m = JSON.parse(e.data); } catch (x) { return; }
        if (m.topic !== "realtime:" + room) return;
        if (m.event === "phx_reply" && m.ref === "1") { if (m.payload && m.payload.status === "ok") { live = true; late = 700; up(true); } else ws.close(); }
        else if (m.event === "phx_error" || m.event === "phx_close") ws.close();
        else if (m.event === "broadcast" && m.payload && m.payload.event === "m") heard(String((m.payload.payload || {}).s || ""));
      };
      ws.onclose = () => { clearInterval(beat); if (live) { live = false; up(false); } if (!off) { setTimeout(dial, late); late = Math.min(late * 2, 20000); } };
    };
    dial();
    return {say: s => post("realtime:" + room, "broadcast", {type:"broadcast", event:"m", payload:{s}}), stop: () => { off = true; if (ws) ws.close(); }};
  }
  /* снимок в мегабайты канал целиком не берёт: режем на куски, первый байт говорит, последний ли он и текст ли это */
  const PIECE = 60000, FULL = 1 << 20;
  function wrap(dc, got) {
    const queue = []; let parts = [], waiting = 0;
    dc.binaryType = "arraybuffer"; dc.bufferedAmountLowThreshold = FULL / 4;
    const push = () => { while (queue.length && dc.readyState === "open" && dc.bufferedAmount < FULL) { const q = queue.shift(); waiting -= q.length; dc.send(q); } };
    dc.addEventListener("bufferedamountlow", push); dc.addEventListener("open", push);
    dc.addEventListener("message", e => {
      const a = new Uint8Array(e.data); parts.push(a.subarray(1));
      if (!(a[0] & 1)) return;
      const all = new Uint8Array(parts.reduce((n, p) => n + p.length, 0)); let at = 0;
      for (const p of parts) { all.set(p, at); at += p.length; }
      parts = []; got(a[0] & 2 ? new TextDecoder().decode(all) : all.buffer);
    });
    return {
      get waiting() { return waiting + dc.bufferedAmount; },
      send(data) {
        const text = typeof data === "string", a = text ? bytes(data) : new Uint8Array(data.buffer || data, data.byteOffset || 0, data.byteLength);
        for (let at = 0; at === 0 || at < a.length; at += PIECE) {
          const cut = a.subarray(at, at + PIECE), q = new Uint8Array(cut.length + 1);
          q[0] = (at + PIECE >= a.length ? 1 : 0) | (text ? 2 : 0); q.set(cut, 1); queue.push(q); waiting += q.length;
        }
        push();
      }};
  }
  const gathered = pc => new Promise(ok => {
    if (pc.iceGatheringState === "complete") return ok();
    const t = setTimeout(ok, 1500); pc.addEventListener("icegatheringstatechange", () => { if (pc.iceGatheringState === "complete") { clearTimeout(t); ok(); } });
  });

  /* телефон: LoviPipe.phone(...).socket("ws?id=…") ведёт себя как обычный WebSocket */
  function phone(cfg) {
    let pc = null, ready = null, seals = null;
    async function dial() {
      seals = seals || await seal(cfg.secret);
      const mine = pc = new RTCPeerConnection(), who = b64(crypto.getRandomValues(new Uint8Array(9)));
      const keep = mine.createDataChannel("keep");
      await mine.setLocalDescription(await mine.createOffer()); await gathered(mine);
      const offer = await seals.close({to:"pc", who, sdp:mine.localDescription.sdp});
      return new Promise((ok, no) => {
        let ask, room;
        const over = bad => { clearInterval(ask); clearTimeout(limit); room.stop(); if (bad) { mine.close(); if (pc === mine) { pc = null; ready = null; } no(new Error(bad)); } else ok(mine); };
        const limit = setTimeout(() => over("far"), 14000);
        room = line(cfg.url, seals.room, async s => {
          const m = await seals.open(s);
          if (m && m.to === who && mine.signalingState === "have-local-offer") { clearInterval(ask); mine.setRemoteDescription({type:"answer", sdp:m.sdp}).catch(() => {}); }
        }, on => { clearInterval(ask); if (on) { room.say(offer); ask = setInterval(() => room.say(offer), 1800); } });
        keep.onopen = () => over("");
        const gone = () => { if (["failed", "closed", "disconnected"].includes(mine.connectionState) && pc === mine && keep.readyState !== "connecting") { pc = null; ready = null; mine.close(); } };
        mine.onconnectionstatechange = gone;
      });
    }
    return {socket(path) {
      const s = {readyState:0, onopen:null, onmessage:null, onclose:null, why:"", get bufferedAmount() { return pipe ? pipe.waiting : 0; },
        send(d) { if (s.readyState === 1) pipe.send(d); }, close() { if (dc) dc.close(); end(); }};
      let dc = null, pipe = null;
      const end = why => { if (s.readyState === 3) return; s.readyState = 3; s.why = why || ""; if (s.onclose) s.onclose(s); };
      ready = ready || dial();
      ready.then(link => {
        if (s.readyState === 3) return;
        dc = link.createDataChannel(path + "&ua=" + encodeURIComponent(navigator.userAgent.slice(0, 220)));
        pipe = wrap(dc, d => s.onmessage && s.onmessage({data:d}));
        dc.onopen = () => { s.readyState = 1; if (s.onopen) s.onopen(); };
        dc.onclose = () => end(); link.addEventListener("connectionstatechange", () => ["failed", "closed", "disconnected"].includes(link.connectionState) && end());
      }).catch(e => end(e.message || "far"));
      return s;
    }};
  }

  /* компьютер: спрятанная страница LOVI. Каждый канал телефона становится соединением с программой на этом же компьютере */
  async function desk(cfg, tell) {
    const seals = await seal(cfg.secret), known = new Map(); let link = null, room = null;
    // браузер прячет адрес компьютера за именем вида «xxx.local», телефон его находит не всегда: ставим настоящий
    const plain = sdp => sdp.split("\r\n").flatMap(l => { const m = l.match(/^(a=candidate:\S+ \d+ \S+ \d+ )(\S+\.local)( .*)$/); return m ? cfg.ips.map(ip => m[1] + ip + m[3]) : [l]; }).join("\r\n");
    const listen = () => { room = room || line(cfg.url, seals.room, heard, on => tell(on ? "ready" : "wait")); };
    async function heard(s) {
      const m = await seals.open(s);
      if (!m || m.to !== "pc" || !m.who || !m.sdp) return;
      if (known.has(m.who)) { const a = await known.get(m.who); return a && room && room.say(a); }
      known.set(m.who, (async () => {
        const pc = new RTCPeerConnection();
        pc.ondatachannel = e => {
          const dc = e.channel;
          if (dc.label === "keep") { const old = link; link = pc; if (old && old !== pc) old.close(); tell("live"); return; }
          if (!/^ws\?[\w=&%.\-~()!*']+$/.test(dc.label)) return dc.close();
          const ws = new WebSocket(cfg.home + dc.label), early = []; ws.binaryType = "arraybuffer";
          const pipe = wrap(dc, d => ws.readyState === 1 ? ws.send(d) : early.push(d));
          ws.onopen = () => early.splice(0).forEach(d => ws.send(d));
          ws.onmessage = e => { const d = e.data; pipe.send(d); };
          ws.onclose = () => setTimeout(() => dc.close(), 250); dc.onclose = () => ws.close();
        };
        pc.onconnectionstatechange = () => { if (["failed", "closed"].includes(pc.connectionState)) { pc.close(); if (link === pc) { link = null; tell("ready"); } } };
        await pc.setRemoteDescription({type:"offer", sdp:m.sdp});
        await pc.setLocalDescription(await pc.createAnswer()); await gathered(pc);
        return seals.close({to:m.who, sdp:plain(pc.localDescription.sdp)});
      })().catch(() => null));
      if (known.size > 40) known.delete(known.keys().next().value);
      const a = await known.get(m.who); if (a && room) room.say(a);
    }
    listen();
  }
  return {phone, desk};
})();
