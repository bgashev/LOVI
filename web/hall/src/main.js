// «Слушать из зала»: сцена, на которой сидят ровно те музыканты, что звучат, и играют то, что написано.
// Время приходит из программы; всё движение считается от него, поэтому перемотка и пауза не сбивают рук.
import * as THREE from 'three';
import { RoomEnvironment } from 'three/examples/jsm/environments/RoomEnvironment.js';
import { weld, V, clamp, smooth, mix, noise, mats, prepare, Limb, ball, box, chair, stand, fiddle, bow, piano } from './parts.js';
import { cast, sit, rise, B } from './human.js';

const send = text => { document.title = 'lovi:' + text + ':' + (send.n = (send.n || 0) + 1); };
let renderer;
try { renderer = new THREE.WebGLRenderer({ antialias: true, powerPreference: 'high-performance' }); }
catch (e) { send('nogl'); throw e; }
renderer.outputColorSpace = THREE.SRGBColorSpace;
renderer.toneMapping = THREE.ACESFilmicToneMapping;
renderer.toneMappingExposure = .98;
renderer.shadowMap.enabled = true;
renderer.shadowMap.type = THREE.PCFShadowMap;
document.body.appendChild(renderer.domElement);
prepare();

const scene = new THREE.Scene();
scene.background = new THREE.Color(0x050304);
scene.fog = new THREE.Fog(0x050304, 13, 30);
const pm = new THREE.PMREMGenerator(renderer);
scene.environment = pm.fromScene(new RoomEnvironment(), .05).texture;
scene.environmentIntensity = .17;
const camera = new THREE.PerspectiveCamera(30, 1, .1, 60);

// --- зал ------------------------------------------------------------------------------------
function planks(w, h, base, spread, seed, line) {
  const c = document.createElement('canvas'); c.width = 1024; c.height = 512;
  const g = c.getContext('2d'), r = noise(seed), n = Math.round(w), high = c.height / h;
  for (let row = 0; row < h; row++) for (let i = -1; i < n + 1; i++) {
    const x = (i + (row % 2) * .5) * c.width / n, l = base[2] + (r() - .5) * spread;
    g.fillStyle = `hsl(${base[0] + (r() - .5) * 6} ${base[1]}% ${l}%)`; g.fillRect(x, row * high, c.width / n + 1, high + 1);
    for (let k = 0; k < 9; k++) { g.fillStyle = `rgba(20,8,2,${.03 + r() * .06})`; g.fillRect(x + r() * 30, row * high + r() * high, c.width / n * (.4 + r() * .6), 1 + r() * 1.5); }
    g.fillStyle = `rgba(0,0,0,${line})`; g.fillRect(x, row * high, 1.5, high); g.fillRect(x, row * high, c.width / n, 1.5);
  }
  const t = new THREE.CanvasTexture(c); t.colorSpace = THREE.SRGBColorSpace; t.wrapS = t.wrapT = THREE.RepeatWrapping; t.anisotropy = 8;
  return t;
}
const floorMap = planks(6, 16, [23, 44, 17], 5, 3, .4); floorMap.repeat.set(5, 4);
const floor = new THREE.Mesh(new THREE.PlaneGeometry(26, 13), new THREE.MeshPhysicalMaterial({ map: floorMap, roughness: .62, clearcoat: .16, clearcoatRoughness: .5, envMapIntensity: .55 }));
floor.rotation.x = -Math.PI / 2; floor.position.set(0, 0, -1.2); floor.receiveShadow = true; scene.add(floor);
scene.add(box(new THREE.MeshStandardMaterial({ color: 0x2a140b, roughness: .55 }), 0, -.6, 5.32, 26, 1.2, .1));
{ // деревянная раковина: гранёные панели с ребром света между ними
  const wood = planks(1, 5, [21, 44, 15], 3, 9, .14); wood.rotation = Math.PI / 2; wood.repeat.set(1, 1);
  const panel = new THREE.MeshStandardMaterial({ map: wood, roughness: .62 }), glow = new THREE.MeshBasicMaterial({ color: 0xd98a3e, fog: false });
  const n = 11;
  for (let i = 0; i < n; i++) {
    const a = mix(-1.12, 1.12, i / (n - 1)), x = Math.sin(a) * 9.2, z = -Math.cos(a) * 6.3 + .9;
    const p = box(panel, x, 3.2, z, 1.95, 6.6, .12); p.rotation.y = -a * .82; p.castShadow = false; scene.add(p);
    if (i < n - 1) { const b = mix(-1.12, 1.12, (i + .5) / (n - 1)), s = box(glow, Math.sin(b) * 9.32, 3.1, -Math.cos(b) * 6.42 + .9, .035, 5.6, .02); s.rotation.y = -b * .82; s.castShadow = false; scene.add(s); }
  }
}
const drapes = [];
{ // занавес: складки в самой геометрии, половины разъезжаются при входе
  const cloth = new THREE.MeshStandardMaterial({ color: 0x64101a, roughness: .88, side: THREE.DoubleSide });
  for (const s of [-1, 1]) {
    const geo = new THREE.PlaneGeometry(8, 7.4, 220, 1), p = geo.attributes.position;
    for (let i = 0; i < p.count; i++) { const x = p.getX(i); p.setZ(i, Math.sin(x * 11) * .13 + Math.sin(x * 4.3 + s) * .06); }
    geo.computeVertexNormals();
    const m = new THREE.Mesh(geo, cloth); m.position.set(s * 4, 3.6, 4.75); m.castShadow = false; m.receiveShadow = true; m.side = s; scene.add(m); drapes.push(m);
  }
  const geo = new THREE.PlaneGeometry(26, 1.7, 420, 1), p = geo.attributes.position;
  for (let i = 0; i < p.count; i++) { const x = p.getX(i); p.setZ(i, Math.sin(x * 9) * .1); if (p.getY(i) < 0) p.setY(i, p.getY(i) - Math.abs(Math.sin(x * .62)) * .32); }
  geo.computeVertexNormals();
  const v = new THREE.Mesh(geo, cloth); v.position.set(0, 6.35, 4.95); scene.add(v);
  const fringe = new THREE.Mesh(new THREE.BoxGeometry(26, .05, .05), mats.gold); fringe.position.set(0, 5.5, 5.02);  scene.add(fringe);
}
{ // спинки кресел и головы зрителей: только тени внизу кадра
  const dark = new THREE.MeshStandardMaterial({ color: 0x0c0709, roughness: 1 }), r = noise(21);
  const seats = new THREE.InstancedMesh(new THREE.CapsuleGeometry(.24, .34, 4, 12), dark, 90), heads = new THREE.InstancedMesh(new THREE.SphereGeometry(.115, 14, 12), dark, 90), backs = new THREE.InstancedMesh(new THREE.CapsuleGeometry(.2, .2, 4, 12), dark, 90);
  const m = new THREE.Matrix4(); let n = 0, k = 0;
  for (let row = 0; row < 3; row++) for (let i = 0; i < 30; i++) {
    const x = (i - 14.5) * .62 + (row % 2) * .31, z = 6.7 + row * 1.05, y = -.62 + row * .1;
    seats.setMatrixAt(n++, m.makeScale(1, 1, .5).setPosition(x, y, z));
    if (r() < .62) { const dy = r() * .07, dx = (r() - .5) * .08; heads.setMatrixAt(k, m.makeScale(.92, 1.15, 1).setPosition(x + dx, y + .78 + dy, z + .06)); backs.setMatrixAt(k++, m.makeScale(1.05, 1, .6).setPosition(x + dx, y + .42 + dy, z + .06)); }
  }
  heads.count = backs.count = k; scene.add(seats, heads, backs);
}

