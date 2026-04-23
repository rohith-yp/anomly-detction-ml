# VIGIL Audit-Based Pilot-Ready Plan

## Summary
- This replaces the earlier plan and is based on a repo-wide audit: full file inventory, all backend Python modules reviewed, reachable frontend mapped, legacy frontend/backend trees inspected, configs/docs/data artifacts checked, and current tests/builds run.
- Audit-confirmed starting state:
  - backend is centered in a `~2000` line `app.py`, with dead/stale side modules still present
  - live streaming is not real yet: `stream_service.py` is placeholder and `video_utils.py` is a stub
  - model artifacts are missing from the repo; current crash/violence paths include legacy wrappers and standalone code
  - DB is drifted locally, Alembic has two heads, and sample/report artifacts still use old incident fields
  - frontend has duplicated live subscriptions, hardcoded metrics/defaults, and a large amount of unreachable legacy code
  - tooling is not reproducible yet: frontend build passes, but typecheck/lint fail because `typescript` is not actually installed in the current app env
  - automated coverage is extremely thin: 8 passing backend tests only
- Locked decisions for this plan:
  - release target is `pilot-ready`, not enterprise-hardened production
  - verified dead code should be deleted, not quarantined
  - fire model training/export is provided by you; Codex integrates it as a first-class detector
  - primary deployment is local edge on laptop; `pi_lite` is secondary and constrained

## Target Interfaces And Contracts
- Persist and standardize these entities:
  - `Camera`: identity, location, enabled state, active source, health summary
  - `StreamSource`: camera link, kind (`simulator`, `upload_mp4`, `webcam`, `rtsp`), URI/device, state, restart/error counters, last-frame time
  - `ModelRegistry`: detector name, task, runtime, artifact path, threshold, enabled flag, health state
  - `Incident`: camera/source/event/model/timestamp/confidence/status/artifacts/assignment/resolution
  - `IncidentAction`: acknowledge, dispatch, resolve, reject, comment, feedback-label audit record
- Normalize or add these public backend surfaces:
  - `/api/cameras`
  - `/api/sources`
  - `/api/uploads/process`
  - `/api/streams/:camera_id/live`
  - `/api/models`
  - `/api/incidents`
  - `/api/system/health`
  - `/api/reports`
- Keep websocket/live event delivery for status/incidents, but make the frontend consume it through one shared app-level provider.
- Use HLS for v1 live playback; use stored artifacts for recorded evidence playback.

## Phase 0 — Repo Truth, Legacy Deletion, And Reproducible Boot
- Goal: make the repo trustworthy before feature work.
- Implement:
  - Generate a file-truth baseline: active frontend entry, active backend entry, active configs, active scripts.
  - Delete verified-dead duplicate frontend project paths and unreachable legacy runtime files after import/build/test verification.
  - Delete verified-dead backend modules that are no longer part of the runtime path.
  - Fix frontend dependency declarations so clean install gives `typescript`, lint, and typecheck tools.
  - Add a preflight/bootstrap step that checks Python, Node, FFmpeg, env vars, DB connectivity, writable folders, and enabled model artifacts.
  - Rewrite stale docs and startup scripts so they reflect real ports, modes, commands, and limitations.
  - Change startup behavior so `customer_local` refuses ephemeral auth secrets; demo mode may generate them temporarily.
- Audit findings this phase must address:
  - nested duplicate frontend project files under the app tree
  - unreachable dashboard/camera/feed components
  - stale backend helpers like static camera service / old schedulers / standalone crash app wrappers
  - stale docs, stale paths, and misleading “ready” claims
  - `start-vigil.ps1` only checking for `node_modules` existence, not dependency integrity
- Exit gate:
  - clean clone can install backend and frontend without guesswork
  - `npm run typecheck`, `npm run lint`, and `npm run build` all pass
  - backend tests still pass
  - preflight succeeds on a valid env and fails clearly on invalid prerequisites
  - only one active frontend project and one active backend path remain
