# VIGIL

VIGIL is a local-first, AI-powered surveillance stack that turns ordinary camera
feeds into real-time safety alerts. It runs four detectors — **violence**,
**crash**, **people counting**, and **fire** — over live or recorded video,
captures incident evidence, and surfaces everything through an operator web UI.

- **Backend** — Flask app at `backend/app.py` with a model registry that drives
  all detectors through one inference path.
- **Frontend** — React/Vite single-page app in `frontend/`, including a live
  webcam detection demo and multi-language (i18n) UI.
- **Media pipeline** — FFmpeg-managed sources with HLS playback, bundled demo
  videos, and stored incident evidence artifacts.
- **Persistence** — SQLAlchemy models with **Alembic** migrations (SQLite for
  demos, PostgreSQL for customer/production).
- **Deployment** — Dockerized backend + frontend with `docker compose`, plus an
  AWS ECS task-definition example and an image-push helper.

## Getting the code (Git LFS)

Model weights and demo media are stored with **Git LFS**, so install it once and
**clone** the repo (don't use GitHub's "Download ZIP" — that yields LFS pointer
files, not the real weights/videos):

```bash
git lfs install
git clone https://github.com/AAA2026/VIGIL.git
# already cloned without LFS? fetch the binaries:
git lfs pull
```

## Quick start with Docker

The fastest way to run the full stack end-to-end:

```bash
cp .env.example .env          # fill in AUTH_SECRET_KEY, DB settings, etc.
docker compose up --build
```

- Frontend: http://localhost:3000
- Backend API: http://127.0.0.1:5000

## Run from source

### Backend

```bash
pip install -r requirements.txt
alembic upgrade head           # bring the database to the current schema
python -m backend.app
```

### Frontend

```bash
cd frontend
npm install
npm run dev
```

Default demo/dev SQLite database: `runtime/vigil.db`.

## Run modes

- **`demo_local`** — demo toggles enabled; may generate a temporary `AUTH_SECRET_KEY`.
- **`customer_local`** — demo toggles disabled; requires a real `AUTH_SECRET_KEY`
  (≥16 non-placeholder characters) and a PostgreSQL `DATABASE_URL`; refuses
  ephemeral auth secrets.
- **`pi_lite`** — non-demo, lightweight control-plane profile for local or
  edge-style runs; SQLite by default, simulator disabled unless enabled.

### Windows fast start (PowerShell)

```powershell
.\start-vigil.ps1 -Mode demo_local
```

For a customer-style local run with PostgreSQL:

```powershell
$env:AUTH_SECRET_KEY = python -c "import secrets; print(secrets.token_hex(32))"
$env:DATABASE_URL = "postgresql://<db_user>:<db_password>@127.0.0.1:5432/vigil"
.\start-vigil.ps1 -Mode customer_local -SyncDefaultUsers
```

`-SyncDefaultUsers` installs the supported local pilot accounts:

- `admin@vigil.com` / `admin123`
- `officer@vigil.com` / `officer123`
- `security@vigil.com` / `security123`

## Detectors

| Detector       | Model            | Purpose                                  |
| -------------- | ---------------- | ---------------------------------------- |
| `violence`     | sequence model   | Detect violent activity in a clip        |
| `crash`        | sequence model   | Detect vehicle/impact crashes            |
| `people_count` | YOLOv8           | Count people in frame                    |
| `fire`         | YOLOv8           | Detect fire/smoke                        |

All four are loaded and orchestrated through `backend/ai/model_registry_service.py`.
The shipped model weights **are committed** (see `.gitignore` allowlist), so a
fresh clone runs out-of-the-box with no extra download step.

> **Crash detector caveat.** The current crash model is miscalibrated (it scores
> some violence footage higher than real crashes), so it is **hard gated**: a
> crash incident is only raised on a crash-profile camera, when the violence
> model did not fire on the same clip, and crash confidence clears
> `CRASH_HEADLINE_MIN_CONFIDENCE`. The orchestrator also emits a single incident
> per clip (`SINGLE_INCIDENT_PER_CLIP`), so a violence clip never also files a
> phantom crash. Tune/disable via the env vars in `.env.example`; retraining the
> crash model is the real fix.

### Model weights

These artifacts are **committed to the repo**, so cloning/downloading `main` is
enough to run the full stack — no separate weight download:

```
backend/models/Violence.pt
backend/models/Violence_config.json
backend/models/yolov8n.pt
backend/models/fire_detector_yolo.pt
backend/ai/crash_detector/mobilenetv2_lstm_finetuned.pt
```

The backend image bakes them in and **fails the build** if any are missing
(`--build-arg REQUIRE_MODELS=0` to skip when mounting from EFS instead). If you
swap in your own weights, keep the same paths. `customer_local` refuses to boot
if an **enabled** detector's artifact cannot load, so problems fail fast and loud.

## Database migrations

Schema changes are managed with Alembic:

```bash
alembic upgrade head      # apply all migrations
alembic revision -m "..." # create a new migration
```

## AWS deployment

`aws/ecs-task-definition.example.json` and `scripts/aws-push-images.sh` provide a
starting point for deploying the backend and frontend images to AWS ECS. Copy the
example task definition, fill in your account ID, region, and image URIs, then push
images with the helper script.

### ⚠️ Single-instance constraint (run exactly one backend task)

The backend keeps several pieces of state **in-process**, so it must run as a
**single instance** — set the ECS service **desired count to 1 with no
autoscaling**, and keep gunicorn at `--workers 1` (scale with `--threads`, not
`--workers`). Running two or more tasks/workers breaks:

- **Login + demo-booking rate limiting** (`backend/utils/rate_limit.py`) — each
  process has its own counters, so limits multiply per task.
- **Detection smoothing** (`backend/utils/smoothing.py`) — per-camera rolling
  windows are process-local.
- **Realtime fan-out** — SocketIO uses `async_mode="threading"` with no message
  queue, so events emitted by one task don't reach clients on another.

To scale horizontally later, move rate-limit + smoothing state to Redis and add a
SocketIO Redis message queue; only then raise the task/worker count.

The edge config also matters for security:

- Terminate **TLS at the ALB** and add HSTS/CSP there (the SPA is served by nginx
  without those headers).
- Block public access to **`/metrics`** at the ALB/security group (it also
  requires `METRICS_TOKEN` or admin auth now — see `.env.example`).
- Set **`TRUSTED_PROXY_COUNT`** to the number of proxies in front of the backend
  (ALB → nginx → backend = `2`) so client-IP rate limiting isn't spoofable.

## Tests

```bash
python -m pytest                 # backend test suite
cd frontend && npm run test      # frontend tests
```

## Repository layout

```
backend/      Flask app, AI detectors, services, API routes
frontend/     React/Vite SPA (operator UI + live demo)
alembic/      database migrations
aws/          deployment examples
scripts/      bootstrap, runtime, benchmarking, and ops helpers
tests/        backend test suite
```
