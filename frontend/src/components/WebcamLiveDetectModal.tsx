import { useCallback, useEffect, useMemo, useRef, useState } from 'react';
import { toast } from 'sonner';
import { AlertCircle, Camera, Loader2, Play, Square, Video } from 'lucide-react';

import {
  Dialog,
  DialogContent,
  DialogDescription,
  DialogHeader,
  DialogTitle,
} from './ui/dialog';
import { Button } from './ui/button';
import { Badge } from './ui/badge';
import { Select, SelectContent, SelectItem, SelectTrigger, SelectValue } from './ui/select';
import { useI18n } from '../i18n/I18nProvider';
import { apiFetch, buildAuthHeaders } from '../utils/api';

type Phase = 'idle' | 'starting' | 'ready' | 'error';

interface WebcamLiveDetectModalProps {
  isOpen: boolean;
  onClose: () => void;
  onIncidentCreated?: (incidentId: string) => void;
}

interface OverlayState {
  event: string;
  confidence: number;
  score?: number | null;
  is_incident: boolean;
  task?: string | null;
  people_count?: number | null;
  vehicle_count?: number | null;
  latency_ms?: number | null;
}

// 1-second clips keep predictions feeling second-by-second. The V11 violence
// model samples a fixed 16 frames regardless of clip duration, so a shorter
// clip does not lose accuracy — it just refreshes the verdict more often.
const CLIP_SECONDS = 1;
// A single in-flight upload keeps the on-screen verdict matched to what the
// user is doing right now. Anything higher backlogs slow predictions.
const MAX_INFLIGHT_UPLOADS = 1;
// Rolling window length for the latency stat shown beside the verdict tile.
const LATENCY_HISTORY_LENGTH = 10;

function pickMimeType(): string {
  if (typeof MediaRecorder === 'undefined') return '';
  const candidates = [
    'video/webm;codecs=vp8,opus',
    'video/webm;codecs=vp9,opus',
    'video/webm;codecs=vp8',
    'video/webm;codecs=vp9',
    'video/webm',
    'video/mp4',
  ];
  for (const candidate of candidates) {
    if (MediaRecorder.isTypeSupported(candidate)) return candidate;
  }
  return '';
}

function isSecureContext(): boolean {
  if (typeof window === 'undefined') return false;
  if (window.isSecureContext) return true;
  const host = window.location.hostname;
  return host === 'localhost' || host === '127.0.0.1' || host === '::1';
}

function eventToTone(event?: string | null): { color: string; label: string } {
  const value = String(event || '').toLowerCase();
  if (value === 'violence') return { color: 'bg-red-500/90 text-white', label: 'VIOLENCE' };
  if (value === 'crash' || value === 'car_crash') return { color: 'bg-orange-500/90 text-white', label: 'CRASH' };
  if (value === 'fire') return { color: 'bg-amber-500/90 text-white', label: 'FIRE' };
  return { color: 'bg-emerald-500/90 text-white', label: 'NORMAL' };
}

