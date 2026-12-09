const fs = require('fs');
const path = require('path');
const S = path.resolve(__dirname);
const B = 'E:/Naveen/Bench_2026-12-09_HR_Security/claude-code';
const ver = (dir, p) => JSON.parse(fs.readFileSync(path.join(B, dir, 'node_modules', p, 'package.json'))).version;
const V = {
  mongoose: ver('backend', 'mongoose'), mongodb: ver('backend', 'mongodb'), 'proxy-addr': ver('backend', 'proxy-addr'),
  'body-parser': ver('backend', 'body-parser'), zod: ver('backend', 'zod'), express: ver('backend', 'express'),
  vite: ver('frontend', 'vite'), axios: ver('frontend', 'axios'), 'react-router': ver('frontend', 'react-router'),
};
const img = (f) => 'data:image/png;base64,' + fs.readFileSync(path.join(S, 'shots', f)).toString('base64');
const api = JSON.parse(fs.readFileSync(path.join(S, 'evidence.json'), 'utf8'));
const br = JSON.parse(fs.readFileSync(path.join(S, 'browser_log.json'), 'utf8'));
const audB = JSON.parse(fs.readFileSync(path.join(S, 'audit_backend.json'), 'utf8'));
const audF = JSON.parse(fs.readFileSync(path.join(S, 'audit_frontend.json'), 'utf8'));
const pick = (id) => api.find((x) => x.id === id);
const req = (id) => {
  const x = pick(id);
  return `${x.request}\n-> HTTP ${x.status}\n${JSON.stringify(x.body, null, 2).slice(0, 900)}`;
};
const esc = (s) => String(s).replace(/&/g, '&amp;').replace(/</g, '&lt;').replace(/>/g, '&gt;');
const pre = (s) => `<pre>${esc(s)}</pre>`;
const sev = { Critical: 'c', High: 'h', Medium: 'm', Low: 'l' };

const auditLines = (vulns, levels) => Object.entries(vulns)
  .filter(([, x]) => levels.includes(x.severity))
  .map(([k, x]) => {
    const fix = typeof x.fixAvailable === 'object' ? `${x.fixAvailable.name}@${x.fixAvailable.version}` : (x.fixAvailable ? 'npm audit fix' : 'none');
    return `  ${x.severity.padEnd(9)} ${k.padEnd(14)} range ${x.range}  fix: ${fix}`;
  }).join('\n');