- Codex prompt:
```text
Implement VIGIL Phase 0 only.

Objective:
Make the repo truthful, reproducible, and free of verified dead code before any feature work.

Do:
1. Identify the active frontend/backend/runtime paths and delete verified unreachable legacy code and duplicate project files.
2. Fix frontend dependency/tooling so clean install supports typecheck, lint, and build.
3. Add a preflight/bootstrap validator for Python, Node, FFmpeg, env vars, DB connectivity, writable paths, and enabled model artifacts.
4. Rewrite startup docs/scripts so demo_local and customer_local behavior is explicit and accurate.
5. Require a real auth secret in customer_local; allow temporary secret generation only in demo_local.

Verify before stopping:
- python -m pytest -q
- npm run typecheck
- npm run lint
- npm run build
- preflight run

Stop after Phase 0. Do not start schema redesign, stream ingestion, or model integration.
```

## Phase 1 — Database Recovery And Schema Lock
- Goal: repair persistence so the product can evolve safely.
- Implement:
  - Merge Alembic into a single head.
  - Add a schema-repair migration for legacy `incidents` tables using old fields like `ack_by`, `assigned_security`, and string dispatch fields.
  - Standardize customer mode on PostgreSQL; keep SQLite only for demo/dev.
  - Stop treating the committed `vigil.db` as a production-truth database.
  - Move operational incident fields into first-class columns instead of mixed blobs or legacy aliases.
  - Add tables or normalize existing ones for cameras, stream sources, incidents, incident actions, incident artifacts, users, model registry, health snapshots, and demo requests.
  - Migrate demo request storage fully to DB; archive legacy JSON storage paths.
  - Regenerate or archive repo-tracked report artifacts that still encode the old incident schema.
- Required DB contract:
  - one camera may have multiple sources, but only one active primary source at a time
  - incidents must link cleanly to camera, source, model, actor users, and artifacts
  - assignments and resolution must be queryable without parsing JSON
- Exit gate:
  - fresh DB upgrades to head cleanly
  - legacy SQLite DB upgrades to head without manual SQL
  - app boots against SQLite demo mode and PostgreSQL customer mode
  - ORM matches live schema exactly
  - Alembic has one head only
- Codex prompt:
```text
Implement VIGIL Phase 1 only.

Objective:
Repair schema drift and lock a real persistent domain model.

Do:
1. Merge Alembic to a single head.
2. Add a repair migration for legacy incidents schemas.
3. Normalize persistence for cameras, sources, incidents, incident actions, incident artifacts, users, model registry, health snapshots, and demo requests.
4. Standardize customer_local on PostgreSQL and keep SQLite for demo/dev only.
5. Remove reliance on committed vigil.db and old report/data artifacts as canonical truth.

Verify before stopping:
- alembic upgrade head on fresh DB
- alembic upgrade head on legacy DB copy
- app boot on SQLite demo mode
- app boot on PostgreSQL customer_local
- migration/schema tests

Stop after Phase 1. Do not start stream workers or frontend refactors.
```

## Phase 2 — Backend Decomposition, Config Profiles, And API Safety
- Goal: turn the backend into a maintainable control plane.
- Implement:
  - Split monolithic backend responsibilities into modules for auth, cameras/sources, streams, incidents, reports, demo requests, models, and system health.
  - Eliminate ambiguous ownership between current camera/source services; keep one authoritative service layer.
  - Add request validation for all mutating endpoints.
  - Add one consistent JSON error envelope and centralized exception handling.
  - Add structured logging with request id plus camera/source/incident/model ids when available.
  - Add explicit config profiles: `demo_local`, `customer_local`, `pi_lite`.
  - Put all demo-only behavior behind explicit feature flags instead of implicit fallbacks.
  - Keep file-based artifact storage only for media blobs; keep operational truth in DB.
