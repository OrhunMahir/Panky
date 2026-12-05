// The accountant's desk: a separate WebGL layer behind the SVG invoice.
// Procedural textures only (no image files), so the deck stays one offline file.
import * as THREE from 'three';
import { RoomEnvironment } from 'three/examples/jsm/environments/RoomEnvironment.js';
import { RoundedBoxGeometry } from 'three/examples/jsm/geometries/RoundedBoxGeometry.js';

let s = 1234567;
const rnd = () => ((s = (s * 16807) % 2147483647) - 1) / 2147483646;
const W = (x, y, z = 0) => new THREE.Vector3(x, -y, z);

export const LAMP = { x: -1900, y: -1500, z: 5600 }; // svg coords of the desk lamp

function woodCanvases(size = 4096) {
  const c = document.createElement('canvas'); c.width = c.height = size;
  const b = document.createElement('canvas'); b.width = b.height = size / 2;
  const g = c.getContext('2d'), h = b.getContext('2d');
  const planks = 6, ph = size / planks;
  const tones = [[92, 58, 33], [80, 49, 27], [99, 64, 38], [74, 45, 25], [88, 55, 31], [96, 61, 35]];
  h.fillStyle = '#808080'; h.fillRect(0, 0, b.width, b.height);
  for (let p = 0; p < planks; p++) {
    const [r, gg, bb] = tones[p % tones.length];
    const y0 = p * ph;
    const grad = g.createLinearGradient(0, y0, 0, y0 + ph);
    grad.addColorStop(0, `rgb(${r - 8},${gg - 6},${bb - 4})`);
    grad.addColorStop(.5, `rgb(${r + 6},${gg + 4},${bb + 2})`);
    grad.addColorStop(1, `rgb(${r - 10},${gg - 7},${bb - 5})`);
    g.fillStyle = grad; g.fillRect(0, y0, size, ph);
    // long grain lines
    for (let i = 0; i < 520; i++) {
      const yy = y0 + rnd() * ph, amp = 4 + rnd() * 26, freq = 0.0008 + rnd() * 0.003, ph0 = rnd() * 6.28;
      const dark = rnd() < .62;
      const a = 0.03 + rnd() * 0.11;
      g.strokeStyle = dark ? `rgba(28,14,6,${a})` : `rgba(160,112,70,${a * .7})`;
      g.lineWidth = 0.6 + rnd() * (dark ? 3.2 : 2);
      g.beginPath();
      const x0 = -50 + rnd() * size * .3, len = size * (0.4 + rnd() * .9);
      for (let x = x0; x < x0 + len; x += 24) {
        const y = yy + Math.sin(x * freq + ph0) * amp + Math.sin(x * freq * 3.7 + ph0 * 2) * amp * .25;
        if (x === x0) g.moveTo(x, y); else g.lineTo(x, y);
      }
      g.stroke();
      if (dark && i % 3 === 0) { // bump: grain pores
        h.strokeStyle = `rgba(40,40,40,${a * 2})`; h.lineWidth = g.lineWidth * .5; h.beginPath();
        for (let x = x0; x < x0 + len; x += 24) { const y = yy + Math.sin(x * freq + ph0) * amp; if (x === x0) h.moveTo(x / 2, y / 2); else h.lineTo(x / 2, y / 2); }
        h.stroke();
      }
    }
    // knots
    for (let k = 0; k < 2; k++) {
      const kx = rnd() * size, ky = y0 + ph * (.25 + rnd() * .5), kr = 30 + rnd() * 50;
      for (let rr = kr * 4; rr > 4; rr -= 7 + rnd() * 5) {
        g.strokeStyle = `rgba(30,15,6,${0.05 + (1 - rr / (kr * 4)) * .18})`; g.lineWidth = 2;
        g.beginPath(); g.ellipse(kx, ky, rr * 2.6, rr * .7, 0, 0, Math.PI * 2); g.stroke();
      }
      g.fillStyle = 'rgba(25,12,5,.55)'; g.beginPath(); g.ellipse(kx, ky, kr * .9, kr * .45, 0, 0, Math.PI * 2); g.fill();
    }
    // plank seam
    g.fillStyle = 'rgba(10,5,2,.85)'; g.fillRect(0, y0, size, 5);
    g.fillStyle = 'rgba(190,140,90,.12)'; g.fillRect(0, y0 + 5, size, 2);
    h.fillStyle = '#202020'; h.fillRect(0, y0 / 2, b.width, 4);
    // butt joints
    const jx = rnd() * size;
    g.fillStyle = 'rgba(10,5,2,.8)'; g.fillRect(jx, y0, 4, ph);
  }
  // fine noise + wear
  const img = g.getImageData(0, 0, size, size), d = img.data;
  for (let i = 0; i < d.length; i += 4) { const n = (rnd() - .5) * 10; d[i] += n; d[i + 1] += n * .8; d[i + 2] += n * .6; }
  g.putImageData(img, 0, 0);
  return [c, b];
}

