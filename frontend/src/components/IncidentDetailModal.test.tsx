import { render, screen, waitFor } from '@testing-library/react';
import { vi } from 'vitest';

import { IncidentDetailModal } from './IncidentDetailModal';

const apiFetchMock = vi.fn();

vi.mock('../utils/api', () => ({
  apiFetch: (...args: unknown[]) => apiFetchMock(...args),
  withApiBase: (path: string | undefined | null) => path || '',
}));

vi.mock('./HlsVideoPlayer', () => ({
  HlsVideoPlayer: ({ src }: { src?: string }) => <div data-testid="video-player">{src || 'no-src'}</div>,
}));

vi.mock('sonner', () => ({
  toast: {
    error: vi.fn(),
    success: vi.fn(),
  },
}));

const baseIncident = {
  id: 'INC-1771160488-CAM-074',
  type: 'crash',
  severity: 'medium' as const,
  location: 'Camera CAM-074',
  cameraId: 'CAM-074',
  timestamp: '2026-04-22T11:47:12Z',
  status: 'active',
  confidence: 74.4,
  description: 'Possible vehicle crash detected',
  artifacts: [],
  actions: [],
};

describe('IncidentDetailModal', () => {
  beforeEach(() => {
    apiFetchMock.mockReset();
  });

  it('shows admin resolve, dismiss, and dispatch controls in the notification-driven detail flow', async () => {
    apiFetchMock.mockResolvedValue({
      ok: true,
      json: async () => [
        {
          id: 'USR-OFFICER-1',
          name: 'Officer One',
          role: 'officer',
          status: 'active',
        },
      ],
    });

    render(
      <IncidentDetailModal
        incident={baseIncident}
        isOpen
        onClose={vi.fn()}
        onDismiss={vi.fn()}
        onConfirm={vi.fn()}
        onReject={vi.fn()}
        onResolve={vi.fn()}
        onDispatch={vi.fn()}
        onComment={vi.fn()}
        userRole="admin"
      />,
    );

    await waitFor(() => {
      expect(apiFetchMock).toHaveBeenCalledWith('/api/security');
    });

    expect(screen.getByRole('button', { name: /verify/i })).toBeInTheDocument();
    expect(screen.getByRole('button', { name: /false alarm/i })).toBeInTheDocument();
    expect(screen.getByRole('button', { name: /^resolve$/i })).toBeInTheDocument();
    expect(screen.getByRole('button', { name: /^dismiss$/i })).toBeInTheDocument();

    await waitFor(() => {
      expect(screen.getByRole('button', { name: /^dispatch$/i })).toBeEnabled();
    });

    expect(screen.getByText(/admins can assign responders/i)).toBeInTheDocument();
  });

  it('explains that dispatch requires an active responder account when none are available', async () => {
    apiFetchMock.mockResolvedValue({
      ok: true,
      json: async () => [],
    });

    render(
      <IncidentDetailModal
        incident={baseIncident}
        isOpen
        onClose={vi.fn()}
        onDismiss={vi.fn()}
        onResolve={vi.fn()}
        onDispatch={vi.fn()}
        onComment={vi.fn()}
        userRole="admin"
      />,
    );

    await waitFor(() => {
      expect(screen.getByText(/dispatch needs an active officer or security user/i)).toBeInTheDocument();
    });

    expect(screen.getByRole('button', { name: /^dispatch$/i })).toBeDisabled();
  });

  it('surfaces YOLO people count for violence incidents', async () => {
    apiFetchMock.mockResolvedValue({
      ok: true,
      json: async () => [],
    });

    render(
      <IncidentDetailModal
        incident={{
          ...baseIncident,
          type: 'violence',
          description: 'Possible violence detected',
          people_count: 4,
        }}
        isOpen
        onClose={vi.fn()}
        onDismiss={vi.fn()}
        onResolve={vi.fn()}
        onDispatch={vi.fn()}
        onComment={vi.fn()}
        userRole="admin"
      />,
    );

    expect(screen.getAllByText(/possible violence detected involving 4 people/i).length).toBeGreaterThan(0);
    expect(screen.getByText(/yolo: 4 people/i)).toBeInTheDocument();
  });
});