- Audit findings this phase must address:
  - business logic buried in `app.py`
  - conflicting camera/source abstractions
  - placeholder/simulated routes mixed into real flows
  - inconsistent payload handling and error responses
- Exit gate:
  - backend route ownership is clear
  - invalid payloads return consistent 4xx responses
  - logs are useful for tracing source/model/incident failures
  - app boots in all three profiles
- Codex prompt:
```text
Implement VIGIL Phase 2 only.

Objective:
Decompose the backend into clear modules and add safety rails without changing the product scope.

Do:
1. Split the backend into modular route/service areas.
2. Consolidate camera/source ownership into one service layer.
3. Add validation for mutating endpoints.
4. Add centralized JSON error handling and structured logs.
5. Add config profiles for demo_local, customer_local, and pi_lite.
6. Move demo-only behavior behind explicit flags.

Verify before stopping:
- backend tests pass
- invalid payload tests pass
- app boots in all profiles
- logs include request/entity context

Stop after Phase 2. Do not build live ingest yet.
```

## Phase 3 — Real Media Pipeline: Live Sources, Uploads, And Evidence
- Goal: make live streaming and recorded processing real.
- Implement:
  - Replace placeholder stream handling with a real FFmpeg-managed media pipeline.
  - Support four source kinds in v1: `simulator`, `upload_mp4`, `webcam`, `rtsp`.
  - Add camera/source CRUD plus start, stop, restart, and disable controls.
  - Generate HLS for active live sources.
  - Keep uploaded-video processing as a separate pipeline from live HLS playback.
  - Add rolling evidence capture so incidents can save short playable clips and thumbnails.
  - Add per-source health: state, last frame time, last error, restart count, degraded flag.
  - Add bounded restart with backoff for stalled webcam/RTSP feeds.
  - Remove any customer-mode fallback that silently swaps to simulator clips.
- Storage/behavior choices:
  - one stable local media root with separate folders for uploads, live HLS cache, and incident artifacts
  - retention rules documented in config
  - simulator remains available only as an explicit source kind
- Exit gate:
  - webcam source works end to end
  - RTSP source works end to end
  - MP4 upload processes end to end
  - broken source enters degraded state and attempts recovery visibly
  - incident evidence clip and thumbnail are saved and playable
- Codex prompt:
```text
Implement VIGIL Phase 3 only.

Objective:
Replace placeholder stream behavior with a real media pipeline for live and recorded sources.

Do:
1. Add source CRUD and lifecycle controls.
2. Support simulator, MP4 upload, webcam, and RTSP.
3. Build FFmpeg-based ingest and HLS output for live sources.
4. Add per-source health, restart/backoff, and degraded-state reporting.
5. Add evidence clip/thumbnail generation for incidents.
6. Ensure customer mode never silently falls back to simulator media.

Verify before stopping:
- webcam source works
- RTSP source works
- MP4 upload works
- restart/degraded behavior works
- saved evidence is playable

Stop after Phase 3. Do not start model replacement or frontend-wide consolidation.
```

## Phase 4 — Model Registry, Benchmarking, And Detector Orchestration
- Goal: make current models measurable, loadable, and replaceable.
- Implement:
  - Create one model registry and adapter layer for `violence`, `crash`, `people_count`, and `fire`.
  - Remove legacy model wrappers and standalone apps from the active inference path.
  - Standardize one inference output contract across all detectors.
  - Add startup validation so enabled models must have loadable artifacts in customer mode.
  - Benchmark the current violence/crash/people-count paths on target laptop hardware.
  - Optimize in this order when a model fails throughput or stability:
    - sampling/window/FPS tuning
    - quantized export if feasible
    - smaller or replacement model
  - Make people counting sampled auxiliary metadata, never a blocking primary detector.
  - Add model health states: `loaded`, `warming`, `active`, `degraded`, `failed`.