// --- свет -----------------------------------------------------------------------------------
const key = new THREE.SpotLight(0xffe4bd, 420, 30, .36, .85, 1.7); key.position.set(-3.5, 8.6, 8.2); key.castShadow = true;
key.shadow.mapSize.set(2048, 2048); key.shadow.bias = -.0004; key.shadow.normalBias = .02; key.shadow.camera.near = 4; key.shadow.camera.far = 20; key.shadow.radius = 5;
const fill = new THREE.SpotLight(0xffcf9c, 90, 30, .42, .95, 1.7); fill.position.set(6, 7.5, 7.5);
const rim = new THREE.SpotLight(0xb9c8ff, 120, 26, .6, .8, 1.7); rim.position.set(4.5, 7.2, -4.6);
const back = new THREE.SpotLight(0xffb070, 170, 26, .6, .8, 1.7); back.position.set(-6, 7, -4.2);
for (const l of [key, fill, rim, back]) { l.target.position.set(0, .8, 0); scene.add(l, l.target); }
const lamps = wide => { const k = clamp((wide - 3.5) / 5); key.angle = mix(.3, .5, k); fill.angle = mix(.34, .55, k); key.intensity = mix(400, 470, k); for (const l of [key, fill, rim, back]) l.target.position.x = view.x; key.position.x = view.x - 3.2; };
scene.add(new THREE.HemisphereLight(0xffd2a4, 0x140806, .2));
const wash = [-6.2, -2.4, 2.4, 6.2].map(x => { const p = new THREE.PointLight(0xff8a3a, 5, 9, 1.5); p.position.set(x, .25, -3.7); scene.add(p); return p; });
{ // лучи и пылинки
  const c = document.createElement('canvas'); c.width = 8; c.height = 256; const g = c.getContext('2d'), k = g.createLinearGradient(0, 0, 0, 256);
  k.addColorStop(0, 'rgba(255,226,180,.55)'); k.addColorStop(.5, 'rgba(255,214,160,.14)'); k.addColorStop(1, 'rgba(255,214,160,0)'); g.fillStyle = k; g.fillRect(0, 0, 8, 256);
  const t = new THREE.CanvasTexture(c), beam = new THREE.MeshBasicMaterial({ map: t, transparent: true, opacity: .085, depthWrite: false, blending: THREE.AdditiveBlending, side: THREE.DoubleSide, fog: false });
  for (const [x, z, tx, tz] of [[-3.5, 5.4, -1.2, .4], [3.6, 5.2, 1.6, .5], [0, 5.6, .4, .8]]) { const m = new THREE.Mesh(new THREE.CylinderGeometry(.1, 1.75, 8.4, 40, 1, true), beam); const a = V(x, 7.9, z), b = V(tx, 0, tz); m.position.copy(a).lerp(b, .5); m.quaternion.setFromUnitVectors(V(0, 1, 0), a.clone().sub(b).normalize()); scene.add(m); }
}
const dust = (() => { const n = 170, r = noise(5), g = new THREE.BufferGeometry(), a = new Float32Array(n * 3); for (let i = 0; i < n; i++) { a[i * 3] = (r() - .5) * 11; a[i * 3 + 1] = r() * 5; a[i * 3 + 2] = (r() - .5) * 6 + .8; } g.setAttribute('position', new THREE.BufferAttribute(a, 3)); const p = new THREE.Points(g, new THREE.PointsMaterial({ color: 0xffdcaa, size: .017, transparent: true, opacity: .42, depthWrite: false, blending: THREE.AdditiveBlending })); scene.add(p); return p; })();

