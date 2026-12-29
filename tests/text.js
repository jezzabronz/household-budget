// The app must look the same whatever text size the phone or browser is set to. Screen size: Galaxy S24 Ultra.
const { chromium } = require('playwright-core'), { spawn } = require('child_process'), fs = require('fs');
fs.rmSync('tmp/text', { recursive: true, force: true }); require('./demo')('tmp/text');
const P = spawn('python3', ['../server.py'], { env: { ...process.env, BUDGET_PIN: '482913', BUDGET_DATA: 'tmp/text', BUDGET_PORT: 18221, BUDGET_HOST: '127.0.0.1' }, stdio: 'ignore' });
const ok = (n, c, x = '') => console.log(c ? 'ok  ' : 'FAIL', n, c ? '' : x), U = 'http://127.0.0.1:18221/';
(async () => {
  await require('./ready')(18221);
  const br = await chromium.launch({ args: ['--no-sandbox'] });
  try {
    const look = async size => {
      const p = await (await br.newContext({ locale: 'en-NZ', viewport: { width: 412, height: 830 }, deviceScaleFactor: 2, hasTouch: true, isMobile: true })).newPage(), out = {};
      p.setDefaultTimeout(8000);
      const cdp = await p.context().newCDPSession(p); await cdp.send('Page.enable'); await cdp.send('Page.setFontSizes', { fontSizes: { standard: size } });
      const grab = async n => { out[n] = await p.evaluate(() => JSON.stringify([...document.querySelectorAll('body *')].filter(e => e.offsetWidth).map(e => { const r = e.getBoundingClientRect(); return [e.tagName, r.width, r.height, getComputedStyle(e).fontSize]; }))); await p.screenshot({ path: `tmp/text-${n}-${size}.png` }); };
      await p.goto(U); out.setting = await p.evaluate(() => { const e = document.body.appendChild(document.createElement('div')); e.style.font = 'medium sans-serif'; const s = getComputedStyle(e).fontSize; e.remove(); return s; });
      await grab('PIN'); await p.keyboard.type('482913'); await p.keyboard.press('Enter'); await p.waitForSelector('#free');
      for (const t of ['Home', 'Bills', 'Funds', 'Log', 'More', 'Weekly', 'Settings']) { await p.evaluate(t => go(t), t); await grab(t); }
      await p.tap('#fab'); await grab('Spend'); await p.goto(U + 'mortgage'); await p.waitForSelector('#years table'); await grab('Mortgage');
      return out;
    };
    const [a, b] = await Promise.all([look(16), look(26)]);
    ok('test really changes the text setting', a.setting === '16px' && b.setting === '26px', a.setting + ' ' + b.setting);
    for (const n of Object.keys(a)) if (n !== 'setting') ok(n + ' same at any text setting', a[n] === b[n]);
  } catch (e) { console.log('ERR', e.message.slice(0, 300)); } finally { await br.close(); P.kill(); }
})();
