# VIGIL System Overview

This document reflects the active runtime after Phases 0 through 3.

## What The System Does

- Serves a Flask control plane from `backend/app.py`
- Persists cameras, sources, incidents, actions, artifacts, models, health snapshots, and demo requests in the database
- Manages live media sources through FFmpeg and publishes camera playback as HLS
- Processes uploaded MP4 files through a separate recorded-media path
- Stores incident evidence as short playable clips and thumbnails under `backend/media/incidents/`
- Delivers camera and incident updates over Socket.IO, consumed by one shared frontend provider

## Canonical Backend Surfaces

- `/api/cameras`
- `/api/sources`
- `/api/uploads/process`
- `/api/streams/<camera_id>/live`
- `/api/models`
- `/api/incidents`
- `/api/system/health`
- `/api/reports`

## Runtime Ownership

- `backend/services/camera_source_service.py`
  Owns camera/source CRUD, active-source switching, FFmpeg lifecycle, HLS output, and source health.
- `backend/services/incident_storage.py`
  Persists incidents, action audit records, and incident artifacts.
- `backend/api/`
  Exposes the public JSON and media surfaces with centralized validation and error handling.
- `frontend/src/providers/VigilRealtimeProvider.tsx`
  Owns the shared websocket and polling layer for live status and incidents.

## Media Layout

```text
backend/media/
  uploads/      recorded files submitted through /api/uploads/process
  live/         active per-camera HLS manifests, segments, and FFmpeg logs
  incidents/    saved incident evidence clips and thumbnails
```

## Live Source Kinds

- `simulator`
  Explicit synthetic or file-backed source for demo/local testing.
- `upload_mp4`
  File-backed source that can be registered to a camera and replayed through HLS when started explicitly.
- `webcam`
  Device-backed live source.
- `rtsp`
  Network live source with degraded-state and bounded restart/backoff handling.

## Health Model

Each `StreamSource` tracks:

- `state`
- `restart_count`
- `error_count`
- `last_frame_at`
- `last_error`
- `degraded`
- `hls_manifest_path`

Each `Camera` exposes an active-source health summary derived from that source.

## Recorded Evidence

When an incident is persisted from uploaded or live media, the system attempts to save:

- a short MP4 clip
- a JPEG thumbnail

Those files are registered in `incident_artifacts` and returned by `/api/incidents` with public media URLs.

## Local Startup

1. `.\scripts\bootstrap.ps1 -Mode demo_local`
2. `.\start-vigil.ps1 -Mode demo_local`
3. Visit `http://127.0.0.1:5000/api/system/health`
4. Use the authenticated frontend at `http://localhost:3000`

## Troubleshooting

- If live playback never becomes ready, inspect `backend/media/live/<camera_id>/ffmpeg.log`.
- If uploads process but no incident is created, check the detector result and configured thresholds in `backend/config.py`.
- If a webcam or RTSP feed stalls, inspect the source row in `/api/sources` for `degraded`, `restart_count`, and `last_error`.
- If recorded evidence is missing, confirm FFmpeg can read the input source and write into `backend/media/incidents/`.