// --- ноты как функции времени ------------------------------------------------------------------
function last(list, t) { let a = 0, b = list.length; while (a < b) { const m = (a + b) >> 1; list[m][0] <= t ? a = m + 1 : b = m; } return a - 1; }
const FPS = 40;
function blur(a, r) {                                 // три прохода скользящего среднего: почти гауссиана
  for (let k = 0; k < 3; k++) { const o = new Float32Array(a.length); let s = 0; for (let i = -r; i <= r; i++) s += a[clamp(i, 0, a.length - 1)]; for (let i = 0; i < a.length; i++) { o[i] = s / (2 * r + 1); s += a[Math.min(a.length - 1, i + r + 1)] - a[Math.max(0, i - r)]; } a = o; }
  return a;
}
const look = (a, t) => { const x = clamp(t * FPS, 0, a.length - 1.001), i = Math.floor(x); return mix(a[i], a[i + 1] ?? a[i], x - i); };
function track(points, total, rest, r, lead) {          // [[t, значение]] → плавная кривая; к новому месту рука уходит заранее
  const n = Math.max(2, Math.ceil(total * FPS) + 2), a = new Float32Array(n); let k = 0, now = points.length ? points[0][1] : rest;
  for (let i = 0; i < n; i++) { const t = i / FPS + lead; while (k < points.length && points[k][0] <= t) now = points[k++][1]; a[i] = now; }
  return blur(a, r);
}

// --- музыканты --------------------------------------------------------------------------------
const band = new THREE.Group(); scene.add(band);
let players = [], grand = null, total = 1, energy = null, song = null;
const tmp = V(), tmp2 = V(), tmp3 = V();

class Pianist {
  constructor(data, seed) {
    this.g = new THREE.Group(); this.piano = piano(); this.g.add(this.piano);
    this.body = cast(false, seed); this.back = .6; sit(this.body, { seat: .5, foot: .42, back: true, z: 0 });
    this.body.g.position.set(0, 0, this.back); this.body.g.rotation.y = Math.PI; this.g.add(this.body.g);
    // ноты: [начало, длительность, midi, рука, сила]
    this.notes = data.map(n => [n[0], Math.max(.07, n[1]), n[2], n[3], n[4]]).sort((a, b) => a[0] - b[0]);
    this.longest = Math.min(12, this.notes.reduce((m, n) => Math.max(m, n[1]), .2));
    this.at = [0, 1].map(h => {
      const mine = this.notes.filter(n => n[3] === h), heads = [];
      for (const n of mine) { const x = this.piano.keys[clamp(n[2], 21, 108)].x, one = heads[heads.length - 1]; if (one && n[0] - one[0] < .07) { one[1].push(x); } else heads.push([n[0], [x]]); }
      const mean = heads.map(p => [p[0], (Math.min(...p[1]) + Math.max(...p[1])) / 2]);
      const wide = heads.map(p => [p[0], Math.max(...p[1]) - Math.min(...p[1])]);
      const hits = new Float32Array(Math.ceil(total * FPS) + 2);
      for (const n of mine) { const i = Math.round((n[0] - .03) * FPS); if (i >= 0 && i < hits.length) hits[i] = Math.max(hits[i], n[4]); }
      return { x: track(mean, total, h ? .22 : -.22, 5, .16), wide: track(wide, total, .08, 5, .12), hits: blur(hits, 2) };
    });
    // если руки сходятся, расходятся в стороны: сквозь друг друга они не проходят
    const [l, r] = this.at; for (let i = 0; i < l.x.length; i++) { const gap = r.x[i] - l.x[i]; if (gap < .13) { const c = (l.x[i] + r.x[i]) / 2; l.x[i] = c - .065; r.x[i] = c + .065; } }
    this.lean = blur(l.x.map((x, i) => (x + r.x[i]) / 2), 22);
    this.pressed = new Map();
  }
  frame(t, on, force) {
    const down = new Map(), keys = this.piano.keys;
    let i = last(this.notes, t + .05);
    for (; i >= 0 && this.notes[i][0] > t - this.longest - .2; i--) {
      const n = this.notes[i], a = clamp((t + .045 - n[0]) / .06), b = clamp((n[0] + n[1] - t) / .09), v = smooth(a) * smooth(b);
      if (v > .01 && v > (down.get(n[2])?.v || 0)) down.set(n[2], { v, hand: n[3], x: keys[clamp(n[2], 21, 108)].x, dark: keys[clamp(n[2], 21, 108)].dark });
    }
    for (const m of this.pressed.keys()) if (!down.has(m)) { this.piano.press(m, 0); this.pressed.delete(m); }
    for (const [m, d] of down) { this.piano.press(m, d.v); this.pressed.set(m, 1); }
    const lean = look(this.lean, t), breathe = Math.sin(t * 1.25) * .006, sway = Math.sin(t * .62) * .022 * (.4 + force);
    const h = this.body, near = (x, y, z, out) => out.set(-x, y, this.back - z);      // из мира рояля — в мир пианиста
    h.spine(tmp.copy(h.hip).add(tmp2.set(lean * .1, 0, 0)), tmp3.set(.17 + force * .08 + breathe, -lean * .25 + sway * .4, lean * .2 + sway * .5), tmp2.set(.26 + force * .06 + Math.sin(t * .8) * .03, -lean * .55, sway));
    h.pose();
    for (const k of [0, 1]) {
      const at = this.at[k], x = look(at.x, t), wide = look(at.wide, t), hit = look(at.hits, t), s = k ? 'R' : 'L', way = k ? 1 : -1;
      const lift = .02 * (1 - clamp(hit * 2.2)), dir = tmp2.set((x - lean) * .55 + way * -.12, -.2, 1), pal = tmp3.set(way * .12, -1, -.2);
      h.shrug(s, .0, .12);
      const w = h.arm(s, near(x + way * .012, .842 + lift + hit * .006, .118, tmp), (this.poles ||= [V(.85, -.55, -.35), V(-.85, -.55, -.35)])[k], dir, pal);
      // пальцы: свободные лежат над клавишами, занятый тянется к своей
      const mine = [...down.values()].filter(d => d.hand === k).sort((a, b) => a.x - b.x), spread = clamp(.0235 + (wide - .09) * .16, .0235, .036), busy = [null, null, null, null, null];
      mine.forEach((d, i) => { let f = clamp(mine.length > 1 ? Math.round(mix(0, 4, i / (mine.length - 1))) : Math.round((d.x - x) / spread + 2), 0, 4); if (!busy[f]) busy[f] = d; });
      for (let i = 0; i < 5; i++) {
        const f = k ? i : 4 - i, d = busy[i], home = (i - 2) * spread, v = d ? d.v : 0, off = home + (d ? clamp(d.x - x - home, -.05, .05) * v : 0);
        const yaw = way * (off - (i - 2) * .021) / (f ? .085 : .06);
        if (f) h.finger(s, f, .34 + .22 * v - lift * 4, .55 - .06 * v, .36 - .1 * v, yaw); else h.finger(s, 0, .12 + .2 * v, .1, .12 + .16 * v, yaw * .5);
      }
    }
  }
}

