// Кирпичики сцены: материалы, сужающиеся «косточки», рука из двух костей, форма рояля и скрипки.
import * as THREE from 'three';
import { mergeGeometries } from 'three/examples/jsm/utils/BufferGeometryUtils.js';

export const V = (x = 0, y = 0, z = 0) => new THREE.Vector3(x, y, z);
export const clamp = (x, a = 0, b = 1) => Math.min(b, Math.max(a, x));
export const smooth = x => { x = clamp(x); return x * x * (3 - 2 * x); };
export const mix = (a, b, t) => a + (b - a) * t;

export function noise(seed) {                       // свой случай: сцена каждый раз одинаковая
  let s = seed * 9301 + 49297;
  return () => (s = (s * 1103515245 + 12345) & 0x7fffffff) / 0x7fffffff;
}

export const mats = {};
export function prepare() {
  const std = (color, rough, metal = 0, more = {}) => new THREE.MeshStandardMaterial({ color, roughness: rough, metalness: metal, ...more });
  mats.lacquer = new THREE.MeshPhysicalMaterial({ color: 0x050506, roughness: .16, clearcoat: 1, clearcoatRoughness: .04, envMapIntensity: 1.15 });
  mats.gold = std(0xc9983f, .34, .85, { envMapIntensity: 1.1 });
  mats.spruce = std(0xb98246, .55);
  mats.brass = std(0xd8b25a, .28, 1);
  mats.ivory = std(0xf3eee2, .38);
  mats.ebony = std(0x0b0b0c, .3);
  mats.felt = std(0x6d0f16, .95);
  mats.suit = std(0x121318, .82);
  mats.suit2 = std(0x181a22, .85);
  mats.shirt = std(0xe9e6df, .75);
  mats.dress = [std(0x3b0d18, .6), std(0x10131f, .55), std(0x0d2620, .6), std(0x1c1024, .58)];
  mats.shoe = new THREE.MeshPhysicalMaterial({ color: 0x070708, roughness: .3, clearcoat: .7 });
  mats.skin = [std(0xd8a988, .62), std(0xc48f6b, .62), std(0xe4bb9c, .62), std(0x9a6a4a, .62)];
  mats.hair = [std(0x17110d, .7), std(0x3a2416, .68), std(0x6b4a2b, .66), std(0x0c0c10, .7), std(0x8a7a6a, .75)];
  mats.varnish = [new THREE.MeshPhysicalMaterial({ color: 0x6e2a0b, roughness: .3, clearcoat: .9, clearcoatRoughness: .15 }),
    new THREE.MeshPhysicalMaterial({ color: 0x54200a, roughness: .32, clearcoat: .9, clearcoatRoughness: .15 })];
  mats.stick = std(0x4a2210, .45);
  mats.hairline = std(0xf0ead8, .6);
  mats.steel = std(0x9a9da3, .35, .9);
  mats.paper = std(0xf4efe2, .9, 0, { emissive: 0x2a2418 });
  mats.stand = std(0x0d0d10, .5, .6);
}

export function weld(group, keep = []) {              // неподвижные детали одной группы — одной сеткой на материал
  group.updateMatrixWorld(true);
  const home = group.matrixWorld.clone().invert(), piles = new Map(), gone = [];
  const walk = o => { if (keep.includes(o)) return; if (o.isMesh && !o.isInstancedMesh) { const g = (o.geometry.index ? o.geometry.toNonIndexed() : o.geometry.clone()); for (const n of Object.keys(g.attributes)) if (!['position', 'normal', 'uv'].includes(n)) g.deleteAttribute(n); g.applyMatrix4(home.clone().multiply(o.matrixWorld)); if (!piles.has(o.material)) piles.set(o.material, []); piles.get(o.material).push(g); gone.push(o); } o.children.slice().forEach(walk); };
  group.children.slice().forEach(walk);
  gone.forEach(o => o.removeFromParent());
  for (const [mat, list] of piles) { const m = new THREE.Mesh(mergeGeometries(list), mat); m.castShadow = m.receiveShadow = true; group.add(m); list.forEach(g => g.dispose()); }
  return group;
}