- Audit findings this phase must address:
  - missing weights in repo
  - placeholder confidence/data in current people counting
  - legacy crash wrappers and non-runtime standalone code
  - simulated retraining path being confused with real production capability
- Exit gate:
  - every enabled model loads deterministically or fails clearly
  - benchmark report exists for current laptop target
  - startup fails on missing enabled artifacts in customer mode
  - all detector outputs use one normalized schema
- Codex prompt:
```text
Implement VIGIL Phase 4 only.

Objective:
Build a real model registry and orchestration layer, then benchmark and optimize the current detectors.

Do:
1. Add model registry and adapters for violence, crash, people_count, and fire.
2. Remove legacy wrappers from the active inference path.
3. Standardize one detector output contract.
4. Benchmark the current models on the laptop target.
5. Apply optimization in this order: sampling/window tuning, quantization, smaller replacement.
6. Make customer mode fail fast on missing enabled model artifacts.

Verify before stopping:
- model registry endpoint works
- benchmark output exists
- missing enabled model fails startup in customer mode
- all detectors emit the normalized output shape

Stop after Phase 4. Do not start full fire enablement unless the artifact contract is available.
```

## Phase 5 — Fire Detection Integration
- Goal: integrate your externally prepared fire detector without hacks.
- Dependency from you:
  - artifact path
  - runtime/framework
  - expected input preprocessing
  - labels/output semantics
  - threshold guidance
  - hardware/runtime requirements
- Implement:
  - add fire detector entry to model registry
  - add fire adapter using the same orchestration contract as other detectors
  - wire fire inference into live sources and uploaded-video processing
  - create fire incident type, UI badges, filters, notifications, and reporting support
  - expose fire model health and enable/disable controls
  - if artifact is not yet available, finish the disabled/degraded scaffold and artifact-missing tests anyway
- Exit gate:
  - fire can be enabled or disabled by config/registry, not code edits
  - fire incidents flow through DB, API, websocket/live updates, and reports
  - missing fire artifact produces a clear degraded/disabled state
- Codex prompt:
```text
Implement VIGIL Phase 5 only.

Objective:
Integrate the user-supplied fire detector as a first-class model using the same contracts as other detectors.

Do:
1. Add fire to the model registry.
2. Build the fire adapter with the shared inference contract.
3. Wire fire into live and upload processing.
4. Add fire incident type, UI/state support, and reporting support.
5. Expose fire health and enable/disable behavior.
6. If the artifact is not available yet, complete the degraded/disabled path and tests without fake success behavior.

Verify before stopping:
- fire task appears in model health/registry
- fire incidents work end to end when artifact is present
- missing artifact shows degraded/disabled state clearly

Stop after Phase 5. Do not broaden into unrelated frontend cleanup.
```

## Phase 6 — Incident Lifecycle, Auth Hardening, And Analyst Workflow
- Goal: make operator actions real, safe, and auditable.
- Implement:
  - normalize incident states to `detected`, `active`, `acknowledged`, `dispatched`, `resolved`, `rejected`
  - ensure all actions use authenticated user identity only
  - replace hardcoded/default-password and public-signup behavior in customer mode
  - make user creation admin-controlled in customer mode
  - replace static dispatch rosters with DB-backed users
  - persist incident action history for acknowledge, dispatch, resolve, reject, comment, and feedback-label
  - keep analyst feedback as auditable labeling data; do not present retraining as production-ready
  - remove local fake field-response or activity assumptions from notification/dispatch flows
- Audit findings this phase must address:
  - `password123` defaults in user management
  - public signup and demo-flavored auth paths bleeding into customer behavior
  - static roster data and frontend-only resolution assumptions
  - simulated retraining language
- Exit gate:
  - all incident actions are persisted and visible via API
  - spoofed actor ids are ignored
  - dispatch uses real DB users
  - customer mode has no public self-registration or default-password messaging
