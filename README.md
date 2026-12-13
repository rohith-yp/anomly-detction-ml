# VIGIL — AI Surveillance & Incident Monitoring Platform

VIGIL is a local-first, AI-powered surveillance platform that monitors live and recorded camera feeds, detects safety incidents (**violence**, **vehicle crashes**, **fire/smoke**, and **people/vehicle counts**), highlights priority cameras, dispatches nearby responder units, announces alerts via browser text-to-speech (TTS), and exports structured reports.

## What is included

- **Backend (`backend/`)** — Flask + Flask-SocketIO API at `backend/app.py` with trained PyTorch and YOLOv8 detectors (`Violence.pt`, `mobilenetv2_lstm_finetuned.pt`, `fire_detector_yolo.pt`, `yolov8n.pt`) orchestrated through `backend/ai/model_registry_service.py`.
- **Frontend (`frontend/`)** — React + TypeScript + Vite Admin dashboard featuring:
  - **Live Monitor** — Single-screen split view with live camera feeds, continuous hybrid full-video + Groq vision/text incident monitoring, glowing red attention borders, automatic nearby officer dispatch, browser TTS voice alerts, and **Analyser / Report / Download** tabs (PDF, CSV, JSON, TXT).
  - **Video Analysis** — Dedicated external footage upload interface (`MP4`, `AVI`, `MOV`, `MKV`), local object-URL preview, `Violence.pt` (`MobileNetV2_BiLSTM_Attn`) target specification, segment timeline, and human-in-the-loop administrator approval workflow (frontend module ready for backend upload-job integration).
  - **Cameras** — Camera catalog, stream binding, and per-camera detection profile configuration (`violence`, `crash`, `fire`, `all`).
- **Media pipeline** — FFmpeg-managed sources, bundled demo videos, and evidence storage.
- **Persistence** — SQLAlchemy models with **Alembic** migrations (`runtime/vigil.db` SQLite for local/demo runs, PostgreSQL for production).

---

## Prerequisites & Required Versions

Install these tools before setting up the project:

| Tool | Required Version | Notes |
| --- | --- | --- |
| **Python** | **3.11.x (recommended `3.11.9`)** | Supports `3.10–3.12`. **Do NOT use Python 3.13 or 3.14** — pinned packages (`torch==2.3.1`, `numpy==1.26.4`, `decord==0.6.0`) do not have compatible wheels for 3.13/3.14. |
| **Node.js & npm** | **Node 20+ (tested on `v24.18.0` / `npm 11.16.0`)** | On Windows PowerShell with `RemoteSigned` policy, use `npm.cmd` (or the provided PowerShell scripts, which call `npm.cmd` automatically). |
| **FFmpeg** | **Any recent build on `PATH`** | Verified with FFmpeg 9.0 (`ffmpeg -version`). |
| **Git LFS** | **Latest** | Required so model weights (`.pt`) and demo videos (`.mp4`) download instead of pointer files. |

---

## Step 1 — Clone the Repository (with Git LFS)

```powershell
git lfs install
git clone https://github.com/rohith-yp/anomly-detction-ml.git
cd anomly-detction-ml
git lfs pull
```

> Do not use GitHub's "Download ZIP" button — ZIP archives omit Git LFS model weights and demo videos.

---

## Step 2 — Create a Python 3.11 Virtual Environment

Create `.venv` explicitly with **Python 3.11** (critical if Python 3.13/3.14 is your system default):

```powershell
py -3.11 -m venv .venv
.\.venv\Scripts\Activate.ps1
python --version   # should print Python 3.11.x
```

*(macOS / Linux: `python3.11 -m venv .venv && source .venv/bin/activate`)*

---

## Step 3 — Configure Your Groq API Key

Create `frontend/.env.local` from the example template and add your Groq API key (`gsk_...`):

```powershell
Copy-Item frontend\.env.example frontend\.env.local
```

Open `frontend/.env.local` and set:

```env
VITE_GROQ_API_KEY=gsk_your_actual_groq_api_key_here
VITE_API_BASE_URL=
```

> Keep `VITE_API_BASE_URL=` blank so requests go same-origin with zero CORS errors (both on the combined `http://127.0.0.1:5000` server and via the Vite dev proxy on `http://localhost:3000`). `frontend/.env.local` is listed in `.gitignore` and is never committed. Once you place your key in `frontend/.env.local`, the web app picks it up automatically on startup with no UI key-entry step needed.

---

## Step 4 — Run the Application

### Option A: One-Command Windows Start (Recommended)

From the repository root:

```powershell
.\start-vigil.ps1 -Mode demo_local
```

This automatically:
1. Installs backend dependencies into `.venv` (`pip install -r requirements.txt`)
2. Installs frontend dependencies (`npm.cmd install` in `frontend/`) and builds `frontend/dist` (`npm.cmd run build`)
3. Runs preflight checks (`python -m scripts.preflight run --mode demo_local`)
4. Runs Alembic database migrations (`alembic upgrade head`)
5. Seeds the demo Admin account
6. Starts the combined server (`http://127.0.0.1:5000`) and the Vite dev server (`http://localhost:3000`)

On subsequent runs (after dependencies and migrations are already installed), start faster with:

