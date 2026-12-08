// Browser-based security tests (Playwright + Chromium) against the LOCAL test instance only:
//   frontend http://127.0.0.1:5173  (Vite)  -> backend http://localhost:5000 (harness of the real server)
const { chromium } = require('/tmp/sectest/node_modules/playwright');
const fs = require('fs');
const path = require('path');

const EV = path.join(__dirname, 'evidence');
const FE = 'http://localhost:5173'; // must match backend CLIENT_URL (CORS allow-list)
const BE = 'http://localhost:5000';
const results = [];
const log = (id, msg, data) => { results.push({ id, msg, data }); console.log(`[${id}] ${msg}`, data === undefined ? '' : JSON.stringify(data)); };

// Render a plain evidence card in the browser (used for command/fetch output that is not a page)
const card = async (page, title, text) => {
  await page.setContent(`<html><body style="margin:0;font-family:Arial;background:#f5f5f5">
    <div style="background:#111;color:#fff;padding:14px 22px;font-size:18px"><b>${title}</b></div>
    <pre style="margin:18px;padding:18px;background:#fff;border:1px solid #ccc;font-size:14px;white-space:pre-wrap;word-break:break-word">${
      text.replace(/[&<>]/g, (c) => ({ '&': '&amp;', '<': '&lt;', '>': '&gt;' }[c]))}</pre></body></html>`);
};
const shot = (page, name) => page.screenshot({ path: path.join(EV, name), fullPage: true });