class Bowed {                                         // скрипка, альт: сидя или стоя; виолончель и контрабас
  constructor(kind, notes, spot, seed, standing) {
    const r = noise(seed * 7 + 3), low = kind === 'cello' || kind === 'bass';
    this.kind = kind; this.low = low; this.off = (r() - .5) * .05; this.phase = r() * 6.28; this.temper = .8 + r() * .45;
    const seated = kind === 'bass' ? false : !standing;
    this.g = new THREE.Group();
    this.body = cast(r() < .5, Math.floor(r() * 30)); this.g.add(this.body.g);
    if (seated) { this.g.add(chair()); sit(this.body, { knees: kind === 'cello' ? .15 : 0, foot: kind === 'cello' ? .3 : .38 }); } else rise(this.body);
    this.body.spine(this.body.hip, V(.05, 0, 0), V(.05, 0, 0));
    const neck = this.body.at[B.neck01].clone();
    this.tool = fiddle(kind); this.g.add(this.tool);
    this.stick = bow(low ? kind : 'violin'); this.g.add(this.stick);
    const k = this.tool.size;
    if (kind === 'cello') { this.root = V(.02, .3, .43); this.axis = V(.11, .92, -.36).normalize(); this.front = V(-.05, .36, .93).normalize(); this.hit = .185 * k; this.across = V(-1, -.1, .12).normalize(); this.neck = [.47 * k, .30 * k]; }
    else if (kind === 'bass') { this.root = V(.16, .17, .34); this.axis = V(.07, .97, -.2).normalize(); this.front = V(-.38, .2, .9).normalize(); this.hit = .19 * k; this.across = V(-.93, -.16, -.32).normalize(); this.neck = [.47 * k, .28 * k]; }
    else { this.root = neck.clone().add(V(.06, .012, .05)); this.neckAt = neck; this.axis = V(.66, -.06, .75).normalize(); this.front = V(-.22, .96, .17).normalize(); this.hit = .2 * k; this.across = V(-.76, -.2, .62).normalize(); this.neck = [.475 * k, .34 * k]; }
    const x = V().crossVectors(this.axis, this.front).normalize(); this.front.crossVectors(x, this.axis).normalize();
    this.basis = new THREE.Quaternion().setFromRotationMatrix(new THREE.Matrix4().makeBasis(x, this.axis, this.front));
    this.notes = notes; const span = { violin: [55, 93], viola: [48, 81], cello: [36, 67], bass: [28, 48] }[kind];
    this.fret = track(notes.map(n => [n[0], clamp((n[2] - span[0]) / (span[1] - span[0]))]), total, .1, 6, .09);
    // смычок: ведётся всю ноту, на следующей меняет сторону; длинная нота — медленнее
    let side = 1; const marks = [];
    for (const n of notes) { if (n[4]) { marks.push([n[0], .5]); continue; } const go = clamp(.3 + n[1] * .28, .3, .8) * (.75 + n[3] * .4); marks.push([n[0], .5 - side * go / 2, n[1], .5 + side * go / 2]); side = -side; }
    const size = Math.ceil(total * FPS) + 2, q = new Float32Array(size), lift = new Float32Array(size); let c = -1;
    for (let i = 0; i < size; i++) { const t = i / FPS; while (c + 1 < marks.length && marks[c + 1][0] <= t) c++; const m = marks[c]; if (!m) { q[i] = marks[0] ? marks[0][1] : .2; lift[i] = 1; continue; } if (m.length < 3) { q[i] = .15; lift[i] = 1; continue; } const u = (t - m[0]) / m[2]; q[i] = mix(m[1], m[3], clamp(u)); lift[i] = u > 1.12 ? 1 : 0; }
    this.pull = blur(q, 4); this.lift = blur(lift, 9);
    this.g.position.copy(spot.at); this.g.rotation.y = spot.turn;
  }
  frame(t0, on, force) {
    const t = Math.max(0, t0 - this.off), pull = look(this.pull, t), lift = look(this.lift, t), fret = look(this.fret, t), T = t0 * .7 + this.phase;
    const sway = (Math.sin(T) * .03 + (pull - .5) * .05) * this.temper * (.35 + force * .9), h = this.body, low = this.low;
    h.spine(h.hip, tmp3.set((low ? .1 : .04) + Math.sin(T * .7) * .015, sway * .8, -sway * .55), tmp2.set(low ? .1 : .13, low ? .16 : .55, (low ? 0 : -.22) + sway * .3));
    h.pose();
    // инструмент дышит вместе с корпусом
    const rock = this.tool.rock ||= new THREE.Quaternion(); rock.setFromAxisAngle(tmp.set(0, 1, 0), sway * .8);
    const pivot = this.low ? 0 : 1;
    const root = tmp2.copy(this.root); if (pivot) root.add(h.at[B.neck01]).sub(this.neckAt);
    const turn = this.turned ||= new THREE.Quaternion(); turn.copy(this.basis); if (pivot) turn.premultiply(rock);
    this.tool.position.copy(root); this.tool.quaternion.copy(turn);
    const axis = (this.a1 ||= V()).copy(this.axis), front = (this.a2 ||= V()).copy(this.front), across = (this.a3 ||= V()).copy(this.across);
    if (pivot) { axis.applyQuaternion(rock); front.applyQuaternion(rock); across.applyQuaternion(rock); }
    across.addScaledVector(axis, -across.dot(axis)).normalize();
    // низкая струна — локоть выше
    const tilt = (this.low ? -1 : 1) * mix(.2, -.26, fret), b = (this.a4 ||= V()).copy(across).multiplyScalar(Math.cos(tilt)).addScaledVector(front, Math.sin(tilt) * (this.low ? -1 : 1)).normalize();
    const touch = (this.a5 ||= V()).copy(root).addScaledVector(axis, this.hit).addScaledVector(front, this.tool.top + .017 * this.tool.size + lift * .05);
    const L = this.stick.long, frog = (this.a6 ||= V()).copy(touch).addScaledVector(b, L * clamp(pull, .06, .94)).addScaledVector(front, lift * .03);
    frog.y -= lift * (this.low ? .06 : .12);
    // смычок: от колодки к струнам
    const X = (this.a7 ||= V()).copy(b).negate(), Y = (this.a8 ||= V()).copy(front).addScaledVector(X, -front.dot(X)).normalize(), Z = (this.a9 ||= V()).crossVectors(X, Y);
    this.stick.quaternion.setFromRotationMatrix((this.m ||= new THREE.Matrix4()).makeBasis(X, Y, Z)); this.stick.position.copy(frog);
    // правая рука держит колодку: кисть продолжает предплечье, пальцы лежат поперёк трости
    const D = this.b1 ||= V(), P = this.b2 ||= V(), W = this.b3 ||= V(), xv = this.b4 ||= V();
    if (low) { D.copy(X).multiplyScalar(.30).addScaledVector(axis, -.92).addScaledVector(Y, .10); P.copy(Y).multiplyScalar(-1).addScaledVector(axis, -.12); }
    else { D.copy(axis).multiplyScalar(.80).addScaledVector(Y, -.42).addScaledVector(X, .34); P.copy(Y).multiplyScalar(-.82).addScaledVector(axis, -.42); }
    D.normalize(); P.addScaledVector(D, -P.dot(D)).normalize();
    // трость лежит в сгибе пальцев: указательный ближе к концу, мизинец у винта, большой снизу
    W.copy(frog).addScaledVector(X, .022).addScaledVector(Y, .019).addScaledVector(D, -.112).addScaledVector(P, -.021);
    h.shrug('R', low ? 0 : .05, .1);
    h.arm('R', W, this.poleR ||= V(-.8, low ? -.3 : -.5, -.25), D, P);
    h.finger('R', 0, .5, .45, .5); for (let f = 1; f < 5; f++) h.finger('R', f, .30 + f * .03, .92, .62);
    // левая — на грифе; вибрато едва видно
    const shake = on && lift < .3 ? Math.sin(t0 * 33 + this.phase) * .0022 : 0; xv.crossVectors(axis, front).normalize();
    const at = tmp3.copy(root).addScaledVector(axis, mix(this.neck[0], this.neck[1], fret) + shake);
    if (low) { D.copy(xv).multiplyScalar(-.8).addScaledVector(front, .32).addScaledVector(axis, .12); D.normalize(); P.copy(front).multiplyScalar(-1); W.copy(at).addScaledVector(xv, .085).addScaledVector(front, .045); }
    else { D.copy(front).multiplyScalar(.8).addScaledVector(axis, .12).addScaledVector(xv, .1).normalize(); P.copy(xv).multiplyScalar(-1); W.copy(at).addScaledVector(front, -.075).addScaledVector(xv, .04); }
    h.shrug('L', low ? .05 : .04, .16);
    h.arm('L', W, this.poleL ||= (low ? V(.9, -.3, -.2) : V(.3, -1, .1)), D, P);
    const beat = Math.floor(fret * 40);
    h.finger('L', 0, .1, .15, .1); for (let f = 1; f < 5; f++) { const press = (beat + f) % 4 === 0 ? .14 : 0; low ? h.finger('L', f, .35 + press, .75, .5) : h.finger('L', f, .55 + press, 1.05, .6); }
  }
}

