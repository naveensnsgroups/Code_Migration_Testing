// Browser evidence for F08 (rate limiting). Run AFTER the curl burst in evidence/F08-rate-limit.txt.
// The browser reaches the API through the Vite proxy, which may use a different socket address than
// curl, so the browser result is recorded as observed and is not assumed to share curl's counter.
const { chromium } = require('/tmp/sectest/node_modules/playwright');
const fs = require('fs');
const path = require('path');
const EV = path.join(__dirname, 'evidence');

(async () => {
  const browser = await chromium.launch({
    executablePath: '/home/user/.cache/ms-playwright/chromium-1246/chrome-linux64/chrome',
    args: ['--no-sandbox'],
  });
  const page = await (await browser.newContext({ viewport: { width: 1280, height: 900 } })).newPage();
  await page.goto('http://localhost:5173/records', { waitUntil: 'domcontentloaded' });
  const res = await page.evaluate(async () => {
    const r = await fetch('/api/employees');
    return { status: r.status, body: await r.text() };
  });
  const curlText = fs.readFileSync(path.join(EV, 'F08-rate-limit.txt'), 'utf8');
  const text = `${curlText}\n\$ browser fetch GET /api/employees (executed on the records page)\nHTTP ${res.status}\n${res.body}`;
  await page.setContent(`<html><body style="margin:0;font-family:Arial;background:#f5f5f5">
    <div style="background:#111;color:#fff;padding:14px 22px;font-size:18px"><b>F08 - Rate limit results (curl burst + browser request)</b></div>
    <pre style="margin:18px;padding:18px;background:#fff;border:1px solid #ccc;font-size:14px;white-space:pre-wrap;word-break:break-word">${
      text.replace(/[&<>]/g, (c) => ({ '&': '&amp;', '<': '&lt;', '>': '&gt;' }[c]))}</pre></body></html>`);
  await page.screenshot({ path: path.join(EV, 'F08-rate-limit-evidence.png'), fullPage: true });
  console.log('browser status', res.status);
  await browser.close();
})().catch((e) => { console.error('FAILED', e.message); process.exit(1); });
