import { useEffect, useRef } from 'react';
import type {
  CameraTrackingData,
  TrackedObjectBox,
  TrackedVideoFrame,
} from '../providers/VigilRealtimeProvider';

export interface VideoDetectionOverlayProps {
  videoEl: HTMLVideoElement | null;
  tracking: CameraTrackingData | null | undefined;
  objectFit?: 'cover' | 'contain';
}

export interface VideoRenderRect {
  offsetX: number;
  offsetY: number;
  drawnWidth: number;
  drawnHeight: number;
}

export interface InterpolatedObjectBox {
  object: TrackedObjectBox;
  alpha: number;
}

/**
 * Compute exact displayed video rectangle inside a container of size
 * containerW x containerH given natural video dimensions videoW x videoH.
 */
export function computeVideoRenderRect(
  containerW: number,
  containerH: number,
  videoW: number,
  videoH: number,
  objectFit: 'cover' | 'contain' = 'cover',
): VideoRenderRect | null {
  if (containerW <= 0 || containerH <= 0 || videoW <= 0 || videoH <= 0) {
    return null;
  }
  const scale =
    objectFit === 'contain'
      ? Math.min(containerW / videoW, containerH / videoH)
      : Math.max(containerW / videoW, containerH / videoH);
  const drawnWidth = videoW * scale;
  const drawnHeight = videoH * scale;
  return {
    offsetX: (containerW - drawnWidth) / 2,
    offsetY: (containerH - drawnHeight) / 2,
    drawnWidth,
    drawnHeight,
  };
}

/**
 * Sample/interpolate tracked bounding boxes at the given playback time.
 * Keeps tracking smooth across frames and avoids flickering during brief misses.
 */
export function resolveObjectsAtTime(
  tracking: CameraTrackingData | null | undefined,
  currentTimeS: number,
): InterpolatedObjectBox[] {
  if (!tracking) return [];

  const frames: TrackedVideoFrame[] = Array.isArray(tracking.frames) ? tracking.frames : [];
  if (frames.length === 0) {
    return (tracking.latest_objects || []).map((obj) => ({ object: obj, alpha: 1 }));
  }
  if (frames.length === 1) {
    return (frames[0].objects || []).map((obj) => ({ object: obj, alpha: 1 }));
  }

  const duration = Number(tracking.duration_s || 0);
  const maxFrameTime = frames[frames.length - 1].time_s;
  const effectiveDuration = duration > 0 ? duration : maxFrameTime;

  // Live HLS streams can advance video.currentTime past a clip's 0..duration range;
  // wrap into the tracked window only when duration is finite and positive.
  const t =
    effectiveDuration > 0 && currentTimeS >= 0
      ? currentTimeS % Math.max(effectiveDuration, 0.001)
      : 0;

  let prev = frames[0];
  let next = frames[frames.length - 1];

  if (t <= frames[0].time_s) {
    return (frames[0].objects || []).map((obj) => ({ object: obj, alpha: 1 }));
  }
  if (t >= frames[frames.length - 1].time_s) {
    return (frames[frames.length - 1].objects || []).map((obj) => ({ object: obj, alpha: 1 }));
  }

  for (let i = 0; i < frames.length - 1; i += 1) {
    if (frames[i].time_s <= t && t <= frames[i + 1].time_s) {
      prev = frames[i];
      next = frames[i + 1];
      break;
    }
  }

  const span = next.time_s - prev.time_s;
  if (span <= 0.001 || span > 1.25) {
    const chosen = Math.abs(t - prev.time_s) <= Math.abs(next.time_s - t) ? prev : next;
    return (chosen.objects || []).map((obj) => ({ object: obj, alpha: 1 }));
  }

  const ratio = Math.max(0, Math.min(1, (t - prev.time_s) / span));
  const nextById = new Map<number, TrackedObjectBox>();
  for (const obj of next.objects || []) {
    nextById.set(obj.track_id, obj);
  }

  const matchedIds = new Set<number>();
  const output: InterpolatedObjectBox[] = [];

  for (const prevObj of prev.objects || []) {
    const nextObj = nextById.get(prevObj.track_id);
    if (nextObj) {
      matchedIds.add(prevObj.track_id);
      const interpolatedNorm: [number, number, number, number] = [
        prevObj.bbox_norm[0] + (nextObj.bbox_norm[0] - prevObj.bbox_norm[0]) * ratio,
        prevObj.bbox_norm[1] + (nextObj.bbox_norm[1] - prevObj.bbox_norm[1]) * ratio,
        prevObj.bbox_norm[2] + (nextObj.bbox_norm[2] - prevObj.bbox_norm[2]) * ratio,
        prevObj.bbox_norm[3] + (nextObj.bbox_norm[3] - prevObj.bbox_norm[3]) * ratio,
      ];
      output.push({
        object: {
          ...nextObj,
          bbox_norm: interpolatedNorm,
        },
        alpha: 1,
      });
    } else if (t - prev.time_s <= 0.45) {
      // Short grace hold avoids single-frame detection flicker.
      output.push({
        object: prevObj,
        alpha: Math.max(0.45, 1 - (t - prev.time_s) / 0.55),
      });
    }
  }

  // Appear new tracks cleanly when approaching nextFrame.
  if (ratio >= 0.5) {
    for (const nextObj of next.objects || []) {
      if (!matchedIds.has(nextObj.track_id)) {
        output.push({
          object: nextObj,
          alpha: Math.min(1, (ratio - 0.5) * 2),
        });
      }
    }
  }

  return output;
}