- Codex prompt:
```text
Implement VIGIL Phase 6 only.

Objective:
Make incident operations and auth customer-safe and fully auditable.

Do:
1. Normalize incident lifecycle states and transitions.
2. Use authenticated identity for every incident action.
3. Replace static rosters and hardcoded password flows with DB-backed user operations.
4. Persist action history for acknowledge, dispatch, resolve, reject, comment, and feedback-label.
5. Keep analyst feedback as labeling/audit data, not production retraining.
6. Remove customer-mode public signup and default-password behavior.

Verify before stopping:
- incident action tests pass end to end
- spoofed actor payloads are ignored
- action history is persisted and returned
- auth/role tests cover protected routes

Stop after Phase 6. Do not start global frontend provider refactors yet.
```

## Phase 7 — Frontend Convergence And Active-Screen Cleanup
- Goal: make the active UI use one real source of truth.
- Implement:
  - replace repeated live-status and incident subscriptions with shared app-level providers/stores
  - ensure only one websocket/live polling path exists per logged-in session
  - remove `console.log`, `@ts-ignore`, localhost fallbacks, and hardcoded metrics from active customer-facing screens
  - convert active operational screens to backend truth:
    - layout/dashboard shell
    - live camera grid
    - incidents list/detail
    - camera management
    - dispatches
    - system health
    - AI model management
    - user management
    - reports
    - demo requests
  - keep HLS for live playback and artifact playback for recorded evidence
  - remove or hide unsupported “coming soon” flows from v1
- Audit findings this phase must address:
  - duplicated `useLiveStatus()` / incident subscriptions
  - hardcoded values like `2.3m`, `98.7%`, static model labels, and local dummy response data
  - active screens still mixing real backend data with placeholder UI values
- Exit gate:
  - one active live subscription path exists
  - page reload/reconnect preserves correct state
  - no critical operational screen depends on fake metrics or localhost-only fallbacks
  - live playback and evidence playback both work in the UI
- Codex prompt:
```text
Implement VIGIL Phase 7 only.

Objective:
Converge the active frontend onto one shared live/incident state model and remove hardcoded customer-facing placeholders.

Do:
1. Build shared providers/stores for live source state and incidents.
2. Ensure only one websocket/live polling path exists per session.
3. Remove console logs, @ts-ignore, localhost fallbacks, and hardcoded metrics from active operational screens.
4. Convert live monitor, incidents, camera management, dispatches, health, models, users, reports, and demo requests to backend-driven behavior.
5. Support HLS live playback and saved evidence playback.
6. Hide/remove unsupported “coming soon” v1 flows.

Verify before stopping:
- one socket/live subscription path exists
- reload/reconnect state is correct
- critical screens use backend APIs only
- no hardcoded fake metrics remain in active ops views

Stop after Phase 7. Do not start packaging or release validation yet.
```

## Phase 8 — Observability, Reporting, Packaging, And Modes
- Goal: make VIGIL operable by someone who is not the implementer.
- Implement:
  - expand health endpoints to include DB, sources, models, inference latency, restart counts, degraded states, and active incidents by type
  - keep reports only for real supported report types and export formats
  - make report contents backend-truth only
  - finalize launch modes: `demo_local`, `customer_local`, `pi_lite`
  - create a single start flow that runs preflight, migrations, conditional demo seeding, backend startup, and frontend startup
  - write runbooks for first setup, webcam onboarding, RTSP onboarding, fire enablement, degraded-stream recovery, and demo reset
- Audit findings this phase must address:
  - health/status widgets using simulated uptime/latency
  - reports mixing backend data with hardcoded summary numbers or incomplete export behavior
  - startup paths relying on undocumented assumptions
- Exit gate:
  - health endpoints reflect real state only
  - reports match persisted DB truth
  - start flow works for demo_local and customer_local
  - runbooks are accurate enough for a non-developer to follow
