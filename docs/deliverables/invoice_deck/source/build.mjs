import fs from 'node:fs';
import * as esbuild from 'esbuild';
import { buildSVG, PAW_DEF } from './src/svg.js';
import { PW, PH } from './src/content.js';

const F = (pkg, file) => fs.readFileSync(`node_modules/@fontsource/${pkg}/files/${file}`).toString('base64');
const face = (fam, pkg, w, sub, range) =>
  `@font-face{font-family:'${fam}';font-weight:${w};font-style:normal;font-display:block;src:url(data:font/woff2;base64,${F(pkg, `${pkg}-${sub}-${w}-normal.woff2`)}) format('woff2');${range ? `unicode-range:${range};` : ''}}`;
const EXT = 'U+0100-024F,U+0259,U+1E00-1EFF,U+20A0-20AB,U+20AD-20C0,U+2113,U+2C60-2C7F,U+A720-A7FF';
const fonts = [
  ...[300, 400, 600, 800].flatMap((w) => [face('Inter Tight', 'inter-tight', w, 'latin'), face('Inter Tight', 'inter-tight', w, 'latin-ext', EXT)]),
  ...[400, 500].map((w) => face('Plex Mono', 'ibm-plex-mono', w, 'latin')),
  ...[500, 700].map((w) => face('Caveat', 'caveat', w, 'latin')),
].join('\n');

// grunge mask for the rubber stamp
let s = 3; const r = () => ((s = (s * 16807) % 2147483647) - 1) / 2147483646;
let holes = '';
for (let i = 0; i < 520; i++) { const x = -1700 + r() * 3400, y = -480 + r() * 960, rr = r() < .85 ? 3 + r() * 9 : 12 + r() * 26; holes += `<circle cx="${x.toFixed(0)}" cy="${y.toFixed(0)}" r="${rr.toFixed(1)}"/>`; }
for (let i = 0; i < 26; i++) { const x = -1700 + r() * 3400, y = -480 + r() * 960; holes += `<rect x="${x.toFixed(0)}" y="${y.toFixed(0)}" width="${(80 + r() * 400).toFixed(0)}" height="${(3 + r() * 6).toFixed(1)}" transform="rotate(${(-8 + r() * 6).toFixed(1)} ${x.toFixed(0)} ${y.toFixed(0)})"/>`; }

