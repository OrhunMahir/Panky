// deterministic frames: Playwright fake clock, so slow software rendering does not skip animation time
require('fs').mkdirSync('shots', { recursive: true });
const { chromium } = require('playwright');
(async () => {
  const beat = +process.argv[2], times = (process.argv[3] || '400,1200,2000,2800,3600,5000').split(',').map(Number);
  const W = +(process.env.W || 1280), H = Math.round(W * 9 / 16);
  const b = await chromium.launch({ args: ['--use-angle=swiftshader', '--enable-unsafe-swiftshader', '--ignore-gpu-blocklist'] });
  const p = await b.newPage({ viewport: { width: W, height: H }, deviceScaleFactor: +(process.env.DSF || 1) });
  p.on('pageerror', e => console.log('PAGEERR', e.message));
  p.on('console', m => { if (!/GL Driver/.test(m.text())) console.log(m.type(), m.text().slice(0, 300)); });
  await p.clock.install({ time: 0 });
  await p.clock.pauseAt(1000);
  await p.goto('file://' + require('path').resolve(__dirname, 'dist/panky_invoice_pitch.html') + (process.env.FIN ? '#finals' : ''));
  await p.clock.runFor(1500);
  await p.evaluate(k => window.__pitch.go(k, true), beat - 1);
  await p.clock.runFor(500);
  await p.keyboard.press('ArrowRight');
  let t = 0;
  for (const ms of times) {
    for (let x = t; x < ms; x += 16) await p.clock.runFor(16);
    t = ms;
    await p.screenshot({ path: `shots/v${beat}_${ms}.png` });
  }
  await b.close();
})();
