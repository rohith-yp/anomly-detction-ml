import { useMemo, useState, type FormEvent } from 'react';
import {
  Activity,
  Camera,
  CheckCircle2,
  Download,
  FileText,
  Loader2,
  MapPin,
  Radio,
  ShieldAlert,
  Trash2,
  UserCheck,
  Volume2,
  VolumeX,
} from 'lucide-react';
import { toast } from 'sonner';

import { Button } from './ui/button';
import { Badge } from './ui/badge';
import { Card, CardContent } from './ui/card';
import { Input } from './ui/input';
import { Label } from './ui/label';
import {
  downloadGroqReport,
  filterGroqReportsForExport,
  type DispatchedOfficerUnit,
  type GroqCameraInput,
  type GroqCameraReport,
  type GroqReportFormat,
  type GroqReportScope,
  type GroqSeverity,
} from '../utils/groqReporter';
import {
  getSeverityTheme,
  resolveReportSeverity,
  SEVERITY_ORDER,
  SEVERITY_RANK,
} from '../utils/severityTheme';
import { playSecurityAlertChime, speakAnnouncement } from '../utils/alertAnnouncer';

interface GroqIncidentPanelProps {
  cameras: GroqCameraInput[];
  reports: GroqCameraReport[];
  latestReportsByCamera: Record<string, GroqCameraReport>;
  hasServiceKey: boolean;
  analyzingCameraId: string | null;
  scanProgress: { done: number; total: number } | null;
  cycleCount: number;
  nextScanInSeconds: number | null;
  voiceAlertsEnabled: boolean;
  onToggleVoiceAlerts: () => void;
  onAdvanceDispatchStatus: (reportId: string, unitId: string) => void;
  onClearReports: () => void;
}

type PanelSection = 'analyser' | 'reports' | 'download';

function unitStatusBadgeClass(status: DispatchedOfficerUnit['status']): string {
  if (status === 'On Scene') {
    return 'bg-emerald-500/20 text-emerald-700 border-emerald-500/40 dark:text-emerald-300';
  }
  if (status === 'En Route') {
    return 'bg-amber-500/20 text-amber-700 border-amber-500/40 dark:text-amber-300';
  }
  return 'bg-cyan-500/20 text-cyan-700 border-cyan-500/40 dark:text-cyan-300';
}

