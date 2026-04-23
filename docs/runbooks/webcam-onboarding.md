# Webcam Onboarding

## Goal

Add a webcam source and verify that it produces HLS output and runtime health updates.

## Before You Start

- FFmpeg must be installed and visible on `PATH`
- VIGIL must already be running
- Use `demo_local` or `customer_local`

## 1. Identify The Camera

- On Windows, note the webcam name shown by the OS or use the DirectShow device name you expect FFmpeg to see.
- In VIGIL, each source must be attached to a camera record.

## 2. Create The Source

Use the camera-management UI or call the backend API with a source kind of `webcam`.

Required values:

- `camera_id`
- `label`
- `kind: webcam`
- `device_name` or `uri`

## 3. Make It Primary

- Set the webcam source as the primary source for the target camera if you want it to drive live playback.

## 4. Start The Source

- Start the source from the UI, or call the start lifecycle action for that source.

## 5. Validate Live Playback

- Open `/api/streams/<camera_id>/live`
- Confirm the payload returns:
  - `status: ready`
  - `playback: hls`
  - a non-empty `stream_url`

## 6. Validate Health

Check the System Health screen or `/api/system-stats`.

Expected fields:

- source state moves to `running`
- `lastFrameAt` updates
- `restartCount` stays at `0` during a healthy run
- `degraded` stays `false`

## If The Webcam Does Not Start

- confirm the device name matches the OS-visible webcam name
- confirm another app is not holding the device
- inspect the source `lastError` field
- inspect `backend/media/live/<camera_id>/ffmpeg.log` if present
- use the degraded-stream recovery runbook if restart/error counters keep increasing
