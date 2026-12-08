# Security Test Report: Code_Migration_Testing (MERN HR app)

**Scope:** `backend/` (Express 4, Mongoose 8, Zod), `frontend/` (React + Vite), and tracked docs/git history.
**Method:** code review, secrets scan of git history, `npm audit`, then live tests of a local instance in Chromium (Playwright) and with curl.
**Date:** 2026-12-08 · **Branch:** `developer` (no app code changed)

## Test setup and limits

- Backend ran the real `backend/server.js` with its real routes, Zod validation, CORS, helmet, rate limiter and error handler.
- **MongoDB was replaced by an in-memory store** (`security-testing/start-backend.js`). The sandbox cannot reach MongoDB Atlas or download `mongod`. Findings about the database itself (F05 advisories) come from `npm audit`, not from exploiting the database.
- Tested on **localhost only** with synthetic records. Production (Render/Vercel) and the Atlas cluster were **not** tested, and the credential in F03 was **not** used.
- The browser screenshots are unstyled: the Tailwind CDN script cannot load from the sandbox.

## Summary

| ID | Severity | Finding | CWE | Status |
|---|---|---|---|---|
| F01 | Critical | No authentication or authorization on create, update, delete | CWE-306, CWE-862 | Confirmed |
| F02 | High | Anyone can read all personal data | CWE-200 | Confirmed |
| F03 | High | Live-looking MongoDB credential in README and git history | CWE-798 | Confirmed (static) |
| F04 | Medium | Internal error text returned to clients; dates not validated | CWE-209, CWE-20 | Confirmed |
| F05 | High | Vulnerable dependencies (2 critical, 9 high across both apps) | CWE-1395 | Confirmed (npm audit) |
| F06 | Medium | Sanitizer runs before body parsing, so it never sees the body | CWE-943 | Config confirmed; not exploitable on current routes |
| F07 | Medium | Anyone can learn whether an Employee ID or email is registered | CWE-203 | Confirmed |
| F08 | Medium | Rate limit is per socket address; proxied deployments may share one bucket | CWE-770 | Limiter confirmed; proxy impact inferred |
| F09 | Medium | Third-party script loaded without SRI; no CSP on the frontend | CWE-829, CWE-693 | Confirmed |
| F10 | Low | Markup accepted and stored in free-text fields | CWE-79 (stored) | Stored; not executed (React escapes it) |

---

## F01: No authentication or authorization (Critical)

- **Where:** `backend/routes/employeeRoutes.js:12-21` (no auth middleware on any route); `backend/server.js:60`.
- **Test 1 (curl, no credentials):** POST created a record (HTTP 201); PUT changed another record's position (HTTP 200); DELETE removed a record (HTTP 200).
- **Test 2 (browser, no login):** On `/records`, the Delete button and the confirmation dialog removed a record. Screenshot: `evidence/F01-delete-without-login-success.png`.
- **Impact:** Anyone who can reach the API can add, alter or delete every employee record.
- **Fix:** Require authentication (for example a verified JWT or session) on all `/api/employees` routes, and enforce role checks on write routes.

## F02: Unauthenticated access to personal data (High)

- **Where:** `backend/controllers/employeeController.js:41-44` (`find()` with no projection and no auth).
- **Evidence:** An anonymous `GET /api/employees` returns `fullName`, `email`, `phone`, `dateOfBirth`, `gender`, `address`, `joinDate` for every record. Screenshots: `evidence/F02-api-anonymous-personal-data.png`, `evidence/F02-records-ui-no-login.png`.
- **Fix:** Require auth and return only the fields each role needs. Add a projection to the query.

## F03: Hard-coded database credential (High)

- **Where:** `README.md:186` and `README.md:335` (current HEAD); the same line exists in commit `3869a47`, so it is in git history. `backend/.env.example:2` uses a placeholder, which is fine.
- **Evidence:** `evidence/F03-secret-locations.txt` (value masked here). Screenshot: `evidence/F03-evidence.png`.
- **Impact:** Anyone with read access to the repository can take the credential and use it against the Atlas cluster.
- **Fix:** Rotate the database password now. Remove the value from the README, and purge it from history (for example with `git filter-repo`) only if you choose to rewrite history. Load the URI from environment variables only.

## F04: Internal error details and unvalidated dates (Medium)

