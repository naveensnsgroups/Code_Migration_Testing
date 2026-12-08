# Migration Report: Express 4 to Express 5, and OpenAPI 3 Documentation

Branch: `express5-openapi` (not pushed)

## 1. Summary

- The backend now runs on **Express 5.3.0** instead of Express 4.22.2.
- Every existing route returns the **same status code, headers and response body** as before. I checked 34 requests against the live database, before and after the change (section 5).
- An **OpenAPI 3.0** description of all six existing operations is served at `/api-docs.json`, with Swagger UI at `/api-docs`.
- The dependency audit went from **5** known vulnerabilities to **2**. The three removed ones came from Express 4's own dependencies (section 6).
- Routes, controllers, the Mongoose model and the Zod validator are unchanged. The only code changes are in `backend/server.js`, plus the new `backend/docs/openapi.js`.

## 2. Versions

| Package | Before | After | Why |
|---|---|---|---|
| `express` | `^4.19.2` (locked 4.22.2) | `^5.3.0` (locked 5.3.0) | The upgrade. Express 5 needs Node.js 18 or later. |
| `swagger-ui-express` | not installed | `^5.0.1` (locked 5.0.1, MIT) | Serves Swagger UI at `/api-docs`. Pulls in `swagger-ui-dist`. |
| `express-mongo-sanitize` | `^2.2.0` | unchanged | Still works once `req.query` is handled (section 3). |
| `cors`, `dotenv`, `express-rate-limit`, `helmet`, `mongoose`, `zod`, `nodemon` | unchanged | unchanged | Not part of this task. |

Sandbox runtime for the tests: Node.js v20.9.0. The README lists Node 22 for deployment. Both are supported by Express 5.

## 3. What changed, and why

All changes are in `backend/`.

| File | Change | Why |
|---|---|---|
| `package.json`, `package-lock.json` | `express` moved to `^5.3.0`; `swagger-ui-express` added. | The upgrade and the docs UI. |
| `server.js` | `app.set('query parser', 'extended')` | Express 5 defaults to the `simple` query parser (`node_modules/express/lib/application.js:97`). Express 4 used `qs`. Keeping `extended` makes nested query keys such as `page[$gt]` parse as before. |
| `server.js` | A small middleware copies `req.query` into a plain property, before `mongoSanitize()`. | In Express 5, `req.query` is a getter (`node_modules/express/lib/request.js:230`). `express-mongo-sanitize` assigns `req.query` in its middleware, which fails on a getter-only property. Without this step, the sanitiser would throw on every request. I reasoned this from the module source; I did not run that variant. The copy is taken once per request, as Express 4 did. |
| `server.js` | A middleware sets `req.body = req.body || {}` after `express.json()`. | `body-parser` 2 (used by Express 5) sets `req.body` to `undefined` when the request has no body (`node_modules/body-parser/lib/read.js:53`). Express 4 gave `{}`. Without this, a POST with no body would reach the Zod validator with `undefined`, which I expect would change the error message. I did not run the server without this line; test R13 checks the case with it in place. |
| `server.js` | `GET /api-docs.json` returns the spec. `app.use('/api-docs', swaggerUi.serve, swaggerUi.setup(spec))` serves Swagger UI. Both are registered after the health check and before the 404 handler. | Section 4. |
| `docs/openapi.js` (new) | OpenAPI 3.0.3 document, written by hand as a JS object. | Documents the six operations and their responses. |

No route, controller, model or validator file changed.

### Express 5 changes checked and not affected

I searched the backend for APIs that Express 5 removed or changed. The app does not use `app.del`, `req.param`, `req.host`, `res.sendfile`, `router.param`, or wildcard route paths. All handlers already catch their own errors, so Express 5's promise handling does not change anything. `express.json`, `express.Router`, and `app.listen` are used the same way as before.

## 4. OpenAPI documentation

| Route | Method | Operation | Documented responses |
|---|---|---|---|
| `/` | GET | `getHealth` | 200 |
| `/api/employees` | GET | `listEmployees` (query `page`, `limit`) | 200, 403, 429, 500 |
| `/api/employees` | POST | `createEmployee` | 201, 400, 409, 413, 403, 429, 500 |
| `/api/employees/{id}` | GET | `getEmployeeById` | 200, 400, 404, 403, 429, 500 |
| `/api/employees/{id}` | PUT | `updateEmployee` | 200, 400, 404, 409, 413, 403, 429, 500 |
| `/api/employees/{id}` | DELETE | `deleteEmployee` | 200, 400, 404, 403, 429, 500 |

