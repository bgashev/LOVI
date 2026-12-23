import * as THREE from 'three';
import { V } from './parts.js'; import { cast } from './human.js';
const r = new THREE.WebGLRenderer({ antialias: true }); r.setSize(1280, 760); r.toneMapping = THREE.ACESFilmicToneMapping; document.body.appendChild(r.domElement); r.domElement.style.opacity = 1;
const s = new THREE.Scene(); s.background = new THREE.Color(0x3a2a22); const c = new THREE.PerspectiveCamera(26, 1280 / 760, .1, 50);
const k = new THREE.SpotLight(0xffe4bd, 260, 0, .8, .8, 1.7); k.position.set(-3, 4.5, 6); s.add(k); const b = new THREE.SpotLight(0xb9c8ff, 90, 0, .8, .8, 1.7); b.position.set(3, 4, -4); s.add(b, new THREE.HemisphereLight(0xffd2a4, 0x140806, .5));
window.go = (mode) => {
  const list = []; for (let i = 0; i < 6; i++) { const h = cast(i % 2 === 1, i); list.push(h); h.g.position.x = (i - 2.5) * (mode === 'face' ? .42 : .8); s.add(h.g);
    h.spine(h.kit.heads[0].clone(), V(0, 0, 0), V(0, i === 0 ? .5 : 0, 0)); for (const q of ['L', 'R']) { const sg = q === 'L' ? 1 : -1; h.shrug(q, 0, 0); h.arm(q, V(sg * .27, .86, .1), V(sg * .5, -.2, -1), V(sg * .1, -1, .15), V(-sg, 0, .1)); h.relax(q); } h.mouth(i === 3 ? .8 : 0); }
  if (mode === 'face') { c.position.set(0, 1.62, 3.4); c.lookAt(0, 1.5, 0); c.fov = 24; } else { c.position.set(0, 1.25, 6.4); c.lookAt(0, .86, 0); }
  c.updateProjectionMatrix(); r.render(s, c); };