(async () => {
  fs.mkdirSync(EV, { recursive: true });
  const browser = await chromium.launch({
    executablePath: '/home/user/.cache/ms-playwright/chromium-1246/chrome-linux64/chrome',
    args: ['--no-sandbox'],
  });
  const ctx = await browser.newContext({ viewport: { width: 1280, height: 900 } });
  const page = await ctx.newPage();
  let dialogs = [];
  page.on('dialog', async (d) => { dialogs.push(d.message()); await d.dismiss(); });

  // ---- F02: unauthenticated read of personal data (raw API in the browser) ----
  await page.goto(`${BE}/api/employees`);
  const apiText = await page.evaluate(() => document.body.innerText);
  const apiJson = JSON.parse(apiText);
  log('F02', 'anonymous GET /api/employees returns personal fields', {
    count: apiJson.count, fields: Object.keys(apiJson.data[0]),
    sampleEmail: apiJson.data[0].email, samplePhone: apiJson.data[0].phone,
  });
  await shot(page, 'F02-api-anonymous-personal-data.png');

  // ---- F02 + F01: the records UI needs no login; delete works with no credentials ----
  // setup: make sure the target record exists (409 = already there, which is fine)
  await page.goto(`${FE}/`, { waitUntil: 'domcontentloaded' });
  await page.evaluate(async () => {
    await fetch('/api/employees', { method: 'POST', headers: { 'Content-Type': 'application/json' },
      body: JSON.stringify({ fullName: 'Security Test', employeeId: 'EMP101', email: 'sec.test@snsgroups.com',
        phone: '9111111111', department: 'IT' }) });
    await fetch('/api/employees', { method: 'POST', headers: { 'Content-Type': 'application/json' },
      body: JSON.stringify({ fullName: 'Payload Test', employeeId: 'EMP104', email: 'payload.test@snsgroups.com',
        phone: '9111111115', position: '<img src=x onerror=alert(document.domain)>' }) });
  });
  await page.goto(`${FE}/records`);
  await page.waitForSelector('table tbody tr');
  await shot(page, 'F02-records-ui-no-login.png');
  await page.getByRole('button', { name: 'Delete Security Test' }).click();
  await page.getByRole('button', { name: 'Yes, Delete' }).click();
  await page.waitForTimeout(2000);
  const rowsAfter = await page.locator('table tbody tr').count();
  const stillThere = await page.getByText('Security Test').count();
  log('F01', 'anonymous delete from records UI succeeded (no login prompt)', { rowsAfter, securityTestRowsLeft: stillThere });
  await shot(page, 'F01-delete-without-login-success.png');

  // ---- F07: duplicate employee ID leaks that the ID already exists ----
  await page.goto(`${FE}/`);
  await page.waitForLoadState('networkidle');
  await page.fill('input[name="fullName"]', 'Enumeration Check');
  await page.fill('input[name="employeeId"]', 'EMP001');
  await page.fill('input[name="email"]', 'enum.check@snsgroups.com');
  await page.fill('input[name="phone"]', '9222222222');
  await page.getByRole('button', { name: /add employee/i }).click();
  await page.getByText('employeeId already exists').waitFor({ timeout: 8000 });
  log('F07', 'UI reports whether an Employee ID is already registered', { message: 'employeeId already exists' });
  await page.waitForTimeout(1000);
  await shot(page, 'F07-duplicate-id-message.png');

  // ---- F10: stored markup payload is accepted; UI must render it as text, not execute it ----
  dialogs = [];
  await page.goto(`${FE}/records`);
  await page.waitForSelector('table tbody tr');
  const payloadVisible = await page.getByText('<img src=x onerror=alert(document.domain)>').count();
  const injectedImgs = await page.locator('img[src="x"]').count();
  log('F10', 'payload rendered as text; no injected img element; no dialog fired', { payloadVisible, injectedImgs, dialogs });
  await shot(page, 'F10-stored-payload-rendered-as-text.png');

  // ---- F04: invalid date reaches the database layer and returns a 500 with internal text ----
  await page.goto(`${FE}/`);
  const f04 = await page.evaluate(async () => {
    const r = await fetch('/api/employees', { method: 'POST', headers: { 'Content-Type': 'application/json' },
      body: JSON.stringify({ fullName: 'Date Test', employeeId: 'EMP102', email: 'date.test@snsgroups.com',
        phone: '9111111112', dateOfBirth: 'not-a-date' }) });
    return { status: r.status, body: await r.text() };
  });
  log('F04', 'browser fetch: invalid dateOfBirth', f04);
  await card(page, 'F04 - Invalid date handling (browser fetch POST /api/employees, executed on the page)',
    `POST /api/employees  {"dateOfBirth":"not-a-date", ...}\n\nHTTP ${f04.status}\n${f04.body}`);
  await shot(page, 'F04-invalid-date-500-with-internal-message.png');

  // ---- F06: operator object in body is rejected only by zod, not by mongo-sanitize ----
  const f06 = await page.evaluate(async () => {
    const r = await fetch('/api/employees', { method: 'POST', headers: { 'Content-Type': 'application/json' },
      body: JSON.stringify({ fullName: { $gt: '' }, employeeId: 'EMP103', email: 'op.test@snsgroups.com', phone: '9111111113' }) });
    return { status: r.status, body: await r.text() };
  });
  log('F06', 'browser fetch: operator object in fullName', f06);
  await card(page, 'F06 - NoSQL operator payload in request body (browser fetch POST, executed on the page)',
    `POST /api/employees  {"fullName":{"$gt":""}, ...}\n\nHTTP ${f06.status}\n${f06.body}`);
  await shot(page, 'F06-operator-payload-rejected-by-zod.png');

  // ---- F09: third-party scripts without SRI, and no CSP on the frontend document ----
  await page.goto(`${FE}/`, { waitUntil: 'domcontentloaded' });
  const f09 = await page.evaluate(() => ({
    scripts: [...document.scripts].filter((s) => s.src).map((s) => ({ src: s.src, integrity: s.integrity || null })),
    stylesheets: [...document.querySelectorAll('link[rel=stylesheet]')].map((l) => ({ href: l.href, integrity: l.integrity || null })),
  }));
  const feResp = await page.request.get(`${FE}/`);
  const csp = feResp.headers()['content-security-policy'] || null;
  log('F09', 'external scripts/styles and frontend CSP header', { ...f09, frontendCSP: csp });
  await card(page, 'F09 - Third-party resources on the frontend document (read from the live DOM)',
    `${JSON.stringify(f09, null, 2)}\n\nFrontend Content-Security-Policy header: ${csp === null ? '(not present)' : csp}`);
  await shot(page, 'F09-third-party-scripts-no-sri.png');

  // ---- F05 / F03 / F06 / F08 evidence cards built from saved command output ----
  for (const [id, title, file] of [
    ['F03', 'F03 - Hard-coded MongoDB credential in tracked docs and git history (masked)', 'F03-secret-locations.txt'],
    ['F05', 'F05 - Vulnerable dependencies (npm audit)', 'F05-dependency-audit.txt'],
    ['F06', 'F06 - Middleware order and config', 'F06-F08-F09-config.txt'],
  ]) {
    await card(page, title, fs.readFileSync(path.join(EV, file), 'utf8'));
    await shot(page, `${id}-evidence.png`);
  }

  await browser.close();
  fs.writeFileSync(path.join(EV, 'browser-results.json'), JSON.stringify(results, null, 2));
  console.log('DONE');
})().catch((e) => { console.error('FAILED', e); process.exit(1); });
