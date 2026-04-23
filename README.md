# VIGIL

VIGIL is a local-first surveillance demo stack with:

- a Flask backend at `backend/app.py`
- a single active React/Vite frontend at `frontend/`
- FFmpeg-managed live sources with HLS playback and stored incident evidence artifacts
- bundled repo videos seeded into database-backed camera sources for recorded playback and detection demos
- a phase-4 model registry/orchestrator for `violence`, `crash`, `people_count`, and a reserved `fire` slot
- local bootstrap and preflight checks for reproducible startup

Phase 0 cleaned the repo so the current runtime matches the docs and startup scripts.

## Active Runtime

- Backend entry: `python -m backend.app`
- Frontend entry: `cd frontend; npm run dev`
- Backend URL: `http://127.0.0.1:5000`
- Frontend URL: `http://localhost:3000`
- Default demo/dev SQLite DB: `runtime/vigil.db`

## Local Modes

- `demo_local`
  - Demo toggles enabled
  - May generate a temporary `AUTH_SECRET_KEY`
- `customer_local`
  - Demo toggles disabled
  - Requires a real `AUTH_SECRET_KEY` with at least 16 non-placeholder characters
  - Requires `DATABASE_URL` to point to PostgreSQL
  - Refuses ephemeral auth secrets
- `pi_lite`
  - Non-demo control-plane profile for lightweight local or edge-style runs
  - Requires a real `AUTH_SECRET_KEY` with at least 16 non-placeholder characters
  - Uses SQLite by default unless `DATABASE_URL` is provided
  - Keeps the simulator disabled unless explicitly enabled

## Fast Start

PowerShell:

```powershell
.\start-vigil.ps1 -Mode demo_local
```

For a customer-style local run:

```powershell
$env:AUTH_SECRET_KEY = python -c "import secrets; print(secrets.token_hex(32))"
$env:DATABASE_URL = "postgresql://<db_user>:<db_password>@127.0.0.1:5432/vigil"
.\start-vigil.ps1 -Mode customer_local -SyncDefaultUsers
```

Replace `<db_user>` and `<db_password>` with the real PostgreSQL credentials configured on your machine.
Do not keep the angle brackets in the final value. If the password contains reserved URL characters such as `#`, encode them, for example `Balo248#` becomes `Balo248%23`.
`-SyncDefaultUsers` installs the supported local pilot accounts:

- `admin@vigil.com` / `admin123`
- `officer@vigil.com` / `officer123`
- `security@vigil.com` / `security123`

If you want a custom strong admin instead, use `-AdminEmail/-AdminPassword/-AdminName`.

For a lightweight local controller run:

```powershell
$env:AUTH_SECRET_KEY = python -c "import secrets; print(secrets.token_hex(32))"
.\start-vigil.ps1 -Mode pi_lite
```

`start-vigil.ps1` calls `scripts/bootstrap.ps1` unless `-SkipBootstrap` is passed.
When the mode is `demo_local`, the launcher also runs `python -m scripts.demo_data --mode demo_local seed` before the backend starts so the supported demo accounts are present.

## Bootstrap And Preflight

Bootstrap installs dependencies, runs migrations, and validates the machine:

```powershell
.\scripts\bootstrap.ps1 -Mode demo_local
```

Preflight can be run directly:

```powershell
python -m scripts.preflight run --mode demo_local
python -m scripts.preflight run --mode customer_local
python -m scripts.preflight run --mode pi_lite
```

Preflight checks:

- Python 3.10+
- Node/npm
- FFmpeg
- frontend tool binaries (`tsc`, `eslint`, `vite`)
- env mode and auth secret rules
- DB connectivity
- writable backend data/report/model/media folders
- enabled model artifacts

The active `violence`, `crash`, and `people_count` artifacts were present on this machine during validation, but the weights are still treated as local install assets rather than committed repo truth. The `fire` model remains disabled until a supported artifact contract is supplied.

## Media Pipeline

- Live source kinds in v1: `simulator`, `upload_mp4`, `webcam`, `rtsp`
- On startup, `demo_local` and `customer_local` sync bundled repo videos from `backend/data/retraining/true_positives/` onto the standard camera catalog so recorded playback/detection is available immediately
- Canonical media root: `backend/media/`
- Uploads: `backend/media/uploads/`
- Live HLS cache: `backend/media/live/`
- Incident evidence: `backend/media/incidents/`
- Live playback: `/api/streams/<camera_id>/live`
- Recorded evidence playback: artifact URLs returned by `/api/incidents`
- Recorded source detection: `POST /api/sources/<source_id>/detect`

## Model Registry

- Model endpoint: `/api/models`
- Active detector output contract: `phase4.v1`
- Primary detector tasks: `violence`, `crash`
- Auxiliary sampled metadata: `people_count`
- Reserved task: `fire` stays disabled by default until a supported artifact contract exists

Benchmark the active adapters on the local machine:

```powershell
python -m scripts.benchmark_models run --stem model-benchmark-2026-04-21
```

Latest benchmark artifact committed in this repo:

- `docs/benchmarks/model-benchmark-2026-04-21.json`
- `docs/benchmarks/model-benchmark-2026-04-21.md`

## Verification

Backend:

```powershell
python -m pytest -q
```

Frontend:

```powershell
cd frontend
npm run typecheck
npm run lint
npm run build
```

## Repo Truth

The repo baseline is documented in `docs/REPO_TRUTH.md`.
Non-runtime historical artifacts live under `docs/archive/`.

See also:

- `docs/QUICK_START.md`
- `docs/RUN_COMMANDS.md`
- `docs/runbooks/README.md`