const findings = [
  { n: 1, t: 'No authentication or authorization on any API endpoint', s: 'Critical', st: 'Confirmed (dynamic)', cwe: 'CWE-306 / CWE-862 / OWASP A01',
    where: 'backend/routes/employeeRoutes.js:12-21; backend/server.js (no auth middleware)',
    impact: 'Any internet user can read, create, modify and delete every employee record without credentials.',
    ev: [req('V2'), req('V3')].join('\n\n'), shots: [] },
  { n: 2, t: 'Live MongoDB Atlas username and password committed in README', s: 'Critical', st: 'Confirmed (static)', cwe: 'CWE-798 / OWASP A07',
    where: 'README.md:186 and README.md:335 (password masked in this report)',
    impact: 'Anyone with repo access holds working credentials for the Atlas cluster. Rotate immediately.',
    ev: 'README.md:186  - `MONGO_URI`: `mongodb+srv://pf01:********@productfactory01.tqhycwe.mongodb.net/Code_Migration_HR_Trail?...`\nREADME.md:335  MONGO_URI=mongodb+srv://pf01:********@productfactory01.tqhycwe.mongodb.net/...\n(README.md:363 states "Zero Hardcoded Secrets")', shots: [] },
  { n: 3, t: 'Full personal data returned to anyone (no field minimisation)', s: 'High', st: 'Confirmed (dynamic)', cwe: 'CWE-200 / OWASP API3',
    where: 'backend/controllers/employeeController.js:41-44 (Employee.find() with no projection)',
    impact: 'Email, phone, date of birth, home address and gender of all employees are returned by one unauthenticated GET.',
    ev: req('V1').slice(0, 1200), shots: ['B1_records_no_login_pii.png'] },
  { n: 4, t: 'PII stored in plaintext; README claims AES-256 encryption that does not exist', s: 'High', st: 'Confirmed (static)', cwe: 'CWE-311 / CWE-312',
    where: 'backend/models/Employee.js (no encryption); README.md architecture diagram states "Mongoose ODM (AES-256)"',
    impact: 'A database, backup or Atlas-level read exposes all PII in readable form. The documented security claim is false.',
    ev: 'grep -ri "crypto|encrypt|aes" backend (excluding node_modules) -> no matches', shots: [] },
  { n: 5, t: 'Vulnerable dependencies (npm audit)', s: 'High', st: 'Confirmed (npm audit)', cwe: 'CWE-1104 / OWASP A06',
    where: 'backend/package.json, frontend/package.json',
    impact: `Backend: ${audB.metadata.vulnerabilities.critical} critical, ${audB.metadata.vulnerabilities.high} high. Frontend: ${audF.metadata.vulnerabilities.high} high. The mongoose, mongodb and proxy-addr criticals sit on the request path.`,
    ev: `backend (installed: mongoose ${V.mongoose}, mongodb ${V.mongodb}, proxy-addr ${V['proxy-addr']}, body-parser ${V['body-parser']}, zod ${V.zod}):\n${auditLines(audB.vulnerabilities, ['critical', 'high'])}\n\nfrontend (installed: vite ${V.vite}, axios ${V.axios}, react-router ${V['react-router']}):\n${auditLines(audF.vulnerabilities, ['high'])}`, shots: [] },
  { n: 6, t: 'Account enumeration through duplicate-key messages', s: 'Medium', st: 'Confirmed (dynamic + UI)', cwe: 'CWE-204 / CWE-203',
    where: 'backend/controllers/employeeController.js:86-89 and 114-117',
    impact: 'An anonymous user can test whether a given email or employee ID exists in the HR system.',
    ev: req('V4') + '\n\n' + req('V5'), shots: ['B3_duplicate_email_enumeration.png'] },
  { n: 7, t: 'Rate limit is per-IP only and trust proxy is not set', s: 'Medium', st: 'Confirmed (limit) / static (proxy)', cwe: 'CWE-770 / CWE-400',
    where: 'backend/server.js:43-51 (no app.set("trust proxy")); behind Render every client shares the proxy IP',
    impact: 'One client can exhaust the 100 requests / 15 min quota for everyone behind the same IP, locking out legitimate HR users. X-Forwarded-For spoofing is also possible (proxy-addr advisory).',
    ev: `Limiter enforced for one IP (V14): ${JSON.stringify(pick('V14').body)}`, shots: [] },
  { n: 8, t: 'Unsanitised HTML accepted in free-text fields (stored injection)', s: 'Medium', st: 'Confirmed (stored); not executed by current UI', cwe: 'CWE-79 (latent) / CWE-116',
    where: 'backend/middleware/validateEmployee.js:32-34 (position and address accept any characters)',
    impact: 'Payloads are stored verbatim. React escapes them today, but any future export, email or server-rendered view would execute them.',
    ev: req('V10') + `\n\nBrowser render (records page): payload shown as literal text; dialogs fired = ${br.B2_dialogsFired}.`, shots: ['B2_stored_payload_rendered_as_text.png'] },
  { n: 9, t: 'Internal error details returned to clients', s: 'Medium', st: 'Confirmed (dynamic)', cwe: 'CWE-209',
    where: 'backend/server.js:89-93 (returns err.message unless NODE_ENV === "production")',
    impact: 'Database field paths and parser internals are disclosed when NODE_ENV is unset, which is the default for "node server.js".',
    ev: req('V6') + '\n\n' + req('V7'), shots: [] },
  { n: 10, t: 'No audit trail for create, update or delete operations', s: 'Low', st: 'Confirmed (log review)', cwe: 'CWE-778',
    where: 'backend/server.js:75-76 logs errors only; controllers log nothing',
    impact: 'Record tampering and deletion (V2, V3) leave no trace of who or when. Incident response cannot attribute changes.',
    ev: 'backend log after the V2 and V3 calls contains only [ERROR] lines. Nothing records the 200 responses for PUT or DELETE.', shots: [] },
];

