# Repo Truth

This file is the Phase 0 baseline for what is active in VIGIL today.

## Active Runtime Paths

Frontend:

- project root: `frontend/`
- entry: `frontend/src/main.tsx`
- app shell: `frontend/src/App.tsx`
- bundler config: `frontend/vite.config.ts`
- TS configs: `frontend/tsconfig.json`, `tsconfig.node.json`

Backend:

- app entry: `backend/app.py`
- inference entry: `backend/ai/inference.py`
- active services:
  - `backend/services/camera_manager.py`
  - `backend/services/camera_source_service.py`
  - `backend/services/incident_service.py`
  - `backend/services/incident_storage.py`
  - `backend/services/demo_service.py`
  - `backend/ai/model_registry_service.py`

## Active Config And Ops Files

- backend runtime config: `backend/config.py`
- media root: `backend/media/`
- runtime root: `runtime/`
- dependency files: `requirements.txt`, `frontend/package.json`
- migrations: `alembic.ini`, `alembic/`
- tests: `pytest.ini`, `tests/`
- launcher: `start-vigil.ps1`
- bootstrap: `scripts/bootstrap.ps1`
- preflight: `scripts/preflight.py`

## Local Modes

- `demo_local`
  - demo features enabled
  - may generate a temporary auth secret
- `customer_local`
  - demo features disabled
  - requires a real `AUTH_SECRET_KEY`
  - requires a PostgreSQL `DATABASE_URL`
- `pi_lite`
  - demo features disabled
  - requires a real `AUTH_SECRET_KEY`
  - uses SQLite by default unless `DATABASE_URL` is provided
  - keeps the simulator disabled unless explicitly enabled

## Ports

- frontend dev server: `3000`
- backend API: `5000`
- demo/dev SQLite fallback: `runtime/vigil.db`

## External Prerequisites

- FFmpeg must be available on `PATH`.
- The active `violence`, `crash`, and `people_count` artifacts must exist locally at the paths declared in `backend/config.py`.
- The `fire` artifact contract is not bundled yet; the task remains disabled by default until a supported artifact is supplied.
- Live media is written under `backend/media/{uploads,live,incidents}`.
- Historical phase archives and generated report samples live under `docs/archive/`, not under the active backend runtime tree.

## Active Media Contracts

- `GET /api/cameras`
- `GET|POST /api/sources`
- `POST /api/sources/<source_id>/{start,stop,restart,disable,enable}`
- `POST /api/uploads/process`
- `GET /api/streams/<camera_id>/live`
- `GET /api/media/<path>`
- Live playback: HLS manifests and segments under `backend/media/live/`
- Incident evidence: stored artifact clips and thumbnails under `backend/media/incidents/`

## Active Model Contracts

- registry endpoint: `GET /api/models`
- normalized detector output: `phase4.v1`
- active tasks: `violence`, `crash`, `people_count`
- reserved task: `fire` remains disabled until a supported artifact contract is supplied
- benchmark script: `python -m scripts.benchmark_models run`
- committed benchmark report: `docs/benchmarks/model-benchmark-2026-04-21.{json,md}`

## Phase 0 Cleanup Completed

Removed from the active tree:

- nested duplicate frontend project files under `frontend/src/`
- unreachable frontend dashboard/camera/feed duplicates
- stale backend helpers and standalone wrappers no longer in the runtime path
- stale docs with old paths, old ports, and misleading ready-state claims
- non-runtime phase archives and generated report samples from the active backend tree

Removed backend legacy files:

- `backend/services/camera_service.py`
- `backend/services/rotation_scheduler.py`
- `backend/services/stream_service.py`
- `backend/ai/accident_model.py`
- `backend/ai/violence_model.py`
- `backend/ai/crash_detector/accident_detector_app.py`
- `backend/ai/crash_detector/dataset_loader.py`
- `backend/ai/crash_detector/inference.py`
- `backend/ai/violence_detector/violence_model.py`

## Validation Commands

```powershell
python -m pytest -q
cd frontend
npm run typecheck
npm run lint
npm run build
cd ..
python -m scripts.preflight run --mode demo_local
```