class Singer {                                        // стоит у рояля: поёт там, где в записи есть голос
  constructor(data, spot, seed) {
    this.g = new THREE.Group(); this.phase = seed * 2.1; this.who = data.who;
    this.body = cast(data.woman, seed * 2 + (data.woman ? 4 : 1)); rise(this.body); this.g.add(this.body.g);
    this.level = data.level; this.slow = blur(Float32Array.from(data.level), 26);
    const mic = new THREE.Group(); mic.add(new Limb(mats.stand, .009, .009).span(V(0, 0, 0), V(0, 1.38, 0)), new Limb(mats.stand, .13, .11).span(V(0, .0, 0), V(0, .02, 0)), new Limb(mats.stand, .007, .007).span(V(0, 1.38, 0), V(0, 1.43, -.09)), ball(mats.steel, 0, 1.44, -.115, .026, .026, .034)); mic.position.set(0, 0, .42); this.g.add(weld(mic));
    this.g.position.copy(spot.at); this.g.rotation.y = spot.turn;
  }
  frame(t, on, force) {
    const v = look(this.level, t), s = clamp(look(this.slow, t) * 1.3), T = t * .55 + this.phase, open = clamp(v * 1.25);
    const h = this.body, sway = Math.sin(T) * .035 * (.4 + s);
    h.spine(h.hip, tmp3.set(-.02 - s * .05 + Math.sin(t * 1.3) * .006, Math.sin(T * .6) * .14, sway), tmp2.set(-.03 - s * .14, Math.sin(T * .43) * .16, -sway * .6));
    h.pose(); h.mouth(.1 + open * .95);
    for (const k of ['R', 'L']) {
      const sg = k === 'L' ? 1 : -1, wave = Math.sin(T * 1.1 + (sg > 0 ? 1.9 : 0)) * .5 + .5, up = smooth(s * (.4 + .6 * wave));
      h.shrug(k, up * .05, 0);
      h.arm(k, tmp.set(sg * mix(.25, .33, up), mix(h.hip.y - .13, h.hip.y + .13, up), mix(.08, .27, up)), (this.poles ||= { L: V(.75, -.35, -.7), R: V(-.75, -.35, -.7) })[k], tmp2.set(sg * mix(.05, .5, up), mix(-1, .15, up), mix(.25, .8, up)), tmp3.set(sg * mix(-1, -.55, up), mix(0, .75, up), mix(.1, .35, up)));
      h.relax(k, mix(.42, .16, up));
    }
  }
}

