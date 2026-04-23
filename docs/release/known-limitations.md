# Known Limitations

Date updated: April 22, 2026

## Current non-blocking limitations

- The fire detector artifact has not been supplied yet.
  - Current behavior is intentional: fire remains present in the registry with a clear disabled/unsupported state and explicit validation errors.
  - This does not block general app usage, but it does block real fire incident detection until the artifact contract is delivered.
- The target-duration soak runs were not completed in this session.
  - Short reproducible soak runs passed.
  - The 60-minute laptop run and 30-minute `pi_lite` run still need to be executed on the actual pilot hardware before the release gate is fully closed.
- The manual E2E checklist still needs operator execution on the real deployment environment.
  - Real webcam hardware, real RTSP credentials, network-drop recovery, and browser reload/reconnect behavior need final hands-on confirmation.
- The frontend production build still emits a large-chunk warning.
  - Current status: build passes.
  - Follow-up: split the largest bundle before a broader rollout if startup or low-end device performance becomes an issue.

## Operational notes

- `customer_local` still requires a real PostgreSQL target and a real auth secret to be considered deployment-ready.
- SQLite remains a demo/dev/test path only.
- The new scripted validation flow uses synthetic `lavfi` webcam sources to make regression checks deterministic; it is not a substitute for final real-hardware sign-off.
