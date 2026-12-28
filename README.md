# DataMind AI

DataMind AI is a private analytics workspace for uploading tabular data, profiling
and cleaning datasets, asking questions in natural language, exploring charts,
forecasting trends, finding anomalies, searching supporting documents, and
downloading reports.

## Table of contents

- [Features](#features)
- [Architecture](#architecture)
- [Project structure](#project-structure)
- [Requirements](#requirements)
- [Run locally on Windows](#run-locally-on-windows)
- [Run with Docker Compose](#run-with-docker-compose)
- [Configuration](#configuration)
- [API reference](#api-reference)
- [Deploy to Render and Vercel](#deploy-to-render-and-vercel)
- [Testing and CI](#testing-and-ci)
- [Limits and behavior](#limits-and-behavior)
- [Troubleshooting](#troubleshooting)

## Features

### Accounts and private workspaces

- Register and sign in with email and password.
- Passwords are hashed with Argon2; API access uses bearer JWTs that expire
  after 45 minutes.
- Dataset, chat, document, and report endpoints require authentication and
  enforce account ownership.
- Dataset metadata, versions, chat sessions, documents, and reports are stored
  in the database. Uploaded dataset and report files live under `DATA_ROOT`.

### Dataset analysis

- Upload CSV, Excel (`.xlsx`), or JSON datasets.
- Review a dataset profile, column types, sample rows, missing values,
  duplicates, category breakdowns, numeric totals, and estimated revenue when
  recognizable quantity and price fields are present.
- Create cleaned dataset versions by dropping rows with missing values, filling
  numeric/categorical values, using a custom fill value, and/or removing
  duplicates. The original upload remains available.
- Choose category and metric fields for visualizations. The app recommends a
  line chart for time series, a pie chart for a small eligible category set, or
  a bar chart for comparisons.
- The dashboard uses Plotly.js for interactive charts, TanStack Table for
  tables, React Markdown for AI answers, and Lucide icons.

### AI Analyst

- Ask natural-language questions about the selected dataset.
- When `GROQ_API_KEY` is configured, a LangGraph workflow asks the Groq model to
  generate a query, executes it against the uploaded data, and asks the model
  to explain the returned evidence.
- Answers include a summary, up to 10 preview rows, a suggested chart when
  available, insights, and the query/full result details.
- Chat history is saved per user and dataset.

### Documents, predictions, anomalies, and reports

- Upload text, Markdown, or text-based PDF documents for retrieval-augmented
  question answering with citations.
- Document chunks are indexed in persistent ChromaDB storage. Development can
  fall back to local TF-IDF retrieval if ChromaDB is unavailable; production
  requires ChromaDB.
- Forecast numeric values over time using a linear trend, with chronological
  holdout MAE and RMSE metrics.
- Detect unusual numeric rows with Isolation Forest.
- Generate and download PDF, Excel (`.xlsx`), or CSV reports.

## Architecture

```text
Browser (React + Vite)
  ├─ Local development: Vite proxies /api to FastAPI
  └─ Production: VITE_API_BASE_URL points to the public API origin
                         │
                         ▼
FastAPI backend
  ├─ SQLAlchemy ── SQLite locally / PostgreSQL in Docker and Render
  ├─ DATA_ROOT ─── uploaded datasets, ChromaDB data, generated reports
  ├─ Pandas ────── profiling, cleaning, statistics, chart preparation
  ├─ DuckDB ────── bounded read-only SQL over an in-memory dataset
  ├─ LangGraph + Groq ── AI analysis and document-grounded answers
  └─ scikit-learn ── forecasting and anomaly detection
```

The browser does not connect directly to the database. It calls the FastAPI
service using JSON, multipart uploads, and bearer tokens. SQLAlchemy stores
durable metadata; Pandas DataFrames are an in-process cache and are reloaded
from the stored dataset file when needed.

## Project structure

```text
backend/
  main.py                 FastAPI routes, request validation, chat/report flows
  auth.py                 Password hashing, JWT creation and verification
  database.py             SQLAlchemy engine and session configuration
  models.py               User, dataset, version, chat, document, report models
  storage.py              Dataset and report file persistence under DATA_ROOT
  analytics.py            Loading, profiling, visualization data, DuckDB SQL
  advanced.py             Forecasting, anomaly detection, document extraction
  charts.py               Matplotlib/Seaborn PNG chart endpoint
  workflows.py            LangGraph chat and document retrieval workflows
  vector_store.py         ChromaDB persistence and local retrieval fallback
  test_*.py               Backend regression tests
  Dockerfile              Production API container
  requirements.txt        Python dependencies
frontend/
  src/main.jsx            React application and API interactions
  src/index.css           UI styles, responsive layout, and animations
  index.html              Vite HTML entry
  vite.config.js          Vite configuration and local API proxy
  .env.production         Production API origin for Vite builds
  vercel.json             SPA route fallback for Vercel
  Dockerfile              Vite build and Nginx static server
  nginx.conf              Static app fallback and Docker API proxy
docker-compose.yml        Local PostgreSQL, API, and frontend services
render.yaml               Render PostgreSQL, API, persistent disk, static site
```

## Requirements

- Python 3.11
- Node.js 20 or newer and npm
- Docker Desktop only if using Docker Compose
- A Groq API key only for AI chat and document answers

## Run locally on Windows

### 1. Configure the backend

In PowerShell:

```powershell
cd backend
Copy-Item .env.example .env
py -3.11 -m venv .venv
.\.venv\Scripts\Activate.ps1
python -m pip install -r requirements.txt
```

Edit `backend\.env`:

- Set `JWT_SECRET` to a long, unique random value.
- Set `GROQ_API_KEY` to enable AI chat and document Q&A. The rest of the app can
  run without it.
- SQLite and `backend\data` are suitable for local development.

Start the API:

```powershell
uvicorn main:app --reload
```

The API listens at `http://127.0.0.1:8000`. FastAPI's interactive API
documentation is at `http://127.0.0.1:8000/docs`.

### 2. Start the frontend

In a second PowerShell window:

```powershell
cd frontend
npm ci
npm run dev
```

Open `http://127.0.0.1:5173`, create an account, and upload a dataset. Vite
forwards local `/api` requests to `http://127.0.0.1:8000`.

## Run with Docker Compose

From the repository root:

```powershell
Copy-Item .env.example .env
```

Replace `POSTGRES_PASSWORD` and `JWT_SECRET` in `.env` with separate,
long random values. Optionally add `GROQ_API_KEY`, then run:

```powershell
docker compose up --build
```

Open `http://localhost:5173`. Compose starts PostgreSQL 16, the FastAPI
container, and the React app served by Nginx. Named volumes persist the
PostgreSQL database and `/data` files across container restarts. Stop the
services with `Ctrl+C`, or run `docker compose down` (this keeps named volumes).

## Configuration

Backend settings are read from environment variables. For local development,
`backend/.env.example` is the template; Docker Compose uses the root
`.env.example`. Production secrets belong in the hosting provider's environment
settings, never in source control.

| Variable | Purpose | Default / requirement |
| --- | --- | --- |
| `APP_ENV` | Runtime mode | `development`; use `production` when deployed |
| `DATABASE_URL` | SQLAlchemy database connection | SQLite under `backend/` if unset; Render/Compose use PostgreSQL |
| `DATA_ROOT` | Root for uploaded files, reports, and ChromaDB data | `backend/data`; set to a persistent mounted path in production |
| `JWT_SECRET` | Signs and verifies access tokens | Development fallback only; required in production |
| `GROQ_API_KEY` | Enables AI-generated analysis and document answers | Optional for non-AI features |
| `GROQ_MODEL` | Groq model identifier | `openai/gpt-oss-120b` |
| `CORS_ORIGINS` | Comma-separated allowed browser origins | Local Vite origins in development; set exact HTTPS frontend origins in production |
| `POSTGRES_PASSWORD` | Docker Compose PostgreSQL password | Required by root `.env.example` when using Compose |
| `VITE_API_BASE_URL` | Frontend's public API origin, compiled at build time | Empty for local Vite proxy; `frontend/.env.production` sets the deployed Render API |

### Local backend `.env` example

Create `backend/.env` from `backend/.env.example`. Replace the JWT placeholder
with a long random value; only add a new Groq key if you want AI features:

```dotenv
APP_ENV=development
DATABASE_URL=sqlite:///./datamind.db
DATA_ROOT=./data
JWT_SECRET=replace_with_a_long_unique_random_secret
GROQ_API_KEY=replace_with_your_new_groq_key
GROQ_MODEL=openai/gpt-oss-120b
CORS_ORIGINS=http://127.0.0.1:5173,http://localhost:5173
```

### Render backend environment

For a manual Render service, use the following shape and replace every example
value. For the repository's `render.yaml` Blueprint, `APP_ENV`, `DATABASE_URL`,
`JWT_SECRET`, `DATA_ROOT`, and the configured Render frontend `CORS_ORIGINS`
are provided by the Blueprint; optionally set `GROQ_API_KEY` in the Render
dashboard. Change `CORS_ORIGINS` in the Blueprint if the frontend uses a
different or additional domain.

```dotenv
APP_ENV=production
DATABASE_URL=postgresql://DB_USER:DB_PASSWORD@DB_HOST:5432/DB_NAME
JWT_SECRET=replace_with_a_long_unique_random_secret
GROQ_API_KEY=replace_with_your_new_groq_key
GROQ_MODEL=openai/gpt-oss-120b
DATA_ROOT=/data
CORS_ORIGINS=https://your-frontend.vercel.app
```

Use the exact frontend origin (scheme and host only, no path or trailing API
route) in `CORS_ORIGINS`. If deploying the frontend on Render instead, use its
HTTPS site origin. Never commit real database credentials, JWT secrets, or
Groq keys.

The names in some generic FastAPI deployment examples differ from this app.
This project reads `JWT_SECRET` and `APP_ENV`; it does not read `SECRET_KEY` or
`ENVIRONMENT`. The signing algorithm is currently fixed to `HS256`, and access
tokens currently expire after 45 minutes; `ALGORITHM` and
`ACCESS_TOKEN_EXPIRE_MINUTES` are not configurable environment variables.
`PYTHONUNBUFFERED=1` is already set in `backend/Dockerfile`.
The container listens on the platform-provided `PORT` (and falls back to
`8000` for local Docker use).

`DATABASE_URL` accepts PostgreSQL URLs beginning with `postgres://` or
`postgresql://`; the backend uses the Psycopg 3 SQLAlchemy driver.

When `APP_ENV=production`, the backend refuses to start without a configured
JWT secret or if ChromaDB cannot be imported. ChromaDB data and uploaded files
must share a persistent `DATA_ROOT`.

## API reference

All `/api/...` endpoints below are the canonical routes. Except for health,
registration, and login, routes require an `Authorization: Bearer <token>`
header. Request validation errors return HTTP 422; missing or invalid
credentials return HTTP 401.

| Method | Route | Purpose |
| --- | --- | --- |
| `GET` | `/` | API information and links to health check and interactive docs |
| `GET` | `/api/health` | Readiness check; verifies database connectivity and reports whether Groq is configured |
| `POST` | `/api/auth/register` | Create an account and return a bearer token |
| `POST` | `/api/auth/login` | Sign in and return a bearer token |
| `GET` | `/api/auth/me` | Return the current account |
| `POST` | `/api/datasets` (also `/api/datasets/upload`) | Upload CSV, XLSX, or JSON file |
| `GET` | `/api/datasets` | List the signed-in user's datasets |
| `GET` | `/api/datasets/latest` | Return the most recently updated dataset |
| `GET` | `/api/datasets/{dataset_id}/preview` | Return dataset metadata and up to 100 preview rows |
| `POST` | `/api/datasets/{dataset_id}/visualization` | Return category/metric options and aggregated chart rows |
| `POST` | `/api/datasets/{dataset_id}/clean` | Apply cleaning actions and create a new dataset version |
| `GET` | `/api/datasets/{dataset_id}/versions` | List version numbers and cleaning logs |
| `POST` | `/api/analysis/eda` | Return a dataset profile |
| `POST` | `/api/chat` | Ask a natural-language question about a dataset |
| `GET` | `/api/history?dataset_id={id}` | Return saved chat sessions, optionally for one dataset |
| `POST` | `/api/visualizations` | Render a PNG chart from supplied rows |
| `POST` | `/api/charts` | Alias for the PNG chart endpoint |
| `POST` | `/api/predictions` | Forecast a numeric target over a date column |
| `POST` | `/api/anomalies` | Find anomalous numeric rows |
| `POST` | `/api/documents/{dataset_id}` | Upload a text, Markdown, or PDF source document |
| `POST` | `/api/rag` | Ask a question against uploaded documents and return source citations |
| `POST` | `/api/reports` | Generate a PDF, XLSX, or CSV report |
| `GET` | `/api/reports` | List the signed-in user's reports |
| `GET` | `/api/reports/{report_id}/download` | Download a report owned by the signed-in user |

FastAPI also exposes `/openapi.json` and `/redoc`. Some routes retain
non-`/api` aliases for compatibility.

### Example requests

Register:

```json
{
  "name": "Example User",
  "email": "user@example.com",
  "password": "a-long-unique-password"
}
```

Ask a question (include the bearer token in the request header):

```json
{
  "dataset_id": "your-dataset-id",
  "question": "Which category has the highest revenue?"
}
```

The chat response includes `answer`, `sql`, `rows`, `summary`, `table`, `chart`,
`insights`, `dataset_name`, and `session_id`. Table preview rows are capped at
10; full query results in the response are capped at 200 rows.

Example response shape:

```json
{
  "answer": "Category A has the highest total.",
  "sql": "SELECT category, SUM(value) AS total FROM data GROUP BY category",
  "rows": [
    { "category": "A", "total": 10 },
    { "category": "B", "total": 5 }
  ],
  "summary": { "total_rows": 2, "average_value": 7.5 },
  "table": {
    "columns": ["category", "total"],
    "rows": [["A", 10], ["B", 5]],
    "total_rows": 2
  },
  "chart": {
    "type": "bar",
    "x": ["A", "B"],
    "y": [10, 5],
    "x_label": "category",
    "y_label": "total"
  },
  "insights": [],
  "dataset_name": "example.csv",
  "session_id": "session-id"
}
```

## Deploy to Render and Vercel

### Render API

1. Deploy the repository's `render.yaml` Blueprint. It defines a managed
   PostgreSQL database, a Docker-based FastAPI service, a persistent disk at
   `/data`, and an optional Render static frontend.
2. Keep the generated `JWT_SECRET`. Set `GROQ_API_KEY` if AI features are
   needed.
3. The Blueprint allows `https://datamind-ai-ready.onrender.com` by default.
   If you use a custom domain or Vercel, change `CORS_ORIGINS` to the exact
   HTTPS frontend origin(s), comma-separated. Arbitrary `*.vercel.app` origins
   are not allowed.
4. Keep persistent storage enabled. The database stores metadata; the mounted
   disk stores uploads, reports, and ChromaDB data.

### Vercel frontend

1. Import the repository in Vercel and set **Root Directory** to `frontend`.
   Vercel detects Vite, runs `npm run build`, and publishes `dist`.
2. `frontend/.env.production` sets
   `VITE_API_BASE_URL=https://datamind-ai-3w5x.onrender.com`. If you change API
   services, update that value or set `VITE_API_BASE_URL` in Vercel to the new
   public API origin (do not append `/api`).
3. If a Vercel environment variable is already set, update it too; environment
   variables supplied by Vercel override the file. Redeploy after changing it.
4. For Preview deployments, add the exact preview origin to Render's
   `CORS_ORIGINS` before testing API calls from that preview.

`frontend/vercel.json` sends client-side routes back to `index.html`. The
Render Blueprint also sets `VITE_API_BASE_URL` for its static site. Include
each deployed frontend's HTTPS origin in the API's `CORS_ORIGINS`.

## Testing and CI

Run backend tests:

```powershell
cd backend
.\.venv\Scripts\python.exe -m pytest -q
```

Build the frontend:

```powershell
cd frontend
npm ci
npm run build
```

GitHub Actions runs the backend test suite and frontend production build on
pushes and pull requests. The frontend currently has a production build check
but no separate automated unit-test script.

## Limits and behavior

- Dataset uploads are limited to 10 MB, 200,000 rows, and 100 columns.
- Supported dataset formats are CSV, XLSX, and JSON.
- AI questions must be 3–500 characters. AI features require a working Groq
  key and network access to the provider.
- Generated SQL is restricted to one `SELECT` statement against an isolated
  in-memory DuckDB table. DuckDB external file/network access is disabled,
  queries are interrupted after 5 seconds, memory is capped at 512 MB, and at
  most 200 result rows are returned.
- Document uploads are limited to 10 MB. Supported formats are TXT, Markdown,
  and text-based PDF; extracted text is limited to 500,000 characters.
  Image-only PDFs need OCR before upload.
- Forecasting needs at least 6 valid, unique date/numeric pairs and supports a
  1–90 step horizon. It uses a linear trend; forecasts are estimates, not
  guarantees.
- Anomaly detection needs at least 20 complete numeric rows. It uses
  Isolation Forest, accepts up to 20 selected numeric columns and contamination
  values greater than 0 and at most 0.2, and returns at most 200 flagged rows.
- Pie charts need non-negative values and support at most 20 categories.
- Generated reports and user data persist only when the configured database
  and `DATA_ROOT` are backed by durable storage.

## Troubleshooting

### Frontend says it cannot reach the server

- Locally, confirm FastAPI is running on port 8000 and Vite on port 5173.
- In Vercel, verify `VITE_API_BASE_URL` is the Render API origin (with
  `https://`, without `/api`) and redeploy the frontend.
- Check that the frontend's exact HTTPS origin appears in Render's
  `CORS_ORIGINS`.

### AI chat or document answers are unavailable

Set `GROQ_API_KEY` in the backend environment and restart/redeploy the API.
Uploads, charts, cleaning, reports, and other non-AI features do not require a
Groq key. If AI requests report that Groq rejected the key, replace the
backend's value with a valid, active API key in the hosting provider's
environment settings and redeploy; a placeholder or revoked key will not work.

### Render health check fails

`/api/health` checks database connectivity. Confirm the Render PostgreSQL
service is available and the API's `DATABASE_URL` references it. A 503 from
this route means the backend cannot reach its database.

### Documents fail in production

Production requires ChromaDB to import successfully. Check the API build and
startup logs, and ensure the `/data` disk is mounted and writable.

### Uploaded files disappear after a restart

The service is using ephemeral storage or `DATA_ROOT` does not point to the
persistent disk. For Render, keep the disk mounted at `/data`; for Docker
Compose, keep the `datamind_files` volume.
