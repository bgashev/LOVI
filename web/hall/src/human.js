// Люди: настоящая анатомия (MakeHuman, CC0) со скелетом и пальцами, рисованный свет и одежда,
// нарисованная прямо в шейдере по месту на теле — рубашка, лацканы, вырез платья, линия волос.
import * as THREE from 'three';
import { V, clamp, mix, ball, elbow } from './parts.js';

const raw = window.PEOPLE;
const bytes = s => Uint8Array.from(atob(s), c => c.charCodeAt(0));
const B = Object.fromEntries(raw.bones.map((n, i) => [n, i]));
const kits = {};
function kit(gender, look) {
  const key = gender + look;
  if (kits[key]) return kits[key];
  const d = raw[gender], l = d.looks[look], base = kits[gender] ||= {
    index: new THREE.BufferAttribute(new Uint16Array(bytes(d.index).buffer), 1),
    part: new THREE.BufferAttribute(Float32Array.from(bytes(d.part)), 1),
    bone: new THREE.BufferAttribute(new Uint8Array(bytes(d.bone)), 4),
    weight: new THREE.BufferAttribute(new Uint8Array(bytes(d.weight)), 4, true),
    rest: new THREE.BufferAttribute(Float32Array.from(new Int16Array(bytes(d.rest).buffer), v => v / 3000), 3),
  };
  const g = new THREE.BufferGeometry(), at = Float32Array.from(new Int16Array(bytes(l.at).buffer), v => v / 16000);
  g.setIndex(base.index);
  g.setAttribute('position', new THREE.BufferAttribute(at, 3));
  g.setAttribute('skinIndex', base.bone); g.setAttribute('skinWeight', base.weight);
  g.setAttribute('aPart', base.part); g.setAttribute('aRest', base.rest);
  g.computeVertexNormals();
  g.boundingSphere = new THREE.Sphere(V(0, .9, 0), 2.2);
  return kits[key] = { g, heads: l.heads.map(p => V(...p)), tails: l.tails.map(p => V(...p)), race: l.race, age: l.age, tall: l.tall };
}

