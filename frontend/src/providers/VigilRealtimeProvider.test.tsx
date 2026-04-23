import { act, render, screen, waitFor } from '@testing-library/react';
import { type ReactNode } from 'react';
import { vi } from 'vitest';

import { VigilRealtimeProvider, useVigilRealtime } from './VigilRealtimeProvider';

const apiFetchMock = vi.fn();
const ioMock = vi.fn();
const socketHandlers: Record<string, (payload: unknown) => void> = {};

vi.mock('@/utils/api', () => ({
  apiFetch: (...args: unknown[]) => apiFetchMock(...args),
  buildAuthHeaders: vi.fn((headers?: HeadersInit) => headers || {}),
  getAuthToken: vi.fn(() => 'unit-test-token'),
  socketBaseUrl: vi.fn(() => 'http://127.0.0.1:5000'),
}));

vi.mock('socket.io-client', () => ({
  io: (...args: unknown[]) => ioMock(...args),
}));

vi.mock('sonner', () => ({
  toast: {
    custom: vi.fn(),
    info: vi.fn(),
    success: vi.fn(),
    error: vi.fn(),
    dismiss: vi.fn(),
  },
}));

function jsonResponse(payload: unknown, ok: boolean = true): Response {
  return {
    ok,
    status: ok ? 200 : 500,
    json: async () => payload,
  } as Response;
}

function Snapshot() {
  const { systemStatus, systemStats, activeIncidents, cameraStatuses } = useVigilRealtime();
  return (
    <div>
      <div data-testid="system-status">{systemStatus}</div>
      <div data-testid="active-incidents">{activeIncidents.length}</div>
      <div data-testid="camera-count">{cameraStatuses.size}</div>
      <div data-testid="active-streams">{systemStats?.counts?.activeStreams ?? 0}</div>
    </div>
  );
}

function renderWithProvider(children: ReactNode) {
  return render(<VigilRealtimeProvider>{children}</VigilRealtimeProvider>);
}

describe('VigilRealtimeProvider', () => {
  beforeEach(() => {
    localStorage.setItem('authToken', 'unit-test-token');
    apiFetchMock.mockImplementation(async (path: string) => {
      if (path === '/api/cameras') {
        return jsonResponse([
          { id: 'CAM-042', location: 'North Lobby', status: 'online', stream_url: '/api/media/live/cam-042/index.m3u8' },
        ]);
      }
      if (path === '/api/offline-mode') {
        return jsonResponse({ offline_mode: false });
      }
      if (path === '/api/system/health') {
        return jsonResponse({ ok: true });
      }
      if (path === '/api/system-stats') {
        return jsonResponse({
          metrics: { latency: 21, dbLatency: 5, uptime: '0h 12m' },
          counts: { activeStreams: 1, incidentsTotal: 2, activeIncidents: 1 },
          services: [{ name: 'Database', status: 'online', responseTime: '5ms', uptime: '0h 12m' }],
          sources: { total: 1, active: 1, degraded: 0, byState: { running: 1 }, byKind: { webcam: 1 } },
          incidents: { total: 2, active: 1, activeByType: { violence: 1 }, byStatus: { active: 1, resolved: 1 } },
          inference: { averageLatencyMs: 12, maxLatencyMs: 18, sampleCount: 2 },
        });
      }
      if (path === '/api/incidents') {
        return jsonResponse([
          {
            id: 'INC-001',
            type: 'violence',
            severity: 'critical',
            location: 'North Lobby',
            cameraId: 'CAM-042',
            status: 'active',
            timestamp: '2026-04-22T00:00:00Z',
            confidence: 92,
          },
        ]);
      }
      return jsonResponse({});
    });

    ioMock.mockImplementation(() => ({
      on: vi.fn((event: string, handler: (payload: unknown) => void) => {
        socketHandlers[event] = handler;
      }),
      disconnect: vi.fn(),
    }));
  });

  afterEach(() => {
    Object.keys(socketHandlers).forEach((key) => delete socketHandlers[key]);
  });

  it('hydrates live status from the shared API path and reacts to socket incidents', async () => {
    renderWithProvider(<Snapshot />);

    await waitFor(() => {
      expect(screen.getByTestId('system-status')).toHaveTextContent('operational');
    });
    expect(screen.getByTestId('camera-count')).toHaveTextContent('1');
    expect(screen.getByTestId('active-incidents')).toHaveTextContent('1');
    expect(screen.getByTestId('active-streams')).toHaveTextContent('1');
    expect(ioMock).toHaveBeenCalledTimes(1);
    expect(ioMock).toHaveBeenCalledWith(
      'http://127.0.0.1:5000',
      expect.objectContaining({
        transports: ['polling'],
      }),
    );

    await act(async () => {
      socketHandlers.incident_update?.({
        id: 'INC-002',
        type: 'fire',
        severity: 'critical',
        location: 'Warehouse',
        cameraId: 'CAM-042',
        status: 'detected',
        timestamp: '2026-04-22T00:02:00Z',
        confidence: 96,
      });
    });

    await waitFor(() => {
      expect(screen.getByTestId('active-incidents')).toHaveTextContent('2');
    });
  });
});
