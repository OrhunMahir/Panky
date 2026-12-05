// play the whole deck start to finish on a fake clock; screenshot mid-transition and settled states
require('fs').mkdirSync('shots', { recursive: true });
const { chromium } = require('playwright');
(async () => {
  const W = 1280, H = 720;
  const b = await chromium.launch({ args: ['--use-angle=swiftshader', '--enable-unsafe-swiftshader', '--ignore-gpu-blocklist'] });
  const p = await b.newPage({ viewport: { width: W, height: H } });
  p.on('pageerror', e => console.log('PAGEERR', e.message));
  p.on('console', m => { if (!/GL Driver/.test(m.text())) console.log(m.type(), m.text().slice(0, 300)); });
  await p.clock.install({ time: 0 }); await p.clock.pauseAt(1000);
  await p.goto('file://' + require('path').resolve(__dirname, 'dist/panky_invoice_pitch.html'));
  await p.clock.runFor(2000);
  await p.screenshot({ path: `shots/p0_end.png` });
  const DUR = { 1: 5600, 2: 6000, 3: 6000, 4: 6500, 5: 5000, 6: 10500, 7: 7000, 8: 6000, 9: 15000 };
  for (let n = 1; n <= 9; n++) {
    await p.keyboard.press('ArrowRight');
    const marks = [500, 1200, 2200, 3500, 5000, 7000, 9500, 12000].filter(t => t < DUR[n]);
    let t = 0;
    for (const m of marks) { while (t < m) { await p.clock.runFor(33); t += 33; } await p.screenshot({ path: `shots/p${n}_${m}.png` }); }
    while (t < DUR[n]) { await p.clock.runFor(33); t += 33; }
    await p.screenshot({ path: `shots/p${n}_end.png` });
    console.log('beat', n, 'done');
  }
  await b.close();
})();
