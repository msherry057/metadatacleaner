# MetadataRemoverLab

MetadataRemoverLab is a privacy-focused Metadata Intelligence, Cleaning, Comparison, Provenance, Digital Forensics, and Reporting platform supporting **Images** (JPEG, PNG, TIFF, WebP, HEIC/HEIF), **PDF** documents, and **Word (`.docx`)** packages.

---

## Architecture Overview

- **Backend (`backend/`)**: Python 3.12+ / FastAPI service using ExifTool (`image`), `pikepdf` (`PDF`), bounded `zipfile` + `defusedxml` (`DOCX`), `c2pa-python` (`C2PA provenance`), and `reportlab` (`PDF/CSV/JSON reports`).
- **Frontend (`frontend/`)**: Next.js 16 (App Router, TypeScript, Tailwind CSS) single-page workspace UI (`/`, `/inspector`, `/cleaner`, `/compare`, `/provenance`, `/forensics`, `/reports`, `/settings`).

---

## Prerequisites

- **Python** 3.12+
- **Node.js** 20+ and **npm**
- **ExifTool** (required for image inspection, cleaning, comparison, and JPEG/TIFF/PNG container checks):
  1. Download the official package from [https://exiftool.org/](https://exiftool.org/).
  2. On Windows, rename `exiftool(-k).exe` to `exiftool.exe` keeping `exiftool_files` alongside it.
  3. Add it to `PATH` or set `EXIFTOOL_PATH` in `backend/.env`.

---

## Development Setup

### 1. Backend (`http://127.0.0.1:8000`)

```powershell
cd backend
python -m venv .venv
.\.venv\Scripts\python.exe -m pip install -r requirements-dev.txt
Copy-Item .env.example .env
.\.venv\Scripts\python.exe -m uvicorn app.main:app --host 127.0.0.1 --port 8000 --reload
```

In development (`ENVIRONMENT=development`):
- OpenAPI docs are enabled at `/docs`, `/redoc`, and `/openapi.json`.
- `CORS_ORIGINS` defaults to `http://localhost:3000,http://127.0.0.1:3000`.
- `TRUSTED_HOSTS` defaults to `localhost,127.0.0.1,testserver`.
- `LOG_FORMAT=auto` outputs readable text logs.

### 2. Frontend (`http://localhost:3000`)

```powershell
cd frontend
npm.cmd install
Copy-Item .env.example .env.local
npm.cmd run dev
```

---

## Production Configuration

Before running in production (`ENVIRONMENT=production`), **both `CORS_ORIGINS` and `TRUSTED_HOSTS` must be configured explicitly** (startup validation rejects missing values or `*` wildcards in production):

```env
ENVIRONMENT=production
HOST=0.0.0.0
PORT=8000
CORS_ORIGINS=https://app.example.com
TRUSTED_HOSTS=api.example.com
TRUST_PROXY_HEADERS=false
LOG_LEVEL=INFO
LOG_FORMAT=json
EXIFTOOL_PATH=/usr/bin/exiftool
```

In `ENVIRONMENT=production`:
- Interactive Swagger/ReDoc/OpenAPI schema endpoints (`/docs`, `/redoc`, `/openapi.json`) are disabled.
- `LOG_FORMAT=auto` automatically emits single-line **structured JSON logs** (`timestamp`, `level`, `logger`, `request_id`, `event`, `method`, `route`, `status_code`, `duration_ms`) and assigns/propagates `X-Request-ID` headers without logging uploaded file bytes, passwords, metadata values, or ephemeral download tokens.
- Unexpected internal exceptions return a generic HTTP `500` JSON response with `code: "INTERNAL_SERVER_ERROR"` and `request_id` while recording full sanitized diagnostics internally — no stack traces, local paths, or environment values are exposed to clients.
- On the frontend, set `NEXT_PUBLIC_API_BASE_URL` at build time (for example `https://api.example.com`). If omitted in a production build, browser requests default to `window.location.origin` (suitable when routed behind a same-origin reverse proxy). **Never place secrets in `NEXT_PUBLIC_*` variables.**

---

## Health & Readiness Endpoints

Both root paths and versioned `API_V1_PREFIX` aliases are exposed and exempted from rate limiting:

| Endpoint | Purpose | Success (`200`) | Failure (`503`) |
| --- | --- | --- | --- |
| `GET /health`<br>`GET /api/v1/health` | **Liveness probe** — non-blocking process availability check | `{"status":"ok","service":...,"version":...,"environment":...,"timestamp":...}` | — |
| `GET /ready`<br>`GET /api/v1/ready` | **Readiness probe** — checks writable temp storage, ExifTool resolution, `pikepdf`, `defusedxml`, `reportlab`, and optional C2PA config (never leaks paths or secrets) | `{"status":"ready","checks":{...},...}` | `{"status":"not_ready","checks":{...},...}` |

---

## Environment Variables

### Backend (`backend/.env`)

| Variable | Default | Notes |
| --- | --- | --- |
| `ENVIRONMENT` | `development` | `development`, `staging`, or `production` |
| `APP_NAME` | `MetadataRemoverLab API` | Service display name |
| `APP_VERSION` | `0.1.0` | Service version reported in health/readiness |
| `API_V1_PREFIX` | `/api/v1` | API v1 path prefix |
| `HOST` / `PORT` | `127.0.0.1` / `8000` | Server bind address |
| `CORS_ORIGINS` | `http://localhost:3000,http://127.0.0.1:3000` (dev) | Required in `production`; `*` is rejected |
| `TRUSTED_HOSTS` | `localhost,127.0.0.1,testserver` (dev) | Required in `production`; `*` is rejected |
| `TRUST_PROXY_HEADERS` | `false` | Set `true` only behind a trusted reverse proxy normalizing `X-Forwarded-For` |
| `LOG_LEVEL` | `INFO` | `DEBUG`, `INFO`, `WARNING`, `ERROR`, `CRITICAL` |
| `LOG_FORMAT` | `auto` | `auto` (`text` in dev, `json` in staging/prod), `json`, or `text` |
| `EXIFTOOL_PATH` | *(unset)* | Explicit path to ExifTool binary if not on `PATH` |
| `EXIFTOOL_TIMEOUT_SECONDS` | `15` | Subprocess timeout (`1`–`120` s) |
| `MAX_UPLOAD_SIZE_BYTES` | `10485760` | Single-file upload cap (`10 MB`) |
| `MAX_MULTIPART_OVERHEAD_BYTES` | `1048576` | Multipart header headroom (`1 MB`) |
| `MAX_REPORT_REQUEST_BYTES` | `16777216` | JSON report export payload limit (`16 MB`) |
| `CLEANED_DOWNLOAD_TTL_SECONDS` | `600` | Temporary download token lifetime (`10 min`) |
| `CLEANED_STORE_MAX_ITEMS` | `32` | Max ephemeral cleaned files held per worker |
| `CLEANED_STORE_MAX_BYTES` | `134217728` | Max cumulative ephemeral download store size (`128 MB`) |
| `MAX_CONCURRENT_PROCESSING` | `4` | Process-local active processing slot cap |
| `PROCESSING_ACQUIRE_TIMEOUT_SECONDS` | `0.5` | Wait timeout before HTTP `503 SERVER_BUSY` |
| `RATE_LIMIT_ENABLED` / `RATE_LIMIT_REQUESTS` / `RATE_LIMIT_WINDOW_SECONDS` | `true` / `120` / `60` | Process-local sliding-window rate limit |
| `C2PA_VERIFY_TRUST`, `C2PA_TRUST_ANCHORS_PATH`, `C2PA_ALLOW_REMOTE_MANIFEST_FETCH`, `C2PA_ALLOW_NETWORK_OCSP` | `true`, *(unset)*, `false`, `false` | C2PA provenance policy (offline by default) |
| `PDF_MAX_*`, `DOCX_MAX_*` | See `backend/.env.example` | Bounded PDF & ZIP/XML anti-DoS inspection caps |

### Frontend (`frontend/.env.local`)

| Variable | Default | Notes |
| --- | --- | --- |
| `NEXT_PUBLIC_API_BASE_URL` | `http://localhost:8000` (dev) / same-origin (prod if unset) | Public backend origin used by browser requests |
| `BACKEND_INTERNAL_URL` | `http://127.0.0.1:8000` | Server-side internal backend origin |

---

## Operational & Deployment Limitations

1. **Process-Local Rate Limiting**: `RateLimitMiddleware` tracks sliding-window IP counters in memory per Python worker process. Multi-worker (`--workers N`) or multi-instance deployments do not share counters; enforce global rate limits at your reverse proxy or API gateway (e.g., Nginx/Envoy/Cloudflare).
2. **Process-Local Concurrency Guard**: `ProcessingConcurrencyLimiter` bounds active CPU/ExifTool tasks per worker event loop (`MAX_CONCURRENT_PROCESSING`). Total concurrency across `N` workers scales by `N × MAX_CONCURRENT_PROCESSING`.
3. **Ephemeral In-Memory Temporary Download Storage**: Cleaned outputs for `GET /api/v1/clean/download/{token}` are stored in process-local memory bounded by TTL, item count, and byte limits. Tokens are lost on worker restart and cannot be retrieved across different worker processes unless sticky routing or a shared encrypted object store is introduced.

---

## Docker & Container Deployment Preparation

### Prerequisites

- **Docker Engine** 24+ and **Docker Compose v2** (`docker compose`)

### Build Images Individually

```bash
# Backend (FastAPI + ExifTool + pikepdf + defusedxml + c2pa-python + reportlab)
docker build -t metadataremoverlab-backend ./backend

# Frontend (Next.js standalone bundle; set public backend URL at build time)
docker build \
  --build-arg NEXT_PUBLIC_API_BASE_URL=http://localhost:8000 \
  -t metadataremoverlab-frontend ./frontend
```

### Start & Stop Local Production-Like Stack (Docker Compose)

`compose.yaml` starts hardened, non-root `backend` (`python:3.12-slim-bookworm`, single worker) and `frontend` (`node:22-alpine`, Next.js standalone) containers with read-only root filesystems, bounded `/tmp` `tmpfs` mounts, `cap_drop: [ALL]`, and `no-new-privileges`:

```bash
# Build and start containers in the background
docker compose up --build -d

# View structured logs
docker compose logs -f

# Stop and remove containers
docker compose down
```

### Production Environment Variables with Docker Compose

Before exposing behind TLS / a reverse proxy (never use default localhost origins in public production):

```bash
# Example inline or shell-exported production overrides (do NOT bake secrets into images)
export NEXT_PUBLIC_API_BASE_URL=https://api.example.com
export CORS_ORIGINS=https://app.example.com
export TRUSTED_HOSTS=api.example.com,backend
export TRUST_PROXY_HEADERS=true
export LOG_LEVEL=INFO
export LOG_FORMAT=json

docker compose build
docker compose up -d
```

- **Note on `NEXT_PUBLIC_API_BASE_URL`**: Next.js inlines `NEXT_PUBLIC_*` client variables at build time, so rebuild the frontend image whenever `NEXT_PUBLIC_API_BASE_URL` changes (or leave it empty `""` when routing frontend and `/api/v1/*` under the same HTTPS origin via reverse proxy).
- **Secrets**: Never copy `.env` or `.env.local` files into Docker images (excluded by `.dockerignore` and `backend/.dockerignore` / `frontend/.dockerignore`). Inject environment values at container runtime only.

### Accessing Services & Verifying Health / Readiness

- **Frontend UI**: `http://127.0.0.1:3000`
- **Backend Liveness**: `curl http://127.0.0.1:8000/health` and `curl http://127.0.0.1:8000/api/v1/health`
- **Backend Readiness**: `curl http://127.0.0.1:8000/ready` and `curl http://127.0.0.1:8000/api/v1/ready` (`200` when `temp_storage`, `exiftool`, `pdf_engine`, `docx_engine`, `report_engine`, and `c2pa_engine` are ready; `503` otherwise)

---

## Verification Commands

```powershell
# Backend tests
cd backend
.\.venv\Scripts\python.exe -m pytest tests

# Frontend checks
cd frontend
npx.cmd tsc --noEmit
npm.cmd run lint
npm.cmd run build
```
