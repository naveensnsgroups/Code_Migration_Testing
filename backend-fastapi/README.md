# Personal Details API: FastAPI backend

A FastAPI port of the Express backend in `../backend`. It keeps the same endpoints, request
and response shapes, status codes, validation rules, MongoDB collection and document shape,
and security behaviour. The frontend is unchanged and works against either backend.

Requires Python 3.11 or newer.

## Layout

```
app/
  __main__.py          python -m app  (listens on PORT)
  main.py              create_app(): middleware order, routers, lifespan (MongoDB connect)
  config.py            settings from environment variables (.env is read like dotenv.config())
  database.py          PyMongo async client, database and collection names, indexes
  errors.py            Express-style error responses and the global error handler
  compat.py            JavaScript semantics the Express results depend on (trim, parseInt, Date)
  query_params.py      query parsing, NoSQL sanitizer, page/limit
  middleware/          security headers, CORS, rate limit, 10kb JSON body
  validation/
    employee_input.py  request body rules (zod schema in the Express code)
    employee_model.py  model rules and date casting (Mongoose schema in the Express code)
  schemas.py           Pydantic model of an Employee record (Mongoose toJSON shape)
  services/employees.py  business logic (the Express controller)
  routers/             /api/employees and the health check
tests/                 pytest suite (unit, middleware, and database tests)
scripts/parity.py      sends the same requests to the Express and the FastAPI backend
```

## Setup

```bash
cd backend-fastapi
python3.11 -m venv .venv
.venv/bin/pip install -r requirements-dev.txt   # runtime only: requirements.txt
cp .env.example .env                            # or set the variables in your environment
```

Environment variables (the same names as the Express backend):

| Variable | Default | Purpose |
| --- | --- | --- |
| `MONGO_URI` | none (required) | MongoDB connection string |
| `CLIENT_URL` | `http://localhost:5173` | Allowed CORS origins, comma-separated |
| `PORT` | `5000` | Port to listen on |
| `NODE_ENV` | `development` | `production` hides error messages behind "Internal Server Error" |

## Run

```bash
.venv/bin/python -m app
```

The app connects to MongoDB at startup, creates the unique indexes on `employeeId` and
`email` (as Mongoose does), and exits with status 1 if the connection fails.

## Test

The database tests run against the cluster in `MONGO_URI` with only the database name
changed to `hr_fastapi_test`. They never read, write or drop the database named in the URI.
Without `MONGO_URI` they are skipped; the unit and middleware tests still run.

```bash
.venv/bin/python -m pytest
```

## Parity check

`scripts/parity.py` runs the same scripted requests against the Express backend and the
FastAPI backend, in development and production mode, and compares the status codes, JSON
bodies (ids and timestamps normalised) and the security, CORS and rate-limit headers. It
needs the Express dependencies: run `npm ci` in `../backend` first, then

```bash
.venv/bin/python scripts/parity.py
```

Use `--express-modules PATH` to point at another `node_modules` folder. Both servers use
`hr_fastapi_test`, reset before each run. Server output is discarded so that no connection
detail is printed.

## Endpoints

Every path works with and without the trailing slash (the frontend calls `/api/employees/`).

| Method | Path | Success | Errors |
| --- | --- | --- | --- |
| GET | `/` | 200 health check | |
| GET | `/api/employees/?page=&limit=` | 200 `{success,count,total,page,pages,data}` | |
| POST | `/api/employees/` | 201 `{success,message,data}` | 400 validation, 409 duplicate |
| GET | `/api/employees/:id` | 200 `{success,data}` | 400 bad id, 404 |
| PUT | `/api/employees/:id` | 200 `{success,message,data}` | 400 validation or bad id, 404, 409 |
| DELETE | `/api/employees/:id` | 200 `{success,message}` | 400 bad id, 404 |

Other paths and methods answer 404 `{success:false,message:"Route not found"}`, as Express does.
Errors have the shape `{success:false,message}`; validation errors also have `errors`, the
zod `format()` tree.