// --- материал ---------------------------------------------------------------------------------
const PAINT = /* glsl */`
  float line(float a, float w) { return 1. - smoothstep(w * .5, w * .5 + .02, abs(a)); }
  float inside(float a) { return smoothstep(-.012, .012, a); }
  vec3 paint(vec3 r, float part, out float gloss, out float skinny) {
    gloss = .0; skinny = 0.;
    float ax = abs(r.x);
    if (part < .5) {                                   // кожа, губы, брови, тень глаз
      skinny = 1.;
      vec3 c = uSkin;
      float cheek = 1. - smoothstep(.0, .42, distance(vec3(ax, r.y, r.z), vec3(.52, 6.95, 1.2)));
      c = mix(c, uSkin * vec3(1.12, .84, .78), cheek * uBlush);
      float mouthY = 6.655 - .035 * ax * ax * 4.;
      vec2 lip = vec2(ax / .30, (r.y - mouthY) / (r.y > mouthY ? .085 : .10));
      float lips = (1. - smoothstep(.8, 1.05, length(lip))) * step(1.15, r.z);
      c = mix(c, uLip, lips * .85);
      float brow = 7.53 + .042 * smoothstep(.1, .4, ax) - .045 * smoothstep(.44, .64, ax);
      float thick = mix(.062, .016, smoothstep(.12, .62, ax)) * uBrow;
      float b = (1. - smoothstep(thick * .7, thick, abs(r.y - brow))) * smoothstep(.09, .15, ax) * (1. - smoothstep(.56, .64, ax)) * step(.8, r.z);
      c = mix(c, uHair * .8, b * .92);
      float eye = length(vec2((ax - .315) / .20, (r.y - 7.285) / .105));
      float rim = (1. - smoothstep(.0, .22, abs(eye - 1.0))) * step(7.27, r.y) * step(.9, r.z);
      c = mix(c, vec3(.07, .04, .035), rim * uLash);
      c *= 1. - .16 * (1. - smoothstep(.9, 1.7, eye)) * step(.9, r.z);
      gloss = .12; return c;
    }
    if (part < 1.5) {                                  // фрак или лиф
      gloss = .0;
      if (uWoman > .5) { gloss = .3; float neck = 4.55 + .55 * smoothstep(.0, 1.3, ax); if (r.z > 0. ? r.y > neck : r.y > 4.9) discard; return uCloth; }
      vec3 c = uCloth, white = vec3(.86, .84, .80);
      float up = clamp((r.y - 1.55) / 4.1, 0., 1.), v = .74 * pow(up, .8);
      if (r.z > -.1 && r.y > 1.55) {
        float open = inside(v - ax);
        float lapel = inside(v + .46 * smoothstep(1.9, 4.6, r.y) * (1. - smoothstep(5.1, 5.75, r.y)) - ax) * (1. - open);
        c = mix(c, uCloth * 1.9 + .012, lapel); gloss = lapel * .55;
        c = mix(c, uCloth * .25, line(ax - v - .46 * smoothstep(1.9, 4.6, r.y) * (1. - smoothstep(5.1, 5.75, r.y)), .03) * step(1.9, r.y) * step(r.y, 5.6));
        vec3 shirt = white * (1. - .06 * line(ax - .14, .02));
        shirt = mix(shirt, vec3(.12), 1. - smoothstep(.035, .05, length(vec2(r.x, mod(r.y + .1, .72) - .36))));
        float vest = inside(2.75 - r.y + ax * .8); shirt = mix(shirt, uCloth * 1.5, vest);
        c = mix(c, shirt, open);
      }
      if (r.y > (r.z > .1 ? 5.50 + .42 * ax : 5.62 + .30 * ax) && ax < 1.0) c = white * .97;
      float tie = inside(.075 + .24 * smoothstep(.03, .3, ax) - abs(r.y - 5.62)) * inside(.36 - ax) * step(.2, r.z);
      c = mix(c, vec3(.012), tie); gloss = max(gloss, tie * .5);
      if (r.z > 0. && r.y < 1.55 && r.y > -.45) c = mix(c, uCloth * .3, line(r.x - .05 - (1.55 - r.y) * .16, .035));
      if (r.z < 0. && r.y > -.8) { c = mix(c, uCloth * .35, line(r.x, .03) * step(r.y, 5.6)); c = mix(c, uCloth * .2, line(ax - .62, .035) * step(r.y, .7)); c = mix(c, uCloth * .55, line(ax - 1.0 + .10 * (5. - r.y) * .5, .025) * step(.7, r.y) * step(r.y, 4.6)); }
      c = mix(c, uCloth * .2, line(r.y + .66, .06) * step(ax, 2.4));
      float sleeve = dot(vec3(ax, r.y, r.z) - vec3(3.13, 3.49, .13), vec3(.52, -.458, .718));
      c = mix(c, white, smoothstep(1.93, 1.95, sleeve) * step(2.6, ax) * step(0., r.y));
      return c;
    }
    if (part < 2.5) {                                  // волосы: ровный край и пряди
      float edge = r.z > .95 ? 7.93 - .10 * smoothstep(.45, .85, ax) : mix(mix(uNape, 7.02, smoothstep(-.55, .28, r.z)), 7.74, smoothstep(.42, .98, r.z));
      if (uWoman > .5) edge = r.z > .95 ? 8.0 - .55 * pow(clamp((ax + r.x * .12) / .8, 0., 1.), 1.6) : mix(6.7, 7.42, smoothstep(-.3, .9, r.z));
      if (r.z > .18 && r.z < .62 && uWoman < .5) edge = min(edge, 6.95);
      if (r.y < edge) discard;
      if (ax > .66 && length(vec2((r.y - mix(7.10, 6.95, uWoman)) / .33, (r.z - .27) / .31)) < 1.) discard;
      float a = atan(r.x, r.z - .1), s = (sin(a * 31. + r.y * 5.) + sin(a * 53. - r.y * 7.) * .6 + sin(a * 17. + r.y * 2.)) * .19 + .5;
      gloss = .3; return uHair * (.8 + .32 * s) * (1. - .35 * (1. - smoothstep(0., .09, r.y - edge)));
    }
    if (part < 3.5) {
      vec2 e = vec2(ax - .312, r.y - 7.288); float d = length(e);
      vec3 c = mix(vec3(.86, .85, .83), uIris, 1. - smoothstep(.062, .072, d));
      c = mix(c, vec3(.01), 1. - smoothstep(.026, .034, d)); c = mix(c, vec3(1.), 1. - smoothstep(.012, .018, length(e - vec2(.02, .025))));
      gloss = .6; return c * (.62 + .38 * smoothstep(.09, .02, e.y));
    }
    if (part < 4.5) { gloss = .45; return vec3(.011); }
    if (part < 5.5) { gloss = .3; float f = sin(atan(r.x, r.z) * 22.) * .5 + .5; return uCloth * (.78 + .3 * f * smoothstep(1., -5., r.y)); }
    if (part > 6.5) { if (uLong < .5 || r.z > .42 || r.y < 3.4 + .5 * sin(r.x * 9.)) discard; float s = sin(r.x * 30. + r.y) * .5 + .5; gloss = .35; return uHair * (.76 + .34 * s); }
    return vec3(.8, .78, .74);
  }`;
