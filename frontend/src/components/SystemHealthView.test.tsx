import { render, screen, waitFor } from '@testing-library/react';
import { vi } from 'vitest';

import { SystemHealthView } from './SystemHealthView';

const apiFetchMock = vi.fn();

vi.mock('../utils/api', () => ({
  apiFetch: (...args: unknown[]) => apiFetchMock(...args),
}));

function jsonResponse(payload: unknown): Response {
  return {
    ok: true,
    status: 200,
    json: async () => payload,
  } as Response;
}

describe('SystemHealthView', () => {
  beforeEach(() => {
    apiFetchMock.mockImplementation(async (path: string) => {
      if (path === '/api/system-stats') {
        return jsonResponse({
          sampledAt: '2026-04-22T00:00:00Z',
          db: { ok: true, driver: 'sqlite', latencyMs: 4.2 },
          metrics: {
            cpu: 23,
            memory: 41,
            disk: 55,
            latency: 18,
            dbLatency: 4.2,
            networkMbps: 1.7,
            uptime: '0h 45m',
            inferenceLatency: 11,
            inferenceLatencyMax: 19,
          },
          sources: {
            total: 4,
            enabled: 4,
            active: 3,
            degraded: 1,
            restartCountTotal: 5,
            errorCountTotal: 2,
            byState: { running: 3, degraded: 1 },
            byKind: { webcam: 2, rtsp: 1, upload_mp4: 1 },
          },
          incidents: {
            total: 7,
            active: 3,
            activeByType: { violence: 1, fire: 2 },
            byStatus: { active: 2, detected: 1, resolved: 4 },
          },
          inference: {
            averageLatencyMs: 11,
            maxLatencyMs: 19,
            sampleCount: 4,
            cameraLatencyMs: { average: 12, max: 19, sampleCount: 3 },
            modelLatencyMs: { average: 10, max: 17, byTask: { violence: 9, crash: 11, fire: 10 } },
          },
          services: [
            { name: 'API Gateway', status: 'online', uptime: '0h 45m', responseTime: '18ms' },
            { name: 'Source Orchestrator', status: 'degraded', uptime: '0h 45m', responseTime: '4.2ms' },
            { name: 'Detection Engine', status: 'online', uptime: '0h 45m', responseTime: '11ms' },
            { name: 'Database', status: 'online', uptime: '0h 45m', responseTime: '4.2ms' },
          ],
          models: [],
          modelHealth: { total: 4, enabled: 3, degraded: 1, failed: 0, byHealthState: { active: 2, degraded: 1, disabled: 1 } },
          counts: { activeStreams: 3, incidentsTotal: 7, activeIncidents: 3, degradedSources: 1, enabledModels: 3, failedModels: 0 },
        });
      }
      if (path === '/api/models') {
        return jsonResponse([
          {
            id: 'MODEL-FIRE-RESERVED',
            task: 'fire',
            name: 'Fire Detector',
            runtime: 'onnx',
            threshold: 0.55,
            enabled: false,
            health_state: 'degraded',
            status: 'disabled',
            validation_errors: ['Missing fire model artifact contract'],
            benchmark_report: null,
            loadable: false,
          },
        ]);
      }
      return jsonResponse({});
    });
  });

  it('renders backend-truth operational highlights instead of placeholders', async () => {
    render(<SystemHealthView />);

    await waitFor(() => {
      expect(screen.getByText('Active Sources')).toBeInTheDocument();
    });

    expect(screen.getByText('3/4')).toBeInTheDocument();
    expect(screen.getByText('5')).toBeInTheDocument();
    expect(screen.getByText('Database reachable')).toBeInTheDocument();
    expect(screen.getByText('fire: 2')).toBeInTheDocument();
    expect(screen.getByText('webcam: 2')).toBeInTheDocument();
    expect(screen.getByText('Source Orchestrator')).toBeInTheDocument();
  });
});