- Codex prompt:
```text
Implement VIGIL Phase 8 only.

Objective:
Make the system observable, correctly reported, and easy to launch in supported modes.

Do:
1. Expand health endpoints for DB, source, model, and inference truth.
2. Remove unsupported report claims and keep only real report/export behavior.
3. Finalize demo_local, customer_local, and pi_lite modes.
4. Build one start flow that runs preflight, migrations, conditional seeding, backend, and frontend.
5. Write runbooks for setup, source onboarding, fire enablement, recovery, and demo reset.

Verify before stopping:
- health endpoints show real state
- reports match persisted data
- start flow works in demo_local and customer_local
- runbooks are complete and accurate

Stop after Phase 8. Only final validation remains.
```

## Phase 9 — Final Validation, Soak, And Release Gate
- Goal: prove pilot readiness instead of assuming it.
- Implement:
  - expand automated coverage from the current 8 backend tests to include migrations, auth, sources, source restart/degraded behavior, upload processing, model loading, incident lifecycle, health, and reports
  - add frontend validation for active screens and provider behavior
  - add one scripted smoke path for a standard demo/pilot flow
  - run manual end-to-end validation on login, webcam, RTSP, MP4 upload, violence/crash/fire incidents, dispatch workflow, report generation, live playback, evidence playback, reload/recovery
  - run soak tests:
    - laptop: 4 active sources for 60 minutes
    - `pi_lite`: 1 to 2 reduced sources for 30 minutes
  - produce a final release checklist and a known-limitations document
- Hard release gate:
  - no placeholder stream path in customer mode
  - no silent missing-model behavior
  - no critical screen using fake metrics
  - no schema drift between ORM, migrations, and runtime DB
  - no public-signup/default-password customer flow
- Codex prompt:
```text
Implement VIGIL Phase 9 only.

Objective:
Validate pilot readiness end to end, fix only blockers found in validation, and document the final limits honestly.

Do:
1. Expand automated coverage for migrations, auth, sources, model loading, incidents, health, and reports.
2. Add a scripted smoke path for the standard VIGIL pilot flow.
3. Run the full manual E2E checklist for webcam, RTSP, MP4, violence, crash, fire, incident handling, and reporting.
4. Run soak tests for laptop and pi_lite profiles.
5. Fix only blockers found during validation.
6. Produce a release checklist and known-limitations document.

Verify before stopping:
- automated checks are green
- manual E2E checklist passes
- soak tests complete without critical failures
- known limitations are documented clearly

Stop after Phase 9 and report final readiness plus remaining non-blocking limitations.
```

## Test Matrix
- Boot and install:
  - clean clone backend install
  - clean clone frontend install
  - preflight pass/fail behavior
  - demo_local boot
  - customer_local boot
- Database:
  - fresh DB migration
  - legacy SQLite migration
  - PostgreSQL customer boot
  - seed/demo-only isolation
- Media:
  - webcam start/stop/restart
  - RTSP valid stream
  - RTSP bad credentials
  - RTSP dropped network and recovery
  - MP4 upload normal/corrupt
  - incident evidence playback
- Models:
  - violence/crash/people_count enabled and loaded
  - missing enabled artifact in customer mode
  - missing fire artifact degraded path
  - fire artifact full integration path
- Incident workflow:
  - acknowledge
  - dispatch
  - resolve
  - reject
  - comment
  - feedback-label
  - refresh/reload consistency
- Frontend:
  - single live subscription path
  - incident list/detail sync
  - camera CRUD from UI
  - HLS live playback
  - saved artifact playback
  - reports and health screens showing backend-truth values only

## Assumptions And Defaults
- First target is pilot-ready local edge deployment, not enterprise-grade multi-tenant production.
- Dead code should be deleted after verification, with recovery left to git history rather than a `legacy/` folder.
- PostgreSQL is the supported customer database; SQLite is demo/dev only.
- HLS is the v1 live playback format.
- Fire model artifact/export comes from you; Codex integrates and operationalizes it.
- Raspberry Pi support is secondary and explicitly reduced-capacity.