- Schemas come from the Zod validator (field patterns, enums, lengths) and from the controllers' response shapes.
- The error examples use the messages the server actually returns, such as `Employee not found` and `request entity too large`.
- The spec sets `security: []`, because the API has no authentication.
- The spec documents what the server does today. The `{ success, message }` error shape is kept, and the spec does not use RFC 7807.
- `npx @redocly/cli lint` reports no errors. Two warnings remain: `info.license` is missing, and the health check has no 4xx response, because the code has none to return.
- Endpoints: `GET /api-docs.json` returned `200 application/json` with `openapi: 3.0.3` and all six operations. `GET /api-docs/` returned `200 text/html`. `GET /api-docs` returns a `301` to `/api-docs/`. The UI loads its scripts from its own origin, so Helmet's `script-src 'self'` does not block it.
- The docs routes are outside `/api`, so the rate limit does not apply to them.

## 5. Test method

- **Harness:** a Node script that makes 34 HTTP calls against a running server. It covers every route, all error paths, CORS (allowed origin, disallowed origin, preflight), unsupported methods and unknown paths. It stores each response with its status and selected headers.
- **Database:** the live MongoDB Atlas database from `MONGO_URI` (value not printed). The harness creates only its own records: employee IDs `EMP99101`, `EMP99201`, `EMP99301` for the "before" run and `EMP99102`, `EMP99202`, `EMP99302` for the "after" run, with `harness.*@snsgroups.com` emails. It deletes them during the run, and a cleanup step deletes them if a step fails. No existing record was read, changed or deleted. The list responses are stored as record counts and field names, not as personal data.
- **Before:** a fresh process running the original Express 4 code. **After:** a fresh process running Express 5. Each process started with a clean rate-limit counter, and each run stayed under the 100-request limit.
- **Comparison:** status, selected headers and the normalised body. Normalisation replaces the object IDs, timestamps and the run-specific test IDs and emails.
- **Result:** all 34 routes match after normalisation. Before the normalisation step, 4 rows differed only because the test emails and IDs contain the run label.

## 6. Results per route

Status codes and bodies before (Express 4) and after (Express 5). "Same" means the status, selected headers and normalised body are identical.

| # | Method | Route | Case | Express 4 | Express 5 | Same |
|---|---|---|---|---|---|---|
| R1 | GET | `/` | health check | 200 | 200 | yes |
| R2 | GET | `/no-such-path` | unknown path, 404 handler | 404 | 404 | yes |
| R3 | GET | `/api/employees` | list, default paging | 200 | 200 | yes |
| R4 | GET | `/api/employees?page=2&limit=5` | list, explicit paging | 200 | 200 | yes |
| R5 | GET | `/api/employees?page=abc&limit=1000` | list, invalid page, limit capped at 100 | 200 | 200 | yes |
| R6 | GET | `/api/employees?page[$gt]=1` | list, operator in query (sanitised) | 200 | 200 | yes |
| R7 | GET | `/api/employees?limit=-5` | list, negative limit | 200 | 200 | yes |
| R8 | GET | `/api/employees/` | list, trailing slash | 200 | 200 | yes |
| R9 | POST | `/api/employees` | create valid record (unknown field stripped) | 201 | 201 | yes |
| R10 | POST | `/api/employees` | duplicate employeeId | 409 | 409 | yes |
| R11 | POST | `/api/employees` | duplicate email | 409 | 409 | yes |
| R12 | POST | `/api/employees` | invalid fields (Zod) | 400 | 400 | yes |
| R13 | POST | `/api/employees` | no body, no content-type | 400 | 400 | yes |
| R14 | POST | `/api/employees` | malformed JSON | 400 | 400 | yes |
| R15 | POST | `/api/employees` | body over 10 kB | 413 | 413 | yes |
| R16 | POST | `/api/employees` | NoSQL operator in a field | 400 | 400 | yes |
| R17 | POST | `/api/employees` | create second test record | 201 | 201 | yes |
| R18 | GET | `/api/employees/:id` | get created record | 200 | 200 | yes |
| R19 | GET | `/api/employees/:id` | invalid id format | 400 | 400 | yes |
| R20 | GET | `/api/employees/:id` | valid id, not found | 404 | 404 | yes |
| R21 | PUT | `/api/employees/:id` | update record | 200 | 200 | yes |
| R22 | PUT | `/api/employees/:id` | employeeId belongs to another record | 409 | 409 | yes |
| R23 | PUT | `/api/employees/:id` | invalid body | 400 | 400 | yes |
| R24 | PUT | `/api/employees/:id` | invalid id format | 400 | 400 | yes |
| R25 | PUT | `/api/employees/:id` | valid id, not found | 404 | 404 | yes |
| R26 | DELETE | `/api/employees/:id` | invalid id format | 400 | 400 | yes |
| R27 | DELETE | `/api/employees/:id` | valid id, not found | 404 | 404 | yes |
| R28 | DELETE | `/api/employees/:id` | delete test record B | 200 | 200 | yes |
| R29 | DELETE | `/api/employees/:id` | delete test record A | 200 | 200 | yes |
| R30 | GET | `/api/employees/:id` | get deleted record | 404 | 404 | yes |
| R31 | PATCH | `/api/employees` | unsupported method | 404 | 404 | yes |
| R32 | GET | `/api/employees` | CORS, allowed origin | 200 | 200 | yes |
| R33 | GET | `/api/employees` | CORS, disallowed origin | 403 | 403 | yes |
| R34 | OPTIONS | `/api/employees` | CORS preflight, allowed origin | 204 | 204 | yes |