const bones = new Map();
export function bone(r1, r2) {                      // капсула единичной длины вдоль +Y, снизу r1, сверху r2
  const key = r1 + '/' + r2;
  if (!bones.has(key)) {
    const points = [];
    for (let i = 0; i <= 5; i++) { const a = -Math.PI / 2 + i * Math.PI / 10; points.push(new THREE.Vector2(Math.cos(a) * r1, Math.sin(a) * r1)); }
    for (let i = 0; i <= 5; i++) { const a = i * Math.PI / 10; points.push(new THREE.Vector2(Math.max(0, Math.cos(a) * r2), 1 + Math.sin(a) * r2)); }
    bones.set(key, new THREE.LatheGeometry(points, r1 < .015 ? 7 : 12));
  }
  return bones.get(key);
}

const up = V(0, 1, 0), dir = V();
export class Limb extends THREE.Mesh {
  constructor(material, r1, r2) { super(bone(r1, r2), material); this.castShadow = true; }
  span(a, b) {
    dir.subVectors(b, a);
    const long = dir.length() || 1e-4;
    this.position.copy(a);
    this.scale.set(1, long, 1);
    this.quaternion.setFromUnitVectors(up, dir.divideScalar(long));
    return this;
  }
}

const sphere = new THREE.SphereGeometry(1, 20, 15), bead = new THREE.SphereGeometry(1, 9, 7);
export function ball(material, x, y, z, sx, sy = sx, sz = sx) {
  const m = new THREE.Mesh(Math.max(sx, sy, sz) < .03 ? bead : sphere, material);
  m.position.set(x, y, z); m.scale.set(sx, sy, sz); m.castShadow = true;
  return m;
}
export function box(material, x, y, z, w, h, d) {
  const m = new THREE.Mesh(new THREE.BoxGeometry(w, h, d), material);
  m.position.set(x, y, z); m.castShadow = m.receiveShadow = true;
  return m;
}

const d1 = V(), d2 = V(), side = V();
export function elbow(shoulder, hand, l1, l2, pole, out) {   // сгиб двух костей в сторону pole
  d1.subVectors(hand, shoulder);
  let far = d1.length();
  const most = (l1 + l2) * .995;
  if (far > most) { d1.multiplyScalar(most / far); far = most; hand.copy(shoulder).add(d1); }
  d1.divideScalar(far || 1);
  const along = clamp((l1 * l1 - l2 * l2 + far * far) / (2 * far), -l1, l1);
  const high = Math.sqrt(Math.max(0, l1 * l1 - along * along));
  d2.copy(pole).addScaledVector(d1, -pole.dot(d1));
  if (d2.lengthSq() < 1e-6) d2.copy(side.set(0, -1, 0));
  d2.normalize();
  return out.copy(shoulder).addScaledVector(d1, along).addScaledVector(d2, high);
}

export class Arm {
  constructor(parent, sleeve, skin, l1 = .29, l2 = .26) {
    this.l1 = l1; this.l2 = l2; this.mid = V(); this.goal = V();
    this.one = new Limb(sleeve, .055, .043); this.two = new Limb(sleeve, .043, .031);
    this.cuff = new Limb(mats.shirt, .0325, .031);
    parent.add(this.one, this.two, this.cuff);
  }
  reach(shoulder, hand, pole) {
    this.goal.copy(hand);
    elbow(shoulder, this.goal, this.l1, this.l2, pole, this.mid);
    this.one.span(shoulder, this.mid);
    this.two.span(this.mid, this.goal);
    dir.subVectors(this.goal, this.mid).normalize();
    this.cuff.span(this.mid.clone().lerp(this.goal, .9), this.goal);
    return this.goal;
  }
}