const css = `
${fonts}
svg{--ink:#15171b;--mute:#6b6f76;--red:#d52b1e;--hair:#cdc6b6;--coffee:#6e4320;--coffee2:#3f240f;--hl:#ffe53b;--penc:#c0241b;--note:#ffe46b;--guard:#e0382b;--paper:#f6f3ea}
#page.bw{--red:#2a2a2a;--coffee:#5c5c5c;--coffee2:#2d2d2d;--hl:#d9d9d9;--penc:#333;--note:#e6e6e6;--guard:#e0382b}
text{font-family:'Inter Tight',sans-serif;fill:var(--ink);font-feature-settings:'tnum' 1,'ss01' 1;text-rendering:geometricPrecision}
.mono{font-family:'Plex Mono',monospace;font-feature-settings:normal}
.logo{font-size:168px;font-weight:800;letter-spacing:-.045em}
.tag{font-size:50px;font-weight:300;fill:var(--mute);letter-spacing:-.01em}
.cap{font-size:25px;font-weight:600;letter-spacing:.14em;fill:var(--mute)}
.big{font-size:48px;font-weight:500}
.st{font-size:64px;font-weight:600;letter-spacing:-.025em}
.fig{font-size:62px;font-weight:800;letter-spacing:-.03em;fill:var(--red)}
.b38{font-size:38px;font-weight:600}.b40{font-size:42px;font-weight:600}.b46{font-size:48px;font-weight:600;letter-spacing:-.015em}.b52{font-size:56px;font-weight:700;letter-spacing:-.02em}
.r36{font-size:36px}.r34{font-size:34px;font-weight:400}.r32{font-size:32px}.r30{font-size:30px}.r28{font-size:28px}.r26{font-size:26px}
.m44{font-size:44px;font-weight:500}.m40{font-size:40px;font-weight:500}.m34{font-size:34px}.m32{font-size:31px}.m30{font-size:29px}
.mute{fill:var(--mute)}.red{fill:var(--red)}
.tint{fill:#ebe5d6;opacity:.55}.tint2{fill:#e9dcc0;opacity:.6}
.hair{stroke:var(--hair);stroke-width:2}.rule{stroke:var(--ink);stroke-width:3}
.cbox{fill:none;stroke:var(--ink);stroke-width:3}.cchk{fill:none;stroke:var(--red);stroke-width:5;stroke-linecap:round;stroke-linejoin:round}
.rt{font-size:56px;font-weight:600;letter-spacing:-.02em}
.totv{font-size:104px;font-weight:800;letter-spacing:-.035em;fill:var(--red)}
.perf{stroke:#222;stroke-width:2;stroke-dasharray:10 10}
.sci{fill:none;stroke:#222;stroke-width:2.2}
.sliph{font-size:44px;font-weight:600}.slipcap{font-size:22px;font-weight:600}
.lampov{pointer-events:none}
.veil{fill:var(--paper);pointer-events:none}
.veilf{fill:none;stroke:var(--paper);pointer-events:none}
/* damage */

.cf-fill{opacity:1}#page.bw .cf-fill{fill:url(#cfgbw)}
.cf-inner{fill:var(--coffee);opacity:.05}
.cf-tide{fill:none;stroke:var(--coffee2);stroke-width:2;opacity:.11}
.cf-ring{fill:none;stroke:var(--coffee2);stroke-width:5;opacity:.62}
.cf-ring2{fill:none;stroke:var(--coffee);stroke-width:26;opacity:.07}
.cf-hi{fill:none;stroke:#fffaf0;stroke-width:4;stroke-linecap:round;opacity:.7}
.cf-dot{fill:var(--coffee);opacity:.32}.cf-dotr{fill:none;stroke:var(--coffee2);stroke-width:2.5;opacity:.5}
.cf-old{fill:none;stroke:var(--coffee);stroke-width:18;opacity:.10;stroke-dasharray:900 120 400 60}
.cf-old2{fill:none;stroke:var(--coffee2);stroke-width:3;opacity:.22;stroke-dasharray:700 90 300 160}
.paw{fill:var(--coffee);fill-opacity:.34;stroke:var(--coffee2);stroke-opacity:.5;stroke-width:3.5}

.hl-a,.hl-b{fill:none;stroke:var(--hl);stroke-linecap:round;stroke-linejoin:round;opacity:.82}
.hl-a{stroke-width:66}.hl-b{stroke-width:34}
.dr-sh{fill:#203040;opacity:.10}
.dr-body{fill:#cfe0ea;opacity:.16}.dr-rim{fill:none;stroke:#203040;stroke-width:3;opacity:.3}
.dr-hi{fill:none;stroke:#fff;stroke-width:7;stroke-linecap:round;opacity:.95}.dr-hi2{fill:#fff;opacity:.85}

.hand{font-family:'Caveat',cursive;font-size:68px;font-weight:700;fill:#2a2a7a}
.hand.big{font-size:92px}.hand.red{fill:var(--penc);font-size:96px}
.handp{fill:none;stroke:#2a2a7a;stroke-width:9;stroke-linecap:round;stroke-linejoin:round}
.guard-box{fill:none;stroke:var(--guard);stroke-width:6;stroke-dasharray:22 12}
.guard-tag{fill:var(--guard)}
.guard-t{fill:#fff;font-size:36px;font-weight:600}

.pen-l{fill:none;stroke:var(--penc);stroke-width:9;stroke-linecap:round;stroke-linejoin:round}

.cp-gray{fill:#8a8a8a;opacity:.14}.cp-spk{fill:#111;opacity:.55}.cp-streak{fill:#222;opacity:.12}.cp-edge{fill:#111;opacity:.55}
.badge{fill:none;stroke:var(--red);stroke-width:5}.badgev{font-size:76px;font-weight:600;fill:var(--red)}
.quote{font-size:46px;font-weight:600;font-style:italic;letter-spacing:-.01em}
.qt{font-size:29px;font-style:italic;fill:#3b3f46}
.shotb{fill:none;stroke:#15171b;stroke-width:2;opacity:.5}
.evt{font-size:76px;font-weight:700;letter-spacing:-.03em}
.grid{stroke:var(--hair);stroke-width:2}.ax{font-size:24px;fill:var(--mute)}
.area{fill:#d52b1e;opacity:.07}.line{fill:none;stroke:var(--ink);stroke-width:6;stroke-linejoin:round;stroke-linecap:round}
.dot{fill:var(--ink)}.dot.drop{fill:var(--paper);stroke:var(--mute);stroke-width:4}.dot.last{fill:var(--red);stroke:#fff;stroke-width:4}
.lastv{font-size:52px;font-weight:600;fill:var(--red)}.pv2{font-size:26px;font-weight:500}
.r24{font-size:24px}.b34{font-size:35px;font-weight:600}.b30{font-size:30px;font-weight:600}.cap2{font-size:54px;font-weight:600;letter-spacing:.14em;fill:var(--mute)}
.nx{font-size:72px;font-weight:600;letter-spacing:-.01em}.r44{font-size:54px}
.hand.sm{font-size:58px;fill:#2a2a7a}
/* finale report */
.rep-h{font-size:150px;font-weight:800;letter-spacing:-.045em}
.rep-s{font-size:58px;font-weight:400;fill:var(--mute)}
.scanl{pointer-events:none}
.tear-p{fill:#f7f4ec;stroke:#d9d0bb;stroke-width:2.5}.tear-f{fill:url(#fiber);opacity:.4}.tear-sh{fill:#140c05}
.tear-hole{fill:#5b3820;stroke:#fbf6ea;stroke-width:3.5;stroke-opacity:.9;stroke-linejoin:round}
.sbox{fill:none;stroke:#13a88f;stroke-width:6;opacity:0;transition:opacity .25s, stroke-width .25s}
.sbox.seen{opacity:.5}.sbox.on{opacity:1;stroke-width:8}.sbox.done{opacity:.4;stroke-width:5}
.pk{font-family:'Plex Mono',monospace;font-size:66px;fill:#41454c;font-feature-settings:normal}
.pv{font-size:92px;font-weight:600;letter-spacing:-.015em}
.pchk{fill:none;stroke:#13a88f;stroke-width:12;stroke-linecap:round;stroke-linejoin:round}
.chip{font-size:92px;font-weight:600;letter-spacing:-.015em;fill:var(--ink);paint-order:stroke;stroke:rgba(246,243,234,.9);stroke-width:16px;stroke-linejoin:round}
.stamp{fill:none;stroke:#1f9a5c}
.payt{font-size:430px;font-weight:800;letter-spacing:.12em;fill:#1f9a5c}
.cl{font-size:108px;font-weight:300;letter-spacing:-.02em}.cl.b{font-weight:700}
`;