export function skinned(o) {                          // o: {skin, hair, cloth, lip, iris, woman, age}
  const m = new THREE.MeshStandardMaterial({ roughness: .8, metalness: 0, side: THREE.FrontSide, envMapIntensity: .5 });
  const u = { uSkin: { value: new THREE.Color(o.skin) }, uHair: { value: new THREE.Color(o.hair) }, uCloth: { value: new THREE.Color(o.cloth) }, uLip: { value: new THREE.Color(o.lip) }, uIris: { value: new THREE.Color(o.iris) },
    uLong: { value: o.long ? 1 : 0 }, uWoman: { value: o.woman ? 1 : 0 }, uBrow: { value: o.woman ? .62 : 1.05 }, uLash: { value: o.woman ? .95 : .55 }, uBlush: { value: o.woman ? .55 : .28 }, uNape: { value: o.woman ? 6.62 : 6.35 } };
  m.onBeforeCompile = s => {
    Object.assign(s.uniforms, u);
    s.vertexShader = s.vertexShader.replace('#include <common>', '#include <common>\nattribute float aPart; attribute vec3 aRest; varying float vPart; varying vec3 vRest;').replace('#include <begin_vertex>', '#include <begin_vertex>\nvPart = aPart; vRest = aRest;');
    s.fragmentShader = s.fragmentShader.replace('#include <common>', '#include <common>\nvarying float vPart; varying vec3 vRest; uniform vec3 uSkin, uHair, uCloth, uLip, uIris; uniform float uLong, uWoman, uBrow, uLash, uBlush, uNape;' + PAINT)
      .replace('#include <color_fragment>', '#include <color_fragment>\nfloat gloss, skinny; diffuseColor.rgb = paint(vRest, floor(vPart + .5), gloss, skinny);')
      .replace('#include <roughnessmap_fragment>', '#include <roughnessmap_fragment>\nroughnessFactor = mix(.92, .32, gloss);')
      // рисованный свет: полутона собираются в мягкие плашки, по краю — тёплый контур
      .replace('#include <opaque_fragment>', `
        float lum = dot(outgoingLight, vec3(.3, .55, .15)), top = max(dot(diffuseColor.rgb, vec3(.3, .55, .15)), .012), k = lum / top;
        float flat3 = .16 + .34 * smoothstep(.16, .26, k) + .42 * smoothstep(.52, .68, k) + .5 * smoothstep(1.25, 1.6, k);
        outgoingLight *= mix(1., flat3 / max(k, .02), .55 * step(.02, k));
        outgoingLight = mix(outgoingLight, outgoingLight * vec3(1.1, .92, .86), skinny * (1. - smoothstep(.2, .7, k)) * .8);
        float edgeK = pow(1. - abs(dot(normalize(vViewPosition), normal)), 3.);
        outgoingLight += edgeK * mix(vec3(.055, .042, .034), uSkin * .16, skinny) * smoothstep(.05, .6, k + .25);
        #include <opaque_fragment>`);
  };
  m.customProgramCacheKey = () => 'human';
  return m;
}

