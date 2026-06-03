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
Model weights (`*.pt`, `*.pth`, …) are **not** committed — see `.gitignore` and the
deployment docs for where weights are sourced.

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