// --- человек ------------------------------------------------------------------------------
export function person(look) {                      // look: {woman, skin, hair, dress, seated, tall}
  const g = new THREE.Group(), cloth = look.woman ? mats.dress[look.dress % mats.dress.length] : (look.dress % 2 ? mats.suit : mats.suit2);
  const skin = mats.skin[look.skin % mats.skin.length], hair = mats.hair[look.hair % mats.hair.length];
  const hip = look.seated ? .50 : .93;
  g.hip = hip;
  const torso = new THREE.Group(); torso.position.y = hip; g.add(torso); g.torso = torso;
  const pts = look.woman
    ? [[.0, -.06], [.135, -.05], [.15, .02], [.118, .16], [.135, .3], [.15, .38], [.12, .455], [.05, .5], [0, .51]]
    : [[.0, -.06], [.14, -.05], [.15, .03], [.148, .16], [.17, .32], [.176, .4], [.14, .47], [.055, .515], [0, .52]];
  const chest = new THREE.Mesh(new THREE.LatheGeometry(pts.map(p => new THREE.Vector2(p[0], p[1])), 22), cloth);
  chest.scale.z = .66; chest.castShadow = true; torso.add(chest);
  const wide = look.woman ? .165 : .195;
  torso.add(ball(cloth, wide - .02, .425, 0, .062, .058, .06), ball(cloth, -wide + .02, .425, 0, .062, .058, .06));
  if (!look.woman) {                                 // рубашка и бабочка
    const front = new THREE.Mesh(new THREE.ConeGeometry(.062, .26, 3), mats.shirt);
    front.rotation.x = Math.PI; front.rotation.y = 0; front.scale.z = .28; front.position.set(0, .37, .103); torso.add(front);
    torso.add(ball(mats.suit, .017, .487, .088, .02, .013, .009), ball(mats.suit, -.017, .487, .088, .02, .013, .009));
  }
  const neck = new Limb(skin, .046, .043).span(V(0, .47, -.005), V(0, .555, .006)); torso.add(neck);
  const head = new THREE.Group(); head.position.set(0, .545, .008); torso.add(head); g.head = head;
  head.add(ball(skin, 0, .105, .012, .078, .103, .09), ball(skin, 0, .055, .03, .054, .05, .058), ball(skin, 0, .1, .103, .011, .02, .014));
  head.add(ball(skin, .078, .1, .005, .012, .024, .016), ball(skin, -.078, .1, .005, .012, .024, .016));
  // намёк на глаза и брови: издалека лицо читается, а кукольности нет
  const shade = mats.hair[look.hair % mats.hair.length];
  for (const s of [-1, 1]) { head.add(ball(shade, s * .03, .118, .092, .011, .0045, .006), ball(shade, s * .031, .138, .088, .017, .0035, .008)); }
  const lips = ball(new THREE.MeshStandardMaterial({ color: look.woman ? 0x9c3b3b : 0x8d5646, roughness: .55 }), 0, .056, .087, .02, .005, .006);
  head.add(lips); g.lips = lips;
  const mouth = ball(new THREE.MeshStandardMaterial({ color: 0x2a0d0d, roughness: .9 }), 0, .055, .088, .001, .001, .006);
  head.add(mouth); g.mouth = mouth;
  head.add(ball(hair, 0, .135, -.016, .087, .095, .094));
  if (look.woman) {
    if (look.hair % 2) head.add(ball(hair, 0, .165, -.095, .042, .042, .038));
    else { const fall = new Limb(hair, .062, .072); fall.span(V(0, -.09, -.05), V(0, .11, -.035)); fall.scale.x = 1.15; head.add(fall); }
  } else head.add(ball(hair, 0, .175, .02, .07, .045, .068));
  g.shoulders = [V(-wide, .425, 0), V(wide, .425, 0)];   // правое плечо — к -x, лицом к +z
  // ноги
  if (look.woman) {
    if (look.seated) {
      const skirt = new THREE.Mesh(new THREE.LatheGeometry([[.0, 0], [.27, 0], [.25, .1], [.2, .34], [.14, .5]].map(p => new THREE.Vector2(...p)), 24), cloth);
      skirt.position.set(0, .015, .2); skirt.scale.z = .95; skirt.castShadow = true; g.add(skirt);
      g.add(new Limb(cloth, .1, .1).span(V(-.07, .49, .02), V(-.1, .5, .36)), new Limb(cloth, .1, .1).span(V(.07, .49, .02), V(.1, .5, .36)));
    } else {
      const skirt = new THREE.Mesh(new THREE.LatheGeometry([[.0, 0], [.33, 0], [.3, .05], [.2, .45], [.14, .8], [.135, .93]].map(p => new THREE.Vector2(...p)), 28), cloth);
      skirt.scale.z = .86; skirt.position.y = .012; skirt.castShadow = true; g.add(skirt);
    }
  } else for (const s of [-1, 1]) {
    const a = V(s * .085, hip - .02, 0), k = look.seated ? V(s * (.13 + (look.knees || 0)), .5, .4) : V(s * .095, .5, .02), f = look.seated ? V(s * (.13 + (look.knees || 0)), .08, look.back ? .2 : .42) : V(s * .1, .08, 0);
    g.add(new Limb(cloth, .078, .058).span(a, k), new Limb(cloth, .056, .042).span(k, f));
    const shoe = ball(mats.shoe, f.x, .04, f.z + .055, .042, .036, .11); g.add(shoe);
    if (s < 0) g.foot = shoe;
  }
  g.skin = skin; g.cloth = cloth;
  weld(head, [lips, mouth]); weld(torso, [head]); weld(g, [torso, g.foot].filter(Boolean));
  return g;
}

