# 🏢 Enterprise HR Personal Details System — React + FastAPI

An enterprise-grade, production-ready **HR Personal Details Management System** built with a **React 18** frontend and a **Python FastAPI** backend (served by **Uvicorn**), storing data in **MongoDB Atlas**. Validation is enforced on both sides: **Zod** in the browser, **Pydantic v2** on the server.

Developed for **SNS IHUB**.

> **Migration note:** the backend was originally written with Node.js/Express/Mongoose. It has been fully migrated to FastAPI. The REST contract (URLs, JSON envelope, status codes, field names) is unchanged, so the React frontend works without modification. See [Express → FastAPI Migration Notes](#-express--fastapi-migration-notes).

---

## 📋 Table of Contents
- [Overview](#-overview)
- [Live Deployment Links](#-live-deployment-links)
- [Architecture & System Flow](#-architecture--system-flow)
- [Key Features](#-key-features)
- [Real-Time Input Transformations & UX](#-real-time-input-transformations--ux)
- [Dual-Layer Validation](#-dual-layer-validation)
- [PII Data Protection & Encryption Standards](#-pii-data-protection--encryption-standards)
- [Lines of Code (LOC) Breakdown](#-lines-of-code-loc-breakdown)
- [Free Hosting & Deployment Guide](#-free-hosting--deployment-guide)
- [Sample Test Records](#-sample-test-records)
- [Tech Stack & Dependencies](#-tech-stack--dependencies)
- [Directory Structure](#-directory-structure)
- [Installation & Setup Guide](#-installation--setup-guide)
- [Environment Configuration](#-environment-configuration)
- [RESTful API Reference](#-restful-api-reference)
- [Testing & Code Quality](#-testing--code-quality)
- [Security & OWASP Best Practices](#-security--owasp-best-practices)
- [Express → FastAPI Migration Notes](#-express--fastapi-migration-notes)
- [License](#-license)

---

## 🌐 Overview

The **HR Personal Details System** is designed for modern corporate environments to seamlessly onboard employees, track employee information across departments, and enforce company-specific data governance rules (e.g. `@snsgroups.com` email domain restrictions and `EMP` formatted employee IDs).

It features a **pure white design system**, **sharp-cornered black action controls**, **Poppins typography**, and responsive layouts.

---

## 🚀 Live Deployment Links

- **Frontend Client (Vercel)**: [`https://mernstack-project-trail.vercel.app/`](https://mernstack-project-trail.vercel.app/)
- **Backend API (Render)**: [`https://sns-hr-backend.onrender.com/api/employees`](https://sns-hr-backend.onrender.com/api/employees)
  *(the Render service must be redeployed with the Python build/start commands in the [deployment guide](#-free-hosting--deployment-guide) to serve the FastAPI backend)*
- **Database (MongoDB Atlas Cloud)**: `Code_Migration_HR_Trail` -> Collection `HR`

---

## 🏗 Architecture & System Flow

```
                      +-----------------------+
                      |     Browser / Client  |
                      | (React 18 + Vite SPA) |
                      +-----------+-----------+
                                  |
                                  |  HTTPS / TLS (Axios + Zod)
                                  v
                      +-----------+-----------+
                      |    Uvicorn (ASGI)     |
                      +-----------+-----------+
                                  |
            +---------------------v----------------------+
            |   FastAPI application  (app/main.py)       |
            |   CORS -> Security headers -> Rate limit   |
            |   -> Body limit -> Error boundary          |
            +---------------------+----------------------+
                                  |
                                  v
                      +-----------+-----------+
                      |  Router  (routers/)   |   Pydantic v2 validation
                      |  /api/employees       |   (schemas/) -> 400 on error
                      +-----------+-----------+
                                  |
                                  v
                      +-----------+-----------+
                      | Repository            |   Unique-index violations
                      | (repositories/)       |   -> 409 Conflict
                      +-----------+-----------+
                                  |
                                  |  PyMongo async driver (TLS)
                                  v
                      +-----------+-----------+
                      |     MongoDB Atlas     |
                      |  Collection: HR       |
                      +-----------------------+
```

**Layering (backend):**

| Layer | Responsibility |
|---|---|
| `routers/` | HTTP concerns only: routes, status codes, response models, OpenAPI docs. |
| `schemas/` | Pydantic models: request validation, whitelisting of accepted fields, response serialisation. |
| `repositories/` | The only code that talks to MongoDB (queries, timestamps, unique-index → `409` mapping). |
| `models/` | Collection name, enumerations (`Gender`, `Department`) and index definitions. |
| `errors.py` | Domain exceptions and handlers that guarantee every error is `{"success": false, "message": ...}`. |
| `middleware.py` | Security headers, request-size limit, rate limiting and the unexpected-error boundary (pure ASGI). |
| `config.py` / `database.py` | Typed settings from the environment; connection lifecycle (fail-fast at startup). |

---

## ✨ Key Features

- **Multi-Page Client Navigation** (`react-router-dom` v6):
  - `/` — Add New Employee Registration Page.
  - `/records` — Employee Records Dashboard with live statistics and CRUD operations.
- **Full CRUD Functionality**:
  - **Create**: Register new employee personal details.
  - **Read**: View employee records in a responsive table with department badges & pagination.
  - **Update**: Edit existing employee details via an accessible modal.
  - **Delete**: Double-confirmation deletion modal with auto-focused cancel safety button.
- **Interactive Department Analytics**:
  - Live counters for Total Employees, IT Department, HR Department, and Other Departments (clean, soft-bordered UI).
- **Accessibility & UX**:
  - ARIA attributes (`aria-label`, `aria-modal`, `role="dialog"`).
  - Modal keyboard listeners (`Escape` key closes modals).
  - Toast feedback via `react-hot-toast`.

---

## ⚡ Real-Time Input Transformations & UX

The application enforces real-time input formatting as the user types:

| Field | Real-Time Input Transformation | Formatting Rules |
|---|---|---|
| **Full Name\*** | Letters & Single Spaces Only | Blocks numbers & symbols; collapses consecutive spaces into a single space. |
| **Employee ID\*** | Auto-Uppercase (`EMP001`) | Converts typed letters to uppercase automatically; blocks special characters. |
| **Email Address\*** | Domain Restriction (`@snsgroups.com`) | Auto-converts to lowercase; strictly requires `@snsgroups.com` domain. |
| **Phone Number\*** | 10-Digit Restrict + Country Flag | Displays **🇮🇳 +91** badge inside input; strictly caps length at 10 numeric digits. |

---

## 🛡 Dual-Layer Validation

Validation runs on **both the client (React + Zod)** and the **server (FastAPI + Pydantic v2)**. The server is the source of truth: requests that fail validation get **`400 Bad Request`** with a readable message plus a per-field `errors` map.

### Validation Rules Matrix

| Field | Type | Required | Validation Rule | Error Message |
|---|---|---|---|---|
| `fullName` | `string` | Yes | `^[A-Za-z ]+$`, max 100 | *Full name must contain only letters and spaces (no numbers or special characters)* |
| `employeeId` | `string` | Yes | `^EMP[0-9]+$`, max 20 | *Employee ID must start with capital EMP followed by numbers (e.g. EMP001)* |
| `email` | `string` | Yes | `^[a-z0-9_%+-]+(\.[a-z0-9_%+-]+)*@snsgroups\.com$` (no leading/trailing/double dots), max 150; trimmed and lowercased first | *Email must be in lowercase and end with @snsgroups.com domain* |
| `phone` | `string` | Yes | `^[0-9]{10}$` | *Phone number must be exactly 10 digits (numbers only)* |
| `dateOfBirth` | `date / ISO datetime` | No | Valid date; `""` / `null` = none | *Pydantic date parsing error* |
| `gender` | `enum` | No | `Male, Female, Other` | *`<value>` is not a valid gender option* |
| `address` | `string` | No | max 500 | *Address cannot exceed 500 characters* |
| `department` | `enum` | No | `IT, HR, Finance, Marketing, Operations, Sales, Admin, Other` | *`<value>` is not a valid department* |
| `position` | `string` | No | max 100 | *Position cannot exceed 100 characters* |
| `joinDate` | `date / ISO datetime` | No | Valid date; `""` / `null` = none | *Pydantic date parsing error* |

Unknown JSON keys are ignored (mass-assignment protection): only the fields above can ever be written.

---

## 🔐 PII Data Protection & Encryption Standards

1. **Encryption in Transit (HTTPS / TLS)**:
   - Network payloads between client, the FastAPI backend and MongoDB Atlas are encrypted with TLS. Terminate HTTPS at your host (Render/Vercel do this) or reverse proxy.
2. **Encryption at Rest (MongoDB Atlas AES-256)**:
   - Cloud storage disks are encrypted with hardware-level **AES-256 bit encryption**.
3. **Secrets handling**:
   - The MongoDB URI is loaded from the environment as a `SecretStr`, so it never appears in logs or object representations.
4. **GDPR / Privacy Compliance Rights**:
   - **Right to Rectification**: Employee details can be modified at any time via `/records`.
   - **Right to Erasure**: Complete deletion supported via confirmation modal.

---

## 📊 Lines of Code (LOC) Breakdown

| Layer | File Count | Lines of Code (LOC) |
|---|---|---|
| **Frontend UI (React + Tailwind)** | 15 files | **1,054 lines** |
| **Backend API (FastAPI + Pydantic + PyMongo)** | 10 modules (+ package `__init__.py` files) | **928 lines** |
| **Backend tests (pytest)** | 3 files | **596 lines** |

### Backend File-by-File LOC Matrix

| File Path | Purpose | LOC |
|---|---|---|
| `backend/app/schemas/employee.py` | Pydantic request/response models and validation rules | **239** |
| `backend/app/middleware.py` | Security headers, body-size limit, rate limiter, error boundary | **199** |
| `backend/app/routers/employees.py` | `/api/employees` CRUD routes | **119** |
| `backend/app/main.py` | Application factory, lifespan, CORS and middleware wiring | **89** |
| `backend/app/errors.py` | Exceptions and JSON error handlers | **76** |
| `backend/app/repositories/employee_repository.py` | MongoDB data access | **74** |
| `backend/app/config.py` | Typed settings (`pydantic-settings`) | **40** |
| `backend/app/models/employee.py` | Collection name, enums, unique indexes | **35** |
| `backend/app/database.py` | Async MongoDB client lifecycle | **31** |
| `backend/app/dependencies.py` | Repository and `ObjectId` path dependencies | **26** |
| `backend/tests/*.py` | API, middleware and configuration tests | **596** |

### Frontend File-by-File LOC Matrix

| File Path | Purpose | LOC |
|---|---|---|
| `frontend/src/components/PersonalDetailsForm.jsx` | Add Employee Form with live typing filters & Flag | **288** |
| `frontend/src/components/EditModal.jsx` | Edit Modal component with Zod validation | **272** |
| `frontend/src/pages/EmployeeRecordsPage.jsx` | `/records` Dashboard & Stat Counters | **138** |
| `frontend/src/components/EmployeeTable.jsx` | Employee Records Table | **131** |
| `frontend/src/components/ConfirmDeleteModal.jsx` | Deletion confirmation modal | **106** |
| `frontend/src/components/Navbar.jsx` | Navigation Header with active tab styling | **62** |
| `frontend/src/pages/AddEmployeePage.jsx` | `/` Page component | **47** |
| `frontend/index.html` | Entry HTML with Tailwind CDN & Poppins font | **46** |
| `frontend/src/utils/employeeSchema.js` | Frontend Zod schema validator | **44** |
| `frontend/src/main.jsx` | React root entry & Toast config | **33** |
| `frontend/package.json` | Client dependencies | **29** |
| `frontend/src/services/api.js` | Axios client & global interceptor | **26** |
| `frontend/src/App.jsx` | React Router shell | **20** |
| `frontend/src/index.css` | Base CSS resets | **7** |
| `frontend/vercel.json` | Vercel SPA routing rewrite config | **5** |

---

## ☁️ Free Hosting & Deployment Guide

### Backend (Render Web Service — Python)
1. Sign up on **[Render.com](https://render.com)** -> Connect GitHub repo.
2. Select Runtime: **Python 3** | Root Directory: `backend`.
3. Build Command: `pip install -r requirements.txt`
4. Start Command:
   ```bash
   uvicorn app.main:create_app --factory --host 0.0.0.0 --port $PORT --no-server-header
   ```
   Render sets `$PORT` for you.

   > **Rate limiting behind a proxy:** the limiter keys on the client IP Uvicorn reports. Without proxy headers, every
   > request behind Render's proxy appears to come from the proxy, so all users share one 100 req / 15 min budget
   > (the previous Express setup behaved the same, as it did not set `trust proxy`). Adding
   > `--proxy-headers --forwarded-allow-ips='<proxy ip or CIDR>'` fixes that. **Do not use `--forwarded-allow-ips='*'`**:
   > Uvicorn then trusts the left-most `X-Forwarded-For` entry, which clients can forge to dodge the limit.
   > For limits that must hold across instances or behind arbitrary proxies, use a shared store such as Redis.

5. Set Environment Variables (use your own values; never commit them):
   - `PYTHON_VERSION`: `3.11.9` (or any 3.11+)
   - `MONGO_URI`: `mongodb+srv://<username>:<password>@<cluster>.mongodb.net/Code_Migration_HR_Trail?retryWrites=true&w=majority`
   - `CLIENT_URL`: `https://mernstack-project-trail.vercel.app`
   - `ENVIRONMENT`: `production`

### Frontend (Vercel Static Site)
1. Sign up on **[Vercel.com](https://vercel.com)** -> Import GitHub repo.
2. Select Root Directory: `frontend` | Framework: `Vite` | Output: `dist`.
3. Set Environment Variable:
   - `VITE_API_URL`: `https://sns-hr-backend.onrender.com/api/employees`

---

## 🧪 Sample Test Records

```json
{
  "fullName": "Naveen Kumar",
  "employeeId": "EMP101",
  "email": "naveen@snsgroups.com",
  "phone": "9876543210",
  "department": "IT",
  "position": "Software Engineer"
}
```

```json
{
  "fullName": "Priya Sharma",
  "employeeId": "EMP102",
  "email": "priya@snsgroups.com",
  "phone": "9123456789",
  "department": "HR",
  "position": "HR Manager"
}
```

---

## 🛠 Tech Stack & Dependencies

### Frontend (`frontend/package.json`)
- **Framework**: React 18.3 + Vite 5
- **Routing**: `react-router-dom` v6.24
- **Schema Validation**: `zod` v3.23
- **Styling**: Tailwind CSS + Google Fonts (`Poppins`)
- **HTTP Client**: Axios v1.7 (with response interceptors)
- **Icons**: Lucide React v0.395
- **Toasts**: `react-hot-toast` v2.4

### Backend (`backend/requirements.txt`)
- **Runtime**: Python 3.11+
- **Web Framework**: FastAPI 0.165 (async, OpenAPI docs at `/docs` outside production)
- **ASGI Server**: Uvicorn 0.54 (`uvicorn[standard]`: uvloop, httptools)
- **Validation & Settings**: Pydantic 2.14, `pydantic-settings` 2.16
- **Database**: MongoDB Atlas via PyMongo 4.20 (native async API, `AsyncMongoClient`)
- **Security**: CORS (Starlette), plus in-repo ASGI middleware for security headers, body-size limit and rate limiting

### Backend dev tools (`backend/requirements-dev.txt`)
- `pytest`, `pytest-asyncio`, `httpx` (test client), `mongomock-motor` (in-memory MongoDB for tests), `ruff` (lint + format), `mypy` (strict)

---

## 📁 Directory Structure

```
Code_Migration_Testing/
├── backend/
│   ├── app/
│   │   ├── main.py                     # create_app() factory, lifespan, middleware wiring
│   │   ├── config.py                   # Settings (env vars / .env)
│   │   ├── database.py                 # Async MongoDB client lifecycle
│   │   ├── dependencies.py             # Repository + ObjectId path dependencies
│   │   ├── errors.py                   # ApiError + JSON error handlers
│   │   ├── middleware.py               # Security headers, body limit, rate limit, error boundary
│   │   ├── models/
│   │   │   └── employee.py             # Collection 'HR', enums, unique indexes
│   │   ├── schemas/
│   │   │   └── employee.py             # Pydantic request/response models
│   │   ├── repositories/
│   │   │   └── employee_repository.py  # All MongoDB queries
│   │   └── routers/
│   │       └── employees.py            # /api/employees endpoints
│   ├── tests/                          # pytest suite (in-memory MongoDB)
│   ├── .env.example                    # Environment template (copy to .env)
│   ├── pyproject.toml                  # ruff / mypy / pytest configuration
│   ├── requirements.txt                # Runtime dependencies (pinned)
│   └── requirements-dev.txt            # Test + lint dependencies
│
└── frontend/
    ├── index.html                  # Entry HTML with Tailwind CDN & Poppins font
    ├── package.json                # Client dependencies
    └── src/
        ├── App.jsx                 # Router shell (/ and /records)
        ├── main.jsx                # React root entry & Toast styling
        ├── index.css               # Base CSS resets
        ├── components/
        │   ├── Navbar.jsx          # Navigation header component
        │   ├── PersonalDetailsForm.jsx # Add Employee Form
        │   ├── EmployeeTable.jsx   # Employee Records Table
        │   ├── EditModal.jsx       # Modal for updating employee details
        │   └── ConfirmDeleteModal.jsx # Deletion confirmation modal
        ├── pages/
        │   ├── AddEmployeePage.jsx    # Route: /
        │   └── EmployeeRecordsPage.jsx # Route: /records
        ├── services/
        │   └── api.js              # Axios instance with global interceptor
        └── utils/
            └── employeeSchema.js   # Frontend Zod validation helper
```

---

## 🚀 Installation & Setup Guide

### Prerequisites
- Python >= 3.11
- Node.js >= 18.x and npm >= 9.x (frontend only)
- A MongoDB Atlas cluster (or any MongoDB server) and its connection string

---

### 1. Backend Setup

```bash
# Navigate to backend directory
cd backend

# Create and activate a virtual environment
python -m venv .venv
source .venv/bin/activate          # Windows: .venv\Scripts\activate

# Install dependencies (use requirements-dev.txt to also get the test/lint tools)
pip install -r requirements-dev.txt

# Configure environment
cp .env.example .env               # then edit MONGO_URI

# Start the development server (auto-reload)
uvicorn app.main:create_app --factory --reload --port 5000
```
*Backend server will start at `http://localhost:5000` — interactive API docs at `http://localhost:5000/docs`.*

The server **refuses to start** if `MONGO_URI` is missing or MongoDB is unreachable. Unique indexes on `employeeId` and `email` are created automatically at startup.

**Production run** (no reload, hidden server header, several workers; behind a reverse proxy also add `--proxy-headers --forwarded-allow-ips=<proxy ip>`, see the rate-limiting note in the deployment guide):
```bash
uvicorn app.main:create_app --factory --host 0.0.0.0 --port 5000 --workers 2 --no-server-header
```
> The rate limiter keeps its counters in process memory, so with `--workers N` each worker enforces its own limit.

---

### 2. Frontend Setup

```bash
# Navigate to frontend directory
cd frontend

# Install dependencies (React, React Router, Zod, Axios, etc.)
npm install

# Start Vite development server
npm run dev
```
*Frontend client will start at `http://localhost:5173`*

---

## ⚙️ Environment Configuration

Create `backend/.env` (see `backend/.env.example`):

```env
# MongoDB connection string (required) — include the database name in the path
MONGO_URI=mongodb+srv://<username>:<password>@<cluster>.mongodb.net/Code_Migration_HR_Trail?retryWrites=true&w=majority

# Only needed if MONGO_URI does not name a database
# MONGO_DB_NAME=Code_Migration_HR_Trail

# Environment mode: development | production | test
ENVIRONMENT=development

# Frontend allowed origin(s) for CORS, comma-separated ("*" allows any)
CLIENT_URL=http://localhost:5173
```

| Variable | Required | Default | Description |
|---|---|---|---|
| `MONGO_URI` | **Yes** | — | MongoDB connection string. Treated as a secret. |
| `MONGO_DB_NAME` | No | database in `MONGO_URI` | Fallback database name when the URI has none. |
| `ENVIRONMENT` | No | `development` | `production` hides internal error messages and disables `/docs`, `/redoc` and `/openapi.json`. |
| `CLIENT_URL` | No | `http://localhost:5173` | Allowed CORS origin(s). |

The listening **port** is no longer an environment variable: pass `--port` to Uvicorn (the Vite dev proxy expects `5000`).
`NODE_ENV` and `PORT` from the Express version are not used any more.

---

## 📡 RESTful API Reference

Base path: `/api/employees` (a trailing slash is also accepted). Full interactive documentation: `GET /docs` (disabled when `ENVIRONMENT=production`).

| Method | Endpoint | Description | Request Body / Params | Status Codes |
|---|---|---|---|---|
| **GET** | `/` | Health check | — | `200 OK` |
| **GET** | `/api/employees` | Get all employees (newest first, paginated) | Query: `?page=1&limit=50` (`limit` capped at 100) | `200 OK`, `400 Bad Request` |
| **GET** | `/api/employees/{id}` | Get single employee by ID | Path: `id` (Mongo ObjectId) | `200 OK`, `400 Bad Request`, `404 Not Found` |
| **POST** | `/api/employees` | Create new employee | Body: Employee JSON | `201 Created`, `400 Bad Request`, `409 Conflict` |
| **PUT** | `/api/employees/{id}` | Update existing employee | Body: Employee JSON (required fields always sent) | `200 OK`, `400 Bad Request`, `404 Not Found`, `409 Conflict` |
| **DELETE** | `/api/employees/{id}` | Delete employee record | Path: `id` | `200 OK`, `400 Bad Request`, `404 Not Found` |

Cross-cutting responses: `413 Payload Too Large` (body > 10 KB), `429 Too Many Requests` (rate limit), `500 Internal Server Error`.

### Response envelopes

```jsonc
// GET /api/employees
{ "success": true, "count": 1, "total": 1, "page": 1, "pages": 1, "data": [ /* employees */ ] }

// GET /api/employees/{id}
{ "success": true, "data": { /* employee */ } }

// POST / PUT
{ "success": true, "message": "Employee created successfully", "data": { /* employee */ } }

// DELETE
{ "success": true, "message": "Employee deleted successfully" }

// Any error
{ "success": false, "message": "Phone number must be exactly 10 digits (numbers only)" }

// Validation error (400) additionally carries a per-field map
{ "success": false, "message": "...", "errors": { "phone": ["Phone number must be exactly 10 digits (numbers only)"] } }
```

An employee looks like this (`_id` and the timestamps are generated by the server; unset optional fields are omitted):

```json
{
  "_id": "665f1c2e8b3a4c0012a4d9e1",
  "fullName": "Naveen Kumar",
  "employeeId": "EMP101",
  "email": "naveen@snsgroups.com",
  "phone": "9876543210",
  "department": "IT",
  "position": "Software Engineer",
  "createdAt": "2026-11-23T06:50:06.787Z",
  "updatedAt": "2026-11-23T06:50:06.787Z"
}
```

### Update semantics (`PUT`)
- The four required fields (`fullName`, `employeeId`, `email`, `phone`) must always be present.
- An **omitted** optional field is left unchanged; an optional field sent as `null` or `""` is **cleared**.
- A duplicate `employeeId` or `email` returns `409` with `"<field> already exists"`.

### Example

```bash
curl -X POST http://localhost:5000/api/employees \
  -H "Content-Type: application/json" \
  -d '{"fullName":"Naveen Kumar","employeeId":"EMP101","email":"naveen@snsgroups.com","phone":"9876543210","department":"IT"}'
```

---

## ✅ Testing & Code Quality

All commands run from `backend/` with the virtual environment active and `requirements-dev.txt` installed.

```bash
pytest                     # API, middleware and configuration tests
ruff check . && ruff format --check .
mypy app tests             # strict type checking
```

- Tests run the real FastAPI app through `httpx` against an **in-memory MongoDB** (`mongomock-motor`), so no database is needed.
- `mongomock` is not a real server: behaviour that depends on MongoDB itself (for example which field a duplicate-key error names on updates, or index creation on Atlas) should additionally be checked once against a real MongoDB instance.

---

## 🔒 Security & OWASP Best Practices

1. **Zero Hardcoded Secrets**: The connection string lives in `backend/.env` (git-ignored) and is held as a `SecretStr`.
2. **Mass Assignment Guard**: `EmployeeIn` accepts only the whitelisted fields; unknown keys (e.g. `_id`, `createdAt`, `isAdmin`) are discarded.
3. **NoSQL Injection Guard**: every field is strictly typed by Pydantic, so operator objects such as `{"$ne": ""}` are rejected with `400`, and path IDs must be valid ObjectIds. No request data is ever used as a query operator.
4. **DoS Protection**: rate limit of 100 requests / 15 minutes per client IP on `/api` (`429` + `Retry-After`), and a 10 KB request body limit (`413`), enforced for declared and streamed bodies.
5. **Security Headers**: `X-Content-Type-Options`, `X-Frame-Options`, `Strict-Transport-Security`, `Referrer-Policy` and `Cross-Origin-Resource-Policy` on every response, including `413`/`429`/`500` (Helmet equivalent); run Uvicorn with `--no-server-header` to hide the server signature.
6. **CORS Isolation**: only the origins in `CLIENT_URL`, methods `GET/POST/PUT/DELETE`, header `Content-Type`.
7. **Invalid ID Guard**: malformed IDs return `400` instead of crashing the request.
8. **Safe Errors**: unexpected failures are logged server-side and returned as JSON `500` (with CORS headers, so the browser can read it); in `production` clients only ever see `Internal Server Error`. API docs are disabled in production.
9. **Fail-fast Startup**: the app will not start without a reachable database.

---

## 🔄 Express → FastAPI Migration Notes

| Express (before) | FastAPI (now) |
|---|---|
| `server.js` | `app/main.py` (`create_app()` factory) |
| `routes/employeeRoutes.js` + `controllers/employeeController.js` | `app/routers/employees.py` |
| `middleware/validateEmployee.js` (Zod) | `app/schemas/employee.py` (Pydantic v2) |
| `models/Employee.js` (Mongoose) | `app/models/employee.py` + `app/repositories/employee_repository.py` (PyMongo) |
| `config/db.js` | `app/database.py` + `app/config.py` |
| `helmet`, `cors`, `express-rate-limit`, `express-mongo-sanitize` | `app/middleware.py`, Starlette `CORSMiddleware`, strict Pydantic types |
| `.env`: `MONGO_URI`, `PORT`, `NODE_ENV`, `CLIENT_URL` | `.env`: `MONGO_URI`, `MONGO_DB_NAME` (optional), `ENVIRONMENT`, `CLIENT_URL`; port via `uvicorn --port` |
| `npm start` / `npm run dev` | `uvicorn app.main:create_app --factory [--reload]` |

**Preserved:** all URLs and methods, JSON envelopes, status codes (`400` for validation, `404`, `409`), field names, validation messages, the `HR` collection and its camelCase document shape (existing data keeps working), pagination (`page`, `limit` ≤ 100), 10 KB body limit, 100 req / 15 min rate limit.

**Intentional differences to be aware of:**
- Invalid `page` / `limit` (non-numeric, `< 1`) now return `400` instead of being silently coerced; `limit` above 100 is still capped.
- Blank (`""`) `gender`, `department` and dates are treated as "no value" (the React form sends them by default); on `PUT`, `null`/`""` clears an optional field.
- `fullName` allows letters and plain spaces only (the old pattern also allowed tabs/newlines).
- Responses no longer include Mongoose's `__v`, and unset optional fields are omitted (never `null`).
- A request from a disallowed CORS origin is no longer answered with a custom `403`; the response simply carries no CORS headers, so the browser blocks it (standard Starlette behaviour).
- Unknown routes with a wrong HTTP method return `405` (Express returned `404`).
- The email rule is the Zod `.email()` + domain check merged into one pattern, so its message is *Email must be in lowercase and end with @snsgroups.com domain* for every email failure.
- Dates must be sent as strings (`YYYY-MM-DD` or ISO 8601); numbers are rejected.
- **Before cutover**, run the new API once against a copy of the production `HR` collection: list responses return `gender`/`department` as stored, but required fields (`fullName`, `employeeId`, `email`, `phone`, `createdAt`, `updatedAt`) must exist on every document.
- Interactive documentation is available at `/docs` outside production.

---

## 📄 License & Brand

**Built for SNS IHUB**  
*HR Personal Details Portal — All Rights Reserved.*