export function GroqIncidentPanel({
  cameras,
  reports,
  latestReportsByCamera,
  hasServiceKey,
  analyzingCameraId,
  scanProgress,
  cycleCount,
  nextScanInSeconds,
  voiceAlertsEnabled,
  onToggleVoiceAlerts,
  onAdvanceDispatchStatus,
  onClearReports,
}: GroqIncidentPanelProps) {
  const [activeSection, setActiveSection] = useState<PanelSection>('analyser');
  const [severityFilter, setSeverityFilter] = useState<'all' | GroqSeverity>('all');
  const [feedFilterCamera, setFeedFilterCamera] = useState<string>('all');
  const [alertsOnlyReports, setAlertsOnlyReports] = useState<boolean>(false);

  // Download Report Form state
  const [reportTitle, setReportTitle] = useState('VIGIL Incident & Dispatch Report');
  const [downloadCameraFilter, setDownloadCameraFilter] = useState<string>('all');
  const [downloadScope, setDownloadScope] = useState<GroqReportScope>('all');
  const [downloadFormat, setDownloadFormat] = useState<GroqReportFormat>('pdf');

  const priorityAlerts = useMemo(
    () =>
      Object.values(latestReportsByCamera)
        .filter((item) => item.incidentDetected || item.needsAttention)
        .sort((a, b) => {
          const rankDiff =
            SEVERITY_RANK[resolveReportSeverity(b)] - SEVERITY_RANK[resolveReportSeverity(a)];
          if (rankDiff !== 0) return rankDiff;
          return Date.parse(b.timestamp) - Date.parse(a.timestamp);
        }),
    [latestReportsByCamera],
  );

  const latestCameraSnapshots = useMemo(
    () =>
      cameras
        .map((cam) => {
          const latest = latestReportsByCamera[cam.id] || null;
          const effectiveSeverity = resolveReportSeverity(latest, Boolean(cam.hasAlert));
          return {
            camera: cam,
            latest,
            effectiveSeverity,
          };
        })
        .sort((a, b) => {
          const rankDiff = SEVERITY_RANK[b.effectiveSeverity] - SEVERITY_RANK[a.effectiveSeverity];
          if (rankDiff !== 0) return rankDiff;
          return a.camera.id.localeCompare(b.camera.id);
        }),
    [cameras, latestReportsByCamera],
  );

  const severityCounts = useMemo(() => {
    const counts: Record<GroqSeverity, number> = {
      critical: 0,
      high: 0,
      medium: 0,
      low: 0,
      normal: 0,
    };
    for (const item of latestCameraSnapshots) {
      counts[item.effectiveSeverity] += 1;
    }
    return counts;
  }, [latestCameraSnapshots]);

  const highestActiveSeverity = useMemo<GroqSeverity>(() => {
    for (const level of SEVERITY_ORDER) {
      if (level !== 'normal' && severityCounts[level] > 0) {
        return level;
      }
    }
    return 'normal';
  }, [severityCounts]);

  const highestSeverityTheme = getSeverityTheme(highestActiveSeverity);

  const filteredCameraSnapshots = useMemo(() => {
    if (severityFilter === 'all') {
      return latestCameraSnapshots;
    }
    return latestCameraSnapshots.filter((item) => item.effectiveSeverity === severityFilter);
  }, [latestCameraSnapshots, severityFilter]);

  const filteredAnomalyAlerts = useMemo(() => {
    if (severityFilter === 'all') {
      return priorityAlerts;
    }
    if (severityFilter === 'normal') {
      return [];
    }
    return priorityAlerts.filter((item) => resolveReportSeverity(item) === severityFilter);
  }, [priorityAlerts, severityFilter]);

  const totalDispatchedUnits = useMemo(
    () => priorityAlerts.reduce((acc, alert) => acc + (alert.dispatchedOfficers?.length || 0), 0),
    [priorityAlerts],
  );

  const visibleFeedReports = useMemo(
    () =>
      reports.filter((report) => {
        if (feedFilterCamera !== 'all' && report.cameraId !== feedFilterCamera) {
          return false;
        }
        if (alertsOnlyReports && !report.incidentDetected && !report.needsAttention) {
          return false;
        }
        return true;
      }),
    [alertsOnlyReports, feedFilterCamera, reports],
  );

  const exportPreviewReports = useMemo(
    () =>
      filterGroqReportsForExport(reports, {
        cameraFilter: downloadCameraFilter,
        scope: downloadScope,
      }),
    [downloadCameraFilter, downloadScope, reports],
  );

  const handleTestVoice = () => {
    playSecurityAlertChime();
    const firstAlert = priorityAlerts[0];
    const spokenText = firstAlert
      ? `Security alert at ${firstAlert.cameraId}, ${firstAlert.location}. ${firstAlert.title}. ${firstAlert.recommendedUnits} alerted.`
      : 'Security voice alert system active. Monitoring all live cameras.';
    window.setTimeout(() => {
      speakAnnouncement(spokenText, { interrupt: true });
    }, 450);
  };

  const handleDownloadSubmit = (event: FormEvent) => {
    event.preventDefault();
    if (exportPreviewReports.length === 0) {
      toast.error('No camera reports available yet. Please wait a few seconds.');
      return;
    }

    const result = downloadGroqReport(reports, {
      title: reportTitle,
      cameraFilter: downloadCameraFilter,
      scope: downloadScope,
      format: downloadFormat,
    });
    toast.success(`Downloaded ${result.filename} (${result.count} entries).`);
  };

  const progressPct =
    scanProgress && scanProgress.total > 0
      ? Math.min(100, Math.round((scanProgress.done / scanProgress.total) * 100))
      : 0;

  return (
    <div className="flex flex-col gap-2 xl:h-full xl:min-h-0 xl:overflow-hidden">
      {/* Slim Top Status + Voice Control + 3-Option Section Switcher */}
      <Card className="shrink-0 border-cyan-500/30 bg-white/90 backdrop-blur-xl dark:border-cyan-500/30 dark:bg-[#13182b]/90">
        <CardContent className="p-3 space-y-2.5">
          <div className="flex items-center justify-between gap-2">
            <div className="min-w-0">
              <div className="flex items-center gap-1.5 text-sm font-bold text-gray-900 dark:text-white">
                <Activity className="h-4 w-4 text-cyan-500 shrink-0" />
                <span className="truncate">Live Incident Monitor</span>
                <span className="font-mono text-[11px] font-normal text-gray-500 dark:text-gray-400">
                  (Pass #{cycleCount})
                </span>
              </div>
              <div className="mt-0.5 flex items-center gap-1.5 text-[11px] font-medium text-cyan-700 dark:text-cyan-300">
                {!hasServiceKey ? (
                  <span className="text-amber-500">Live watch standby</span>
                ) : analyzingCameraId ? (
                  <>
                    <Loader2 className="h-3 w-3 animate-spin shrink-0" />
                    <span className="truncate">
                      Checking <span className="font-mono font-bold">{analyzingCameraId}</span>
                      {scanProgress ? ` (${scanProgress.done + 1}/${scanProgress.total})` : '...'}
                    </span>
                  </>
                ) : nextScanInSeconds !== null ? (
                  <>
                    <Radio className="h-3 w-3 animate-pulse text-emerald-500 shrink-0" />
                    <span>All feeds checked • Next pass in {nextScanInSeconds}s</span>
                  </>
                ) : (
                  <>
                    <Radio className="h-3 w-3 animate-pulse text-cyan-500 shrink-0" />
                    <span>Starting live feed inspection...</span>
                  </>
                )}
              </div>
            </div>

            <div className="flex items-center gap-1 shrink-0">
              <button
                type="button"
                onClick={onToggleVoiceAlerts}
                className={`inline-flex items-center gap-1 rounded border px-2 py-1 text-[11px] font-semibold transition ${
                  voiceAlertsEnabled
                    ? 'border-emerald-500/40 bg-emerald-500/15 text-emerald-700 dark:text-emerald-300'
                    : 'border-gray-400/40 bg-gray-500/10 text-gray-500 dark:text-gray-400'
                }`}
                title={voiceAlertsEnabled ? 'Mute voice alerts' : 'Enable voice alerts'}
              >
                {voiceAlertsEnabled ? <Volume2 className="h-3.5 w-3.5" /> : <VolumeX className="h-3.5 w-3.5" />}
                <span>{voiceAlertsEnabled ? 'Voice ON' : 'Muted'}</span>
              </button>
              <button
                type="button"
                onClick={handleTestVoice}
                className="rounded border border-cyan-500/40 bg-cyan-500/10 px-2 py-1 text-[11px] font-semibold text-cyan-700 hover:bg-cyan-500/20 dark:text-cyan-300"
                title="Test alert sound & voice announcement"
              >
                Test Alert
              </button>
            </div>
          </div>

          {scanProgress && scanProgress.total > 0 && (
            <div className="h-1 w-full overflow-hidden rounded-full bg-gray-200 dark:bg-gray-800">
              <div
                className="h-full bg-gradient-to-r from-cyan-500 to-blue-500 transition-all duration-300"
                style={{ width: `${progressPct}%` }}
              />
            </div>
          )}

          {/* Option Selector: Analyser | Report | Download */}
          <div className="grid grid-cols-3 gap-1.5 rounded-lg border border-gray-200 bg-gray-100/80 p-1 dark:border-gray-800 dark:bg-black/40">
            <button
              type="button"
              onClick={() => setActiveSection('analyser')}
              className={`flex items-center justify-center gap-1.5 rounded-md px-2 py-1.5 text-xs font-semibold transition ${
                activeSection === 'analyser'
                  ? 'bg-gradient-to-r from-cyan-600 to-blue-600 text-white shadow'
                  : 'text-gray-700 hover:bg-white/70 dark:text-gray-300 dark:hover:bg-white/10'
              }`}
            >
              <ShieldAlert className="h-3.5 w-3.5" />
              <span>Analyser</span>
              {priorityAlerts.length > 0 && (
                <Badge className="h-4 border-0 bg-red-500 px-1.5 text-[10px] text-white">
                  {priorityAlerts.length}
                </Badge>
              )}
            </button>

            <button
              type="button"
              onClick={() => setActiveSection('reports')}
              className={`flex items-center justify-center gap-1.5 rounded-md px-2 py-1.5 text-xs font-semibold transition ${
                activeSection === 'reports'
                  ? 'bg-gradient-to-r from-cyan-600 to-blue-600 text-white shadow'
                  : 'text-gray-700 hover:bg-white/70 dark:text-gray-300 dark:hover:bg-white/10'
              }`}
            >
              <Camera className="h-3.5 w-3.5" />
              <span>Report</span>
              <Badge className="h-4 border-0 bg-slate-600 px-1.5 text-[10px] text-white dark:bg-slate-700">
                {reports.length}
              </Badge>
            </button>

            <button
              type="button"
              onClick={() => setActiveSection('download')}
              className={`flex items-center justify-center gap-1.5 rounded-md px-2 py-1.5 text-xs font-semibold transition ${
                activeSection === 'download'
                  ? 'bg-gradient-to-r from-cyan-600 to-blue-600 text-white shadow'
                  : 'text-gray-700 hover:bg-white/70 dark:text-gray-300 dark:hover:bg-white/10'
              }`}
            >
              <Download className="h-3.5 w-3.5" />
              <span>Download</span>
            </button>
          </div>
        </CardContent>
      </Card>

      {/* Main Content Area: 100% of remaining height dedicated to selected option */}
      <Card className="flex min-h-0 flex-1 flex-col border-gray-200 bg-white/90 backdrop-blur-xl dark:border-gray-800 dark:bg-[#13182b]/90">
        {activeSection === 'analyser' && (
          <CardContent className="flex min-h-0 flex-1 flex-col gap-3 p-3">
            {/* Compact Summary Counters */}
            <div className="grid shrink-0 grid-cols-3 gap-2 text-center">
              <div className="rounded-lg border border-gray-200 bg-gray-50 px-2 py-1.5 dark:border-gray-800 dark:bg-black/30">
                <div className="font-mono text-sm font-bold text-gray-900 dark:text-white">
                  {Object.keys(latestReportsByCamera).length}/{cameras.length}
                </div>
                <div className="text-[11px] text-gray-500 dark:text-gray-400">Cameras Checked</div>
              </div>
              <div className="rounded-lg border border-red-500/30 bg-red-500/10 px-2 py-1.5">
                <div className="font-mono text-sm font-bold text-red-600 dark:text-red-400">
                  {priorityAlerts.length}
                </div>
                <div className="text-[11px] text-red-600/80 dark:text-red-300/80">Attention Needed</div>
              </div>
              <div className="rounded-lg border border-cyan-500/30 bg-cyan-500/10 px-2 py-1.5">
                <div className="font-mono text-sm font-bold text-cyan-700 dark:text-cyan-300">
                  {totalDispatchedUnits}
                </div>
                <div className="text-[11px] text-cyan-700/80 dark:text-cyan-300/80">Officers Dispatched</div>
              </div>
            </div>

            {/* Full Scrollable Results for Analyser */}
            <div className="min-h-0 flex-1 space-y-2.5 overflow-y-auto pr-1">
              {/* Always-Visible Severity-Based Anomaly Box */}
              <div
                data-testid="severity-anomaly-box"
                className={`rounded-lg p-2.5 transition-colors ${highestSeverityTheme.panelContainerClass}`}
              >
                <div className="flex flex-wrap items-center justify-between gap-2">
                  <div className="flex items-center gap-2">
                    <Badge className={`px-2 py-0.5 text-[10px] font-bold ${highestSeverityTheme.badgeClass}`}>
                      {highestActiveSeverity === 'normal'
                        ? 'ALL NORMAL'
                        : `${highestSeverityTheme.label} ANOMALY`}
                    </Badge>
                    <span className={`text-xs font-bold ${highestSeverityTheme.titleTextClass}`}>
                      {priorityAlerts.length > 0
                        ? `${priorityAlerts.length} Active Anomaly Camera${priorityAlerts.length > 1 ? 's' : ''}`
                        : 'No Anomaly Detected — All Cameras Monitored'}
                    </span>
                  </div>
                  {severityFilter !== 'all' && (
                    <button
                      type="button"
                      onClick={() => setSeverityFilter('all')}
                      className="text-[11px] font-semibold text-cyan-600 hover:underline dark:text-cyan-400"
                    >
                      Show All ({cameras.length})
                    </button>
                  )}
                </div>

                {/* Severity Level Filter Boxes */}
                <div className="mt-2 grid grid-cols-5 gap-1.5">
                  {SEVERITY_ORDER.map((level) => {
                    const theme = getSeverityTheme(level);
                    const count = severityCounts[level];
                    const selected = severityFilter === level;
                    return (
                      <button
                        key={level}
                        type="button"
                        onClick={() => setSeverityFilter((prev) => (prev === level ? 'all' : level))}
                        className={`rounded border px-1.5 py-1 text-center transition ${
                          selected
                            ? `${theme.cardBorderClass} ring-2 ring-cyan-400`
                            : count > 0
                              ? theme.cardBorderClass
                              : 'border-gray-200 bg-white/40 opacity-70 dark:border-gray-800 dark:bg-black/25'
                        }`}
                        title={`Filter ${theme.label} cameras`}
                      >
                        <div className="font-mono text-xs font-bold text-gray-900 dark:text-white">
                          {count}
                        </div>
                        <div className={`text-[9px] font-bold uppercase ${theme.titleTextClass}`}>
                          {theme.label}
                        </div>
                      </button>
                    );
                  })}
                </div>

                {/* Active Anomaly Boxes Sorted by Severity */}
                {filteredAnomalyAlerts.length > 0 ? (
                  <div className="mt-2.5 space-y-2">
                    {filteredAnomalyAlerts.map((alert) => {
                      const alertSeverity = resolveReportSeverity(alert);
                      const alertTheme = getSeverityTheme(alertSeverity);
                      return (
                        <div
                          key={alert.id}
                          className={`rounded-lg p-2.5 ${alertTheme.cardBorderClass}`}
                        >
                          <div className="flex items-center justify-between gap-2">
                            <div className="flex min-w-0 items-center gap-2">
                              <Badge className={`px-1.5 py-0.5 text-[10px] ${alertTheme.badgeClass}`}>
                                {alertTheme.label}
                              </Badge>
                              <span className="font-mono text-xs font-bold text-gray-900 dark:text-white">
                                {alert.cameraId}
                              </span>
                              <span className="truncate text-xs text-gray-600 dark:text-gray-300">
                                <MapPin className="mr-0.5 inline h-3 w-3 text-red-500" />
                                {alert.location}
                              </span>
                            </div>
                            <span className="shrink-0 font-mono text-[11px] text-gray-500 dark:text-gray-400">
                              {new Date(alert.timestamp).toLocaleTimeString()}
                            </span>
                          </div>

                          <p className={`mt-1.5 text-sm font-semibold ${alertTheme.titleTextClass}`}>
                            {alert.title}
                          </p>
                          <p className="mt-0.5 text-[11px] font-medium text-amber-700 dark:text-amber-300">
                            Prediction: {alert.prediction || alert.title} ({alert.confidencePercent ?? 85}%)
                          </p>
                          <p className="mt-1 text-xs leading-relaxed text-gray-700 dark:text-gray-200">
                            {alert.summary}
                          </p>

                          {alert.dispatchedOfficers && alert.dispatchedOfficers.length > 0 && (
                            <div className="mt-2 space-y-1.5 border-t border-black/10 pt-2 dark:border-white/10">
                              <div className="flex items-center justify-between text-[11px] font-semibold text-cyan-700 dark:text-cyan-300">
                                <span className="flex items-center gap-1">
                                  <UserCheck className="h-3.5 w-3.5" />
                                  Nearby Security Dispatched
                                </span>
                                <span>{alert.recommendedUnits}</span>
                              </div>
                              {alert.dispatchedOfficers.map((unit) => (
                                <div
                                  key={unit.unitId}
                                  className="flex items-center justify-between gap-2 rounded bg-white/85 px-2.5 py-1.5 text-xs dark:bg-black/40"
                                >
                                  <div className="min-w-0">
                                    <span className="font-mono font-bold text-gray-900 dark:text-white">
                                      {unit.unitId}
                                    </span>{' '}
                                    <span className="text-gray-800 dark:text-gray-200">{unit.officerName}</span>
                                    <div className="text-[11px] text-gray-500 dark:text-gray-400">
                                      {unit.role} • {unit.distanceKm} km away • ETA {unit.etaMinutes} min
                                    </div>
                                  </div>
                                  <button
                                    type="button"
                                    onClick={() => onAdvanceDispatchStatus(alert.id, unit.unitId)}
                                    className={`shrink-0 rounded border px-2 py-0.5 text-[11px] font-semibold transition hover:opacity-80 ${unitStatusBadgeClass(unit.status)}`}
                                    title="Click to update unit status"
                                  >
                                    {unit.status}
                                  </button>
                                </div>
                              ))}
                            </div>
                          )}
                        </div>
                      );
                    })}
                  </div>
                ) : (
                  <div className="mt-2 flex items-center gap-2 rounded border border-emerald-500/30 bg-white/60 px-2.5 py-2 text-xs text-emerald-800 dark:bg-black/30 dark:text-emerald-300">
                    <CheckCircle2 className="h-4 w-4 shrink-0 text-emerald-500" />
                    <span>
                      {severityFilter === 'all'
                        ? 'No active anomalies detected right now. All live camera statuses are shown below.'
                        : `No cameras currently at ${severityFilter.toUpperCase()} anomaly level.`}
                    </span>
                  </div>
                )}
              </div>

              {/* Current Status Across All Cameras (Always Shown Regardless of Anomaly) */}
              <div className="pt-1 flex items-center justify-between text-xs font-bold uppercase tracking-wide text-gray-700 dark:text-gray-300">
                <span>
                  All Camera Activity ({filteredCameraSnapshots.length}/{cameras.length})
                </span>
                <span className="font-mono text-[10px] font-normal text-gray-500 dark:text-gray-400">
                  Sorted by severity
                </span>
              </div>
              <div className="space-y-1.5">
                {filteredCameraSnapshots.map(({ camera, latest, effectiveSeverity }) => {
                  const rowTheme = getSeverityTheme(effectiveSeverity);
                  return (
                    <div
                      key={camera.id}
                      className={`rounded-lg px-2.5 py-2 ${rowTheme.cardBorderClass}`}
                    >
                      <div className="flex items-center justify-between gap-2">
                        <div className="flex min-w-0 items-center gap-2">
                          <span className="font-mono text-xs font-bold text-gray-900 dark:text-white">
                            {camera.id}
                          </span>
                          <span className="truncate text-xs text-gray-600 dark:text-gray-300">
                            {camera.location}
                          </span>
                        </div>
                        {latest ? (
                          <Badge className={`px-1.5 py-0 text-[10px] ${rowTheme.badgeClass}`}>
                            {rowTheme.label}
                          </Badge>
                        ) : (
                          <Badge className="border-cyan-500/40 bg-cyan-500/15 px-1.5 py-0 text-[10px] text-cyan-700 dark:text-cyan-300">
                            {analyzingCameraId === camera.id ? 'SCANNING' : 'QUEUED'}
                          </Badge>
                        )}
                      </div>
                      {latest ? (
                        <div className="mt-1 space-y-0.5">
                          <p className={`text-[11px] font-semibold ${rowTheme.titleTextClass}`}>
                            {rowTheme.isAnomaly ? 'Anomaly: ' : 'Normal: '}
                            {latest.prediction || latest.title} ({latest.confidencePercent ?? 85}%)
                          </p>
                          <p className="text-xs text-gray-700 dark:text-gray-300">
                            {latest.summary}
                          </p>
                        </div>
                      ) : (
                        <p className="mt-1 text-[11px] text-gray-500 dark:text-gray-400">
                          {analyzingCameraId === camera.id
                            ? 'Analyzing live camera frames...'
                            : 'Waiting in live inspection queue.'}
                        </p>
                      )}
                    </div>
                  );
                })}
              </div>
            </div>
          </CardContent>
        )}

        {activeSection === 'reports' && (
          <CardContent className="flex min-h-0 flex-1 flex-col gap-2.5 p-3">
            <div className="flex shrink-0 flex-wrap items-center justify-between gap-2">
              <select
                value={feedFilterCamera}
                onChange={(e) => setFeedFilterCamera(e.target.value)}
                className="h-8 rounded border border-gray-300 bg-white px-2 text-xs text-gray-900 dark:border-gray-700 dark:bg-[#0a0e1a] dark:text-white"
                aria-label="Filter camera reports"
              >
                <option value="all">All Cameras ({cameras.length})</option>
                {cameras.map((cam) => (
                  <option key={cam.id} value={cam.id}>
                    {cam.id} — {cam.location}
                  </option>
                ))}
              </select>

              <div className="flex items-center gap-1.5">
                <Button
                  type="button"
                  size="sm"
                  variant={alertsOnlyReports ? 'default' : 'outline'}
                  className="h-8 text-xs"
                  onClick={() => setAlertsOnlyReports((prev) => !prev)}
                >
                  Alerts Only ({reports.filter((r) => r.incidentDetected || r.needsAttention).length})
                </Button>
                {reports.length > 0 && (
                  <Button
                    type="button"
                    size="sm"
                    variant="ghost"
                    className="h-8 px-2 text-xs text-gray-500 hover:text-red-500"
                    onClick={onClearReports}
                    title="Clear Report History"
                  >
                    <Trash2 className="h-3.5 w-3.5" />
                  </Button>
                )}
              </div>
            </div>

            <div className="min-h-0 flex-1 space-y-2 overflow-y-auto pr-1">
              {visibleFeedReports.length === 0 ? (
                <div className="flex h-full min-h-[140px] items-center justify-center rounded-lg border border-dashed border-gray-300 p-4 text-center text-xs text-gray-500 dark:border-gray-700 dark:text-gray-400">
                  No matching camera reports recorded yet.
                </div>
              ) : (
                visibleFeedReports.map((item) => {
                  const itemTheme = getSeverityTheme(resolveReportSeverity(item));
                  return (
                    <div
                      key={item.id}
                      className={`rounded-lg p-2.5 ${itemTheme.cardBorderClass}`}
                    >
                      <div className="flex items-center justify-between gap-2">
                        <div className="flex min-w-0 items-center gap-2">
                          <Badge className={`px-1.5 py-0 text-[10px] ${itemTheme.badgeClass}`}>
                            {itemTheme.label}
                          </Badge>
                          <span className="font-mono text-xs font-bold text-gray-900 dark:text-white">
                            {item.cameraId}
                          </span>
                          <span className="truncate text-xs text-gray-500 dark:text-gray-400">
                            {item.location}
                          </span>
                        </div>
                        <span className="shrink-0 font-mono text-[11px] text-gray-500">
                          {new Date(item.timestamp).toLocaleTimeString()}
                        </span>
                      </div>
                      <p className="mt-1 text-xs font-semibold text-gray-900 dark:text-white">
                        {item.title}
                      </p>
                      <p className="text-[11px] font-medium text-cyan-700 dark:text-cyan-300">
                        Prediction: {item.prediction || item.title} ({item.confidencePercent ?? 85}%)
                      </p>
                      <p className="mt-0.5 text-xs leading-relaxed text-gray-700 dark:text-gray-300">
                        {item.summary}
                      </p>
                      {item.dispatchedOfficers && item.dispatchedOfficers.length > 0 && (
                        <p className="mt-1 text-[11px] font-medium text-cyan-700 dark:text-cyan-300">
                          Dispatched:{' '}
                          {item.dispatchedOfficers.map((u) => `${u.unitId} (${u.officerName})`).join(', ')}
                        </p>
                      )}
                    </div>
                  );
                })
              )}
            </div>
          </CardContent>
        )}

        {activeSection === 'download' && (
          <CardContent className="flex min-h-0 flex-1 flex-col gap-3 p-3">
            <form onSubmit={handleDownloadSubmit} className="shrink-0 space-y-2.5">
              <div className="flex items-center justify-between">
                <span className="flex items-center gap-1.5 text-xs font-bold uppercase tracking-wide text-gray-900 dark:text-white">
                  <FileText className="h-4 w-4 text-cyan-500" />
                  Export Camera Report
                </span>
                <span className="font-mono text-xs text-cyan-600 dark:text-cyan-400">
                  {exportPreviewReports.length} matching entries
                </span>
              </div>

              <div>
                <Label htmlFor="groq-report-title" className="text-xs text-gray-700 dark:text-gray-300">
                  Report Title
                </Label>
                <Input
                  id="groq-report-title"
                  value={reportTitle}
                  onChange={(e) => setReportTitle(e.target.value)}
                  placeholder="VIGIL Incident & Dispatch Report"
                  className="mt-1 h-8 bg-white dark:bg-[#0a0e1a] border-gray-300 dark:border-gray-700 text-xs"
                />
              </div>

              <div className="grid grid-cols-3 gap-2">
                <div>
                  <Label htmlFor="groq-report-camera" className="text-xs text-gray-700 dark:text-gray-300">
                    Camera
                  </Label>
                  <select
                    id="groq-report-camera"
                    value={downloadCameraFilter}
                    onChange={(e) => setDownloadCameraFilter(e.target.value)}
                    className="mt-1 h-8 w-full rounded border border-gray-300 bg-white px-2 text-xs text-gray-900 dark:border-gray-700 dark:bg-[#0a0e1a] dark:text-white"
                  >
                    <option value="all">All Cameras</option>
                    {cameras.map((cam) => (
                      <option key={cam.id} value={cam.id}>
                        {cam.id}
                      </option>
                    ))}
                  </select>
                </div>

                <div>
                  <Label htmlFor="groq-report-scope" className="text-xs text-gray-700 dark:text-gray-300">
                    Include
                  </Label>
                  <select
                    id="groq-report-scope"
                    value={downloadScope}
                    onChange={(e) => setDownloadScope(e.target.value as GroqReportScope)}
                    className="mt-1 h-8 w-full rounded border border-gray-300 bg-white px-2 text-xs text-gray-900 dark:border-gray-700 dark:bg-[#0a0e1a] dark:text-white"
                  >
                    <option value="all">All Activity</option>
                    <option value="alerts_only">Alerts Only</option>
                  </select>
                </div>

                <div>
                  <Label htmlFor="groq-report-format" className="text-xs text-gray-700 dark:text-gray-300">
                    Format
                  </Label>
                  <select
                    id="groq-report-format"
                    value={downloadFormat}
                    onChange={(e) => setDownloadFormat(e.target.value as GroqReportFormat)}
                    className="mt-1 h-8 w-full rounded border border-gray-300 bg-white px-2 text-xs text-gray-900 dark:border-gray-700 dark:bg-[#0a0e1a] dark:text-white"
                  >
                    <option value="pdf">PDF (.pdf)</option>
                    <option value="csv">CSV (.csv)</option>
                    <option value="json">JSON (.json)</option>
                    <option value="txt">TXT (.txt)</option>
                  </select>
                </div>
              </div>

              <Button
                type="submit"
                disabled={exportPreviewReports.length === 0}
                className="w-full h-9 bg-gradient-to-r from-cyan-600 to-blue-600 text-xs font-semibold text-white hover:from-cyan-700 hover:to-blue-700"
              >
                <Download className="mr-1.5 h-4 w-4" />
                Download {downloadFormat.toUpperCase()} Report ({exportPreviewReports.length})
              </Button>
            </form>

            {/* Preview of entries included in the selected download */}
            <div className="text-xs font-semibold text-gray-600 dark:text-gray-300">
              Preview ({exportPreviewReports.length} entries to be exported)
            </div>
            <div className="min-h-0 flex-1 space-y-1.5 overflow-y-auto pr-1">
              {exportPreviewReports.length === 0 ? (
                <div className="rounded-lg border border-dashed border-gray-300 p-4 text-center text-xs text-gray-500 dark:border-gray-700 dark:text-gray-400">
                  No matching entries for the selected filter yet.
                </div>
              ) : (
                exportPreviewReports.map((item) => {
                  const previewTheme = getSeverityTheme(resolveReportSeverity(item));
                  return (
                    <div
                      key={item.id}
                      className={`rounded px-2.5 py-1.5 text-xs ${previewTheme.cardBorderClass}`}
                    >
                      <div className="flex items-center justify-between gap-2">
                        <span className="font-mono font-bold text-gray-900 dark:text-white">
                          {item.cameraId} • {item.title}
                        </span>
                        <Badge className={`px-1.5 py-0 text-[10px] ${previewTheme.badgeClass}`}>
                          {previewTheme.label}
                        </Badge>
                      </div>
                      <p className="mt-0.5 line-clamp-2 text-[11px] text-gray-600 dark:text-gray-300">
                        {item.summary}
                      </p>
                    </div>
                  );
                })
              )}
            </div>
          </CardContent>
        )}
      </Card>
    </div>
  );
}