// --- поза ---------------------------------------------------------------------------------------
const Q = () => new THREE.Quaternion(), I = Q();
const mA = new THREE.Matrix4(), vx = V(), vy = V(), vz = V();
function frame(dir, normal, out) {                    // базис: Y вдоль кости, Z — нормаль плоскости
  vy.copy(dir).normalize(); vz.copy(normal).addScaledVector(vy, -normal.dot(vy)).normalize(); vx.crossVectors(vy, vz);
  return out.setFromRotationMatrix(mA.makeBasis(vx, vy, vz));
}
const SIDES = { R: -1, L: 1 };
export class Human {
  constructor(gender, look, paint) {
    const k = kit(gender, look % raw[gender].looks.length);
    this.kit = k; this.g = new THREE.Group(); this.woman = gender === 'woman';
    this.bones = raw.bones.map(() => new THREE.Bone()); this.rest = k.heads;
    raw.parents.forEach((p, i) => { if (p < 0) return; this.bones[p].add(this.bones[i]); this.bones[i].position.copy(k.heads[i]).sub(k.heads[p]); });
    this.root = this.bones[0]; this.root.position.copy(k.heads[0]);
    this.material = skinned(paint);
    this.mesh = new THREE.SkinnedMesh(k.g, this.material); this.mesh.castShadow = this.mesh.receiveShadow = true; this.mesh.frustumCulled = false;
    this.mesh.add(this.root); this.g.add(this.mesh); this.g.updateMatrixWorld(true);
    this.mesh.bind(new THREE.Skeleton(this.bones));
    this.world = this.bones.map(Q); this.at = this.bones.map((_, i) => k.heads[i].clone());
    this.side = {};
    for (const s of ['L', 'R']) {                       // меры и направления рук в покое
      const j = n => k.heads[B[n + s]], a = j('upperarm01'), e = j('lowerarm01'), w = j('wrist'), up = e.clone().sub(a), low = w.clone().sub(e);
      const knuckle = j('finger3-1').clone().sub(w), palm = V().crossVectors(j('finger2-1').clone().sub(w), j('finger5-1').clone().sub(w)).normalize(); if (s === 'R') palm.negate();
      if (palm.y > 0) palm.negate();                    // ладони в покое смотрят вниз
      const n0 = V().crossVectors(up, low).normalize(), o = { l1: up.length(), l2: low.length(), up: up.clone().normalize(), low: low.clone().normalize(), n0, hand: knuckle.clone().normalize(), palm, reach: knuckle.length() };
      o.qUp = frame(o.up, n0, Q()).invert(); o.qLow = frame(o.low, n0, Q()).invert(); o.qHand = frame(o.hand, palm, Q()).invert(); o.qTwist = frame(o.low, palm, Q()).invert();
      o.fingers = [1, 2, 3, 4, 5].map(f => [1, 2, 3].map(n => { const i = B[`finger${f}-${n}${s}`], d = (n < 3 ? k.heads[B[`finger${f}-${n + 1}${s}`]] : k.tails[i]).clone().sub(k.heads[i]); return { i, long: d.length(), dir: d.clone().normalize(), curl: V().crossVectors(d.normalize(), palm).normalize() }; }));
      const h = j('upperleg01'), n = j('lowerleg01'), f = j('foot'); o.thigh = n.clone().sub(h); o.shin = f.clone().sub(n); o.t1 = o.thigh.length(); o.t2 = o.shin.length();
      this.side[s] = o;
    }
    this.elbow = { L: V(), R: V() };
    this.t = [Q(), Q(), Q(), Q()]; this.v = [V(), V(), V(), V(), V()];
  }
  // поворот кости в пространстве группы → местный
  set(i, q) { this.world[i].copy(q); const p = raw.parents[i]; this.bones[i].quaternion.copy(p < 0 ? q : this.t[3].copy(this.world[p]).invert().multiply(q)); }
  settle(i) { const p = raw.parents[i]; this.at[i].copy(this.bones[i].position); if (p >= 0) this.at[i].applyQuaternion(this.world[p]).add(this.at[p]); return this.at[i]; }
  spine(hip, bend, neck) {                             // bend, neck — Эйлер (наклон вперёд, поворот, вбок)
    this.root.position.copy(hip); this.at[0].copy(hip); this.set(0, this.t[0].setFromEuler(e1.set(bend.x * .25, bend.y * .15, bend.z * .2)));
    let share = 0;
    for (const [n, k] of [['spine05', .5], ['spine03', .75], ['spine01', 1]]) { share = k; this.settle(B[n]); this.set(B[n], this.t[0].setFromEuler(e1.set(bend.x * share, bend.y * share, bend.z * share))); }
    this.settle(B.neck01); this.set(B.neck01, this.t[1].copy(this.world[B.spine01]).multiply(this.t[0].setFromEuler(e1.set(neck.x * .45, neck.y * .45, neck.z * .45))));
    this.settle(B.head); this.set(B.head, this.t[1].copy(this.world[B.spine01]).multiply(this.t[0].setFromEuler(e1.set(neck.x, neck.y, neck.z))));
    this.settle(B.jaw); this.set(B.jaw, this.world[B.head]);
  }
  mouth(open) { this.bones[B.jaw].quaternion.setFromAxisAngle(X, open * .3); }
  shrug(s, up, forward) { const i = B['clavicle' + s]; this.settle(i); this.set(i, this.t[1].copy(this.world[B.spine01]).multiply(this.t[0].setFromEuler(e1.set(0, -SIDES[s] * forward, SIDES[s] * up)))); }
  // wrist — где запястье, pole — куда смотрит локоть, dir и palm — куда пальцы и ладонь
  arm(s, wrist, pole, dir, palm) {
    const o = this.side[s], [a, d, n, low, hi] = this.v; a.copy(this.settle(B['upperarm01' + s]));
    d.subVectors(wrist, a); let far = d.length(); const most = (o.l1 + o.l2) * .992; if (far > most) far = most; d.normalize();
    const along = clamp((o.l1 * o.l1 - o.l2 * o.l2 + far * far) / (2 * far), -o.l1, o.l1), high = Math.sqrt(Math.max(0, o.l1 * o.l1 - along * along));
    n.copy(pole).addScaledVector(d, -pole.dot(d)).normalize();
    const elbow = this.elbow[s].copy(a).addScaledVector(d, along).addScaledVector(n, high), end = low.copy(a).addScaledVector(d, far);
    const u = hi.subVectors(elbow, a).normalize(), l = n.subVectors(end, elbow).normalize();
    const plane = d.crossVectors(u, l).normalize();
    const full = frame(u, plane, this.t[0]).multiply(o.qUp), clav = this.world[B['clavicle' + s]];
    const swing = this.t[1].setFromUnitVectors(a.copy(o.up).applyQuaternion(clav), u).multiply(clav);
    const iu = B['upperarm01' + s]; this.set(iu, this.t[2].copy(swing).slerp(full, .45)); const i2 = B['upperarm02' + s]; this.settle(i2); this.set(i2, full);
    const il = B['lowerarm01' + s]; this.settle(il); const ql = frame(l, plane, this.t[0]).multiply(o.qLow); this.set(il, ql);
    const twist = frame(l, palm, this.t[1]).multiply(o.qTwist), it = B['lowerarm02' + s]; this.settle(it); this.set(it, this.t[2].copy(ql).slerp(twist, .6));
    const iw = B['wrist' + s]; this.settle(iw); this.set(iw, frame(dir, palm, this.t[0]).multiply(o.qHand));
    return this.at[iw];
  }
  finger(s, f, c1, c2, c3, yaw = 0) {                  // сгибы трёх суставов и отведение в сторону
    const o = this.side[s].fingers[f], c = [c1, c2, c3];
    for (let k = 0; k < 3; k++) { const b = this.bones[o[k].i].quaternion.setFromAxisAngle(o[k].curl, c[k]); if (!k && yaw) b.premultiply(this.t[0].setFromAxisAngle(this.side[s].palm, yaw)); }
  }
  relax(s, c = .32) { for (let f = 0; f < 5; f++) f ? this.finger(s, f, c * (.8 + f * .1), c * 1.3, c * .8) : this.finger(s, 0, .12, .18, .12); }
  leg(s, foot, pole, toe) {                            // щиколотка, куда смотрит колено, куда носок
    const o = this.side[s], i = B['upperleg01' + s], [a, d, n, knee] = this.v; this.settle(i);
    foot = n.copy(foot); elbow(this.at[i], foot, o.t1, o.t2, pole, knee);
    d.subVectors(knee, this.at[i]).normalize(); this.set(i, this.t[0].setFromUnitVectors(a.copy(o.thigh).normalize(), d));
    const k = B['lowerleg01' + s]; this.settle(k); d.subVectors(foot, this.at[k]).normalize(); this.set(k, this.t[0].setFromUnitVectors(a.copy(o.shin).normalize(), d));
    const f = B['foot' + s]; this.settle(f); this.set(f, this.t[0].setFromAxisAngle(Y, toe || 0));
  }
}
export function sit(h, o = {}) {                       // высота сиденья, разворот коленей, ноги назад
  const at = V(0, (o.seat ?? .46) + .105, o.z ?? -.02);
  h.hip = at; h.pose = () => { for (const s of ['L', 'R']) { const k = SIDES[s]; h.leg(s, V(k * ((h.woman ? .085 : .13) + (o.knees || 0)), .085, (o.foot ?? .4) - (o.back && s === 'L' ? .16 : 0)), V(k * (o.knees ? .55 : .04), .5, 1), k * (h.woman ? .08 : .2)); } };
}
export function rise(h) {
  h.hip = h.kit.heads[0].clone(); h.pose = () => { for (const s of ['L', 'R']) { const k = SIDES[s]; h.leg(s, V(k * (h.woman ? .09 : .13), h.kit.heads[B['foot' + s]].y, s === 'R' ? .05 : -.03), V(k * .15, 0, 1), k * .22); } };
}
const e1 = new THREE.Euler(), X = V(1, 0, 0), Y = V(0, 1, 0);

