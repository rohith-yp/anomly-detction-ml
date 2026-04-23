# VIGIL Deployment Guide

This guide reflects the active pilot-ready local deployment layout in this repo.

## Prerequisites

Install these first:

1. Python 3.10+
2. Node.js 18+ with npm
3. FFmpeg on `PATH`
4. PostgreSQL if you plan to use `customer_local`
5. The local model artifacts expected by `backend/config.py`

## Active Layout

- Backend: `backend/`
- Frontend: `frontend/`
- Runtime SQLite fallback: `runtime/vigil.db`
- Runtime media: `backend/media/`
- Runtime reports: `backend/reports/`
- Historical non-runtime artifacts: `docs/archive/`

## Supported Modes

- `demo_local`
  Uses the local SQLite fallback at `runtime/vigil.db` when `DATABASE_URL` is unset and may generate a temporary `AUTH_SECRET_KEY`.
- `customer_local`
  Requires a real `AUTH_SECRET_KEY` and a PostgreSQL `DATABASE_URL`.
- `pi_lite`
  Requires a real `AUTH_SECRET_KEY`, defaults to SQLite when `DATABASE_URL` is unset, and keeps the simulator disabled unless explicitly enabled.

## Recommended Start Flow

### Demo local

```powershell
.\start-vigil.ps1 -Mode demo_local
```

### Customer local

```powershell
$env:AUTH_SECRET_KEY = python -c "import secrets; print(secrets.token_hex(32))"
$env:DATABASE_URL = "postgresql://<db_user>:<db_password>@127.0.0.1:5432/vigil"
.\start-vigil.ps1 -Mode customer_local -SyncDefaultUsers
```

Replace `<db_user>` and `<db_password>` with the real PostgreSQL credentials configured on the target machine.
Do not keep the angle brackets in the final value. If the password contains reserved URL characters such as `#`, encode them, for example `Balo248#` becomes `Balo248%23`.
On a fresh database, `-SyncDefaultUsers` installs the supported local pilot accounts without reopening public signup:

- `admin@vigil.com` / `admin123`
- `officer@vigil.com` / `officer123`
- `security@vigil.com` / `security123`

If you prefer a custom strong admin instead, use `-AdminEmail/-AdminPassword/-AdminName`.

### Pi-lite

```powershell
$env:AUTH_SECRET_KEY = python -c "import secrets; print(secrets.token_hex(32))"
.\start-vigil.ps1 -Mode pi_lite
```

The launcher runs bootstrap, migrations, preflight, optional demo seeding, then opens backend and frontend windows.

## Manual Start Flow

### 1. Bootstrap once

```powershell
.\scripts\bootstrap.ps1 -Mode demo_local
```

### 2. Start backend

```powershell
python -m backend.app
```

### 3. Start frontend

```powershell
cd frontend
$env:VITE_API_URL = "http://127.0.0.1:5000"
npm run dev
```

### 4. Open the app

- Frontend: `http://localhost:3000`
- Backend health: `http://127.0.0.1:5000/api/system/health`

## Storage Notes

- Incidents, users, models, cameras, sources, health snapshots, and demo requests are persisted in the database.
- Media artifacts are stored under `backend/media/`.
- Generated reports are written under `backend/reports/`.
- `demo_local` seeds the supported default users automatically.
- `customer_local` can install the same local pilot users explicitly with `start-vigil.ps1 -SyncDefaultUsers` or `python -m scripts.user_admin --mode customer_local sync-defaults`.
- `customer_local` can also bootstrap a custom strong admin with `start-vigil.ps1 -AdminEmail ...` or `python -m scripts.user_admin --mode customer_local ensure ...`.

## Troubleshooting

- If preflight fails on models, install the required artifacts at the exact paths configured in `backend/config.py`.
- If `customer_local` fails at startup, verify both `AUTH_SECRET_KEY` and `DATABASE_URL` are set before launching.
- If live playback fails, inspect `backend/media/live/<camera_id>/ffmpeg.log`.
- If the frontend cannot reach the API, confirm `VITE_API_URL` points to `http://127.0.0.1:5000`.