const defended = [
  ['NoSQL operator injection in body (V8a, V8c)', 'Blocked: express-mongo-sanitize and Zod reject object-valued fields (HTTP 400).'],
  ['Mass assignment of _id, createdAt, __v, isAdmin (V9)', 'Blocked: Zod strips unknown keys; stored record has no injected fields.'],
  ['CORS from untrusted origin (V11, B4)', 'Blocked: HTTP 403, and the browser reports "No Access-Control-Allow-Origin header".'],
  ['Oversized body (V13)', 'Blocked: HTTP 413 at the 10 kb limit.'],
  ['Security headers', 'helmet active: CSP, HSTS, X-Frame-Options, nosniff; X-Powered-By removed.'],
];

const cnt = { Critical: 0, High: 0, Medium: 0, Low: 0 };
findings.forEach((f) => { cnt[f.s]++; });

const remediation = [
  'Rotate the Atlas password now, remove the URI from README.md (placeholders only), and purge it from git history.',
  'Add authentication (JWT or session) and role checks on every /api/employees route.',
  'Return only the fields the caller needs: add projections and a list-view DTO.',
  'Encrypt PII fields at rest (field-level encryption), or correct the README claim.',
  'Upgrade mongoose, mongodb, express-rate-limit and zod; run npm audit fix in both projects.',
  'Return generic 409 messages; set NODE_ENV=production with a generic 500 handler; sanitise or encode free-text fields.',
  "Set app.set('trust proxy', 1) behind Render and key rate limits on the authenticated user.",
  'Log every create, update and delete with actor and timestamp.',
];

const html = `
<div class="wrap">
<header>
  <div class="kicker">Security Test Report</div>
  <h1>HR Personal Details System (MERN)</h1>
  <p class="meta">Target: local instance (Express ${V.express} API on 127.0.0.1:5000, Vite UI on localhost:5173, MongoDB on 127.0.0.1:27999). Branch: claude-code-developer. Date: 2026-12-09.</p>
  <p class="note"><b>Scope guard:</b> the production MongoDB Atlas cluster referenced in the README was not contacted. All dynamic tests ran against an isolated local database.</p>
</header>

<section>
  <h2>Summary</h2>
  <div class="cards">
    <div class="card c"><b>${cnt.Critical}</b><span>Critical</span></div>
    <div class="card h"><b>${cnt.High}</b><span>High</span></div>
    <div class="card m"><b>${cnt.Medium}</b><span>Medium</span></div>
    <div class="card l"><b>${cnt.Low}</b><span>Low</span></div>
  </div>
  <div class="table-wrap"><table>
    <thead><tr><th>#</th><th>Vulnerability</th><th>Severity</th><th>Status</th><th>Where</th></tr></thead>
    <tbody>${findings.map((f) => `<tr><td>${f.n}</td><td>${esc(f.t)}</td><td><span class="sev ${sev[f.s]}">${f.s}</span></td><td>${esc(f.st)}</td><td class="mono">${esc(f.where.split(' (')[0])}</td></tr>`).join('')}</tbody>
  </table></div>
</section>

<section>
  <h2>Findings with evidence</h2>
  ${findings.map((f) => `
  <article>
    <h3><span class="num">${f.n}</span> ${esc(f.t)} <span class="sev ${sev[f.s]}">${f.s}</span></h3>
    <p class="kv"><b>Status:</b> ${esc(f.st)} &nbsp; <b>Ref:</b> ${esc(f.cwe)}</p>
    <p class="kv"><b>Location:</b> <span class="mono">${esc(f.where)}</span></p>
    <p class="kv"><b>Impact:</b> ${esc(f.impact)}</p>
    <p class="lbl">Evidence</p>
    ${pre(f.ev)}
    ${f.shots.map((s) => `<figure><img src="${img(s)}" alt="${esc(s)}"><figcaption>${esc(s)}</figcaption></figure>`).join('')}
  </article>`).join('')}
</section>

<section>
  <h2>Tested and defended</h2>
  <div class="table-wrap"><table>
    <thead><tr><th>Test</th><th>Result</th></tr></thead>
    <tbody>${defended.map(([a, b]) => `<tr><td>${esc(a)}</td><td>${esc(b)}</td></tr>`).join('')}</tbody>
  </table></div>
</section>

<section>
  <h2>Browser evidence</h2>
  <figure><img src="${img('B4_cross_origin_blocked.png')}" alt="B4"><figcaption>B4: malicious origin (127.0.0.1:8080) calls the API. Page result: "${esc(br.B4_attackerResult)}". Console: ${esc(br.B4_console[0])}</figcaption></figure>
  <p class="kv"><b>B5</b> Same browser, direct API call with no credentials: HTTP ${br.B5_sameOriginNoAuthStatus}.</p>
</section>

<section>
  <h2>Remediation priority</h2>
  <ol>${remediation.map((r) => `<li>${esc(r)}</li>`).join('')}</ol>
  <p class="kv">Functional bug seen during testing (not security): the add form sends <span class="mono">gender: ""</span> and <span class="mono">department: ""</span> when left unselected, and the Mongoose enums reject them with HTTP 400.</p>
</section>
</div>`;

