# Manual E2E Checklist

Date prepared: April 22, 2026

Use this checklist on the target pilot machine before declaring release readiness.

## Boot and auth

- [ ] `demo_local` starts from the single supported start flow.
- [ ] `customer_local` starts with a real PostgreSQL database and a non-ephemeral auth secret.
- [ ] Admin login works with a real customer-managed user.
- [ ] Customer mode does not expose public signup.
- [ ] Customer mode does not show default-password messaging anywhere in the active UI.

## Media sources

- [ ] Real webcam source can be created, started, stopped, and restarted from the UI.
- [ ] Real RTSP source with valid credentials reaches `running` and produces HLS playback.
- [ ] RTSP source with bad credentials enters a clear degraded/error state.
- [ ] RTSP source recovers visibly after a dropped network or source restart.
- [ ] MP4 upload with a valid file completes processing and persists the result.
- [ ] MP4 upload with a corrupt file fails clearly without leaving fake success state behind.

## Detection and incidents

- [ ] Violence incident appears end to end in DB, API, websocket/live updates, and UI.
- [ ] Crash incident appears end to end in DB, API, websocket/live updates, and UI.
- [ ] Fire model remains clearly disabled/degraded when no artifact is configured.
- [ ] Fire incident appears end to end only if the real fire artifact is installed and enabled.
- [ ] Evidence clip playback works from an incident detail view.
- [ ] Evidence thumbnail renders correctly.

## Incident workflow

- [ ] Acknowledge action persists and refresh/reload still shows the acknowledged state.
- [ ] Dispatch action targets a real DB-backed user.
- [ ] Comment action persists and is visible in action history.
- [ ] Resolve action persists and closes the incident cleanly.
- [ ] Reject action persists and closes the incident cleanly.
- [ ] Feedback-label action is captured as audit data, not described as production retraining.

## Screens and reload behavior

- [ ] Live monitor shows backend-truth status only.
- [ ] Incident list and incident detail stay in sync after reload.
- [ ] Camera management UI performs CRUD against backend APIs only.
- [ ] Health screen reflects backend truth only.
- [ ] Reports screen reflects backend truth only.
- [ ] Reload/reconnect preserves the current operational state without duplicate subscriptions.

## Sign-off

- [ ] Operator sign-off recorded.
- [ ] Deployment machine and OS recorded.
- [ ] Database target recorded.
- [ ] Fire-artifact status recorded.