// --- рассадка -----------------------------------------------------------------------------------
function place(info) {
  const spots = { strings: [], singers: [] }, b = info.band, n = b.reduce((s, x) => s + x.count, 0), face = new THREE.Vector2(n > 1 ? 1.4 : .4, 6);
  let shift = n === 0 ? .55 : n === 1 ? .1 : n <= 5 ? -1.05 : n <= 18 ? -1.9 : -2.2;
  const turn = (x, z) => Math.atan2(face.x - x, face.y - z);
  if (n === 1) { const k = b.find(x => x.count).key; spots.strings.push({ key: k, at: V(shift + 1.7, 0, 1.6), turn: turn(shift + 1.7, 1.6) - .25, solo: k !== 'cello' }); }
  else if (n) {
    const row = []; for (const x of b) for (let i = 0; i < x.count; i++) row.push(x.key);
    const seats = [], few = n <= 5, tail = shift + 1.35;
    const cx = few ? shift + 3.15 : tail + 1.95, cz = few ? 2.35 : 1.95; let left = n;
    const rings = few ? [[1.5, 5]] : [[1.7, n > 22 ? 5 : 4], [2.7, n > 22 ? 6 : 5], [3.7, 7], [4.7, 8], [5.6, 9]];
    for (const [r, most] of rings) {
      const m = Math.min(most, left); if (!m) break; left -= m;
      const a0 = few ? -1.75 : -Math.asin(Math.min(1, 1.42 / r)), a1 = few ? 1.25 : 1.52 - r * .07;
      for (let i = 0; i < m; i++) { const a = m === 1 ? (few ? -.2 : .3) : mix(a0, a1, i / (m - 1)); seats.push({ a, r, x: cx + Math.sin(a) * r, z: cz - Math.cos(a) * r * .84 }); }
    }
    seats.sort((p, q) => p.a - q.a || p.r - q.r);     // слева направо: первые скрипки … контрабасы
    row.forEach((k, i) => { const s = seats[i], c = Math.atan2(cx - s.x, cz + 1.2 - s.z), f = turn(s.x, s.z); spots.strings.push({ key: k, at: V(s.x, k === 'bass' ? 0 : 0, s.z), turn: mix(f, c, n <= 5 ? .55 : .62) }); });
  }
  const v = info.singers || [], x0 = n === 0 ? shift + 1.15 : n === 1 ? shift + .35 : shift + .62;
  v.forEach((s, i) => { const x = x0 + (i - (v.length - 1) / 2) * .95 + 0, z = n > 5 ? 2.75 : 2.35 - Math.abs(i - (v.length - 1) / 2) * .1; spots.singers.push({ at: V(x, 0, z), turn: Math.atan2(.3 - x, 9 - z) }); });
  spots.piano = V(shift - .75, 0, n > 5 ? .25 : 0);
  return spots;
}