export function hand(skin) {                         // ладонь для смычковых: кисть и сомкнутые пальцы
  const g = new THREE.Group();
  g.add(ball(skin, 0, 0, 0, .034, .02, .042), ball(skin, 0, -.012, .036, .029, .018, .03), ball(skin, .026, -.01, .012, .012, .012, .026));
  return weld(g);
}

export function chair() {
  const g = new THREE.Group();
  g.add(box(mats.stand, 0, .43, -.02, .42, .05, .4), box(mats.stand, 0, .75, -.21, .4, .3, .03));
  for (const [x, z] of [[-.18, -.19], [.18, -.19], [-.18, .15], [.18, .15]]) g.add(new Limb(mats.stand, .012, .012).span(V(x, 0, z), V(x, .42, z)));
  return weld(g);
}

export function stand() {
  const g = new THREE.Group();
  g.add(new Limb(mats.stand, .01, .01).span(V(0, 0, 0), V(0, .76, 0)));
  for (let i = 0; i < 3; i++) { const a = i * 2.09 + .5; g.add(new Limb(mats.stand, .009, .009).span(V(Math.cos(a) * .24, .01, Math.sin(a) * .24), V(0, .18, 0))); }
  const desk = new THREE.Group(); desk.position.y = .8; desk.rotation.x = -.86;     // лицом к музыканту (он со стороны -z)
  desk.add(box(mats.stand, 0, 0, 0, .44, .3, .012), box(mats.paper, -.1, .01, -.012, .19, .26, .004), box(mats.paper, .1, .01, -.012, .19, .26, .004));
  g.add(desk);
  return weld(g);
}

// --- скрипка, альт, виолончель, контрабас ----------------------------------------------------
function outline(k) {
  const s = new THREE.Shape();
  s.moveTo(0, 0);
  s.bezierCurveTo(.075 * k, 0, .108 * k, .035, .104 * k, .085);
  s.bezierCurveTo(.1 * k, .125, .06 * k, .13, .057 * k, .17);
  s.bezierCurveTo(.056 * k, .205, .085 * k, .215, .084 * k, .27);
  s.bezierCurveTo(.08 * k, .33, .04 * k, .352, 0, .352);
  s.bezierCurveTo(-.04 * k, .352, -.08 * k, .33, -.084 * k, .27);
  s.bezierCurveTo(-.085 * k, .215, -.056 * k, .205, -.057 * k, .17);
  s.bezierCurveTo(-.06 * k, .13, -.1 * k, .125, -.104 * k, .085);
  s.bezierCurveTo(-.108 * k, .035, -.075 * k, 0, 0, 0);
  return s;
}
const shells = {};
export function fiddle(kind) {                       // длинной стороной вдоль +Y, струны к +Z, низ корпуса в нуле
  const k = { violin: 1, viola: 1.12, cello: 2.13, bass: 3.1 }[kind], thick = { violin: .036, viola: .04, cello: .056, bass: .06 }[kind];
  if (!shells[kind]) shells[kind] = new THREE.ExtrudeGeometry(outline(1), { depth: thick, bevelEnabled: true, bevelThickness: .006, bevelSize: .006, bevelSegments: 3, curveSegments: 18 });
  const g = new THREE.Group(), body = new THREE.Mesh(shells[kind], mats.varnish[kind === 'viola' || kind === 'bass' ? 1 : 0]);
  body.position.z = -thick / 2; body.castShadow = true;
  const inner = new THREE.Group(); inner.scale.setScalar(k); g.add(inner); inner.add(body);
  const z = thick / 2 + .006;
  inner.add(box(mats.ebony, 0, .345, z + .012, .022, .27, .007), box(mats.varnish[0], 0, .42, z + .0, .02, .15, .016), box(mats.ebony, 0, .055, z + .012, .024, .09, .006));
  inner.add(box(mats.spruce, 0, .145, z + .013, .04, .003, .026));
  inner.add(ball(mats.varnish[0], 0, .515, z - .004, .011, .02, .016), box(mats.ebony, 0, .5, z, .07, .006, .006), box(mats.ebony, 0, .485, z, .06, .006, .006));
  for (let i = 0; i < 4; i++) inner.add(new Limb(mats.steel, .0007, .0007).span(V(-.0085 + i * .0057, .08, z + .017), V(-.0068 + i * .0045, .49, z + .015)));
  for (const s of [-1, 1]) { const f = box(mats.ebony, s * .038, .145, z + .001, .004, .06, .002); f.rotation.z = -s * .18; inner.add(f); }
  if (kind === 'cello' || kind === 'bass') inner.add(new Limb(mats.steel, .003, .003).span(V(0, kind === 'bass' ? -.05 : -.16, 0), V(0, 0, 0)));
  weld(g); g.size = k; g.top = z * k;
  return g;
}

