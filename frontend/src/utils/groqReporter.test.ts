import { describe, expect, it, vi, beforeEach, afterEach } from 'vitest';

import {
  analyzeCameraWithGroq,
  downloadGroqReport,
  filterGroqReportsForExport,
  type GroqCameraReport,
} from './groqReporter';
import { buildDispatchAnnouncement } from './alertAnnouncer';

describe('groqReporter', () => {
  beforeEach(() => {
    vi.restoreAllMocks();
  });

  afterEach(() => {
    vi.unstubAllGlobals();
  });

  it('analyzes a camera frame via Groq chat completions and normalizes the report', async () => {
    const fetchMock = vi.fn().mockResolvedValue({
      ok: true,
      json: async () => ({
        choices: [
          {
            message: {
              content: JSON.stringify({
                incident_detected: true,
                severity: 'critical',
                category: 'violence',
                title: 'Altercation near parked car',
                summary: 'Two individuals are physically fighting beside a red sedan in CAM-042.',
                recommended_action: 'Alert security and review CAM-042 immediately.',
              }),
            },
          },
        ],
      }),
    });
    vi.stubGlobal('fetch', fetchMock);

    const report = await analyzeCameraWithGroq({
      apiKey: 'gsk_test_123',
      model: 'qwen/qwen3.8-27b',
      camera: {
        id: 'CAM-042',
        name: 'North Gate',
        location: 'North Parking',
        status: 'online',
      },
      frameDataUrl: 'data:image/jpeg;base64,abc123',
      frameCount: 3,
    });

    expect(fetchMock).toHaveBeenCalledTimes(1);
    expect(report.cameraId).toBe('CAM-042');
    expect(report.incidentDetected).toBe(true);
    expect(report.severity).toBe('critical');
    expect(report.title).toBe('Altercation near parked car');
    expect(report.summary).toContain('physically fighting');
    expect(report.needsAttention).toBe(true);
    expect(report.dispatchedOfficers.length).toBeGreaterThan(0);
    expect(report.prediction).toBeTruthy();
    expect(report.confidencePercent).toBeGreaterThan(0);
    expect(report.analyzedFromFrame).toBe(true);
  });

  it('preserves full-video backend incident detection even when Groq vision falls back or misses a frame', async () => {
    const fetchMock = vi.fn().mockResolvedValue({
      ok: true,
      json: async () => ({
        choices: [
          {
            message: {
              content: JSON.stringify({
                incident_detected: false,
                needs_attention: false,
                severity: 'normal',
                category: 'normal',
                title: 'Calm street view',
                summary: 'Normal road frame.',
              }),
            },
          },
        ],
      }),
    });
    vi.stubGlobal('fetch', fetchMock);

    const report = await analyzeCameraWithGroq({
      apiKey: 'gsk_test_123',
      model: 'qwen/qwen3.8-27b',
      camera: {
        id: 'CAM-074',
        name: 'Highway East',
        location: 'Highway 4',
        status: 'online',
      },
      frameDataUrl: null,
      useVision: false,
      backendDetection: {
        event: 'crash',
        confidence: 0.817,
        isIncident: true,
        vehicleCount: 3,
      },
    });

    expect(report.incidentDetected).toBe(true);
    expect(report.needsAttention).toBe(true);
    expect(report.severity).toBe('critical');
    expect(report.confidencePercent).toBe(82);
    expect(report.dispatchedOfficers.length).toBeGreaterThan(0);
  });

  it('filters and exports Groq reports by camera and alert scope', () => {
    const sampleReports: GroqCameraReport[] = [
      {
        id: 'R1',
        cameraId: 'CAM-042',
        cameraName: 'North Gate',
        location: 'North Parking',
        timestamp: '2026-12-13T02:00:00Z',
        model: 'qwen/qwen3.8-27b',
        incidentDetected: true,
        needsAttention: true,
        severity: 'high',
        category: 'violence',
        prediction: 'Physical Violence (90%)',
        confidencePercent: 90,
        title: 'Fight detected',
        summary: 'Altercation observed near gate.',
        recommendedAction: 'Dispatch responder.',
        recommendedUnits: '2 Patrol Officers',
        dispatchedOfficers: [
          {
            unitId: 'UNIT-A1',
            officerName: 'Sgt. Marcus Vance',
            role: 'Rapid Response Patrol',
            distanceKm: 0.3,
            etaMinutes: 2,
            status: 'En Route',
          },
        ],
        analyzedFromFrame: true,
      },
      {
        id: 'R2',
        cameraId: 'CAM-074',
        cameraName: 'Highway East',
        location: 'Highway 4',
        timestamp: '2026-12-13T02:01:00Z',
        model: 'qwen/qwen3.8-27b',
        incidentDetected: false,
        needsAttention: false,
        severity: 'normal',
        category: 'normal',
        prediction: 'Normal Traffic (88%)',
        confidencePercent: 88,
        title: 'Normal traffic',
        summary: 'Red truck moving steadily along highway.',
        recommendedAction: 'Continue monitoring.',
        recommendedUnits: 'None',
        dispatchedOfficers: [],
        analyzedFromFrame: true,
      },
    ];

    expect(
      filterGroqReportsForExport(sampleReports, { cameraFilter: 'all', scope: 'alerts_only' }),
    ).toHaveLength(1);
    expect(
      filterGroqReportsForExport(sampleReports, { cameraFilter: 'CAM-074', scope: 'all' }),
    ).toHaveLength(1);

    const createObjectUrlMock = vi.fn(() => 'blob:mock-url');
    const revokeObjectUrlMock = vi.fn();
    vi.stubGlobal('URL', {
      ...URL,
      createObjectURL: createObjectUrlMock,
      revokeObjectURL: revokeObjectUrlMock,
    });
    const clickSpy = vi.spyOn(HTMLAnchorElement.prototype, 'click').mockImplementation(() => undefined);

    const csvResult = downloadGroqReport(sampleReports, {
      title: 'Test Report',
      cameraFilter: 'all',
      scope: 'alerts_only',
      format: 'csv',
    });

    expect(csvResult.count).toBe(1);
    expect(csvResult.filename).toMatch(/^test_report_.*\.csv$/);
    expect(clickSpy).toHaveBeenCalledTimes(1);

    const announcement = buildDispatchAnnouncement(sampleReports[0]);
    expect(announcement).toContain('Camera 042');
    expect(announcement).toContain('North Parking');
    expect(announcement).toContain('Fight detected');
    expect(announcement).toContain('Rapid Response Patrol');
    expect(announcement).toContain('UNIT A1');
  });
});