export function getBoxVisualStyle(severity: string, label: string): {
  stroke: string;
  labelBg: string;
  labelText: string;
  tagText: string;
} {
  const normalizedSeverity = (severity || 'normal').trim().toLowerCase();
  const normalizedLabel = (label || 'object').trim().toUpperCase();

  if (normalizedSeverity === 'high' || normalizedSeverity === 'critical') {
    return {
      stroke: '#ef4444',
      labelBg: 'rgba(220, 38, 38, 0.92)',
      labelText: '#ffffff',
      tagText: `HIGH ANOMALY: ${normalizedLabel}`,
    };
  }
  if (normalizedSeverity === 'suspicious' || normalizedSeverity === 'medium' || normalizedSeverity === 'low') {
    return {
      stroke: '#eab308',
      labelBg: 'rgba(234, 179, 8, 0.95)',
      labelText: '#090d16',
      tagText: `SUSPICIOUS: ${normalizedLabel}`,
    };
  }
  return {
    stroke: '#22c55e',
    labelBg: 'rgba(22, 163, 74, 0.88)',
    labelText: '#ffffff',
    tagText: normalizedLabel,
  };
}

export function VideoDetectionOverlay({
  videoEl,
  tracking,
  objectFit = 'cover',
}: VideoDetectionOverlayProps) {
  const canvasRef = useRef<HTMLCanvasElement | null>(null);
  const trackingRef = useRef<CameraTrackingData | null | undefined>(tracking);
  trackingRef.current = tracking;
  const videoRef = useRef<HTMLVideoElement | null>(videoEl);
  videoRef.current = videoEl;
  const sizeRef = useRef<{ width: number; height: number; dpr: number }>({
    width: 0,
    height: 0,
    dpr: 1,
  });

  useEffect(() => {
    const canvas = canvasRef.current;
    if (!canvas) return;

    const updateCanvasSize = () => {
      const rect = canvas.getBoundingClientRect();
      const dpr = Math.min(window.devicePixelRatio || 1, 2);
      const width = Math.max(0, Math.round(rect.width));
      const height = Math.max(0, Math.round(rect.height));
      if (
        sizeRef.current.width !== width ||
        sizeRef.current.height !== height ||
        sizeRef.current.dpr !== dpr
      ) {
        sizeRef.current = { width, height, dpr };
        canvas.width = Math.max(1, Math.round(width * dpr));
        canvas.height = Math.max(1, Math.round(height * dpr));
      }
    };

    updateCanvasSize();

    let resizeObserver: ResizeObserver | null = null;
    if (typeof ResizeObserver !== 'undefined') {
      resizeObserver = new ResizeObserver(() => {
        updateCanvasSize();
      });
      resizeObserver.observe(canvas);
    }

    let rafId = 0;

    const drawFrame = () => {
      const ctx = canvas.getContext('2d');
      const { width: cssW, height: cssH, dpr } = sizeRef.current;
      const currentTracking = trackingRef.current;
      const video = videoRef.current;

      if (ctx && cssW > 0 && cssH > 0) {
        ctx.setTransform(dpr, 0, 0, dpr, 0, 0);
        ctx.clearRect(0, 0, cssW, cssH);

        if (currentTracking) {
          const vidW = (video && video.videoWidth > 0 ? video.videoWidth : currentTracking.width) || 0;
          const vidH = (video && video.videoHeight > 0 ? video.videoHeight : currentTracking.height) || 0;
          const renderRect = computeVideoRenderRect(cssW, cssH, vidW, vidH, objectFit);

          if (renderRect) {
            const currentTime = video && Number.isFinite(video.currentTime) ? video.currentTime : 0;
            const items = resolveObjectsAtTime(currentTracking, currentTime);

            ctx.font = '600 10px ui-monospace, SFMono-Regular, Menlo, Monaco, Consolas, monospace';
            ctx.textBaseline = 'top';

            for (const { object: obj, alpha } of items) {
              const [nx1, ny1, nx2, ny2] = obj.bbox_norm;
              const rawX1 = renderRect.offsetX + nx1 * renderRect.drawnWidth;
              const rawY1 = renderRect.offsetY + ny1 * renderRect.drawnHeight;
              const rawX2 = renderRect.offsetX + nx2 * renderRect.drawnWidth;
              const rawY2 = renderRect.offsetY + ny2 * renderRect.drawnHeight;

              // Clip strictly within visible video canvas bounds.
              const x1 = Math.max(1, Math.min(cssW - 1, rawX1));
              const y1 = Math.max(1, Math.min(cssH - 1, rawY1));
              const x2 = Math.max(1, Math.min(cssW - 1, rawX2));
              const y2 = Math.max(1, Math.min(cssH - 1, rawY2));
              const boxW = x2 - x1;
              const boxH = y2 - y1;
              if (boxW < 6 || boxH < 6) {
                continue;
              }

              const visual = getBoxVisualStyle(obj.severity, obj.label);
              ctx.save();
              ctx.globalAlpha = alpha;
              ctx.strokeStyle = visual.stroke;
              ctx.lineWidth = 1.5;
              ctx.strokeRect(x1, y1, boxW, boxH);

              // Subtle corner brackets for quick CV readability
              const cornerLen = Math.min(8, boxW * 0.25, boxH * 0.25);
              ctx.lineWidth = 2.25;
              ctx.beginPath();
              ctx.moveTo(x1, y1 + cornerLen);
              ctx.lineTo(x1, y1);
              ctx.lineTo(x1 + cornerLen, y1);
              ctx.moveTo(x2 - cornerLen, y1);
              ctx.lineTo(x2, y1);
              ctx.lineTo(x2, y1 + cornerLen);
              ctx.moveTo(x1, y2 - cornerLen);
              ctx.lineTo(x1, y2);
              ctx.lineTo(x1 + cornerLen, y2);
              ctx.moveTo(x2 - cornerLen, y2);
              ctx.lineTo(x2, y2);
              ctx.lineTo(x2, y2 - cornerLen);
              ctx.stroke();

              const labelText = `[ID:${obj.track_id}] ${visual.tagText}`;
              const textWidth = ctx.measureText(labelText).width;
              const pillW = Math.min(cssW - 4, textWidth + 8);
              const pillH = 14;
              const pillX = Math.max(2, Math.min(cssW - pillW - 2, x1));
              // Place above box cleanly; drop just inside bottom edge only if at top border
              const pillY = y1 >= pillH + 3 ? y1 - pillH - 2 : Math.min(cssH - pillH - 2, y1 + 2);

              ctx.fillStyle = visual.labelBg;
              ctx.fillRect(pillX, pillY, pillW, pillH);

              ctx.fillStyle = visual.labelText;
              ctx.fillText(labelText, pillX + 4, pillY + 2, pillW - 6);
              ctx.restore();
            }
          }
        }
      }

      rafId = window.requestAnimationFrame(drawFrame);
    };

    rafId = window.requestAnimationFrame(drawFrame);

    return () => {
      window.cancelAnimationFrame(rafId);
      if (resizeObserver) {
        resizeObserver.disconnect();
      }
      const ctx = canvas.getContext('2d');
      if (ctx) {
        ctx.clearRect(0, 0, canvas.width, canvas.height);
      }
    };
  }, [objectFit]);

  return (
    <canvas
      ref={canvasRef}
      data-testid="video-detection-overlay"
      className="pointer-events-none absolute inset-0 h-full w-full"
    />
  );
}