const defs = `<defs id="defs">
<pattern id="fiber" patternUnits="userSpaceOnUse" width="512" height="512"><image id="fiberimg" width="512" height="512" preserveAspectRatio="none"/></pattern>
<linearGradient id="paperg" x1="0" y1="0" x2="1" y2="1"><stop offset="0" stop-color="#fbf9f3"/><stop offset=".55" stop-color="#f5f2e9"/><stop offset="1" stop-color="#ebe6d8"/></linearGradient>
<radialGradient id="lamp" gradientUnits="userSpaceOnUse" cx="300" cy="200" r="6400"><stop offset="0" stop-color="#fff6e0" stop-opacity=".0"/><stop offset=".45" stop-color="#5a3c14" stop-opacity=".03"/><stop offset=".8" stop-color="#4a3010" stop-opacity=".11"/><stop offset="1" stop-color="#3a250c" stop-opacity=".2"/></radialGradient>
<radialGradient id="cfg" cx=".46" cy=".52" r=".56"><stop offset="0" stop-color="#9a6332" stop-opacity=".20"/><stop offset=".55" stop-color="#8a5426" stop-opacity=".27"/><stop offset=".86" stop-color="#7a4520" stop-opacity=".38"/><stop offset="1" stop-color="#4a2810" stop-opacity=".55"/></radialGradient>
<radialGradient id="cfgbw" cx=".46" cy=".52" r=".56"><stop offset="0" stop-color="#777" stop-opacity=".2"/><stop offset=".86" stop-color="#555" stop-opacity=".38"/><stop offset="1" stop-color="#2d2d2d" stop-opacity=".55"/></radialGradient>
<linearGradient id="scang" x1="0" y1="0" x2="0" y2="1"><stop offset="0" stop-color="#fff8e6" stop-opacity="0"/><stop offset=".6" stop-color="#fff8e6" stop-opacity=".16"/><stop offset=".97" stop-color="#fffdf5" stop-opacity=".72"/><stop offset="1" stop-color="#ffffff" stop-opacity="0"/></linearGradient>
<linearGradient id="noteg" x1="0" y1="0" x2="0" y2="1"><stop offset="0" stop-color="#fff07e"/><stop offset="1" stop-color="#f8dc55"/></linearGradient>
<filter id="f3" x="-20%" y="-60%" width="140%" height="220%"><feGaussianBlur id="fb3" stdDeviation="0"/></filter>
<filter id="f3b" x="-5%" y="-60%" width="110%" height="220%"><feGaussianBlur id="fb3b" stdDeviation="0"/></filter>
${PAW_DEF}
<linearGradient id="scanholeg" x1="0" y1="0" x2="0" y2="1"><stop offset="0" stop-color="#fff"/><stop offset=".55" stop-color="#000"/><stop offset=".7" stop-color="#000"/><stop offset="1" stop-color="#fff"/></linearGradient>
<mask id="scanmask" maskUnits="userSpaceOnUse" x="-100" y="-100" width="${PW + 200}" height="${PH + 200}"><rect x="-100" y="-100" width="${PW + 200}" height="${PH + 200}" fill="#fff"/><rect id="scanhole" x="-100" y="-4000" width="${PW + 200}" height="620" fill="url(#scanholeg)"/></mask>
<clipPath id="pageclip"><rect x="0" y="0" width="${PW}" height="${PH}"/></clipPath>
<mask id="grunge" maskUnits="userSpaceOnUse" x="-1800" y="-600" width="3600" height="1200"><rect x="-1800" y="-600" width="3600" height="1200" fill="#fff"/><g fill="#000">${holes}</g></mask>
</defs>`;