- **Where:** `backend/server.js:89-93` (message is shown unless `NODE_ENV === 'production'`; it is unset by default); `backend/middleware/validateEmployee.js:30,35` (`dateOfBirth` and `joinDate` are `z.string()` with no date check).
- **Evidence (browser fetch):** `dateOfBirth: "not-a-date"` returned HTTP 500 with `Cast to date failed for value "not-a-date" ... "CastError"`. Screenshot: `evidence/F04-invalid-date-500-with-internal-message.png`.
- **Note:** The message text comes from the in-memory stand-in, which copies Mongoose's format. The 500 response and the error-handler code are real.
- **Fix:** Validate dates in Zod (for example `z.coerce.date()` with a range check). Always return a generic message for 500s.

## F05: Vulnerable dependencies (High)

- **Where:** `backend/package-lock.json`, `frontend/package-lock.json`.
- **Evidence:** `evidence/F05-dependency-audit.txt`; screenshot `evidence/F05-evidence.png`.
  - Backend (installed): `mongoose@8.24.2` (critical: `sanitizeFilter` bypass, prototype pollution), `proxy-addr@2.0.7` (critical: IP spoofing), `body-parser@1.20.6` (high: DoS), `zod@3.25.76` (high: memory exhaustion).
  - Frontend: `axios` (high), `react-router` (high: open redirect), `vite` (high), `follow-redirects` (high), `source-map-js` (high).
- **Fix:** Upgrade. npm reports fixes for all listed packages. Zod 4 is a breaking change, so check the schemas after upgrading.

## F06: Sanitizer runs before body parsing (Medium)

- **Where:** `backend/server.js:54` (`app.use(mongoSanitize())`) is before `backend/server.js:57` (`app.use(express.json(...))`). The sanitizer therefore runs before `req.body` exists.
- **Evidence (browser fetch):** `fullName: {"$gt": ""}` returned HTTP 400 `Expected string, received object`. Zod blocked it, not the sanitizer. Screenshot: `evidence/F06-operator-payload-rejected-by-zod.png`; config: `evidence/F06-F08-F09-config.txt`.
- **Impact:** Not exploitable on the current routes, because Zod rejects objects and drops unknown keys. The defence is only one layer deep, and the mongoose `sanitizeFilter` advisory (F05) shows why that matters.
- **Fix:** Move `mongoSanitize()` after `express.json()`, and keep Zod.

## F07: Record enumeration through duplicate errors (Medium)

- **Where:** `backend/controllers/employeeController.js:86-88` and `:114-116`.
- **Evidence:** A duplicate `employeeId` returned HTTP 409 `employeeId already exists`; a duplicate email returned `email already exists`. In the UI, the Add form showed the same message. Screenshot: `evidence/F07-duplicate-id-message.png`.
- **Fix:** Return one generic error for duplicate values, or validate uniqueness only for authenticated users.

## F08: Rate limit keyed on socket address (Medium)

- **Where:** `backend/server.js:44-51` (100 requests / 15 min, in memory, `/api` only). No `app.set('trust proxy', ...)` is configured.
- **Evidence:** `evidence/F08-rate-limit.txt`; screenshot `evidence/F08-rate-limit-evidence.png`.
  - Request 101 returned HTTP 429. Spoofed `X-Forwarded-For` headers were ignored, which is correct for direct connections.
  - The same limit applies to IPv4 and IPv6 separately, so the counter is per socket address.
- **Impact (inferred, not tested in production):** Behind a reverse proxy such as Render, every user may share the proxy's address. One client could then lock out all users. The fix needs `trust proxy` set to the proxy's hop count.
- **Fix:** Set `trust proxy` to the correct hop count, and use a shared store for the limiter if you run several instances.

## F09: Third-party script without SRI, no frontend CSP (Medium)

- **Where:** `frontend/index.html:15` (`<script src="https://cdn.tailwindcss.com">`, no `integrity`); `:12` loads Google Fonts; `frontend/vercel.json` sets no headers.
- **Evidence:** Live DOM read in the browser: the Tailwind script has `integrity: null`; the frontend response has no `Content-Security-Policy` header. Screenshot: `evidence/F09-third-party-scripts-no-sri.png`.
- **Impact:** If the CDN is compromised, it can run code in your users' sessions. Without a CSP, an injected script is not blocked.
- **Fix:** Build Tailwind into the bundle (remove the CDN script), or add `integrity`. Add a CSP header in `vercel.json`.

