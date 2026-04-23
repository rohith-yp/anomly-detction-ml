# RTSP Onboarding

## Goal

Add an RTSP stream and verify that VIGIL ingests it through FFmpeg, exposes HLS playback, and reports live source health accurately.

## Before You Start

- Confirm the RTSP URL works outside VIGIL first
- Make sure the host machine can reach the camera over the network
- VIGIL must already be running

## 1. Create The Source

Use the camera-management UI or the backend API with:

- `camera_id`
- `label`
- `kind: rtsp`
- `uri: rtsp://...`

## 2. Set It As The Active Primary Source

- Mark the RTSP source as primary if it should drive the live monitor for that camera.

## 3. Start The Source

- Start the source from the UI or through the source lifecycle endpoint.

## 4. Validate HLS Playback

Open:

```text
/api/streams/<camera_id>/live
```

Expected result:

- `status: ready`
- `playback: hls`
- valid `stream_url`

## 5. Validate Runtime Health

Check `/api/system-stats` or the System Health screen.

Expected values:

- source kind reported as `rtsp`
- state transitions into `running`
- `lastFrameAt` keeps updating
- `degraded` stays `false`
- restart and error counts remain stable during a healthy session

## Common Failure Signals

- `state: degraded`
- `lastError` mentions timeout, authentication, or transport problems
- `restartCount` keeps increasing
- `lastFrameAt` stops moving

## First Recovery Steps

- verify the RTSP credentials
- verify the URL still works outside VIGIL
- reduce network instability between the host and the camera
- restart the source
- follow the degraded-stream recovery runbook if the feed keeps flapping