const PAWPNG = 'data:image/png;base64,' + fs.readFileSync('assets/paw.png').toString('base64'); // the team's logo: tab icon and the corner of every slide
const DEMO_MP4 = fs.readFileSync('assets/panky-demo-deck.mp4').toString('base64'); // docs/demo/panky-demo.mp4 (13:35 recording) re-encoded smaller (x264 crf 23), played inside the demo slide, offline
const js = await esbuild.build({ entryPoints: ['src/main.js'], bundle: true, minify: true, format: 'iife', write: false, target: 'es2020', legalComments: 'none' });
const bundle = js.outputFiles[0].text.replace(/<\/script/gi, '<\\/script');

const html = `<!DOCTYPE html>
<html lang="en"><head><meta charset="utf-8">
<meta name="viewport" content="width=device-width,initial-scale=1">
<title>Panky · To pay, or not to pay</title>
<link rel="icon" type="image/png" href="${PAWPNG}">
<style>
html,body{margin:0;height:100%;background:#1a120b;overflow:hidden;cursor:default}
#desk,#inv,#gl,#grain,#vign{position:fixed;inset:0;width:100vw;height:100vh;display:block}
#grain{pointer-events:none;opacity:.03;background-size:256px;animation:gr .5s steps(4) infinite}
@keyframes gr{0%{background-position:0 0}25%{background-position:-80px 40px}50%{background-position:60px -90px}75%{background-position:-30px -50px}}
body.static #grain{animation:none}
#vign{pointer-events:none;background:radial-gradient(ellipse 120% 95% at 42% 40%,rgba(0,0,0,0) 52%,rgba(18,10,4,.42) 88%,rgba(10,6,2,.7) 100%)}
#gl{pointer-events:none}
#vidbg{position:fixed;inset:0;background:#0b0806;opacity:0;pointer-events:none}
#vid{position:fixed;left:0;top:0;width:10px;height:10px;object-fit:cover;display:none;border-radius:6px;box-shadow:0 24px 70px rgba(0,0,0,.55);background:#000;pointer-events:none}
#flash{position:fixed;inset:0;background:#fff;opacity:0;pointer-events:none}
#hud img{height:17px;vertical-align:-3px;margin-right:9px;opacity:.85}
#hud{position:fixed;right:28px;bottom:22px;font:500 13px/1.3 'Plex Mono',monospace;color:#5d636b;letter-spacing:.06em;user-select:none}
#notes{position:fixed;left:50%;bottom:28px;transform:translateX(-50%);width:min(1100px,86vw);padding:20px 26px;border-radius:14px;background:rgba(14,15,18,.92);color:#e9e5dc;font:400 20px/1.5 'Inter Tight',sans-serif;display:none;box-shadow:0 18px 50px rgba(0,0,0,.45)}
body.shownotes #notes{display:block}
body:not(.ready) #inv,body:not(.ready) #desk{opacity:0}
body.static #hud{display:none}
#inv,#desk{transition:opacity .6s}
</style></head>
<body>
<canvas id="desk"></canvas>
<svg id="inv" xmlns="http://www.w3.org/2000/svg" viewBox="0 0 2600 1462" preserveAspectRatio="xMidYMid meet">
<style id="svgstyle">${css}</style>
${defs}
${buildSVG()}
</svg>
<canvas id="gl"></canvas>
<div id="grain"></div>
<div id="vign"></div>
<div id="flash"></div>
<div id="vidbg"></div>
<video id="vid" muted playsinline preload="auto"></video>
<div id="hud"><img src="${PAWPNG}" alt=""><span id="count">0 / 9</span> · ← → · N notes · F fullscreen</div>
<div id="notes"></div>
<script>${bundle}</script>
<script id="demomp4" type="application/octet-stream">${DEMO_MP4}</script>
</body></html>`;

fs.mkdirSync('dist', { recursive: true });
fs.writeFileSync('dist/panky_invoice_pitch.html', html);
console.log('ok', (html.length / 1e6).toFixed(2), 'MB');