Shared behaviour: CORS only for `CLIENT_URL` origins (403 otherwise); helmet security
headers; 100 requests per 15 minutes per IP on `/api`, answered with 429; 10kb JSON body
limit (413); query sanitizer; API docs (`/docs`) are off, as they were in Express.

## Behaviour kept from the Express backend

These are how the Express backend behaves, so the FastAPI backend keeps them. Some look
like bugs. They are listed here so you can decide whether to change them in both backends.

1. **Empty `gender` or `department` is rejected** with the message `" is not a valid gender option"`
   (note the leading space). zod accepts `''`, but the Mongoose enum does not.
2. **Empty `dateOfBirth` or `joinDate` is stored as `null`** (Mongoose casts `''` to null).
3. **Invalid dates on update give 500, on create 400.** Mongoose's cast error on an update is
   not a validation error, so the global handler answers 500 (message hidden in production).
4. **Body validation runs before the id check on PUT.** `PUT /api/employees/abc` with an empty
   body answers the validation 400, not "Invalid employee ID format".
5. **Null fields on PUT keep the stored value.** `null` is removed before the update, so a field
   cannot be cleared through the API.
6. **The sanitizer does not see the request body.** express-mongo-sanitize runs before
   `express.json`, so it only cleans the query string and headers. Injection through the body is
   stopped because zod drops unknown keys and accepts only strings for the known fields.
7. **A negative `limit` gives negative pages, and `page > 1` with a negative limit is a 500**
   (MongoDB rejects the negative skip). `limit=-5` alone returns up to 5 documents.
8. **Rate limit counts every `/api` request,** including 400s and 404s, and is kept in memory
   per process. Several server processes each have their own count.
9. **CORS refused origins skip the rate limiter and all routes,** and `/` answers 403 to them too.
10. **Any `CLIENT_URL` of `*` allows every origin** (the origin is reflected).
11. **A 24-character hex id is the only valid id.** A 12-character string is "Invalid employee ID format".
12. **Dates follow JavaScript:** `1990-02-30` is stored as `1990-03-02`, and a date-time without
    an offset is read as local server time.
13. **Duplicate keys report the first key of the MongoDB error** (`employeeId already exists`
    or `email already exists`).
14. **Production mode also hides the 400 and 413 messages** of body parsing (the status stays).

## Differences from the Express backend (not on purpose, or not fully reproducible)

- **JSON syntax error text differs.** The status is 400 in both; the message text comes from
  V8 in Express and from Python's `json` module here. A body nested several thousand levels
  deep is also 400 in both, with a different message (Express parses it and then reports the
  array; FastAPI reports "JSON nesting is too deep").
- **Negative skip error text differs.** The status is 500 in both; Express returns MongoDB's
  server message, the driver returns its own message.
- **Date strings are narrower.** JavaScript's `Date.parse` accepts many free-form strings (for
  example `January 1, 2000`). The FastAPI version accepts ISO 8601 forms (including JavaScript's
  day overflow), `M/D/YYYY`, and numeric millisecond strings. Other strings are a 400 here.
- **No `ETag` header.** Express adds one to JSON responses.
- **Startup logs do not print the database host** (the Express log does). Connection errors
  log only the error type, and `python -m app` checks the connection before the server starts,
  so a failed check exits with status 1 and no traceback.
- **Database error text in development:** as in Express, an unexpected error in development mode
  returns its message to the client. For a MongoDB error that message can name the server host.
  Production mode hides it.

## Packages

Added for this backend (all pinned in `requirements.txt` and `requirements-dev.txt`):

- fastapi 0.165.0, uvicorn 0.55.0, pydantic 2.14.4, pymongo 4.20.2 (its async client, not Motor),
  python-dotenv 1.2.4
- dev: pytest 9.2.0, pytest-asyncio 1.5.0, httpx 0.29.0
