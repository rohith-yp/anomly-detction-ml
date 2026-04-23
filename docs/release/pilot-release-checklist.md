# Pilot Release Checklist

Date prepared: April 22, 2026

## Hard gate

- [x] No placeholder stream path remains in customer mode.
- [x] No silent missing-model behavior remains for enabled models.
- [x] Fire-missing behavior is explicit and non-fatal while the model stays disabled.
- [x] No public-signup/default-password customer flow remains.
- [x] Schema drift checks exist between migrations, ORM, and runtime DB tests.
- [x] Active frontend screens now have automated checks for shared provider behavior and backend-truth rendering.

## Validation gate

- [x] Backend automated suite passed on April 22, 2026.
- [x] Frontend `test`, `typecheck`, `lint`, and `build` passed on April 22, 2026.
- [x] Scripted smoke flow passed on April 22, 2026.
- [x] Short laptop-profile soak passed on April 22, 2026.
- [x] Short `pi_lite` soak passed on April 22, 2026.
- [ ] Full manual E2E checklist completed on the target pilot machine.
- [ ] Laptop soak completed for the target duration of 60 minutes with 4 active sources.
- [ ] `pi_lite` soak completed for the target duration of 30 minutes with 1 to 2 active sources.
- [ ] `customer_local` validated against the real PostgreSQL deployment target and customer secrets.

## Decision

- Current decision: `conditional_go`
- Meaning: code and automation are in much better shape, but the final pilot release should wait for the remaining environment-dependent validations above.
