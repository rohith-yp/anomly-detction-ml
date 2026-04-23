# Fire Enablement

## Current Supported State

The fire detector is integrated into the registry and runtime flow, but the real artifact contract is not available yet.

That means:

- the app remains usable without fire weights
- the fire model can stay disabled without blocking startup
- a missing artifact surfaces as degraded or failed state instead of fake success

## Default Artifact Path

If you use the default location, place the fire artifact at:

```text
backend/models/fire_detector.onnx
```

You can also point the runtime elsewhere with:

```powershell
$env:FIRE_MODEL_PATH = "C:\path\to\your\fire-model.onnx"
```

## Before Enabling Fire

You need all of the following from the fire-model handoff:

- artifact path
- runtime/framework
- expected preprocessing
- output labels and semantics
- threshold guidance
- runtime and hardware requirements

## How To Check Readiness

1. Start VIGIL.
2. Open the System Health screen or query `/api/models`.
3. Find the `fire` registry entry.

Ready-to-enable behavior:

- `enabled` can be turned on through the registry/API
- `validation_errors` is empty
- artifact exists at the configured path

Not-ready behavior:

- `enabled` should remain off
- health will show `degraded` or `failed`
- validation notes will explain that the artifact contract is missing or unsupported

## How To Enable

- Use the model-management UI, or send an admin `PATCH` request to `/api/models/<model_id>` with `{"enabled": true}`.

## If The Artifact Is Still Missing

- keep the fire model disabled
- continue using the app normally for violence, crash, people-count, source health, incident workflows, and reporting
- do not treat placeholder or degraded fire status as a production-ready detector
