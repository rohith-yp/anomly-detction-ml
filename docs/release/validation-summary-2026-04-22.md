# Phase 9 Validation Summary

Date executed: April 22, 2026

## Automated checks

- `python -m pytest -q`
  - Result: pass
  - Coverage snapshot: 49 backend tests passed, including migrations, auth, sources, upload processing, model loading, fire-disabled behavior, incident lifecycle, health, reports, and the new Phase 9 smoke/soak harness tests.
- `npm test`
  - Result: pass
  - Scope: active frontend provider and high-value operational screen checks.
- `npm run typecheck`
  - Result: pass
- `npm run lint`
  - Result: pass
- `npm run build`
  - Result: pass
  - Note: Vite still warns about a large production chunk. This is a performance follow-up, not a release blocker for the pilot runtime.

## Scripted validation

- `python -m scripts.pilot_smoke run --mode demo_local --output docs/release/results/pilot-smoke-2026-04-22.json`
  - Result: pass
  - Verified: login, health, model registry, synthetic webcam source, live HLS playback, MP4 upload processing, incident evidence generation, incident lifecycle actions, and report generation/download.
- `python -m scripts.soak_runner run --profile laptop --mode demo_local --duration-seconds 10 --source-count 4 --poll-seconds 2 --output docs/release/results/soak-laptop-2026-04-22.json`
  - Result: pass
  - Verified: 4 concurrent synthetic live sources stayed running during the short validation window with no degraded state, restart, or error count increase.
- `python -m scripts.soak_runner run --profile pi_lite --mode pi_lite --duration-seconds 8 --source-count 1 --poll-seconds 2 --output docs/release/results/soak-pi-lite-2026-04-22.json`
  - Result: pass
  - Verified: reduced-capacity `pi_lite` profile booted and sustained a live source without degraded state.

## Result artifacts

- `docs/release/results/pilot-smoke-2026-04-22.json`
- `docs/release/results/soak-laptop-2026-04-22.json`
- `docs/release/results/soak-pi-lite-2026-04-22.json`

## Honest status

- The automated release gate is materially stronger than it was at the start of Phase 9.
- The short smoke and short soak validations are now reproducible and passed on April 22, 2026.
- The full pilot release gate is not fully closed yet until the manual E2E checklist and the target-duration soak runs are completed in the real deployment environment.
