# Quick Start

## 1. Pick A Mode

- `demo_local`: easiest local boot, temporary auth secret allowed
- `customer_local`: closer to a real deployment, requires a real `AUTH_SECRET_KEY` with at least 16 non-placeholder characters and a PostgreSQL `DATABASE_URL`
- `pi_lite`: non-demo lightweight local profile, requires a real `AUTH_SECRET_KEY`, uses SQLite by default, and keeps the simulator off unless explicitly enabled

## 2. Run Bootstrap

Demo mode:

```powershell
.\scripts\bootstrap.ps1 -Mode demo_local
```

Customer mode:

```powershell
$env:AUTH_SECRET_KEY = python -c "import secrets; print(secrets.token_hex(32))"
$env:DATABASE_URL = "postgresql://<db_user>:<db_password>@127.0.0.1:5432/vigil"
.\scripts\bootstrap.ps1 -Mode customer_local
```

Replace `<db_user>` and `<db_password>` with the real PostgreSQL credentials for your local instance.
Do not keep the angle brackets in the final value. If the password contains reserved URL characters such as `#`, encode them, for example `Balo248#` becomes `Balo248%23`.

Pi-lite mode:

```powershell
$env:AUTH_SECRET_KEY = python -c "import secrets; print(secrets.token_hex(32))"
.\scripts\bootstrap.ps1 -Mode pi_lite
```

Bootstrap does four things:

1. installs Python dependencies from `requirements.txt`
2. installs frontend dependencies in `frontend`
3. runs `python -m scripts.preflight run --mode ...`
4. runs `python -m alembic upgrade head`

## 3. Start The App

Launcher:

Demo:

```powershell
.\start-vigil.ps1 -Mode demo_local
```

Customer local first run:

```powershell
.\start-vigil.ps1 -Mode customer_local -SyncDefaultUsers
```

The launcher is the supported Phase 8 start flow. It runs bootstrap, migrations, preflight, demo-user seeding when the mode is `demo_local`, then starts backend and frontend windows.

Or start each side manually.

Backend:

```powershell
python -m backend.app
```

Frontend:

```powershell
cd frontend
$env:VITE_API_URL = "http://127.0.0.1:5000"
npm run dev
```

## 4. Open The Active URLs

- Frontend: `http://localhost:3000`
- Backend health: `http://127.0.0.1:5000/api/health`

## Notes

- `demo_local` and `customer_local` automatically sync bundled repo videos from `backend/data/retraining/true_positives/` into the camera/source catalog for recorded playback and detection demos.
- `customer_local` will fail fast if `AUTH_SECRET_KEY` is missing or too weak.
- `customer_local` will fail fast if `DATABASE_URL` is missing or not PostgreSQL.
- `customer_local` does not auto-seed users unless you opt in with `-SyncDefaultUsers` or run `python -m scripts.user_admin --mode customer_local sync-defaults`.
- Supported local pilot accounts are `admin@vigil.com` / `admin123`, `officer@vigil.com` / `officer123`, and `security@vigil.com` / `security123`.
- If you prefer a custom strong admin instead, use `python -m scripts.user_admin --mode customer_local ensure ...` or pass `-AdminEmail/-AdminPassword/-AdminName` to `start-vigil.ps1`.
- `pi_lite` will fail fast if `AUTH_SECRET_KEY` is missing or too weak.
- `demo_local` may generate a temporary auth secret only for that local session.
- Preflight will fail if required model artifacts or FFmpeg are missing.
- Model weights are local install assets, not committed repo truth; install them at the paths listed in `backend/config.py`.
- The only active frontend is `frontend/`.
- The only active backend entry is `backend/app.py`.
- Demo/dev SQLite now lives at `runtime/vigil.db`.
- Operator runbooks live under `docs/runbooks/`.