let view = null;
window.show = info => {
  song = info; total = info.length + 2; players = [];
  band.traverse(o => { if (o.isInstancedMesh) o.dispose(); }); band.clear();
  const spots = place(info);
  grand = new Pianist(info.piano, 0); grand.g.rotation.y = -Math.PI / 2 + .13; grand.g.position.copy(spots.piano); band.add(grand.g); players.push(grand);
  const lamp = new THREE.PointLight(0xffd9a0, .55, 1.6, 1.6); lamp.position.set(.05, 1.35, -.18); grand.g.add(lamp);
  const kinds = { violin1: 'violin', violin2: 'violin', viola: 'viola', cello: 'cello', bass: 'bass' };
  spots.strings.forEach((s, i) => {
    const notes = info.band.find(x => x.key === s.key).notes, p = new Bowed(kinds[s.key], notes, s, i + 2, s.solo); band.add(p.g); players.push(p);
    if (!s.solo && (spots.strings.length <= 5 || i % 2 === 0)) { const d = stand(); d.position.set(s.at.x + Math.sin(s.turn) * (kinds[s.key] === 'cello' ? 1.05 : .72) + Math.cos(s.turn) * .2, 0, s.at.z + Math.cos(s.turn) * (kinds[s.key] === 'cello' ? 1.05 : .72) - Math.sin(s.turn) * .2); d.rotation.y = s.turn; if (kinds[s.key] !== 'bass') band.add(d); }
  });
  spots.singers.forEach((s, i) => { const p = new Singer(info.singers[i], s, i); band.add(p.g); players.push(p); });
  energy = blur(Float32Array.from(info.energy.length > 1 ? info.energy : [.4, .4]), 20);
  const xs = [spots.piano.x - .9, spots.piano.x + 2.3, ...spots.strings.map(s => s.at.x), ...spots.singers.map(s => s.at.x)], a = Math.min(...xs) - .35, b = Math.max(...xs) + .4;
  view = { x: (a + b) / 2, wide: b - a, hands: grand.g.localToWorld(V(.1, .8, 0)) };
  lamps(view.wide); grand.g.updateMatrixWorld(); view.hands = grand.g.localToWorld(V(.12, .85, -.05));
  aim(seat, true); clock.t = 0; document.getElementById('title').textContent = info.title || ''; document.getElementById('sub').textContent = info.artist || '';
  document.body.classList.add('ready'); curtain.goal = 1; send('ready');
};

// --- место в зале ---------------------------------------------------------------------------------
const curtain = { now: 0, goal: 0 }, cam = { pos: V(0, 1.9, 13), at: V(0, 1.2, 0), fov: 30 }, want = { pos: V(0, 1.9, 13), at: V(0, 1.2, 0), fov: 30 }, drag = { x: 0, y: 0, dx: 0, dy: 0, zoom: 1, goal: 1 };
let seat = 'stalls';
function aim(name, now) {
  seat = name; if (!view) return;
  const ratio = innerWidth / innerHeight;
  const back = (w, fov) => w / 2 / Math.tan(fov * Math.PI / 360) / ratio;
  if (name === 'balcony') { want.fov = 30; const d = Math.max(9.6, back(view.wide + 1.4, 30)); want.pos.set(view.x * .9, 4.9, Math.min(15, d + 1.2)); want.at.set(view.x, .75, 0); }
  else if (name === 'close') { want.fov = 34; want.pos.set(view.hands.x - .95, 1.78, view.hands.z + 1.75); want.at.copy(view.hands).add(V(.16, -.02, -.1)); }
  else { want.fov = 25; const d = Math.max(11.4, back(view.wide + 2.6, 25)); want.pos.set(view.x * .7 - .5, 1.42, Math.min(17, d)); want.at.set(view.x * .92, 1.42, 0); }
  drag.goal = 1; drag.x = drag.y = 0;
  if (now) { cam.pos.copy(want.pos); cam.at.copy(want.at); cam.fov = want.fov; }
  document.querySelectorAll('[data-seat]').forEach(b => b.classList.toggle('on', b.dataset.seat === name));
}
const hold = { on: false };
renderer.domElement.addEventListener('pointerdown', e => { hold.on = true; hold.x = e.clientX; hold.y = e.clientY; });
addEventListener('pointerup', () => hold.on = false);
addEventListener('pointermove', e => { wake(); if (!hold.on) return; drag.x = clamp(drag.x + (hold.x - e.clientX) * .0022, -.75, .75); drag.y = clamp(drag.y + (e.clientY - hold.y) * .0016, -.12, .45); hold.x = e.clientX; hold.y = e.clientY; });
addEventListener('wheel', e => { drag.goal = clamp(drag.goal * Math.exp(-e.deltaY * .0009), .8, 2.6); wake(); }, { passive: true });

// --- управление -------------------------------------------------------------------------------------
const clock = { t: 0, on: false, mark: 0, real: 0 };
window.tick = (t, on) => {                            // программа говорит, что слышно сейчас; между вызовами досчитываем
  const now = performance.now() / 1000, guess = clock.on ? clock.real + (now - clock.mark) : clock.real;
  clock.shift = Math.abs(t - guess) < .35 ? guess - t : 0;       // малое расхождение сходит на нет плавно
  clock.real = t; clock.mark = now; clock.on = on;
  document.body.classList.toggle('playing', on);
};
const $ = id => document.getElementById(id), stamp = s => `${Math.floor(s / 60)}:${String(Math.floor(s % 60)).padStart(2, '0')}`;
$('play').onclick = () => send('play'); $('close').onclick = () => send('close');
document.querySelectorAll('[data-seat]').forEach(b => b.onclick = () => aim(b.dataset.seat));
$('bar').onpointerdown = e => { const go = x => { const r = $('bar').getBoundingClientRect(); send('seek=' + (clamp((x - r.left) / r.width) * song.length).toFixed(2)); }; go(e.clientX); const mv = m => go(m.clientX), up = () => { removeEventListener('pointermove', mv); removeEventListener('pointerup', up); }; addEventListener('pointermove', mv); addEventListener('pointerup', up); };
addEventListener('keydown', e => { if (e.code === 'Space') { e.preventDefault(); send('play'); } else if (e.code === 'Escape') send('close'); else if (e.code === 'ArrowLeft' || e.code === 'ArrowRight') send('seek=' + clamp(clock.t + (e.code === 'ArrowLeft' ? -5 : 5), 0, song.length).toFixed(2)); });
let idle = 0; function wake() { document.body.classList.remove('still'); clearTimeout(idle); idle = setTimeout(() => clock.on && document.body.classList.add('still'), 2600); }
wake();

