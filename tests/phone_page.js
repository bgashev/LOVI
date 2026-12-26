// Страница телефона без телефона: вместо браузера — пустышки, вместо связи — список сказанного.
// node phone_page.js camera.html steps.js → печатает JSON того, что вернул сценарий.
const fs = require("fs"), html = fs.readFileSync(process.argv[2], "utf8"), code = html.slice(html.lastIndexOf("<script>") + 8, html.lastIndexOf("</script>"));
const things = {}, loops = [];
function thing(id) {
  const names = new Set(), one = {id, style:{}, textContent:"", innerHTML:"", offsetWidth:0, children:[], append() {}, remove() {}, animate: () => ({set onfinish(f) { setTimeout(f); }}), addEventListener() {}, getBoundingClientRect: () => ({left:0, top:0, width:9, height:9}),
    classList:{add:n => names.add(n), remove:n => names.delete(n), contains:n => names.has(n), toggle(n, on) { (on === undefined ? !names.has(n) : on) ? names.add(n) : names.delete(n); }},
    querySelector:n => things[id + n] ||= thing(id + n), querySelectorAll: () => []};
  one.getContext = () => new Proxy({}, {get: (o, k) => o[k] ?? (() => {}), set: (o, k, v) => (o[k] = v, true)});
  return one;
}
const lights = [];      // включённые камеры
function stream() { const track = {readyState:"live", stop() { this.readyState = "ended"; lights.splice(lights.indexOf(this), 1); }, applyConstraints: async () => {}, getCapabilities: () => ({torch:true})}; lights.push(track); return {getTracks: () => [track], getVideoTracks: () => [track]}; }
const document = {body:thing("body"), hidden:false, documentElement:{}, getElementById:id => things[id] ||= thing(id), querySelector:s => things[s] ||= thing(s), querySelectorAll: () => [], addEventListener() {},
  createElement() { const one = thing("new"); one.toBlob = done => setTimeout(() => done({arrayBuffer: async () => new ArrayBuffer(8)}), 5); return one; }};
Object.assign(document.getElementById("view"), {videoWidth:3000, videoHeight:4000, play: async () => {}});
const sent = [], ws = {readyState:1, bufferedAmount:0, send: m => sent.push(typeof m === "string" ? JSON.parse(m) : {photo:m[0]}), close() { this.readyState = 3; }};
const world = {document, window:{}, location:{pathname:"/x/", host:"x"}, navigator:{mediaDevices:{getUserMedia: async () => stream()}, wakeLock:{request: async () => ({release: async () => {}})}}, localStorage:{getItem: () => "me"},
  getComputedStyle: () => ({getPropertyValue: () => "#fff"}), Image: class { set src(v) { this.width = this.height = 1; } }, requestAnimationFrame() {}, addEventListener() {}, innerWidth:400, innerHeight:800, devicePixelRatio:1,
  setInterval: f => loops.push(f), fetch: async () => { throw new Error("нет сети"); }, WebSocket: function () { return ws; }};
const steps = fs.readFileSync(process.argv[3], "utf8");
const run = new Function(...Object.keys(world), "sent", "wire", "lights", "loops", code + `
return (async () => {
  const sleep = ms => new Promise(r => setTimeout(r, ms)), beat = () => loops.forEach(f => f()), told = t => sent.filter(m => m.t === t).length;
  const screen = () => ({lit:lights.length, covered:body.classList.contains("dead"), gone:body.classList.contains("gone"), title:$("overt").textContent, resting});
  await camera(); body.classList.add("live"); connect(); wire.onopen(); got({t:"ok"}); ${steps}
})();`);
run(...Object.values(world), sent, ws, lights, loops).then(v => { console.log(JSON.stringify(v)); process.exit(0); }, e => { console.error(e); process.exit(1); });