export function WebcamLiveDetectModal({
  isOpen,
  onClose,
  onIncidentCreated,
}: WebcamLiveDetectModalProps) {
  const { t } = useI18n();
  const videoRef = useRef<HTMLVideoElement | null>(null);
  const streamRef = useRef<MediaStream | null>(null);
  const recorderRef = useRef<MediaRecorder | null>(null);
  const runningRef = useRef(false);
  const inflightRef = useRef(0);

  const [phase, setPhase] = useState<Phase>('idle');
  const [error, setError] = useState<string>('');
  const [devices, setDevices] = useState<MediaDeviceInfo[]>([]);
  const [selectedDeviceId, setSelectedDeviceId] = useState<string>('');
  const [running, setRunning] = useState(false);
  const [overlay, setOverlay] = useState<OverlayState | null>(null);
  const [clipsAnalyzed, setClipsAnalyzed] = useState(0);
  const [incidentsDetected, setIncidentsDetected] = useState(0);
  const [debug, setDebug] = useState<string>('');
  const [latencyHistory, setLatencyHistory] = useState<number[]>([]);

  // Pre-flight checks that don't require any user gesture.
  const secure = isSecureContext();
  const recorderSupported = typeof MediaRecorder !== 'undefined' && Boolean(pickMimeType());
  const mediaDevicesSupported = typeof navigator !== 'undefined'
    && Boolean(navigator.mediaDevices && navigator.mediaDevices.getUserMedia);

  const stopRecorderIfAny = useCallback(() => {
    if (recorderRef.current && recorderRef.current.state !== 'inactive') {
      try {
        recorderRef.current.stop();
      } catch {
        // ignore
      }
    }
    recorderRef.current = null;
  }, []);

  const stopStreamTracks = useCallback(() => {
    if (streamRef.current) {
      streamRef.current.getTracks().forEach((track) => track.stop());
      streamRef.current = null;
    }
    if (videoRef.current) {
      try {
        videoRef.current.srcObject = null;
      } catch {
        // ignore
      }
    }
  }, []);

  const stopLiveLoop = useCallback(() => {
    runningRef.current = false;
    stopRecorderIfAny();
    setRunning(false);
  }, [stopRecorderIfAny]);

  const fullCleanup = useCallback(() => {
    stopLiveLoop();
    stopStreamTracks();
    setPhase('idle');
    setError('');
    setOverlay(null);
    setClipsAnalyzed(0);
    setIncidentsDetected(0);
    setDebug('');
    setLatencyHistory([]);
  }, [stopLiveLoop, stopStreamTracks]);

  // Reset state every time the modal opens; tear down on close.
  useEffect(() => {
    if (!isOpen) {
      fullCleanup();
    } else {
      setPhase('idle');
      setError('');
      setOverlay(null);
      setClipsAnalyzed(0);
      setIncidentsDetected(0);
      setLatencyHistory([]);
      // Enumerate devices up-front so the dropdown isn't empty even before
      // the user grants permission. Labels stay blank until permission, but
      // we get device IDs and a count, which is what we need to show "N
      // camera(s) detected".
      if (mediaDevicesSupported && navigator.mediaDevices.enumerateDevices) {
        navigator.mediaDevices
          .enumerateDevices()
          .then((list) => {
            const inputs = list.filter((d) => d.kind === 'videoinput');
            setDevices(inputs);
            setDebug(
              inputs.length === 0
                ? 'No video input devices detected by the browser. Check Windows camera privacy settings and Chrome → chrome://settings/content/camera.'
                : `Detected ${inputs.length} video input device(s). Click Start Camera to allow access.`,
            );
          })
          .catch(() => undefined);
      }
    }
    return () => {
      stopLiveLoop();
      stopStreamTracks();
    };
  // eslint-disable-next-line react-hooks/exhaustive-deps
  }, [isOpen]);

  // When phase becomes 'ready' AND a stream exists, attach to <video>.
  useEffect(() => {
    if (phase !== 'ready' || !streamRef.current || !videoRef.current) return;
    const video = videoRef.current;
    if (video.srcObject !== streamRef.current) {
      video.srcObject = streamRef.current;
    }
    video.muted = true;
    video.playsInline = true;
    video.play().catch(() => undefined);
  }, [phase]);

  const startCamera = useCallback(
    async (deviceId?: string) => {
      setError('');
      setPhase('starting');

      if (!secure) {
        setPhase('error');
        setError(
          'Camera access requires a secure context. Open this page over https:// or via http://localhost — browsers block getUserMedia on plain HTTP from a LAN IP.',
        );
        return;
      }
      if (!mediaDevicesSupported) {
        setPhase('error');
        setError('navigator.mediaDevices.getUserMedia is unavailable in this browser.');
        return;
      }
      if (!recorderSupported) {
        setPhase('error');
        setError('Your browser does not support MediaRecorder for any common codec. Try the latest Chrome, Edge, or Firefox.');
        return;
      }

      // Tear down any prior stream (e.g. user changed camera).
      stopRecorderIfAny();
      stopStreamTracks();

      // Try a sequence of progressively-stricter constraints. The first one
      // is the dead-simplest `{ video: true }` which works on the broadest
      // set of cameras / drivers; the later ones pin a specific device or
      // resolution and only run if the simple call succeeded.
      const attempts: MediaStreamConstraints[] = [];
      if (deviceId) {
        attempts.push({ video: { deviceId: { exact: deviceId } }, audio: false });
      }
      attempts.push({ video: true, audio: false });
      attempts.push({ video: { width: { ideal: 1280 }, height: { ideal: 720 } }, audio: false });

      let stream: MediaStream | null = null;
      let lastError: unknown = null;
      for (const constraints of attempts) {
        try {
          stream = await navigator.mediaDevices.getUserMedia(constraints);
          break;
        } catch (err) {
          lastError = err;
          // If permission was denied, no sense retrying with another shape —
          // every attempt will get the same NotAllowedError.
          const name = (err as Error)?.name || '';
          if (name === 'NotAllowedError' || name === 'SecurityError') break;
        }
      }

      if (!stream) {
        const err = lastError as Error | null;
        const name = err?.name || '';
        const detail = err?.message ? ` (${err.message})` : '';
        let message: string;
        if (name === 'NotAllowedError' || name === 'SecurityError') {
          message =
            'Camera permission denied. Open chrome://settings/content/camera (or click the camera icon in the address bar) and allow camera for this site, then click Retry.';
        } else if (name === 'NotFoundError' || name === 'OverconstrainedError') {
          message =
            'No camera found by the browser. ' +
            '1) Confirm Windows → Privacy & security → Camera shows your webcam under "Let desktop apps access your camera". ' +
            '2) Confirm chrome://settings/content/camera does NOT block this site. ' +
            '3) Try unplugging and re-plugging a USB camera.' +
            detail;
        } else if (name === 'NotReadableError') {
          message =
            'Camera is busy. Close any other app using the webcam (Zoom, Teams, OBS, the Windows Camera app), then click Retry.' +
            detail;
        } else {
          message = `getUserMedia failed: ${name || 'Unknown error'}${detail}`;
        }
        setPhase('error');
        setError(message);
        return;
      }

      streamRef.current = stream;

      // Refresh device labels (only filled in after permission is granted).
      const list = await navigator.mediaDevices.enumerateDevices();
      const inputs = list.filter((d) => d.kind === 'videoinput');
      setDevices(inputs);

      const track = stream.getVideoTracks()[0];
      const trackLabel = track?.label || 'unknown camera';
      const settings = track?.getSettings?.() || {};
      const activeDeviceId = settings.deviceId || track?.getCapabilities?.().deviceId || '';
      if (!selectedDeviceId) {
        setSelectedDeviceId(typeof activeDeviceId === 'string' ? activeDeviceId : (inputs[0]?.deviceId || ''));
      }
      setDebug(
        `Camera: ${trackLabel} · ${settings.width || '?'}x${settings.height || '?'} · ${pickMimeType() || 'no-recorder'} · ${inputs.length} input(s)`,
      );
      setPhase('ready');
    },
    [mediaDevicesSupported, recorderSupported, secure, selectedDeviceId, stopRecorderIfAny, stopStreamTracks],
  );

  const recordOneClip = useCallback((): Promise<Blob | null> => {
    const stream = streamRef.current;
    if (!stream) return Promise.resolve(null);
    const mimeType = pickMimeType();
    if (!mimeType) return Promise.resolve(null);

    return new Promise<Blob | null>((resolve) => {
      let recorder: MediaRecorder;
      try {
        recorder = new MediaRecorder(stream, { mimeType });
      } catch {
        resolve(null);
        return;
      }
      recorderRef.current = recorder;
      const chunks: Blob[] = [];

      // A single guard so the Promise resolves EXACTLY once, no matter which
      // of onstop / onerror / the hard-fallback timer wins the race. The loop
      // `await`s this Promise, so a path that never resolves would wedge the
      // whole demo at one analyzed clip — which is the bug we're fixing.
      let settled = false;
      let stopTimer = 0;
      let failsafeTimer = 0;
      const settle = (value: Blob | null) => {
        if (settled) return;
        settled = true;
        window.clearTimeout(stopTimer);
        window.clearTimeout(failsafeTimer);
        if (recorderRef.current === recorder) recorderRef.current = null;
        try {
          if (recorder.state !== 'inactive') recorder.stop();
        } catch {
          // ignore
        }
        resolve(value);
      };

      recorder.ondataavailable = (event) => {
        if (event.data && event.data.size > 0) chunks.push(event.data);
      };
      recorder.onstop = () => {
        if (chunks.length === 0) {
          // Surface the silent case: a fresh recorder occasionally yields no
          // data. Visible feedback beats a frozen "1 clip analyzed".
          setDebug('Recorder produced an empty clip — retrying…');
          settle(null);
          return;
        }
        settle(new Blob(chunks, { type: mimeType }));
      };
      recorder.onerror = () => {
        settle(null);
      };
      try {
        // Record WITH a timeslice so ondataavailable fires every 250ms. A
        // plain start() only flushes once on stop, and a freshly-created
        // recorder restarted every second frequently flushes nothing — which
        // froze the loop at a single analyzed clip. A timeslice guarantees
        // chunks accumulate during the window.
        recorder.start(250);
      } catch {
        settle(null);
        return;
      }
      stopTimer = window.setTimeout(() => {
        if (recorder.state !== 'inactive') {
          try {
            // Flush any buffered data before stopping so the final chunk is
            // never lost.
            recorder.requestData();
            recorder.stop();
          } catch {
            // ignore
          }
        }
      }, CLIP_SECONDS * 1000);
      // Hard fallback: if `onstop` never fires (some browsers/drivers drop the
      // event when the recorder is recreated every second), settle from
      // whatever timeslice chunks we accumulated — or null — and force-clean
      // the recorder. Without this the loop's `await` hangs forever.
      failsafeTimer = window.setTimeout(() => {
        settle(chunks.length > 0 ? new Blob(chunks, { type: mimeType }) : null);
      }, CLIP_SECONDS * 1000 + 1500);
    });
  }, []);

  const uploadClip = useCallback(
    async (blob: Blob) => {
      try {
        if (blob.size < 1024) {
          // <1 KB usually means the recorder didn't capture anything — show
          // a soft warning instead of letting the backend reject the upload.
          throw new Error('Captured clip was empty — check that the camera is producing video.');
        }
        const ext = blob.type.includes('mp4') ? 'mp4' : 'webm';
        const file = new File([blob], `webcam-${Date.now()}.${ext}`, { type: blob.type });
        const form = new FormData();
        form.append('file', file);
        form.append('camera_id', 'DEMO-WEBCAM');
        // Live webcam demo is violence-only — the backend pins every clip to
        // the violence detector regardless, but we send it explicitly too.
        form.append('event_type', 'violence');
        form.append('persist_incident', 'true');
        form.append('force', 'false');

        let response: Response;
        // Bound every request with an AbortController so a stuck server (e.g.
        // a hung ffmpeg evidence build) can never pin `inflightRef` at 1 and
        // freeze the loop. On timeout the fetch rejects, we fall through to the
        // `finally`, and the next clip can record.
        const controller = new AbortController();
        const timeoutId = window.setTimeout(() => controller.abort(), 8000);
        try {
          response = await apiFetch('/api/demo/webcam-clip', {
            method: 'POST',
            headers: buildAuthHeaders(), // no Content-Type so the browser sets the multipart boundary
            body: form,
            signal: controller.signal,
          });
        } catch (networkErr) {
          if ((networkErr as Error)?.name === 'AbortError') {
            throw new Error('Inference timed out (>8s) — dropping this clip and continuing.');
          }
          const message = networkErr instanceof Error ? networkErr.message : 'Network error';
          throw new Error(`Network unreachable — ${message}`);
        } finally {
          window.clearTimeout(timeoutId);
        }
        if (response.status === 401) {
          throw new Error('Session expired — sign back in as admin to keep the demo running.');
        }
        if (response.status === 403) {
          throw new Error('Live demo requires the admin role. Sign in as admin to use it.');
        }
        if (response.status === 413) {
          throw new Error('Clip is too large for the server. Try a shorter clip duration.');
        }
        if (response.status === 410) {
          throw new Error('Live demo is disabled in this runtime profile. Use demo_local mode.');
        }
        if (response.status === 503) {
          throw new Error('Detection model is degraded — fall back to the bundled-clip demo for now.');
        }
        if (response.status >= 500) {
          const text = await response.text().catch(() => '');
          throw new Error(text ? `Server error: ${text.slice(0, 160)}` : `Server error (HTTP ${response.status})`);
        }
        if (!response.ok) {
          const text = await response.text().catch(() => '');
          throw new Error(text || `HTTP ${response.status}`);
        }
        const payload = await response.json();
        const o = (payload?.overlay || {}) as OverlayState;
        setOverlay({
          event: o.event || 'normal',
          confidence: Number(o.confidence || 0),
          score: o.score ?? null,
          is_incident: Boolean(o.is_incident),
          task: o.task ?? null,
          people_count: o.people_count ?? null,
          vehicle_count: o.vehicle_count ?? null,
          latency_ms: o.latency_ms ?? null,
        });
        const latencyMs = Number(o.latency_ms ?? 0);
        if (Number.isFinite(latencyMs) && latencyMs > 0) {
          setLatencyHistory((previous) => {
            const next = [...previous, latencyMs];
            return next.length > LATENCY_HISTORY_LENGTH
              ? next.slice(next.length - LATENCY_HISTORY_LENGTH)
              : next;
          });
        }
        setClipsAnalyzed((previous) => previous + 1);
        if (payload?.incident?.id) {
          setIncidentsDetected((previous) => previous + 1);
          onIncidentCreated?.(payload.incident.id);
          toast.success(`Incident detected: ${payload.incident.type || 'event'}`);
        }
      } catch (err) {
        const message = err instanceof Error ? err.message : 'Upload failed';
        setDebug((previous) => `${previous}${previous ? ' · ' : ''}upload error: ${message}`);
        toast.error(message);
      } finally {
        inflightRef.current = Math.max(0, inflightRef.current - 1);
      }
    },
    [onIncidentCreated],
  );

  const liveLoop = useCallback(async () => {
    while (runningRef.current) {
      if (!streamRef.current) {
        await new Promise((resolve) => window.setTimeout(resolve, 200));
        continue;
      }
      // Record back-to-back 1s clips so the camera keeps sampling every
      // second. Recording is NOT gated on the in-flight inference: if the
      // previous clip is still being scored we just drop this one to avoid a
      // growing backlog. The on-screen verdict always reflects the newest
      // completed inference, so it stays matched to "now" while refreshing as
      // fast as the backend can keep up.
      const blob = await recordOneClip();
      if (!runningRef.current) break;
      if (!blob) {
        await new Promise((resolve) => window.setTimeout(resolve, 200));
        continue;
      }
      if (inflightRef.current >= MAX_INFLIGHT_UPLOADS) {
        continue;
      }
      inflightRef.current += 1;
      void uploadClip(blob);
    }
  }, [recordOneClip, uploadClip]);

  const startLive = useCallback(() => {
    if (!streamRef.current) {
      toast.error('Camera not ready');
      return;
    }
    runningRef.current = true;
    inflightRef.current = 0;
    setRunning(true);
    setOverlay(null);
    setClipsAnalyzed(0);
    setIncidentsDetected(0);
    void liveLoop();
  }, [liveLoop]);

  const tone = useMemo(() => eventToTone(overlay?.event), [overlay?.event]);
  // Live likelihood of a threat (violence/crash/fire) in [0,100]. Unlike the
  // NORMAL confidence (which pins ~100% on a calm scene), this visibly tracks
  // motion so the operator can see the model reacting second-by-second.
  const scorePct = Math.round((overlay?.score ?? 0) * 100);
  const latencyAvgMs = useMemo(() => {
    if (latencyHistory.length === 0) return 0;
    const total = latencyHistory.reduce((sum, value) => sum + value, 0);
    return Math.round(total / latencyHistory.length);
  }, [latencyHistory]);
  const latencyLatestMs = overlay?.latency_ms ?? null;

  const preflightWarning = useMemo(() => {
    if (!secure) return 'Insecure context — camera access is blocked. Use https:// or http://localhost.';
    if (!mediaDevicesSupported) return 'navigator.mediaDevices.getUserMedia is not available in this browser.';
    if (!recorderSupported) return 'MediaRecorder is not supported in this browser.';
    return '';
  }, [secure, mediaDevicesSupported, recorderSupported]);

  return (
    <Dialog
      open={isOpen}
      onOpenChange={(open) => {
        if (!open) {
          runningRef.current = false;
          onClose();
        }
      }}
    >
      <DialogContent className="max-w-3xl">
        <DialogHeader>
          <DialogTitle className="flex items-center gap-2">
            <Video className="h-5 w-5" />
            {t('demo.title')}
          </DialogTitle>
          <DialogDescription>{t('demo.webcamSubtitle')}</DialogDescription>
        </DialogHeader>

        <div className="space-y-4">
          {preflightWarning ? (
            <div className="flex items-start gap-2 rounded border border-amber-500/40 bg-amber-500/10 p-3 text-sm text-amber-700 dark:text-amber-300">
              <AlertCircle className="mt-0.5 h-4 w-4 shrink-0" />
              <span>{preflightWarning}</span>
            </div>
          ) : null}

          <div className="grid grid-cols-1 gap-3 sm:grid-cols-2">
            <div className="space-y-1">
              <label className="text-xs text-muted-foreground">{t('demo.camera')}</label>
              <Select
                value={
                  devices.some((device) => device.deviceId === selectedDeviceId)
                    ? selectedDeviceId
                    : undefined
                }
                onValueChange={(value) => {
                  if (!value || value === '__none__') return;
                  setSelectedDeviceId(value);
                  if (phase === 'ready' || phase === 'starting') {
                    void startCamera(value);
                  }
                }}
              >
                <SelectTrigger>
                  <SelectValue placeholder={
                    devices.length === 0
                      ? (phase === 'starting' ? t('demo.cameraPending') : t('demo.cameraNone'))
                      : t('demo.cameraPickPrompt')
                  } />
                </SelectTrigger>
                <SelectContent>
                  {(() => {
                    const usable = devices.filter((device) => Boolean(device.deviceId));
                    if (usable.length === 0) {
                      return (
                        <SelectItem value="__none__" disabled>
                          {phase === 'starting'
                            ? t('demo.cameraPending')
                            : devices.length > 0
                              ? t('demo.cameraPending')
                              : t('demo.cameraNone')}
                        </SelectItem>
                      );
                    }
                    return usable.map((device, index) => (
                      <SelectItem key={device.deviceId} value={device.deviceId}>
                        {device.label || `${t('demo.camera')} ${index + 1}`}
                      </SelectItem>
                    ));
                  })()}
                </SelectContent>
              </Select>
            </div>
            <div className="space-y-1">
              <label className="text-xs text-muted-foreground">{t('demo.detectMode')}</label>
              <div className="flex h-10 items-center gap-2 rounded-md border border-red-500/30 bg-red-500/10 px-3 text-sm font-medium text-red-600 dark:text-red-300">
                <span className="h-2 w-2 animate-pulse rounded-full bg-red-500" />
                {t('demo.violence')}
              </div>
            </div>
          </div>

          <div className="relative aspect-video w-full overflow-hidden rounded-lg border border-gray-800 bg-black">
            <video
              ref={videoRef}
              autoPlay
              muted
              playsInline
              className="absolute inset-0 h-full w-full object-cover"
            />

            {/* Live overlay */}
            {running && (
              <div className="absolute left-2 top-2 flex items-center gap-2 rounded bg-red-600/90 px-2 py-1 text-xs font-bold text-white">
                <span className="h-2 w-2 animate-pulse rounded-full bg-white" />
                LIVE
              </div>
            )}
            {overlay && (
              <div className="absolute right-2 top-2 flex flex-col items-end gap-1">
                <span className={`rounded px-2 py-1 text-xs font-bold ${tone.color}`}>
                  {tone.label} · {scorePct}%
                </span>
                {overlay.people_count ? (
                  <span className="rounded bg-red-500/80 px-2 py-1 text-xs text-white">
                    {overlay.people_count} {overlay.people_count === 1 ? 'person' : 'people'}
                  </span>
                ) : null}
                {overlay.vehicle_count ? (
                  <span className="rounded bg-orange-500/80 px-2 py-1 text-xs text-white">
                    {overlay.vehicle_count} {overlay.vehicle_count === 1 ? 'vehicle' : 'vehicles'}
                  </span>
                ) : null}
              </div>
            )}

            {phase !== 'ready' && (
              <div className="absolute inset-0 flex flex-col items-center justify-center bg-black/70 px-4 text-center text-sm text-gray-200">
                {phase === 'starting' ? (
                  <>
                    <Loader2 className="mb-2 h-6 w-6 animate-spin" />
                    {t('demo.cameraStarting')}
                  </>
                ) : phase === 'error' ? (
                  <>
                    <AlertCircle className="mb-2 h-6 w-6 text-red-400" />
                    <div className="max-w-xl text-red-200">{error}</div>
                  </>
                ) : (
                  <>
                    <Camera className="mb-3 h-8 w-8 text-cyan-300" />
                    <div className="mb-3 max-w-md text-gray-100">
                      {t('demo.startCameraHint')}
                    </div>
                    <Button
                      onClick={() => void startCamera(selectedDeviceId || undefined)}
                      disabled={Boolean(preflightWarning)}
                      className="bg-blue-600 hover:bg-blue-700"
                    >
                      <Camera className="mr-2 h-4 w-4" />
                      {t('demo.startCamera')}
                    </Button>
                  </>
                )}
              </div>
            )}
          </div>

          <div className="flex flex-wrap items-center gap-2">
            {phase === 'ready' && !running ? (
              <Button onClick={startLive} className="bg-blue-600 hover:bg-blue-700">
                <Play className="mr-2 h-4 w-4" />
                {t('demo.startLive')}
              </Button>
            ) : null}
            {running ? (
              <Button onClick={stopLiveLoop} variant="destructive">
                <Square className="mr-2 h-4 w-4" />
                {t('demo.stopLive')}
              </Button>
            ) : null}
            {phase === 'error' ? (
              <Button onClick={() => void startCamera(selectedDeviceId || undefined)} variant="outline">
                <Camera className="mr-2 h-4 w-4" />
                {t('demo.retryCamera')}
              </Button>
            ) : null}

            <Badge variant="outline">
              {t('demo.clipsAnalyzed', { count: clipsAnalyzed })}
            </Badge>
            <Badge
              className={
                incidentsDetected > 0
                  ? 'bg-red-500/20 text-red-300 border-red-500/30'
                  : 'bg-emerald-500/20 text-emerald-300 border-emerald-500/30'
              }
            >
              {t('demo.incidentsDetected', { count: incidentsDetected })}
            </Badge>
          </div>

          <div className="grid grid-cols-2 gap-2 sm:grid-cols-3">
            <div className="rounded-lg border border-border bg-muted/30 px-3 py-2">
              <div className="text-[10px] uppercase tracking-wide text-muted-foreground">
                Last clip latency
              </div>
              <div className="text-xl font-bold tabular-nums">
                {latencyLatestMs ? `${latencyLatestMs} ms` : '—'}
              </div>
            </div>
            <div className="rounded-lg border border-border bg-muted/30 px-3 py-2">
              <div className="text-[10px] uppercase tracking-wide text-muted-foreground">
                Rolling avg ({latencyHistory.length}/{LATENCY_HISTORY_LENGTH})
              </div>
              <div className="text-xl font-bold tabular-nums">
                {latencyAvgMs ? `${latencyAvgMs} ms` : '—'}
              </div>
            </div>
            <div className="rounded-lg border border-border bg-muted/30 px-3 py-2 col-span-2 sm:col-span-1">
              <div className="text-[10px] uppercase tracking-wide text-muted-foreground">
                Threat score
              </div>
              <div className="text-xl font-bold tabular-nums">
                {overlay ? `${scorePct}%` : '—'}
              </div>
            </div>
          </div>

          {debug ? (
            <p className="rounded border border-border bg-muted/30 px-2 py-1 text-[11px] font-mono text-muted-foreground">
              {debug}
            </p>
          ) : null}

          <p className="text-xs text-muted-foreground">{t('demo.webcamTip')}</p>
        </div>
      </DialogContent>
    </Dialog>
  );
}