```powershell
.\start-vigil.ps1 -Mode demo_local -SkipBootstrap
```

### Option B: Single-Command / One-Link Server (`http://127.0.0.1:5000` — Zero CORS)

**First-time setup:**

```powershell
.\.venv\Scripts\python.exe -m pip install -r requirements.txt
.\.venv\Scripts\python.exe -m alembic upgrade head
.\.venv\Scripts\python.exe -m scripts.demo_data --mode demo_local seed
cd frontend
npm.cmd install
npm.cmd run build
cd ..
```

**Start everything in ONE terminal (`http://127.0.0.1:5000`):**

```powershell
$env:VIGIL_MODE = "demo_local"
.\.venv\Scripts\python.exe -m backend.app
```

Flask serves the built React app (`frontend/dist`) and all `/api`, `/auth`, `/videos`, and `/socket.io` endpoints together on **`http://127.0.0.1:5000`** (one process, one link, zero CORS).

*(For frontend hot-reload during UI development, open a second terminal in `frontend/` and run `npm.cmd run dev` — Vite proxies everything same-origin on `http://localhost:3000`.)*

---

## Step 5 — Open & Sign In

- **Single-Link Combined App:** http://127.0.0.1:5000 *(or `http://localhost:3000` when running `npm.cmd run dev`)*
- **Backend Health Check:** http://127.0.0.1:5000/api/health
- **Demo Admin Login:** `admin@vigil.com` / `admin123`

---

## Run Modes

- **`demo_local`** — Local SQLite database (`runtime/vigil.db`), bundled camera demo feeds enabled, temporary `AUTH_SECRET_KEY` generated if omitted, seeds `admin@vigil.com` (`admin123`).
- **`customer_local`** — Production-style profile; requires a persistent `AUTH_SECRET_KEY` (≥16 non-placeholder characters) and a PostgreSQL `DATABASE_URL`.
- **`pi_lite`** — Lightweight local/edge profile using SQLite with simulator disabled by default.

For a `customer_local` run with PostgreSQL:

```powershell
$env:AUTH_SECRET_KEY = python -c "import secrets; print(secrets.token_hex(32))"
$env:DATABASE_URL = "postgresql://<db_user>:<db_password>@127.0.0.1:5432/vigil"
.\start-vigil.ps1 -Mode customer_local -SyncDefaultUsers
```

---

## Quick Start with Docker

```bash
cp .env.example .env                    # fill in AUTH_SECRET_KEY and DB settings
cp frontend/.env.example frontend/.env.local  # add VITE_GROQ_API_KEY
docker compose up --build
```

- Frontend: http://localhost:3000
- Backend API: http://127.0.0.1:5000

---

## Detectors & Model Weights

| Detector | Model | Purpose |
| --- | --- | --- |
| `violence` | `MobileNetV2_BiLSTM_Attn` (`Violence.pt`) | Detect violent activity (`16` frames @ `224×224`, threshold `0.44`) |
| `crash` | MobileNetV2-LSTM (`mobilenetv2_lstm_finetuned.pt`) | Detect vehicle/impact crashes |
| `people_count` | YOLOv8 (`yolov8n.pt`) | Count people in frame |
| `fire` | YOLOv8 (`fire_detector_yolo.pt`) | Detect fire/smoke |

Shipped weights are tracked via Git LFS:

```
backend/models/Violence.pt
backend/models/Violence_config.json
backend/models/yolov8n.pt
backend/models/fire_detector_yolo.pt
backend/ai/crash_detector/mobilenetv2_lstm_finetuned.pt
```

> **Crash detector caveat.** The current crash model can score some violence clips high, so crash incidents are gated in `backend/config.py` (`SINGLE_INCIDENT_PER_CLIP`, `CRASH_GATE_REQUIRE_PROFILE`, `CRASH_HEADLINE_MIN_CONFIDENCE`).

---

## Tests & Verification

```powershell
# Backend tests (75 tests)
.\.venv\Scripts\python.exe -m pytest

# Frontend typecheck, tests, and build
cd frontend
npm.cmd run typecheck
.\node_modules\.bin\vitest.cmd run src/components/video-analysis/VideoAnalysisPage.test.tsx src/utils/groqReporter.test.ts
npm.cmd run build
```

---

## AWS / Production Deployment Notes

- `aws/ecs-task-definition.example.json` and `scripts/aws-push-images.sh` provide ECS deployment starting points.
- **Single-instance constraint:** Run exactly one backend task (`desired count = 1`, `gunicorn --workers 1`) because rate-limiting, detection smoothing, and SocketIO (`async_mode="threading"`) state are process-local.
- Terminate TLS at the ALB, protect `/metrics` with `METRICS_TOKEN` or admin auth, and set `TRUSTED_PROXY_COUNT` appropriately.

---

## Repository Layout

```
backend/      Flask app, AI detectors, services, API routes
frontend/     React/TypeScript/Vite Admin UI (Live Monitor, Video Analysis, Cameras)
alembic/      Database migrations
aws/          ECS deployment examples
scripts/      Bootstrap, preflight, runtime, and ops helpers
tests/        Backend pytest suite
```
