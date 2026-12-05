const { chromium } = require('playwright');
require('fs').mkdirSync('shots', { recursive: true });
(async () => {
  const mode = process.argv[2] || 'static';
  const b = await chromium.launch({ args: ['--use-angle=swiftshader', '--enable-unsafe-swiftshader', '--ignore-gpu-blocklist'] });
  const p = await b.newPage({ viewport: { width: 1920, height: 1080 }, deviceScaleFactor: +(process.env.DSF||1) });
  const errs = [];
  p.on('console', m => { if (m.type() === 'error' || m.type()==='warning') errs.push(m.text()); });
  p.on('pageerror', e => errs.push('PAGEERR ' + e.message));
  const url = 'file://' + require('path').resolve(__dirname, 'dist/panky_invoice_pitch.html');
  if (mode === 'static') {
    const F = process.env.FIN ? 'finals&' : ''; await p.goto(url + '#' + F + 'static'); await p.waitForTimeout(1500);
    const last = await p.evaluate(() => window.__pitch.BEATS.length - 1);
    for (let i = 0; i <= last; i++) {
      await p.evaluate(k=>window.__pitch.go(k,true), i); await p.waitForTimeout(900);
      await p.screenshot({ path: `shots/${process.env.FIN ? 'f' : 's'}${i}.png` });
    }
  } else {
    await p.goto(url); await p.waitForTimeout(1500);
    const beats = (process.argv[3]||'1,2,3,4,5,6,7,8,9').split(',').map(Number);
    let cur = 0;
    for (const n of beats) {
      while (cur < n - 1) { await p.keyboard.press('End'); await p.evaluate(k=>window.__pitch.go(k,true), n-1); cur = n-1; await p.waitForTimeout(500); }
      await p.keyboard.press('ArrowRight'); cur = n;
      for (const t of [700, 1500, 2500, 4000, 7000]) { await p.waitForTimeout(t - (t>700? [700,1500,2500,4000,7000][[700,1500,2500,4000,7000].indexOf(t)-1] : 0)); await p.screenshot({ path: `shots/a${n}_${t}.png` }); }
    }
  }
  console.log(errs.slice(0, 20).join('\n') || 'no errors');
  await b.close();
})();