function paperLinesTexture(seed) {
  s = seed;
  const c = document.createElement('canvas'); c.width = 512; c.height = 724;
  const g = c.getContext('2d');
  g.fillStyle = '#efebe1'; g.fillRect(0, 0, 512, 724);
  g.fillStyle = '#2a2a2a'; g.fillRect(40, 44, 140 + rnd() * 80, 22);
  for (let y = 120; y < 680; y += 18 + (rnd() < .15 ? 24 : 0)) {
    g.fillStyle = `rgba(40,40,40,${.25 + rnd() * .3})`;
    g.fillRect(40, y, 120 + rnd() * 320, 6);
    if (rnd() < .4) g.fillRect(400, y, 70, 6);
  }
  if (rnd() < .6) { g.strokeStyle = 'rgba(30,60,160,.5)'; g.lineWidth = 3; g.beginPath(); g.ellipse(330, 640, 60, 26, -.2, 0, 6.28); g.stroke(); }
  const t = new THREE.CanvasTexture(c); t.colorSpace = THREE.SRGBColorSpace; t.anisotropy = 8;
  return t;
}

function lcdTexture(text) {
  const c = document.createElement('canvas'); c.width = 512; c.height = 128;
  const g = c.getContext('2d');
  g.fillStyle = '#9aa58a'; g.fillRect(0, 0, 512, 128);
  g.fillStyle = 'rgba(0,0,0,.08)'; g.fillRect(0, 0, 512, 10);
  g.font = '600 86px "Plex Mono", monospace'; g.textAlign = 'right'; g.fillStyle = '#1d2418';
  g.fillText(text, 490, 98);
  const t = new THREE.CanvasTexture(c); t.colorSpace = THREE.SRGBColorSpace;
  return t;
}

