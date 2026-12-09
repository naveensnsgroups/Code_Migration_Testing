const fs = require('fs');
const B = 'http://127.0.0.1:5000/api/employees';
const out = [];
const rec = async (id, title, reqDesc, fn) => {
  let r;
  try { r = await fn(); } catch (e) { r = { error: e.message }; }
  out.push({ id, title, request: reqDesc, ...r });
  console.log(id, r.status ?? r.error, title);
};
const show = async (res) => { const t = await res.text(); let j; try { j = JSON.parse(t); } catch { j = t; } return { status: res.status, headers: Object.fromEntries([...res.headers].filter(([k]) => ['access-control-allow-origin','x-powered-by','ratelimit-remaining','ratelimit-limit','retry-after'].includes(k))), body: j }; };
const J = (method, url, body, headers = {}) => fetch(url, { method, headers: { 'Content-Type': 'application/json', ...headers }, body: body === undefined ? undefined : (typeof body === 'string' ? body : JSON.stringify(body)) }).then(show);

const emp = (n, extra = {}) => ({ fullName: ["Asha Kumar","Ravi Shankar","Meena Iyer","Dev Patel","Kavya Rao","Arjun Mehta","Sneha Nair","Vikram Singh","Divya Menon","Rahul Verma","Priya Das","Karan Joshi","Lakshmi Pillai","Naveen Raj"][n-1], employeeId: `EMP${String(n).padStart(3,'0')}`, email: `user${n}@snsgroups.com`, phone: '9876543210', department: 'IT', position: 'Engineer', gender: 'Male', dateOfBirth: '1990-05-14', address: '12 Park Street, Chennai', joinDate: '2024-01-10', ...extra });

(async () => {
  // Seed as a normal client, no credentials
  for (const n of [1, 2, 3]) await rec('SEED', `Seed record ${n}`, `POST ${B} (no auth)`, () => J('POST', B, emp(n)));

  await rec('V1', 'Unauthenticated read of all employee PII', `GET ${B}`, () => J('GET', B));

  const created = await J('POST', B, emp(4));
  const id4 = created.body.data._id;
  await rec('V2', 'Unauthenticated modification of another employee record', `PUT ${B}/${id4} (no auth)`, () => J('PUT', `${B}/${id4}`, emp(4, { position: 'CEO (tampered)' })));
  await rec('V3', 'Unauthenticated deletion of employee record', `DELETE ${B}/${id4} (no auth)`, () => J('DELETE', `${B}/${id4}`));

  await rec('V4', 'Duplicate email reveals existing record (enumeration)', `POST ${B} with existing email`, () => J('POST', B, emp(9, { email: 'user1@snsgroups.com' })));
  await rec('V5', 'Duplicate Employee ID reveals existing record', `POST ${B} with existing employeeId`, () => J('POST', B, emp(9, { employeeId: 'EMP001', email: 'other9@snsgroups.com' })));

  await rec('V6', 'Invalid date causes 500 with internal Mongoose error text', `POST ${B} dateOfBirth="not-a-date"`, () => J('POST', B, emp(10, { dateOfBirth: 'not-a-date' })));
  await rec('V7', 'Malformed JSON leaks parser internals', `POST ${B} body={bad json`, () => J('POST', B, '{"fullName": "x", '));

  await rec('V8a', 'NoSQL operator in body (should be blocked)', `POST ${B} fullName={"$ne":null}`, () => J('POST', B, { ...emp(11), fullName: { $ne: null } }));
  await rec('V8b', 'NoSQL operator in query string (page)', `GET ${B}?page[$ne]=0`, () => J('GET', `${B}?page[$ne]=0`));
  await rec('V8c', 'NoSQL operator in update filter via body', `PUT ${B}/${id4} body {"$set":{"role":"x"}}`, () => J('PUT', `${B}/${id4}`, { $set: { position: 'pwned' } }));

  await rec('V9', 'Mass assignment of server-owned fields', `POST ${B} with createdAt/_id/__v`, () => J('POST', B, { ...emp(12), createdAt: '2000-01-01T00:00:00.000Z', _id: '000000000000000000000001', __v: 99, isAdmin: true }));

  await rec('V10', 'Stored HTML in free-text field accepted by API', `POST ${B} position=<img src=x onerror=alert(1)>`, () => J('POST', B, emp(13, { position: '<img src=x onerror=alert(1)>' })));

  await rec('V11', 'Cross-origin request from untrusted origin', `GET ${B} Origin: https://evil.example`, () => J('GET', B, undefined, { Origin: 'https://evil.example' }));
  await rec('V12', 'Allowed origin receives CORS header', `GET ${B} Origin: http://localhost:5173`, () => J('GET', B, undefined, { Origin: 'http://localhost:5173' }));

  await rec('V13', 'Oversized body accepted or rejected', `POST ${B} 20KB payload`, () => J('POST', B, { ...emp(14), address: 'A'.repeat(20000) }));

  // Rate limit last: it consumes the 15-minute window for this IP
  let first429 = null, codes = {};
  for (let i = 1; i <= 105; i++) {
    const r = await fetch(B);
    codes[r.status] = (codes[r.status] || 0) + 1;
    if (r.status === 429 && first429 === null) first429 = i;
  }
  out.push({ id: 'V14', title: 'Rate limiter (100 req / 15 min per IP) enforced', request: `105x GET ${B} from one IP`, status: 'summary', body: { statusCounts: codes, first429Request: first429 } });
  console.log('V14', codes, 'first 429 at', first429);

  fs.writeFileSync('evidence.json', JSON.stringify(out, null, 2));
  console.log('WROTE evidence.json', out.length);
})();
