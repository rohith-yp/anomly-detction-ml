# Runbooks

These runbooks are the supported operator workflows for the current Phase 8 runtime.

- [First Setup](./first-setup.md)
- [Webcam Onboarding](./webcam-onboarding.md)
- [RTSP Onboarding](./rtsp-onboarding.md)
- [Fire Enablement](./fire-enablement.md)
- [Degraded Stream Recovery](./degraded-stream-recovery.md)
- [Demo Reset](./demo-reset.md)

Use `.\start-vigil.ps1` as the supported local launcher:

```powershell
.\start-vigil.ps1 -Mode demo_local
.\start-vigil.ps1 -Mode customer_local
.\start-vigil.ps1 -Mode pi_lite
```

That launcher runs the supported boot sequence:

1. `scripts/bootstrap.ps1`
2. Alembic migrations
3. `python -m scripts.preflight run --mode ...`
4. demo-user seeding when the mode is `demo_local`
5. backend startup
6. frontend startup
