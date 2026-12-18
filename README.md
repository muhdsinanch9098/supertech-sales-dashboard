# Supertech Sales Intelligence Platform

Sales management and analytics for Supertech Computer, Dubai. Approved users sign in with Google, import the Excel sales
workbook, review validation issues, explore invoice lines, and export filtered reports.

- **Frontend:** React, TypeScript, Vite, Tailwind CSS, Recharts, React Router, TanStack Query
- **Backend:** Python 3.12+, FastAPI, Pydantic, SQLAlchemy 2.x, Alembic, openpyxl, Authlib (Google OpenID Connect)
- **Database:** PostgreSQL 14+ (no Docker needed)

## What is in the folder

```
backend/    FastAPI app, Alembic migration, pytest tests      (app/ = code, tests/, alembic/)
frontend/   React app                                          (src/)
docs/       API_CONTRACT.md
```

For backend changes, keep HTTP concerns (authentication, request validation, and response shape) in
the route modules. Put workbook parsing and confirmation in `backend/app/importing`, shared query
filters and analytics in `backend/app/repositories`, and financial rules in `backend/app/domain`.
All report formats use the same report definitions so a worksheet and its individual download agree.

On the frontend, pages compose shared components and hooks. Keep API calls and filter serialization
out of presentation components where a shared hook or helper already handles them.

## 1. Install the tools (Windows)

1. **Python 3.12 or newer** – https://www.python.org/downloads/ (tick "Add python.exe to PATH").
2. **Node.js 20 or newer (LTS)** – https://nodejs.org/
3. **PostgreSQL 16** – https://www.postgresql.org/download/windows/ . Remember the password you set for the `postgres` user.

## 2. Create the database

Open **SQL Shell (psql)** from the Start menu (press Enter for the defaults, then type your password) and run:

```sql
CREATE DATABASE supertech;
```

## 3. Start the backend

Open a terminal in the `backend` folder:

```bat
py -3.12 -m venv .venv
.venv\Scripts\activate
pip install -r requirements.txt
copy .env.example .env
```

Edit `.env` (Notepad is fine):

- `DATABASE_URL` – put your PostgreSQL password in place of `YOUR_PASSWORD`.
- `SECRET_KEY` – paste the output of `python -c "import secrets; print(secrets.token_urlsafe(48))"`.
- `GOOGLE_CLIENT_ID` / `GOOGLE_CLIENT_SECRET` – from step 4 below.
- `ALLOWED_EMAILS` – comma-separated e-mail addresses allowed to sign in (initially `shibunsaffer@gmail.com`).

Then create the tables and start the server:

```bat
alembic upgrade head
uvicorn app.main:app --reload --port 8000
```

Check http://localhost:8000/api/health shows `{"status":"ok"}`. API docs (development only): http://localhost:8000/api/docs

**Mac/Linux:** `python3 -m venv .venv && source .venv/bin/activate`, `cp .env.example .env`; other commands are identical.

## 4. Google sign-in (one-time setup, free)

1. Go to https://console.cloud.google.com/ and create a project (e.g. "Supertech Sales").
2. **APIs & Services → OAuth consent screen**: choose _External_, enter an app name and your e-mail. While the app is in
   _Testing_ status, add every allowed e-mail under **Test users**.
3. **APIs & Services → Credentials → Create credentials → OAuth client ID → Web application**.
4. Under **Authorized redirect URIs** add exactly: `http://localhost:8000/api/auth/google/callback`
   (for production add your real https address, and set `GOOGLE_REDIRECT_URI` and `FRONTEND_URL` to match).
5. Copy the **Client ID** and **Client secret** into `backend/.env`. Restart the backend.

Only e-mails in `ALLOWED_EMAILS` can get in. The check happens on the server, on every request. Anyone else is sent back
to the login page with an "unauthorized" message. There is no registration, password, invitation or role feature.

## 5. Start the frontend

Open a second terminal in the `frontend` folder:

```bat
npm install
npm run dev
```

Open **http://localhost:5173** → _Continue with Google_. In development, Vite forwards `/api` to the backend on port 8000.

## 6. First use

1. **Upload Reports** → choose the `.xlsx` workbook → review sheets, validation results → tick the review box → **Confirm import**.
2. Dashboard, Transactions, Sales Team, Products, Company Comparison and Reports now show the data.
3. Uploading the same file again is safe: the screen forces an explicit choice and nothing is ever deleted automatically.

The dashboard's sales trend shows net sales over time. Its pie chart shows each company's share
of filtered **sales invoice count**, not consolidated revenue. The top individual performer is ranked
by filtered net sales; the Store account stays in the contributor list but cannot win that distinction.

## Customer information
The dashboard does not show or export customer details anywhere (screens, API, reports, Excel and ZIP exports, import preview and validation). A `Customer` column in an uploaded workbook is still accepted, but it stays inside the database only and is never returned.

## Run the tests

```bat
cd backend
pip install -r requirements-dev.txt
pytest
```

Tests use a temporary SQLite file by default. To run them against PostgreSQL as well (recommended before delivery), create an
empty database `supertech_test` and run `set TEST_DATABASE_URL=postgresql+psycopg://postgres:YOUR_PASSWORD@localhost:5432/supertech_test`
(Mac/Linux: `export …`) before `pytest`. Frontend type-check and build: `cd frontend && npm run build`.

## Production notes

- `APP_ENV=production`, `COOKIE_SECURE=true` and HTTPS are required (the app refuses to start otherwise). Use a strong `SECRET_KEY`.
- Build the frontend with `npm run build` (output in `frontend/dist`) and serve it from the same domain as the API behind a
  reverse proxy that forwards `/api` to the backend (Azure App Service / Container Apps both work). Keep secrets in the host's
  settings, never in the repository. The API docs are switched off in production.
- Uploaded workbooks are stored under `UPLOAD_DIR` so the import can be re-read at confirmation; back up or purge it as policy requires.
- **ERP later:** `backend/app/importing/sources.py` defines the ingestion boundary. An ERP adapter only has to produce the same
  parsed rows and validation issues; validation review, overlap handling, persistence and analytics stay unchanged. No ERP
  connectivity is implemented.

## Security summary

Authorization-code flow with state, nonce and PKCE; ID-token signature, issuer, audience and expiry validated, then re-checked;
server-side allowlist re-checked on every request; random session token stored only as a SHA-256 hash; `HttpOnly`, `Secure`,
`SameSite=Lax` cookie; absolute (8 h) and idle (2 h) session expiry; CSRF token required on every non-GET request; upload
validation (extension, size, file signature, server-generated file name); parameterised queries only; CSV/Excel exports neutralise
spreadsheet formulas; audit log for login, logout, import and export; errors never leak internals.