const SKINS = { caucasian: [0xd9a07c, 0xe2b191, 0xcf9570], asian: [0xd6a276, 0xdcae86], african: [0x7a4a30, 0x935c3c] };
const HAIRS = [0x1a120e, 0x3a2215, 0x5d3c20, 0x120f12, 0x7d5530], GREY = [0x8d8a88, 0x5b5552], IRIS = [0x4a2d18, 0x3c5a6a, 0x55603a, 0x2e1c10];
const GOWN = [0x4a0d1c, 0x0e1630, 0x0b2c26, 0x24103a, 0x0a0a0d];
export function cast(woman, n) {                       // человек номер n: лицо, цвет волос, платье
  const gender = woman ? 'woman' : 'man', looks = raw[gender].looks, look = n % looks.length, l = looks[look], pick = (a, k) => a[(n * 7 + k) % a.length];
  const hair = l.age > .6 ? pick(GREY, 1) : l.race === 'caucasian' ? pick(HAIRS, 2) : HAIRS[(n % 2) * 3];
  const skin = pick(SKINS[l.race], 0);
  const long = woman && n % 3 === 1;
  const h = new Human(gender, look, { woman, long, skin, hair, cloth: woman ? pick(GOWN, 3) : 0x0c0d12, lip: woman ? 0xa3353a : l.race === 'african' ? 0x6b3a34 : 0xb0705c, iris: pick(IRIS, l.race === 'caucasian' ? 1 : 0) });
  if (woman && !long) {                              // пучок
    const bun = ball(new THREE.MeshStandardMaterial({ color: hair, roughness: .7 }), 0, 0, 0, .052, .05, .042); const c = h.kit.heads[B.head];
    bun.position.set(0, h.kit.tall - .085 - c.y, c.z - .098 - c.z); h.bones[B.head].add(bun);
  }
  return h;
}
export { B };