## F10: Markup accepted in free-text fields (Low)

- **Where:** `backend/middleware/validateEmployee.js:34` (`position` accepts any string up to 100 characters).
- **Evidence:** The API stored `<img src=x onerror=alert(document.domain)>` (HTTP 201). In the records UI it was shown as text; the injected element count was 0 and no dialog fired. Screenshot: `evidence/F10-stored-payload-rendered-as-text.png`.
- **Impact:** Not exploitable in this UI, because React escapes the value. Other clients that render the field as HTML would be affected.
- **Fix:** Restrict free-text fields to plain text (for example reject `<` and `>`), and encode output in any non-React consumer.

---

## Recommended order

1. Rotate the database password (F03). Do this first.
2. Add authentication and role checks to all `/api/employees` routes (F01, F02).
3. Upgrade the vulnerable packages (F05).
4. Stop returning internal error text and validate dates (F04); fix the sanitizer order (F06).
5. Hide duplicate-value details (F07); set `trust proxy` (F08); add SRI or remove the CDN, and add a CSP (F09).
6. Restrict free-text input (F10).

## Addendum: penetration test of `POST /api/employees` (24 requests)

Script: `security-testing/pentest-post.js`; raw results: `security-testing/evidence/pentest-post-results.json`.

| Test | Result |
|---|---|
| Mass assignment (`isAdmin`, `role`, `_id`, `createdAt`) | Blocked: the fields were not stored |
| Prototype pollution (`__proto__`, `constructor`) | Not reproduced: request accepted, no effect on stored data |
| Duplicate email with uppercase and spaces | Blocked: 409 `email already exists` |
| Duplicate Employee ID with spaces | Blocked: 409 |
| Zero-width character in email | Blocked: 400 |
| Domain trick `x@evil.com@snsgroups.com` | Blocked: 400 |
| Unicode digits in phone, HTML in name | Blocked: 400 |
| Array body, text/plain, form-encoded, malformed JSON, duplicate keys | Blocked: 400 |
| `X-HTTP-Method-Override: DELETE` | Ignored: created the record as POST |
| Body over 10 kB, address over 500 chars | Blocked: 413 and 400 |
| Nesting depth 200, ReDoS-style 4000-char email | Blocked: 400, responded in about 2 ms |
| Path traversal and NoSQL operator in `/:id` | Blocked: 400 |
| **Invalid date `2026-02-31`** | **Accepted and stored as 2026-03-03** (F11) |
| **Year `99999` in `dateOfBirth`** | **Accepted and stored as `+099999-01-01`** (F12) |
| **Employee ID of 42 characters** | **Stored by the harness** (F13); see caveat |

- **F11 (Medium, data integrity):** `validateEmployee.js:30,35` accepts any string for dates, and the JavaScript `Date` parser rolls February 31 over into March. The date is saved as a different date with no error. Fix: validate calendar dates in Zod and reject rollovers. I verified the rollover in Node. I did not run Mongoose's cast, so confirm it there.
- **F12 (Low, data integrity):** No range check on dates. Fix: bound the year.
- **F13 (Low):** Zod sets no maximum length for `employeeId`. Mongoose's `maxlength: 20` would reject it in the real app, and the error would reach the client as a 400. My in-memory stand-in does not enforce Mongoose schema rules, so this result is a caveat, not a confirmed bug. Fix: add `.max(20)` in Zod.

**Conclusion:** No bypass of the validation or the duplicate checks was found. The endpoint's main weakness is the missing authentication already reported as F01. Rate limiting and body size limits held. I did not try to evade the rate limit.

## Not confirmed / out of scope

- Production deployment, the live Atlas cluster and the credential in F03 were not tested.
- Dev-only advisories (for example `esbuild` in the Vite dev server) are not counted.
- The browser run hit a CORS block on `127.0.0.1:5173` because the backend allows only `localhost:5173`. I ran the browser tests from `localhost:5173`; that is an environment mismatch, not a finding.

## Files

- Harness: `security-testing/start-backend.js`
- Browser tests: `security-testing/browser-tests.js`, `security-testing/render-f08.js`
- Raw results: `security-testing/evidence/browser-results.json`
- Evidence: `security-testing/evidence/` (text outputs and PNG screenshots)
