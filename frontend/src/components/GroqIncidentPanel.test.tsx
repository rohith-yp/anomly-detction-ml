import { fireEvent, render, screen } from '@testing-library/react';
import { describe, expect, it, vi } from 'vitest';

import { GroqIncidentPanel } from './GroqIncidentPanel';
import type { GroqCameraInput, GroqCameraReport } from '../utils/groqReporter';

const CAMERAS: GroqCameraInput[] = [
  { id: 'CAM-042', name: 'Camera CAM-042', location: 'Parking Lot A', status: 'online' },
  { id: 'CAM-074', name: 'Camera CAM-074', location: 'Highway Junction', status: 'online' },
  { id: 'CAM-089', name: 'Camera CAM-089', location: 'Market Street', status: 'online' },
];

function makeReport(overrides: Partial<GroqCameraReport> & { cameraId: string }): GroqCameraReport {
  return {
    id: `rep-${overrides.cameraId}`,
    cameraName: `Camera ${overrides.cameraId}`,
    location: 'Zone 1',
    timestamp: '2026-12-13T10:00:00.000Z',
    model: 'qwen/qwen3.8-27b',
    incidentDetected: false,
    needsAttention: false,
    severity: 'normal',
    category: 'normal',
    prediction: 'Routine activity',
    confidencePercent: 90,
    title: 'Normal activity',
    summary: 'Routine traffic and pedestrian movement.',
    recommendedAction: 'Continue monitoring',
    recommendedUnits: 'None',
    dispatchedOfficers: [],
    analyzedFromFrame: true,
    ...overrides,
  };
}

describe('GroqIncidentPanel severity anomaly box', () => {
  it('always displays the severity box and all cameras even when there are no anomalies', () => {
    const reports = [
      makeReport({ cameraId: 'CAM-042', location: 'Parking Lot A' }),
      makeReport({ cameraId: 'CAM-074', location: 'Highway Junction' }),
    ];
    const latestMap = {
      'CAM-042': reports[0],
      'CAM-074': reports[1],
    };

    render(
      <GroqIncidentPanel
        cameras={CAMERAS}
        reports={reports}
        latestReportsByCamera={latestMap}
        hasServiceKey={true}
        analyzingCameraId="CAM-089"
        scanProgress={{ done: 2, total: 3 }}
        cycleCount={1}
        nextScanInSeconds={null}
        voiceAlertsEnabled={true}
        onToggleVoiceAlerts={vi.fn()}
        onAdvanceDispatchStatus={vi.fn()}
        onClearReports={vi.fn()}
      />,
    );

    const box = screen.getByTestId('severity-anomaly-box');
    expect(box).toHaveTextContent('ALL NORMAL');
    expect(box).toHaveTextContent('No Anomaly Detected — All Cameras Monitored');
    expect(screen.getByText('All Camera Activity (3/3)')).toBeInTheDocument();
    expect(screen.getByText('Market Street')).toBeInTheDocument();
    expect(screen.getByText('Analyzing live camera frames...')).toBeInTheDocument();
  });

  it('displays highest active severity, anomaly boxes, and severity filtering when anomalies exist', () => {
    const criticalReport = makeReport({
      cameraId: 'CAM-042',
      location: 'Parking Lot A',
      incidentDetected: true,
      needsAttention: true,
      severity: 'critical',
      category: 'violence',
      prediction: 'Physical assault',
      confidencePercent: 94,
      title: 'Physical altercation detected',
      summary: 'Two individuals fighting near parked car.',
      recommendedUnits: 'Rapid Response',
    });
    const mediumReport = makeReport({
      cameraId: 'CAM-074',
      location: 'Highway Junction',
      incidentDetected: true,
      needsAttention: true,
      severity: 'medium',
      category: 'suspicious',
      prediction: 'Blocked lane',
      confidencePercent: 72,
      title: 'Stopped vehicle obstruction',
      summary: 'Vehicle stopped unexpectedly near crosswalk.',
      recommendedUnits: 'Traffic Patrol',
    });
    const normalReport = makeReport({
      cameraId: 'CAM-089',
      location: 'Market Street',
    });

    render(
      <GroqIncidentPanel
        cameras={CAMERAS}
        reports={[criticalReport, mediumReport, normalReport]}
        latestReportsByCamera={{
          'CAM-042': criticalReport,
          'CAM-074': mediumReport,
          'CAM-089': normalReport,
        }}
        hasServiceKey={true}
        analyzingCameraId={null}
        scanProgress={null}
        cycleCount={2}
        nextScanInSeconds={4}
        voiceAlertsEnabled={true}
        onToggleVoiceAlerts={vi.fn()}
        onAdvanceDispatchStatus={vi.fn()}
        onClearReports={vi.fn()}
      />,
    );

    const box = screen.getByTestId('severity-anomaly-box');
    expect(box).toHaveTextContent('CRITICAL ANOMALY');
    expect(box).toHaveTextContent('2 Active Anomaly Cameras');
    expect(box).toHaveTextContent('Physical altercation detected');
    expect(box).toHaveTextContent('Stopped vehicle obstruction');

    // Filter to MEDIUM severity only
    fireEvent.click(screen.getByTitle('Filter MEDIUM cameras'));
    expect(screen.getByText('All Camera Activity (1/3)')).toBeInTheDocument();
    expect(box).not.toHaveTextContent('Physical altercation detected');
    expect(box).toHaveTextContent('Stopped vehicle obstruction');
  });
});