export function makeDesk(canvas, { PW, PH, REPORT }) {
  const renderer = new THREE.WebGLRenderer({ canvas, antialias: true, powerPreference: 'high-performance' });
  const HI = Math.min(window.devicePixelRatio || 1, 2), LO = Math.max(1, HI * .75); // gentle step: no visible sharpness pop when the camera stops
  let hi = true, sw = 1, sh = 1;
  renderer.setPixelRatio(HI);
  renderer.outputColorSpace = THREE.SRGBColorSpace;
  renderer.toneMapping = THREE.ACESFilmicToneMapping;
  renderer.toneMappingExposure = 1.05;
  renderer.shadowMap.enabled = true;
  renderer.shadowMap.type = THREE.VSMShadowMap;
  renderer.shadowMap.autoUpdate = false;
  const scene = new THREE.Scene();
  scene.background = new THREE.Color(0x0a0705);
  const pmrem = new THREE.PMREMGenerator(renderer);
  scene.environment = pmrem.fromScene(new RoomEnvironment(), 0.04).texture;
  scene.environmentIntensity = 0.16;

  // lights: warm desk lamp (key), cool window fill, faint bounce
  const lamp = new THREE.SpotLight(0xffd2a1, 9.5, 0, Math.PI / 4.2, 0.85, 0);
  lamp.position.copy(W(LAMP.x, LAMP.y, LAMP.z));
  lamp.target.position.copy(W(PW * .45, PH * .42, 0));
  lamp.castShadow = true;
  lamp.shadow.mapSize.set(4096, 4096);
  lamp.shadow.camera.near = 1500; lamp.shadow.camera.far = 16000;
  lamp.shadow.radius = 14; lamp.shadow.blurSamples = 20; lamp.shadow.bias = -0.0002;
  scene.add(lamp, lamp.target);
  const fill = new THREE.DirectionalLight(0x9fb6d8, 0.35);
  fill.position.copy(W(9000, 2000, 5000));
  scene.add(fill, new THREE.HemisphereLight(0x8a7766, 0x120c08, 0.25));

  // the desk
  const [wc, wb] = woodCanvases();
  const map = new THREE.CanvasTexture(wc); map.colorSpace = THREE.SRGBColorSpace;
  const bump = new THREE.CanvasTexture(wb);
  [map, bump].forEach((t) => { t.wrapS = t.wrapT = THREE.RepeatWrapping; t.repeat.set(3.2, 3.2); t.anisotropy = 16; });
  const desk = new THREE.Mesh(new THREE.PlaneGeometry(40000, 40000), new THREE.MeshPhysicalMaterial({
    map, bumpMap: bump, bumpScale: 2.2, roughness: 0.62, clearcoat: 0.55, clearcoatRoughness: 0.22, color: 0xffffff,
  }));
  desk.position.copy(W(PW / 2, PH / 2, -2));
  desk.receiveShadow = true;
  scene.add(desk);

  // invisible page that throws the lamp shadow
  const ghost = (w, h, x, y, z = 6) => {
    const m = new THREE.Mesh(new THREE.BoxGeometry(w, h, 4), new THREE.MeshBasicMaterial({ colorWrite: false, depthWrite: false }));
    m.position.copy(W(x + w / 2, y + h / 2, z)); m.castShadow = true; scene.add(m); return m;
  };
  const pageGhost = ghost(PW, PH, 0, 0);
  const reportGhost = ghost(REPORT.w, REPORT.h, REPORT.x, REPORT.y, 5); reportGhost.visible = false;

  const cast = (o) => { o.traverse((m) => { if (m.isMesh) { m.castShadow = true; m.receiveShadow = true; } }); scene.add(o); return o; };
  const ceramic = new THREE.MeshPhysicalMaterial({ color: 0x1d3557, roughness: 0.22, clearcoat: 1, clearcoatRoughness: 0.06 });

  // coffee mug (full), upper left
  {
    const R = 230, H = 520;
    const pts = [[0, 0], [R * .78, 0], [R * .96, 8], [R, 30], [R, H - 6], [R - 6, H], [R - 22, H], [R - 22, 36], [0, 36]].map(([a, b]) => new THREE.Vector2(a, b));
    const body = new THREE.Mesh(new THREE.LatheGeometry(pts, 128), ceramic);
    const handle = new THREE.Mesh(new THREE.TorusGeometry(H * .26, 34, 32, 64, Math.PI * 1.25), ceramic);
    handle.position.set(R + 10, H * .52, 0); handle.rotation.z = -Math.PI * .62;
    const cc = document.createElement('canvas'); cc.width = cc.height = 256; const g = cc.getContext('2d');
    const rg = g.createRadialGradient(128, 128, 10, 128, 128, 128); rg.addColorStop(0, '#2a160a'); rg.addColorStop(.8, '#3a1f0e'); rg.addColorStop(.93, '#8a5a32'); rg.addColorStop(1, '#5a3418');
    g.fillStyle = rg; g.fillRect(0, 0, 256, 256);
    const ct = new THREE.CanvasTexture(cc); ct.colorSpace = THREE.SRGBColorSpace;
    const coffee = new THREE.Mesh(new THREE.CircleGeometry(R - 22, 64), new THREE.MeshPhysicalMaterial({ map: ct, roughness: .05, clearcoat: 1 }));
    coffee.rotation.x = -Math.PI / 2; coffee.position.y = H * .82;
    const mug = new THREE.Group(); mug.add(body, handle, coffee);
    mug.rotation.x = Math.PI / 2; mug.rotation.y = 0.9;
    const holder = new THREE.Group(); holder.add(mug); holder.position.copy(W(-560, 470));
    cast(holder);
    // old coffee ring on the desk next to it
  }

  // pencils
  const pencil = (x, y, rot, col) => {
    const g = new THREE.Group();
    const body = new THREE.Mesh(new THREE.CylinderGeometry(38, 38, 1500, 6), new THREE.MeshPhysicalMaterial({ color: col, roughness: .35, clearcoat: .8 }));
    const wood = new THREE.Mesh(new THREE.CylinderGeometry(38, 6, 180, 6), new THREE.MeshStandardMaterial({ color: 0xd9b48a, roughness: .8 }));
    wood.position.y = -840;
    const lead = new THREE.Mesh(new THREE.ConeGeometry(7, 26, 12), new THREE.MeshStandardMaterial({ color: 0x222222, metalness: .4, roughness: .3 }));
    lead.position.y = -940; lead.rotation.x = Math.PI;
    const fer = new THREE.Mesh(new THREE.CylinderGeometry(41, 41, 110, 24), new THREE.MeshStandardMaterial({ color: 0xc8c2b4, metalness: 1, roughness: .28 }));
    fer.position.y = 805;
    const er = new THREE.Mesh(new THREE.CylinderGeometry(39, 39, 90, 24), new THREE.MeshStandardMaterial({ color: 0xe58c88, roughness: .9 }));
    er.position.y = 905;
    g.add(body, wood, lead, fer, er);
    g.rotation.z = rot; g.position.copy(W(x, y, 40));
    cast(g);
  };
  pencil(-640, 1950, 0.30, 0x1d4d3a);
  pencil(-330, 2050, 0.30, 0xe2b326);

  // calculator, lower left, showing the clerk's number
  {
    const g = new THREE.Group();
    const body = new THREE.Mesh(new RoundedBoxGeometry(1050, 1500, 110, 6, 50), new THREE.MeshPhysicalMaterial({ color: 0x2b2d31, roughness: .55, clearcoat: .3 }));
    const lcd = new THREE.Mesh(new THREE.PlaneGeometry(860, 230), new THREE.MeshStandardMaterial({ map: lcdTexture('9.00'), roughness: .2 }));
    lcd.position.set(0, 500, 56);
    g.add(body, lcd);
    const keyGeo = new RoundedBoxGeometry(170, 130, 50, 3, 22);
    const keyMat = new THREE.MeshPhysicalMaterial({ color: 0x4a4d53, roughness: .5, clearcoat: .4 });
    const keyMat2 = new THREE.MeshPhysicalMaterial({ color: 0xc8553d, roughness: .5, clearcoat: .4 });
    for (let r = 0; r < 5; r++) for (let c = 0; c < 4; c++) {
      const k = new THREE.Mesh(keyGeo, r === 4 && c === 3 ? keyMat2 : keyMat);
      k.position.set(-300 + c * 200, 220 - r * 170, 70); g.add(k);
    }
    g.rotation.z = -0.22; g.position.copy(W(-1150, 3050, 55));
    cast(g);
  }

  // stack of other invoices, top
  {
    for (let i = 0; i < 5; i++) {
      const m = new THREE.Mesh(new THREE.BoxGeometry(2100, 2970, 3), [0, 0, 0, 0, 0, 0].map((_, k) => k === 4 ? new THREE.MeshStandardMaterial({ map: paperLinesTexture(100 + i), roughness: .92 }) : new THREE.MeshStandardMaterial({ color: 0xe6e1d6, roughness: .95 })));
      m.rotation.z = (rnd() - .5) * .22 + .12;
      m.position.copy(W(-300 + rnd() * 300, -2500 + rnd() * 200, 4 + i * 4));
      cast(m);
    }
  }

  // leather notebook, right of the page, below the report spot
  {
    const g = new THREE.Group();
    const leather = new THREE.MeshPhysicalMaterial({ color: 0x1f4a3a, roughness: .62, clearcoat: .35, clearcoatRoughness: .3, sheen: .5, sheenColor: 0x7fb59a }); // bottle-green cloth: reads apart from the wood
    const cover = new THREE.Mesh(new RoundedBoxGeometry(1500, 2100, 150, 6, 40), leather);
    const pages = new THREE.Mesh(new THREE.BoxGeometry(1470, 2060, 120), new THREE.MeshStandardMaterial({ color: 0xf1ead8, roughness: .9 }));
    pages.position.set(40, 0, 0);
    const band = new THREE.Mesh(new THREE.BoxGeometry(40, 2120, 156), new THREE.MeshPhysicalMaterial({ color: 0x15100c, roughness: .6 }));
    band.position.x = 520;
    g.add(pages, cover, band);
    g.rotation.z = 0.18; g.position.copy(W(6500, 5000, 75));
    cast(g);
  }

  renderer.shadowMap.needsUpdate = true;
  const camera = new THREE.PerspectiveCamera(24, 1, 10, 100000);
  return {
    renderer, scene, camera,
    setReport(v) { reportGhost.visible = v; renderer.shadowMap.needsUpdate = true; },
    setPage(v) { pageGhost.visible = v; renderer.shadowMap.needsUpdate = true; },
    resize(w, h) { sw = w; sh = h; renderer.setSize(w, h, false); },
    // dynamic resolution: cheaper frames while the camera flies, full detail the moment it stops
    quality(v) { if (v === hi) return false; hi = v; renderer.setPixelRatio(v ? HI : LO); renderer.setSize(sw, sh, false); return true; },
    render(cam3) { camera.copy(cam3); renderer.render(scene, camera); },
  };
}