// --- кадр ---------------------------------------------------------------------------------------------
let ratio = Math.min(devicePixelRatio, 1.5), slow = 0, fast = 0, before = 0, frames = 0;
function fit() { renderer.setPixelRatio(ratio); renderer.setSize(innerWidth, innerHeight); camera.aspect = innerWidth / innerHeight; camera.updateProjectionMatrix(); aim(seat); }
addEventListener('resize', fit); fit();
const off = V(), sph = new THREE.Spherical();
function draw(now) {
  const dt = Math.min(.05, now - before || .016);
  if (clock.on || document.hasFocus()) {               // не успевает — сперва чёткость, потом тени; плавность важнее
    const real = now - before; if (real > .024 && real < .3) slow++; else fast++;
    if (slow + fast > 90) { if (slow > 45) { if (ratio > .8) { ratio = Math.max(.75, ratio * .8); fit(); } else if (key.castShadow) key.castShadow = false; } slow = fast = 0; }
  }
  before = now;
  clock.shift = (clock.shift || 0) * Math.exp(-dt * 3);
  clock.t = Math.max(0, clock.real + (clock.on ? now - clock.mark : 0) + clock.shift);
  curtain.now += (curtain.goal - curtain.now) * (1 - Math.exp(-dt * 1.15));
  drapes.forEach(d => d.position.x = d.side * mix(4, 7.9, curtain.now)); drapes.forEach(d => { d.scale.x = mix(1, .62, curtain.now); });
  const k = 1 - Math.exp(-dt * 2.4); cam.pos.lerp(want.pos, k); cam.at.lerp(want.at, k); cam.fov = mix(cam.fov, want.fov, k);
  drag.dx = mix(drag.dx, drag.x, 1 - Math.exp(-dt * 8)); drag.dy = mix(drag.dy, drag.y, 1 - Math.exp(-dt * 8)); drag.zoom = mix(drag.zoom, drag.goal, 1 - Math.exp(-dt * 7));
  off.subVectors(cam.pos, cam.at); sph.setFromVector3(off); sph.theta += drag.dx + Math.sin(now * .13) * .006; sph.phi = clamp(sph.phi - drag.dy, .5, 1.55); off.setFromSpherical(sph);
  camera.position.copy(cam.at).add(off); camera.lookAt(cam.at); camera.fov = cam.fov / drag.zoom; camera.updateProjectionMatrix();
  if (song) {
    const force = look(energy, clock.t); for (const p of players) p.frame(clock.t, clock.on, force);
    wash.forEach(w => w.intensity = 3 + force * 4);
    if (frames++ % 6 === 0) { $('fill').style.width = clamp(clock.t / song.length) * 100 + '%'; $('time').textContent = `${stamp(clock.t)} / ${stamp(song.length)}`; }
  }
  dust.rotation.y = Math.sin(now * .04) * .05; dust.position.y = Math.sin(now * .11) * .12;
  renderer.render(scene, camera);
}
window.frameAt = (t, real) => { clock.real = t; clock.on = false; clock.shift = 0; curtain.now = curtain.goal; cam.pos.copy(want.pos); cam.at.copy(want.at); cam.fov = want.fov; before = real - .016; draw(real); };
window.stats = () => ({ calls: renderer.info.render.calls, tris: renderer.info.render.triangles, ratio });
let manual = location.hash === '#manual'; if (!manual) renderer.setAnimationLoop(ms => draw(ms / 1000));
window.seatAt = (n) => aim(n, true);
send('loaded');
window.probe = (from, long) => {                       // проверка: скорость рук и цена кадра без отрисовки
  const n = Math.round(long * 60), rows = players.map(() => ({ L: [], R: [] })), t0 = performance.now();
  for (let i = 0; i < n; i++) { const t = from + i / 60, f = look(energy, t); players.forEach(p => p.frame(t, true, f)); if (i % 1 === 0) players.forEach((p, k) => { for (const s of ['L', 'R']) rows[k][s].push(p.body.at[B['wrist' + s]].clone()); }); }
  const cost = (performance.now() - t0) / n;
  return { cost: +cost.toFixed(2), hands: rows.map((r, k) => [players[k].kind || players[k].constructor.name, ...['L', 'R'].map(s => { let v = 0, a = 0, last = 0; for (let i = 1; i < r[s].length; i++) { const x = r[s][i].distanceTo(r[s][i - 1]) * 60; v = Math.max(v, x); if (i > 1) a = Math.max(a, Math.abs(x - last) * 60); last = x; } return s + ' ' + v.toFixed(2) + ' м/с, ' + a.toFixed(0) + ' м/с²'; })]) };
};
window.peek = (k, s, dx, dy, dz) => { const p = players[k], at = p.g.localToWorld(p.body.at[B['wrist' + s]].clone()); want.at.copy(at); want.pos.copy(at).add(V(dx, dy, dz)); want.fov = 26; };
