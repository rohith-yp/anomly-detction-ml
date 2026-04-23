# Degraded Stream Recovery

## Goal

Recover a webcam or RTSP source that has entered a degraded state, stopped producing frames, or is repeatedly restarting.

## What To Check First

In the System Health screen or `/api/system-stats`, note:

- source `state`
- `degraded`
- `restartCount`
- `errorCount`
- `lastFrameAt`
- `lastError`

## Healthy Vs Degraded

Healthy:

- `state: running`
- `degraded: false`
- `lastFrameAt` keeps advancing

Degraded:

- `state: degraded` or `state: error`
- `degraded: true`
- `lastFrameAt` is stale
- restart or error counts are increasing

## Recovery Steps

1. Restart the affected source from the UI or source lifecycle control.
2. Verify whether `lastFrameAt` starts moving again.
3. If it is a webcam:
   - confirm no other app is using the device
   - confirm the configured device name still matches the OS-visible device
4. If it is RTSP:
   - verify the URL and credentials
   - verify the host can still reach the camera
   - confirm the RTSP stream still works outside VIGIL
5. Inspect the latest FFmpeg log under `backend/media/live/<camera_id>/ffmpeg.log` when available.

## When To Replace Instead Of Recover

- the device name changed
- the RTSP endpoint moved
- the camera hardware is unreachable or unstable
- the stream repeatedly re-enters degraded state after restart

## After Recovery

Confirm all of the following:

- source returns to `running`
- `degraded` returns to `false`
- `restartCount` stops climbing
- live HLS playback works again
