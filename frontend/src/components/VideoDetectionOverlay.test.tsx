import { render, screen } from '@testing-library/react';
import { describe, expect, it, vi } from 'vitest';

import {
  computeVideoRenderRect,
  getBoxVisualStyle,
  resolveObjectsAtTime,
  VideoDetectionOverlay,
} from './VideoDetectionOverlay';
import type { CameraTrackingData } from '../providers/VigilRealtimeProvider';

describe('VideoDetectionOverlay geometry & tracking helpers', () => {
  it('computes exact object-cover and object-contain rects across container resizes', () => {
    // 16:9 video (1280x720) inside a taller 4:3 container (400x300)
    const coverRect = computeVideoRenderRect(400, 300, 1280, 720, 'cover');
    expect(coverRect).not.toBeNull();
    // scale = max(400/1280=0.3125, 300/720=0.41666) => drawnHeight=300, drawnWidth=533.33, offsetX=-66.66
    expect(coverRect!.drawnHeight).toBeCloseTo(300, 1);
    expect(coverRect!.drawnWidth).toBeCloseTo(533.33, 1);
    expect(coverRect!.offsetX).toBeCloseTo(-66.67, 1);
    expect(coverRect!.offsetY).toBeCloseTo(0, 1);

    const containRect = computeVideoRenderRect(400, 300, 1280, 720, 'contain');
    expect(containRect).not.toBeNull();
    expect(containRect!.drawnWidth).toBeCloseTo(400, 1);
    expect(containRect!.drawnHeight).toBeCloseTo(225, 1);
    expect(containRect!.offsetX).toBeCloseTo(0, 1);
    expect(containRect!.offsetY).toBeCloseTo(37.5, 1);
  });

  it('interpolates tracked boxes smoothly by track_id and wraps looping video time', () => {
    const tracking: CameraTrackingData = {
      width: 1280,
      height: 720,
      duration_s: 4.0,
      frames: [
        {
          frame_index: 0,
          time_s: 0.0,
          width: 1280,
          height: 720,
          objects: [
            {
              track_id: 101,
              label: 'person',
              confidence: 0.9,
              severity: 'normal',
              bbox: [128, 72, 256, 360],
              bbox_norm: [0.1, 0.1, 0.2, 0.5],
            },
          ],
        },
        {
          frame_index: 25,
          time_s: 1.0,
          width: 1280,
          height: 720,
          objects: [
            {
              track_id: 101,
              label: 'person',
              confidence: 0.92,
              severity: 'normal',
              bbox: [384, 72, 512, 360],
              bbox_norm: [0.3, 0.1, 0.4, 0.5],
            },
          ],
        },
      ],
    };

    // t = 0.5s => halfway between 0.0s and 1.0s
    const mid = resolveObjectsAtTime(tracking, 0.5);
    expect(mid).toHaveLength(1);
    expect(mid[0].object.track_id).toBe(101);
    expect(mid[0].object.bbox_norm[0]).toBeCloseTo(0.2, 3);
    expect(mid[0].object.bbox_norm[2]).toBeCloseTo(0.3, 3);

    // Loop wrap at 4.5s === 0.5s
    const wrapped = resolveObjectsAtTime(tracking, 4.5);
    expect(wrapped[0].object.bbox_norm[0]).toBeCloseTo(0.2, 3);
  });

  it('assigns green for normal, yellow for suspicious, and red for high anomalies', () => {
    expect(getBoxVisualStyle('normal', 'person').stroke).toBe('#22c55e');
    expect(getBoxVisualStyle('suspicious', 'fire').stroke).toBe('#eab308');
    expect(getBoxVisualStyle('high', 'fire').stroke).toBe('#ef4444');
    expect(getBoxVisualStyle('critical', 'fire').tagText).toBe('HIGH ANOMALY: FIRE');
  });

  it('mounts transparent canvas overlay and cleans up animation frame on unmount', () => {
    const cancelSpy = vi.spyOn(window, 'cancelAnimationFrame');
    const { unmount } = render(
      <VideoDetectionOverlay videoEl={null} tracking={null} objectFit="cover" />,
    );
    const canvas = screen.getByTestId('video-detection-overlay');
    expect(canvas).toHaveClass('pointer-events-none');
    unmount();
    expect(cancelSpy).toHaveBeenCalled();
  });
});
