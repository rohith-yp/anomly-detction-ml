import { render, screen, waitFor } from '@testing-library/react';
import { vi } from 'vitest';

import { AdminReports } from './AdminReports';

const fetchReportsMock = vi.fn();

vi.mock('../utils/reportsApi', () => ({
  fetchReports: (...args: unknown[]) => fetchReportsMock(...args),
  fetchReportById: vi.fn(),
  downloadReportFile: vi.fn(),
  deleteReport: vi.fn(),
}));

vi.mock('./ReportGenerationModal', () => ({
  ReportGenerationModal: () => null,
}));

vi.mock('./ReportViewer', () => ({
  ReportViewer: () => null,
}));

vi.mock('sonner', () => ({
  toast: {
    success: vi.fn(),
    error: vi.fn(),
  },
}));

describe('AdminReports', () => {
  beforeEach(() => {
    fetchReportsMock.mockResolvedValue([
      {
        id: 'RPT-001',
        title: 'Incident Summary',
        type: 'incidents',
        status: 'completed',
        generatedDate: '2026-04-22 10:00',
        generatedBy: 'Officer User',
        size: '12.0 KB',
        format: 'CSV',
        incidentsCount: 4,
        camerasCount: 2,
      },
      {
        id: 'RPT-002',
        title: 'Fire Summary',
        type: 'fire',
        status: 'completed',
        generatedDate: '2026-04-22 09:00',
        generatedBy: 'Admin User',
        size: '10.0 KB',
        format: 'PDF',
        incidentsCount: 2,
        camerasCount: 1,
      },
    ]);
  });

  it('shows supported backend report types and authenticated generator names', async () => {
    render(<AdminReports />);

    await waitFor(() => {
      expect(screen.getByText('Incident Summary')).toBeInTheDocument();
    });

    expect(screen.getByText('Officer User')).toBeInTheDocument();
    expect(screen.getByRole('button', { name: /all types/i })).toBeInTheDocument();
    expect(screen.getByRole('button', { name: /^incidents$/i })).toBeInTheDocument();
    expect(screen.getByRole('button', { name: /^analytics$/i })).toBeInTheDocument();
    expect(screen.queryByRole('button', { name: /^custom$/i })).not.toBeInTheDocument();
  });
});