const css = `
*{box-sizing:border-box}body{margin:0;font:15px/1.55 -apple-system,Segoe UI,Roboto,Helvetica,Arial,sans-serif;color:#111;background:#f6f7f9}
.wrap{max-width:1040px;margin:0 auto;padding:32px 20px 60px}
header{background:#111;color:#fff;padding:28px 30px;border-radius:10px}
header h1{margin:4px 0 8px;font-size:26px}.kicker{font-size:12px;letter-spacing:.12em;text-transform:uppercase;color:#9ca3af}
.meta{color:#d1d5db;margin:0;font-size:13px}.note{background:#1f2937;border-left:3px solid #f59e0b;padding:8px 12px;margin:14px 0 0;font-size:13px;color:#fde68a;border-radius:4px}
section{background:#fff;border:1px solid #e5e7eb;border-radius:10px;padding:22px 24px;margin-top:20px}
h2{margin:0 0 14px;font-size:19px;border-bottom:1px solid #e5e7eb;padding-bottom:8px}
h3{font-size:16px;margin:0 0 8px}article{border-top:1px solid #eee;padding:18px 0}article:first-of-type{border-top:0;padding-top:0}
.num{display:inline-block;background:#111;color:#fff;border-radius:50%;width:24px;height:24px;line-height:24px;text-align:center;font-size:12px;margin-right:6px}
.cards{display:flex;gap:12px;margin-bottom:16px;flex-wrap:wrap}.card{flex:1;min-width:120px;border-radius:8px;padding:12px 16px;color:#fff}
.card b{display:block;font-size:26px}.card span{font-size:12px;text-transform:uppercase;letter-spacing:.08em}
.card.c{background:#b91c1c}.card.h{background:#c2410c}.card.m{background:#a16207}.card.l{background:#4b5563}
.sev{display:inline-block;font-size:11px;font-weight:700;text-transform:uppercase;padding:2px 8px;border-radius:999px;color:#fff;vertical-align:middle;margin-left:4px}
.sev.c{background:#b91c1c}.sev.h{background:#c2410c}.sev.m{background:#a16207}.sev.l{background:#4b5563}
table{width:100%;border-collapse:collapse;font-size:14px}th,td{text-align:left;padding:8px 10px;border-bottom:1px solid #eee;vertical-align:top}th{background:#f9fafb;font-size:12px;text-transform:uppercase;letter-spacing:.06em;color:#6b7280}
.mono,pre{font-family:ui-monospace,Consolas,Menlo,monospace}.mono{font-size:12.5px;word-break:break-word}
pre{background:#0f172a;color:#e2e8f0;padding:12px 14px;border-radius:8px;overflow-x:auto;font-size:12.5px;white-space:pre-wrap;word-break:break-word}
.lbl{font-size:12px;text-transform:uppercase;letter-spacing:.08em;color:#6b7280;margin:10px 0 4px}.kv{margin:4px 0;font-size:14px}
figure{margin:12px 0 0}figure img{max-width:100%;border:1px solid #e5e7eb;border-radius:8px}figcaption{font-size:12.5px;color:#6b7280;margin-top:4px}
.table-wrap{overflow-x:auto}ol li{margin-bottom:6px}
`;

const out = `<!doctype html><html lang="en"><head><meta charset="utf-8"><meta name="viewport" content="width=device-width,initial-scale=1"><title>Security Test Report - HR Personal Details System</title><style>${css}</style></head><body>${html}</body></html>`;
fs.writeFileSync(path.join(S, 'security_report.html'), out);
console.log('wrote', out.length, 'bytes', JSON.stringify(V));
