const { chromium } = require('playwright-core');
const fs = require('fs');
const EXE = 'C:/Users/HP/AppData/Local/ms-playwright/chromium-1255/chrome-win64/chrome.exe';
const FALLBACK = 'C:/Users/HP/AppData/Local/ms-playwright/chromium_headless_shell-1255/chrome-headless-shell-win64/chrome-headless-shell.exe';
const shots = 'shots'; fs.mkdirSync(shots, { recursive: true });
(async () => {
  let browser;
  try { browser = await chromium.launch({ executablePath: EXE, headless: true }); }
  catch (e) { browser = await chromium.launch({ executablePath: FALLBACK, headless: true }); }
  const ctx = await browser.newContext({ viewport: { width: 1440, height: 900 } });
  const page = await ctx.newPage();
  const log = {};
  let dialogs = 0; page.on('dialog', d => { dialogs++; d.dismiss(); });

  await page.goto('http://localhost:5173/records', { waitUntil: 'networkidle' });
  await page.waitForTimeout(1500);
  await page.screenshot({ path: `${shots}/B1_records_no_login_pii.png`, fullPage: true });
  log.B1_rows = await page.locator('table tbody tr').count();
  log.B1_firstEmail = await page.locator('table tbody tr td').filter({ hasText: '@snsgroups.com' }).first().innerText();

  log.B2_payloadRowsRendered = await page.locator('table tbody tr').filter({ hasText: '<img src=x' }).count();
  await page.locator('table tbody tr').filter({ hasText: '<img src=x' }).first().screenshot({ path: `${shots}/B2_stored_payload_rendered_as_text.png` });
  log.B2_dialogsFired = dialogs;

  await page.goto('http://localhost:5173/', { waitUntil: 'networkidle' });
  await page.getByLabel(/full name/i).fill('Asha Kumar');
  await page.getByLabel(/employee id/i).fill('EMP999');
  await page.locator('#email').fill('user1@snsgroups.com');
  await page.locator('#phone').fill('9000000001');
  await page.locator('#gender').selectOption('Male');
  await page.locator('#department').selectOption('IT');
  await page.getByRole('button', { name: 'Add Employee', exact: true }).click();
  await page.getByText(/already exists/).first().waitFor({ timeout: 8000 }).catch(() => {});
  log.B3_message = await page.getByText(/already exists/).first().innerText().catch(() => 'NOT SHOWN');
  await page.screenshot({ path: `${shots}/B3_duplicate_email_enumeration.png` });

  const atk = await ctx.newPage();
  const consoleMsgs = [];
  atk.on('console', m => consoleMsgs.push(m.text()));
  await atk.goto('http://127.0.0.1:8080/', { waitUntil: 'networkidle' });
  await atk.waitForTimeout(2000);
  log.B4_attackerResult = await atk.locator('#out').innerText();
  log.B4_console = consoleMsgs.filter(t => /CORS|blocked|Failed|403|429/i.test(t));
  await atk.screenshot({ path: `${shots}/B4_cross_origin_blocked.png` });

  log.B5_sameOriginNoAuthStatus = await page.evaluate(async () => (await fetch('http://127.0.0.1:5000/api/employees')).status);

  fs.writeFileSync('browser_log.json', JSON.stringify(log, null, 2));
  console.log(JSON.stringify(log, null, 2));
  await browser.close();
})().catch(e => { console.error('ERR', e); process.exit(1); });
