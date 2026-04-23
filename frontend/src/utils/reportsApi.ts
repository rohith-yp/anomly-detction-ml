import { Report } from '../data/reportsData';

import { apiFetch, buildAuthHeaders } from './api';

interface BackendReportListItem {
  id?: string;
  name?: string;
  type?: string;
  format?: string;
  generated_date?: string;
  generated_by_id?: string;
  generated_by_name?: string;
  generated_by_role?: string;
  size?: string;
  status?: string;
  incidents_count?: number;
  cameras_count?: number;
}

interface SaveReportPayload {
  name: string;
  type: string;
  format: string;
  data: Record<string, unknown>;
}

interface SaveReportResponse {
  success: boolean;
  report_id: string;
  size?: string;
  generated_by_name?: string;
  generated_by_role?: string;
}

const toDisplayDate = (isoDate?: string): string => {
  if (!isoDate) return new Date().toISOString().replace('T', ' ').slice(0, 16);
  const parsed = new Date(isoDate);
  if (Number.isNaN(parsed.getTime())) return isoDate;
  return parsed.toISOString().replace('T', ' ').slice(0, 16);
};

const normalizeType = (type?: string): Report['type'] => {
  const allowed: Report['type'][] = ['fire', 'analytics', 'cameras', 'incidents'];
  const normalized = (type || '').toLowerCase();
  if (normalized === 'violence' || normalized === 'crash') return 'incidents';
  return allowed.includes(normalized as Report['type']) ? (normalized as Report['type']) : 'incidents';
};

const normalizeStatus = (status?: string): Report['status'] => {
  const normalized = (status || '').toLowerCase();
  if (normalized === 'completed' || normalized === 'processing' || normalized === 'failed') return normalized;
  return 'completed';
};

export const normalizeBackendReport = (item: BackendReportListItem): Report => ({
  id: item.id || `RPT-${Date.now()}`,
  title: item.name || 'Untitled Report',
  type: normalizeType(item.type),
  status: normalizeStatus(item.status),
  generatedDate: toDisplayDate(item.generated_date),
  generatedBy: item.generated_by_name || item.generated_by_role || 'System',
  size: item.size || '-',
  format: (item.format || 'JSON').toUpperCase(),
  incidentsCount: typeof item.incidents_count === 'number' ? item.incidents_count : 0,
  camerasCount: typeof item.cameras_count === 'number' ? item.cameras_count : 0,
});

export async function fetchReports(): Promise<Report[]> {
  const res = await apiFetch('/api/reports');
  if (!res.ok) {
    throw new Error(`Failed to load reports (HTTP ${res.status})`);
  }

  const data = await res.json();
  if (!Array.isArray(data)) return [];

  return data.map((item: BackendReportListItem) => normalizeBackendReport(item));
}

export async function fetchReportById(reportId: string): Promise<Record<string, unknown>> {
  const res = await apiFetch(`/api/reports/${reportId}`);
  if (!res.ok) {
    throw new Error(`Failed to open report ${reportId} (HTTP ${res.status})`);
  }

  const data = await res.json();
  if (data && typeof data === 'object' && data.data && typeof data.data === 'object') {
    return data.data as Record<string, unknown>;
  }
  return data;
}

export async function downloadReportFile(reportId: string): Promise<Blob> {
  const res = await apiFetch(`/api/reports/${reportId}/download`);
  if (!res.ok) {
    throw new Error(`Failed to download report ${reportId} (HTTP ${res.status})`);
  }

  return res.blob();
}

export async function deleteReport(reportId: string): Promise<void> {
  const res = await apiFetch(`/api/reports/${reportId}`, {
    method: 'DELETE',
    headers: buildAuthHeaders(),
  });
  if (!res.ok) {
    throw new Error(`Failed to delete report ${reportId} (HTTP ${res.status})`);
  }
}

export async function saveReport(payload: SaveReportPayload): Promise<Report> {
  const res = await apiFetch('/api/reports/save', {
    method: 'POST',
    headers: buildAuthHeaders({ 'Content-Type': 'application/json' }),
    body: JSON.stringify(payload),
  });

  if (!res.ok) {
    throw new Error(`Failed to save report (HTTP ${res.status})`);
  }

  const data = (await res.json()) as SaveReportResponse;
  if (!data?.success || !data?.report_id) {
    throw new Error('Backend returned an invalid save response');
  }

  return {
    id: data.report_id,
    title: payload.name,
    type: normalizeType(payload.type),
    status: 'completed',
    generatedDate: new Date().toISOString().replace('T', ' ').slice(0, 16),
    generatedBy: data.generated_by_name || data.generated_by_role || 'System',
    size: data.size || '-',
    format: payload.format.toUpperCase(),
    incidentsCount: 0,
    camerasCount: 0,
  };
}

export async function fetchIncidentStats(): Promise<Record<string, unknown>> {
  const res = await apiFetch('/api/incidents/stats');
  if (!res.ok) {
    throw new Error(`Failed to load incident stats (HTTP ${res.status})`);
  }
  return res.json();
}

export async function fetchIncidents(limit: number = 100): Promise<Record<string, unknown>[]> {
  const res = await apiFetch(`/api/incidents?limit=${limit}`);
  if (!res.ok) {
    throw new Error(`Failed to load incidents (HTTP ${res.status})`);
  }
  const data = await res.json();
  return Array.isArray(data) ? data : [];
}