New routes, checked after the upgrade only (they did not exist before): `GET /api-docs.json` 200, `GET /api-docs/` 200, `GET /api-docs` 301 to `/api-docs/`.

Not tested: the rate limiter (100 requests per 15 minutes). Triggering it would use the whole quota of the shared IP for the window, so the harness does not do it. The rate-limit middleware is unchanged, and the `/api` mount point is unchanged.

## 7. Dependency audit (`npm audit --omit=dev`)

| | Total | Critical | High | Moderate | Findings |
|---|---|---|---|---|---|
| Before (`main`) | 5 | 2 | 2 | 1 | `body-parser` (high), `proxy-addr` (critical), `qs` (moderate), `mongoose` (critical), `zod` (high) |
| After | 2 | 1 | 1 | 0 | `mongoose` (critical), `zod` (high) |

The three removed findings were in Express 4's dependencies. Upgrading Express removed them. `mongoose` and `zod` were already vulnerable and are not part of this change. I did not upgrade them. The new `swagger-ui-express` package has no findings.

## 8. Test data

- Records created by the harness: 2 per run (4 in total, across both runs). All were deleted, and the database check found 0 `harness.*` or test-ID records afterwards.
- The HR collection had 13 documents before and after the test runs. The list endpoint reported `total: 13` in both runs.

## 9. Open items and decisions

- **Decision (query parser):** I kept Express 4's `qs` parser rather than Express 5's default. This avoids changing how nested query strings are read.
- **Decision (sanitiser):** I kept `express-mongo-sanitize` with a small `req.query` shim, instead of replacing it with custom code. The change is small and the sanitiser's behaviour is unchanged.
- **Decision (spec):** I wrote the OpenAPI document by hand, so it describes exactly what the code returns. I did not generate it from JSDoc comments.
- **Code review:** a read-only review found no behaviour change for existing routes. It found spec inaccuracies, which I fixed: the `:id` pattern (12-character ObjectIds are accepted), the email pattern (uppercase input is accepted), `page`/`limit` bounds that the server never enforces, the production message masking, the missing `maxLength` limits, and an unused constant. The spec's `gender` and `department` enums now also list `null`, because the schema is nullable.
- **Pre-existing, not changed (behaviour change if fixed):** `mongoSanitize()` runs before `express.json()`, so JSON bodies are not sanitised; only query and params are. Zod limits every field the API uses to strings, so an object-valued operator cannot reach MongoDB through those fields. Moving the middleware would change request handling, so I left it. Recommended as a follow-up.
- **Pre-existing, not changed (verified on Express 5):** a negative limit combined with page 2 or later returns `500` with the raw MongoDB error text (`GET /api/employees?page=2&limit=-5`). The cause is the unchanged controller. The spec documents this. Fixing it would change a status code, which you asked me not to do.
- **Not done:** the repository has no test runner, so the harness is the only regression check. A committed supertest suite would be a sensible follow-up.
- **Not done:** upgrading `mongoose` (critical) and `zod` (high). These are outside this task.
- **Not checked:** the Zod schema accepts an empty string for `gender` and `department`. I did not test that case, and the spec does not describe it.
- **Not checked:** the hosted backend on Render. The docs URL there works only after this branch is deployed.
- **Not committed:** the test harness and its results files. They were in a temporary folder that I deleted at the end. They can be recreated from this report if needed.
- **README:** I updated the Express version, the run commands, the docs URLs, the directory listing and the API reference. The LOC table in the README is out of date, and I left it unchanged.