export function bow(kind) {                          // колодка в нуле, конец вдоль +X
  const g = new THREE.Group(), long = kind === 'bass' ? .7 : kind === 'cello' ? .71 : .74, r = kind === 'violin' ? .0042 : .0055;
  g.add(new Limb(mats.stick, r, r * .8).span(V(-.03, .02, 0), V(long, .016, 0)));
  const ribbon = box(mats.hairline, long / 2, 0, 0, long - .02, .0022, .009); g.add(ribbon);
  g.add(box(mats.ebony, .012, .009, 0, .045, .02, .012), box(mats.hairline, long - .002, .008, 0, .008, .02, .009));
  weld(g); g.long = long;
  return g;
}

// --- рояль ----------------------------------------------------------------------------------
// Клавиатура вдоль X (басы слева), пианист со стороны +Z смотрит в -Z, хвост уходит в -Z.
export function piano() {
  const g = new THREE.Group(), wide = 1.5, h = wide / 2, long = 2.25;
  const rim = new THREE.Shape();
  rim.moveTo(-h, .02); rim.lineTo(h, .02); rim.lineTo(h, .72);
  rim.bezierCurveTo(h, 1.12, .3, 1.12, .2, 1.55);
  rim.bezierCurveTo(.13, 1.95, -.06, long, -.36, long);
  rim.bezierCurveTo(-.62, long, -h, 2.1, -h, 1.8);
  rim.lineTo(-h, .02);
  const inner = new THREE.Path();
  const cut = .035;
  inner.moveTo(-h + cut, .34); inner.lineTo(h - cut, .34); inner.lineTo(h - cut, .72);
  inner.bezierCurveTo(h - cut, 1.08, .27, 1.1, .165, 1.54);
  inner.bezierCurveTo(.1, 1.92, -.08, long - cut, -.36, long - cut);
  inner.bezierCurveTo(-.6, long - cut, -h + cut, 2.08, -h + cut, 1.8);
  inner.lineTo(-h + cut, .34);
  const wall = rim.clone(); wall.holes.push(inner);
  const lay = (shape, height, y, mat, bevel = .006) => {
    const m = new THREE.Mesh(new THREE.ExtrudeGeometry(shape, { depth: height, bevelEnabled: bevel > 0, bevelSize: bevel, bevelThickness: bevel, bevelSegments: 2, curveSegments: 28 }), mat);
    m.rotation.x = -Math.PI / 2; m.position.y = y; m.castShadow = m.receiveShadow = true;
    return m;
  };
  g.add(lay(rim, .02, .60, mats.lacquer), lay(wall, .30, .66, mats.lacquer));
  const deck = lay(rim, .004, .74, mats.spruce, 0); deck.scale.set(.96, .955, 1); deck.position.z = -.03; g.add(deck);
  const plate = new THREE.Group();                   // чугунная рама и струны
  for (let i = 0; i < 6; i++) { const x = -.6 + i * .21, end = [2.05, 2.08, 1.72, 1.35, 1.08, .9][i]; plate.add(new Limb(mats.gold, .011, .011).span(V(x, .80, -.42), V(x - .02 * i, .80, -end))); }
  plate.add(box(mats.gold, 0, .795, -.42, 1.38, .02, .09));
  const strings = new THREE.BufferGeometry(), at = [];
  for (let i = 0; i < 70; i++) { const u = i / 69, x = mix(-.66, .66, u), end = u < .5 ? 2.1 - u * .5 : mix(1.85, .8, (u - .5) * 2); at.push(x, .815, -.46, x - (u < .35 ? -.1 : .03), .815, -end); }
  strings.setAttribute('position', new THREE.Float32BufferAttribute(at, 3));
  plate.add(new THREE.LineSegments(strings, new THREE.LineBasicMaterial({ color: 0xd9c08a, transparent: true, opacity: .5 })));
  g.add(plate);
  // крышка: петли на басовой стороне, открыта в зал
  const lid = new THREE.Group(); lid.position.set(-h, .97, 0); lid.rotation.z = .66;
  const flat = new THREE.Shape(); flat.moveTo(0, .36); flat.lineTo(wide, .36); flat.lineTo(wide, .72);
  flat.bezierCurveTo(wide, 1.12, h + .3, 1.12, h + .2, 1.55); flat.bezierCurveTo(h + .13, 1.95, h - .06, long, h - .36, long); flat.bezierCurveTo(h - .62, long, 0, 2.1, 0, 1.8); flat.lineTo(0, .36);
  lid.add(lay(flat, .018, 0, mats.lacquer, .003)); g.add(lid);
  g.add(new Limb(mats.lacquer, .011, .009).span(V(h - .04, .95, -.62), V(-h + 1.24 * Math.cos(.66), .97 + 1.24 * Math.sin(.66), -.62)));
  // клавиатурный узел
  g.add(box(mats.lacquer, 0, .655, -.05, wide, .06, .3), box(mats.lacquer, -.685, .74, -.02, .13, .12, .22), box(mats.lacquer, .685, .74, -.02, .13, .12, .22));
  g.add(box(mats.lacquer, 0, .83, -.2, wide - .04, .2, .02), box(mats.felt, 0, .752, -.166, 1.23, .008, .012));
  const rest = new THREE.Group(); rest.position.set(0, .98, -.36); rest.rotation.x = -.3;        // пюпитр
  rest.add(box(mats.lacquer, 0, .1, 0, .68, .2, .014), box(mats.paper, -.11, .125, .012, .2, .27, .004), box(mats.paper, .1, .125, .012, .2, .27, .004)); g.add(rest);
  for (const [x, z] of [[-.6, -.2], [.6, -.2], [-.32, -1.95]]) { g.add(new Limb(mats.lacquer, .034, .062).span(V(x, .07, z), V(x, .6, z)), ball(mats.brass, x, .035, z, .032)); }
  g.add(new Limb(mats.lacquer, .02, .02).span(V(-.09, .12, -.16), V(-.09, .6, -.2)), new Limb(mats.lacquer, .02, .02).span(V(.09, .12, -.16), V(.09, .6, -.2)), box(mats.lacquer, 0, .1, -.16, .26, .05, .07));
  for (const x of [-.06, 0, .06]) g.add(box(mats.brass, x, .07, -.075, .022, .01, .13));
  // клавиши: каждая ходит сама
  const step = 1.225 / 52, white = new THREE.InstancedMesh(new THREE.BoxGeometry(step - .0011, .02, .148).translate(0, 0, .074), mats.ivory, 52);
  const black = new THREE.InstancedMesh(new THREE.BoxGeometry(.0115, .014, .094).translate(0, 0, .047), mats.ebony, 36);
  g.keys = {}; let w = 0, b = 0;
  for (let midi = 21; midi <= 108; midi++) {
    const dark = [1, 3, 6, 8, 10].includes(midi % 12);
    if (!dark) { g.keys[midi] = { x: -.6125 + (w + .5) * step, mesh: white, i: w, y: .748, z: -.158, dark }; w++; }
    else g.keys[midi] = { x: -.6125 + w * step, mesh: black, i: b++, y: .7645, z: -.158, dark };
  }
  white.receiveShadow = black.castShadow = true;
  g.add(white, black);
  const m = new THREE.Matrix4(), q = new THREE.Quaternion(), e = new THREE.Euler(), one = V(1, 1, 1), p = V();
  g.press = (midi, down) => { const k = g.keys[midi]; if (!k) return; q.setFromEuler(e.set(down * .062, 0, 0)); m.compose(p.set(k.x, k.y, k.z), q, one); k.mesh.setMatrixAt(k.i, m); k.mesh.instanceMatrix.needsUpdate = true; };
  for (let midi = 21; midi <= 108; midi++) g.press(midi, 0);
  const bench = new THREE.Group(); bench.position.set(0, 0, .52);
  bench.add(box(mats.ebony, 0, .47, 0, .62, .07, .34), box(mats.lacquer, 0, .425, 0, .64, .03, .36));
  for (const [x, z] of [[-.28, -.14], [.28, -.14], [-.28, .14], [.28, .14]]) bench.add(new Limb(mats.lacquer, .017, .024).span(V(x, .01, z), V(x, .42, z)));
  g.add(bench);
  return weld(g);
}
