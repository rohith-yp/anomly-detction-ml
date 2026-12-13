/// <reference types="vite/client" />

import { memo, useCallback, useEffect, useMemo, useRef, useState } from 'react';
import { motion } from 'motion/react';
import {
  Camera,
  Download,
  Radio,
  Grid2x2,
  Grid3x3,
  Rows3,
  Camera as CameraIcon,
  WifiOff,
  Wifi,
  Maximize2,
  ChevronLeft,
  ChevronRight,
  RefreshCcw,
} from 'lucide-react';
import { toast } from 'sonner';

import { Button } from './ui/button';
import { Badge } from './ui/badge';
import { VideoModal } from './VideoModal';
import { HlsVideoPlayer } from './HlsVideoPlayer';
import { GroqIncidentPanel } from './GroqIncidentPanel';
import { VideoDetectionOverlay } from './VideoDetectionOverlay';
import { downloadVideoClip, captureScreenshot } from '../utils/exportUtils';
import {
  analyzeCameraWithGroq,
  captureCameraVideoClipFrames,
  detectCameraSourceOnBackend,
  getStoredGroqApiKey,
  getStoredGroqModel,
  loadStoredGroqReports,
  saveStoredGroqReports,
  type DispatchedOfficerUnit,
  type GroqCameraReport,
} from '../utils/groqReporter';
import { announceCameraIncidentAlert, stopAllVoiceAlerts } from '../utils/alertAnnouncer';
import { getSeverityTheme, resolveReportSeverity } from '../utils/severityTheme';
import { useLiveStatus } from '../hooks/useLiveStatus';
import type { CameraTrackingData } from '../providers/VigilRealtimeProvider';
import { isAlertIncident } from '../utils/incidentMeta';
import { useI18n } from '../i18n/I18nProvider';

interface DVRCameraGridProps {
  role: 'admin' | 'officer' | 'security';
}

type CameraGridItem = {
  id: string;
  name: string;
  location: string;
  status: string;
  sourceId: string | null;
  hasAlert: boolean;
  alertType?: string;
  videoUrl: string;
  confidence?: number;
  tracking?: CameraTrackingData | null;
};

const HIDDEN_DASHBOARD_CAMERAS = new Set(['CAM-128', 'CAM-523', 'CAM-604']);

interface CameraFeedTileProps {
  camera: CameraGridItem;
  index: number;
  currentStatus: string;
  offlineMode: boolean;
  gridLayout: '2x2' | '2x3' | '3x3' | '4x4';
  isSelected: boolean;
  isAnalyzingNow: boolean;
  latestGroq: GroqCameraReport | undefined;
  tracking: CameraTrackingData | null;
  offlineLabel: string;
  recordingLabel: string;
  onSelect: (cameraId: string) => void;
  onOpenModal: (camera: CameraGridItem, index: number) => void;
  onScreenshot: (camera: CameraGridItem) => void;
  onDownload: (camera: CameraGridItem) => void;
}

const CameraFeedTile = memo(function CameraFeedTile({
  camera,
  index,
  currentStatus,
  offlineMode,
  gridLayout,
  isSelected,
  isAnalyzingNow,
  latestGroq,
  tracking,
  offlineLabel,
  recordingLabel,
  onSelect,
  onOpenModal,
  onScreenshot,
  onDownload,
}: CameraFeedTileProps) {
  const [videoEl, setVideoEl] = useState<HTMLVideoElement | null>(null);

  const effectiveSeverity = resolveReportSeverity(latestGroq, camera.hasAlert);
  const severityTheme = getSeverityTheme(effectiveSeverity);
  const needsAttention = severityTheme.isAnomaly;
  const activeTrackCount = useMemo(() => {
    if (!tracking) return 0;
    if (Array.isArray(tracking.latest_objects) && tracking.latest_objects.length > 0) {
      return tracking.latest_objects.length;
    }
    const nonEmpty = tracking.frames?.find((f) => (f.objects?.length || 0) > 0);
    return nonEmpty ? nonEmpty.objects.length : 0;
  }, [tracking]);

  // Keep camera card borders clean and neutral so bounding boxes inside the
  // video remain the primary visual signal (Section 6 / Condition 9).
  const frameBorderClass = isSelected
    ? 'border border-cyan-500/80 ring-1 ring-cyan-500/60'
    : needsAttention
      ? 'border border-red-500/65'
      : isAnalyzingNow
        ? 'border border-cyan-500/60'
        : 'border border-slate-800';

  return (
    <motion.div
      initial={{ opacity: 0 }}
      animate={{ opacity: 1 }}
      transition={{ delay: index * 0.03 }}
      onClick={() => onSelect(camera.id)}
      id={`camera-feed-${camera.id}`}
      className="relative cursor-pointer group rounded-md transition-colors duration-200 xl:h-full xl:min-h-0"
    >
      <div
        className={`relative aspect-video xl:aspect-auto xl:h-full overflow-hidden rounded-md bg-slate-950 ${frameBorderClass}`}
      >
        <div className="pointer-events-none absolute inset-0">
          <div className="h-full w-full animate-scanline bg-[linear-gradient(rgba(255,255,255,0.02)_1px,transparent_1px)] bg-[size:100%_4px]" />
        </div>

        {currentStatus === 'online' && !offlineMode && camera.videoUrl ? (
          <>
            <HlsVideoPlayer
              ref={setVideoEl}
              key={camera.videoUrl}
              src={camera.videoUrl}
              className="absolute inset-0 h-full w-full object-cover"
              autoPlay
              muted
              playsInline
              loop
              controls
            />
            <VideoDetectionOverlay
              videoEl={videoEl}
              tracking={tracking}
              objectFit="cover"
            />
          </>
        ) : (
          <div className="absolute inset-0 flex flex-col items-center justify-center bg-black/80">
            {offlineMode ? (
              <>
                <WifiOff
                  className={`mb-2 text-red-500/50 ${
                    gridLayout === '4x4' ? 'h-8 w-8' : gridLayout === '3x3' ? 'h-10 w-10' : 'h-12 w-12'
                  }`}
                />
                <span className="font-mono text-sm font-bold tracking-widest text-red-500/70">
                  {offlineLabel}
                </span>
              </>
            ) : (
              <Camera
                className={`text-cyan-500/20 ${
                  gridLayout === '4x4' ? 'h-8 w-8' : gridLayout === '3x3' ? 'h-10 w-10' : 'h-12 w-12'
                }`}
              />
            )}
          </div>
        )}

        <div className="pointer-events-none absolute left-0 right-0 top-0 bg-gradient-to-b from-black/75 to-transparent p-1.5">
          <div className="flex items-center justify-between gap-2">
            <div className="flex items-center gap-1.5">
              <div
                className={`h-2 w-2 rounded-full ${
                  needsAttention
                    ? 'bg-red-500 animate-pulse'
                    : currentStatus === 'online'
                      ? 'bg-emerald-500'
                      : currentStatus === 'offline'
                        ? 'bg-red-500'
                        : 'bg-amber-500'
                }`}
              />
              <span className="font-mono text-xs font-semibold text-white">{camera.id}</span>
              {needsAttention && (
                <span
                  className={`rounded px-1.5 py-0.5 text-[10px] font-bold uppercase tracking-wide ${severityTheme.badgeClass}`}
                >
                  {severityTheme.label}
                </span>
              )}
              {!needsAttention && isAnalyzingNow && (
                <span className="rounded bg-cyan-600/80 px-1.5 py-0.5 text-[10px] font-semibold uppercase tracking-wide text-white">
                  Scanning
                </span>
              )}
              {activeTrackCount > 0 && (
                <span className="rounded bg-emerald-600/80 px-1.5 py-0.5 font-mono text-[10px] font-semibold text-white">
                  {activeTrackCount} TRK
                </span>
              )}
            </div>
          </div>
        </div>

        <div className="pointer-events-none absolute bottom-0 left-0 right-0 bg-gradient-to-t from-black/85 via-black/45 to-transparent p-1.5">
          {(needsAttention || latestGroq) && (
            <div
              className={`mb-0.5 truncate rounded px-1.5 py-0.5 text-[10px] font-medium ${
                needsAttention
                  ? 'bg-red-950/85 text-red-100 border border-red-500/40'
                  : 'bg-slate-900/75 text-slate-200 border border-slate-700/60'
              }`}
              title={latestGroq?.summary || `${severityTheme.label}: ${camera.location}`}
            >
              {needsAttention
                ? `${severityTheme.label}: ${latestGroq?.title || camera.alertType || 'Anomaly detected'}${
                    latestGroq?.dispatchedOfficers?.length
                      ? ` • ${latestGroq.dispatchedOfficers[0].unitId}`
                      : ''
                  }`
                : latestGroq?.title || 'Monitoring'}
            </div>
          )}
          <div className="flex items-center justify-between text-xs">
            <span className="truncate text-[11px] font-medium text-white/85">{camera.location}</span>
            <span className="ml-1 font-mono text-[11px] text-cyan-400">
              {currentStatus === 'online' ? 'LIVE' : currentStatus.toUpperCase()}
            </span>
          </div>
        </div>

        <div
          className="absolute inset-0 flex flex-wrap items-center justify-center gap-2 bg-black/65 p-2 opacity-0 transition-opacity duration-200 group-hover:opacity-100"
          onClick={(event) => event.stopPropagation()}
        >
          <Button
            size="sm"
            className="h-7 bg-blue-600 text-xs text-white shadow-lg hover:bg-blue-700"
            onClick={() => onOpenModal(camera, index)}
          >
            <Maximize2 className="mr-1 h-3 w-3" />
            Full Screen
          </Button>
          <Button
            size="sm"
            variant="outline"
            className="h-7 border-cyan-500/50 text-xs text-cyan-400 shadow-lg hover:bg-cyan-500/10"
            onClick={() => onScreenshot(camera)}
          >
            <CameraIcon className="mr-1 h-3 w-3" />
            Screenshot
          </Button>
          <Button
            size="sm"
            className="h-7 bg-green-600 text-xs text-white shadow-lg hover:bg-green-700"
            onClick={() => onDownload(camera)}
          >
            <Download className="mr-1 h-3 w-3" />
            Download
          </Button>
        </div>

        {currentStatus === 'online' && (
          <div className="pointer-events-none absolute right-1.5 top-1.5">
            <div className="flex items-center gap-1 rounded bg-red-600/85 px-1.5 py-0.5">
              <div className="h-1.5 w-1.5 animate-pulse rounded-full bg-white" />
              <span className="text-[10px] font-semibold text-white">{recordingLabel}</span>
            </div>
          </div>
        )}
      </div>
    </motion.div>
  );
});

export function DVRCameraGrid({ role: _role }: DVRCameraGridProps) {
  const [gridLayout, setGridLayout] = useState<'2x2' | '2x3' | '3x3' | '4x4'>('3x3');
  const [selectedCamera, setSelectedCamera] = useState<string | null>(null);
  const [videoModalCamera, setVideoModalCamera] = useState<{
    cameraId: string;
    location: string;
    videoUrl: string;
  } | null>(null);
  const [modalIndex, setModalIndex] = useState<number>(0);
  const [gridKey, setGridKey] = useState<number>(0);

  // Autonomous live watch state
  const [groqApiKey] = useState<string>(() => getStoredGroqApiKey());
  const [groqModel] = useState<string>(() => getStoredGroqModel());
  const [groqReports, setGroqReports] = useState<GroqCameraReport[]>(() =>
    loadStoredGroqReports().filter((report) => !HIDDEN_DASHBOARD_CAMERAS.has(report.cameraId)),
  );
  const [analyzingCameraId, setAnalyzingCameraId] = useState<string | null>(null);
  const [scanProgress, setScanProgress] = useState<{ done: number; total: number } | null>(null);
  const [cycleCount, setCycleCount] = useState<number>(0);
  const [nextScanInSeconds, setNextScanInSeconds] = useState<number | null>(null);
  const [voiceAlertsEnabled, setVoiceAlertsEnabled] = useState<boolean>(true);
  const [trackingByCamera, setTrackingByCamera] = useState<Record<string, CameraTrackingData>>({});

  const { t } = useI18n();
  const {
    cameraStatuses,
    systemStatus,
    isPolling,
    lastUpdate,
    getCameraStatus,
    offlineMode,
    refreshStatus,
  } = useLiveStatus();

  const cameras = useMemo<CameraGridItem[]>(
    () =>
      Array.from(cameraStatuses.values())
        .filter((camera) => !HIDDEN_DASHBOARD_CAMERAS.has(camera.id))
        .sort((left, right) => left.id.localeCompare(right.id))
        .map((camera) => ({
          id: camera.id,
          name: camera.name || camera.id,
          location: camera.location || 'Unknown',
          status: camera.status || 'offline',
          sourceId: camera.active_source_id || camera.source_id || null,
          hasAlert: isAlertIncident(camera.event),
          alertType: camera.event,
          videoUrl: camera.stream_url || camera.video || '',
          confidence: camera.confidence,
          tracking: camera.tracking ?? null,
        })),
    [cameraStatuses],
  );

  const gridCols = {
    '2x2': 'grid-cols-2',
    '2x3': 'grid-cols-2 md:grid-cols-3',
    '3x3': 'grid-cols-2 md:grid-cols-3',
    '4x4': 'grid-cols-2 md:grid-cols-4',
  };

  const camerasToShow = {
    '2x2': 4,
    '2x3': 6,
    '3x3': 9,
    '4x4': 16,
  };

  const displayedCameraCount = Math.min(camerasToShow[gridLayout], cameras.length);
  const visibleCameras = cameras.slice(0, camerasToShow[gridLayout]);

  const camerasRef = useRef<CameraGridItem[]>([]);
  camerasRef.current = cameras;

  const handleSelectCamera = useCallback((cameraId: string) => {
    setSelectedCamera((prev) => (prev === cameraId ? null : cameraId));
  }, []);

  const openCameraModal = useCallback((camera: CameraGridItem, index?: number) => {
    if (!camera.videoUrl) {
      toast.error(`No live stream is available for ${camera.id}`);
      return;
    }
    setVideoModalCamera({
      cameraId: camera.id,
      location: camera.location,
      videoUrl: camera.videoUrl,
    });
    setModalIndex(
      index !== undefined ? index : camerasRef.current.findIndex((current) => current.id === camera.id),
    );
  }, []);

  const handleDownloadCamera = useCallback(async (camera: CameraGridItem) => {
    if (!camera.videoUrl) {
      toast.error(`No playable stream is available for ${camera.id}`);
      return;
    }
    try {
      await downloadVideoClip(camera.videoUrl, camera.id, new Date().toISOString());
      toast.success(`Video from ${camera.id} downloaded`);
    } catch {
      toast.error('Failed to download video');
    }
  }, []);

  const handleScreenshot = useCallback(async (camera: CameraGridItem) => {
    try {
      await captureScreenshot(`camera-feed-${camera.id}`, `vigil_snap_${camera.id}_${Date.now()}.png`);
      toast.success(`Screenshot captured from ${camera.id}`);
    } catch {
      toast.error('Failed to capture screenshot');
    }
  }, []);

  const latestGroqByCamera = useMemo(() => {
    const map: Record<string, GroqCameraReport> = {};
    for (const report of groqReports) {
      if (!map[report.cameraId]) {
        map[report.cameraId] = report;
      }
    }
    return map;
  }, [groqReports]);

  const handleToggleVoiceAlerts = useCallback(() => {
    setVoiceAlertsEnabled((prev) => {
      const next = !prev;
      if (!next) {
        stopAllVoiceAlerts();
      }
      return next;
    });
  }, []);

  const handleClearGroqReports = useCallback(() => {
    setGroqReports([]);
    saveStoredGroqReports([]);
    toast.info('Cleared incident report log.');
  }, []);

  const handleAdvanceDispatchStatus = useCallback((reportId: string, unitId: string) => {
    setGroqReports((prev) => {
      const next = prev.map((report) => {
        if (report.id !== reportId) return report;
        return {
          ...report,
          dispatchedOfficers: (report.dispatchedOfficers || []).map((unit) => {
            if (unit.unitId !== unitId) return unit;
            const nextStatus: DispatchedOfficerUnit['status'] =
              unit.status === 'Dispatched'
                ? 'En Route'
                : unit.status === 'En Route'
                  ? 'On Scene'
                  : 'Dispatched';
            return { ...unit, status: nextStatus };
          }),
        };
      });
      saveStoredGroqReports(next);
      return next;
    });
  }, []);

  const voiceAlertsEnabledRef = useRef(voiceAlertsEnabled);
  voiceAlertsEnabledRef.current = voiceAlertsEnabled;

  const notifyGroqIncident = useCallback((report: GroqCameraReport) => {
    if (!report.incidentDetected && !report.needsAttention) return;
    const unitsText =
      report.dispatchedOfficers.length > 0
        ? ` | Dispatched: ${report.dispatchedOfficers.map((u) => `${u.unitId} (${u.officerName})`).join(', ')}`
        : '';
    const message = `${report.cameraId} (${report.location}): ${report.title}${unitsText}`;
    if (report.severity === 'critical' || report.severity === 'high') {
      toast.error(message, { duration: 9000 });
    } else {
      toast.warning(message, { duration: 7000 });
    }
    announceCameraIncidentAlert(report, { enabled: voiceAlertsEnabledRef.current });
  }, []);

  const visibleCamerasRef = useRef<CameraGridItem[]>([]);
  visibleCamerasRef.current = visibleCameras;
  const hasCameras = cameras.length > 0;

  // Autonomous continuous video analysis loop: starts automatically after a short
  // video warm-up, scans all live cameras one by one, highlights attention areas,
  // and auto-dispatches nearby officers without requiring any manual button.
  useEffect(() => {
    const key = groqApiKey.trim();
    if (!hasCameras || offlineMode) {
      setAnalyzingCameraId(null);
      setScanProgress(null);
      setNextScanInSeconds(null);
      return;
    }

    const abortController = new AbortController();
    const lastVisionAtByCamera = new Map<string, number>();
    const lastBackendEventByCamera = new Map<string, string>();
    const VISION_REFRESH_INTERVAL_MS = 90_000;

    const waitMs = (ms: number) =>
      new Promise<void>((resolve, reject) => {
        if (abortController.signal.aborted) {
          reject(new DOMException('Aborted', 'AbortError'));
          return;
        }
        const timer = window.setTimeout(() => {
          abortController.signal.removeEventListener('abort', onAbort);
          resolve();
        }, ms);
        const onAbort = () => {
          window.clearTimeout(timer);
          reject(new DOMException('Aborted', 'AbortError'));
        };
        abortController.signal.addEventListener('abort', onAbort, { once: true });
      });

    const runAutonomousLoop = async () => {
      try {
        // Allow <video> players a brief moment to buffer initial frames.
        await waitMs(1500);

        while (!abortController.signal.aborted) {
          const targets = visibleCamerasRef.current.filter((cam) => cam.status === 'online');
          const scanList = targets.length > 0 ? targets : visibleCamerasRef.current;
          if (scanList.length === 0) {
            await waitMs(2000);
            continue;
          }

          setNextScanInSeconds(null);
          setScanProgress({ done: 0, total: scanList.length });

          for (let idx = 0; idx < scanList.length; idx += 1) {
            if (abortController.signal.aborted) break;
            const cam = scanList[idx];
            setAnalyzingCameraId(cam.id);
            try {
              // 1. Run full-video trained detector on backend (zero token cost, inspects whole clip)
              const backendDetection = await detectCameraSourceOnBackend(cam.sourceId, abortController.signal);
              if (backendDetection?.tracking) {
                const trackedData = backendDetection.tracking;
                setTrackingByCamera((prev) => ({
                  ...prev,
                  [cam.id]: trackedData,
                }));
              }
              const prevEvent = lastBackendEventByCamera.get(cam.id);
              const currEvent = backendDetection?.event || 'unknown';
              const eventChanged = prevEvent !== undefined && prevEvent !== currEvent;
              lastBackendEventByCamera.set(cam.id, currEvent);

              const now = Date.now();
              const lastVisionAt = lastVisionAtByCamera.get(cam.id) || 0;
              const shouldRunVision =
                Boolean(key) &&
                (lastVisionAt === 0 || eventChanged || now - lastVisionAt >= VISION_REFRESH_INTERVAL_MS);

              let clip = { storyboardDataUrl: null as string | null, snapshotDataUrl: null as string | null, frameCount: 0 };
              if (shouldRunVision) {
                clip = await captureCameraVideoClipFrames(cam.id, abortController.signal);
                if (!clip.storyboardDataUrl && cam.status === 'online') {
                  await waitMs(500);
                  clip = await captureCameraVideoClipFrames(cam.id, abortController.signal);
                }
                if (clip.storyboardDataUrl) {
                  lastVisionAtByCamera.set(cam.id, Date.now());
                }
              }

              // Skip only if we have neither a full-video backend result nor a video frame.
              if (!backendDetection && !clip.storyboardDataUrl && cam.status === 'online') {
                setScanProgress({ done: idx + 1, total: scanList.length });
                continue;
              }

              const report = await analyzeCameraWithGroq({
                apiKey: key,
                model: groqModel,
                camera: cam,
                frameDataUrl: clip.storyboardDataUrl,
                snapshotDataUrl: clip.snapshotDataUrl,
                frameCount: clip.frameCount,
                backendDetection,
                useVision: shouldRunVision,
                signal: abortController.signal,
              });
              setGroqReports((prev) => {
                const next = [report, ...prev].slice(0, 100);
                saveStoredGroqReports(next);
                return next;
              });
              if (report.needsAttention && report.dispatchedOfficers.length > 0) {
                notifyGroqIncident(report);
              }
            } catch (error) {
              if ((error as Error)?.name === 'AbortError') {
                throw error;
              }
              // Keep autonomous loop resilient across transient errors/rate limits.
            }
            setScanProgress({ done: idx + 1, total: scanList.length });
            if (idx < scanList.length - 1) {
              await waitMs(350);
            }
          }

          setAnalyzingCameraId(null);
          setCycleCount((prev) => prev + 1);

          for (let sec = 2; sec > 0; sec -= 1) {
            if (abortController.signal.aborted) break;
            setNextScanInSeconds(sec);
            await waitMs(1000);
          }
          setNextScanInSeconds(null);
        }
      } catch (error) {
        if ((error as Error)?.name !== 'AbortError') {
          // Stopped or unmounted
        }
      } finally {
        setAnalyzingCameraId(null);
      }
    };

    void runAutonomousLoop();

    return () => {
      abortController.abort();
    };
  }, [groqApiKey, groqModel, hasCameras, notifyGroqIncident, offlineMode]);

  const onlineCount = cameras.filter((camera) => {
    const liveStatus = getCameraStatus(camera.id);
    return (liveStatus?.status || camera.status) === 'online';
  }).length;

  return (
    <div className="flex flex-col gap-2 xl:flex-1 xl:min-h-0">
      {/* Unified Single-Row Camera & Status Toolbar */}
      <div className="flex shrink-0 flex-wrap items-center justify-between gap-2 rounded-lg border border-gray-200/70 bg-white/60 px-2.5 py-1.5 backdrop-blur-md dark:border-gray-800/80 dark:bg-black/35">
        <div className="flex flex-wrap items-center gap-1.5">
          <Badge className="flex items-center gap-1 bg-blue-100 px-2 py-0.5 text-xs font-semibold text-blue-700 border-blue-200 dark:bg-cyan-900/30 dark:border-cyan-800 dark:text-cyan-400">
            <CameraIcon className="h-3.5 w-3.5" />
            {t('live.camerasCount', { count: cameras.length })}
          </Badge>
          <Badge className="flex items-center gap-1 border-green-500/30 bg-green-500/20 px-2 py-0.5 text-xs font-semibold text-green-700 dark:text-green-400">
            <Radio className="h-3 w-3 animate-pulse" />
            {onlineCount}/{cameras.length}
          </Badge>
          <Badge
            className={`flex items-center gap-1 px-2 py-0.5 text-xs font-semibold ${
              systemStatus === 'operational'
                ? 'bg-green-100 text-green-700 border-green-200 dark:bg-green-900/30 dark:border-green-800 dark:text-green-400'
                : 'bg-red-100 text-red-700 border-red-200 dark:bg-red-900/30 dark:border-red-800 dark:text-red-400'
            }`}
          >
            <Wifi className="h-3.5 w-3.5" />
            {systemStatus === 'operational' ? t('live.systemOperational') : t('live.systemDown')}
          </Badge>
          <Badge
            className={`flex items-center gap-1 px-2 py-0.5 text-xs font-semibold ${
              isPolling
                ? 'bg-green-100 text-green-700 border-green-200 dark:bg-green-900/30 dark:border-green-800 dark:text-green-400'
                : 'bg-red-100 text-red-700 border-red-200 dark:bg-red-900/30 dark:border-red-800 dark:text-red-400'
            }`}
          >
            <Radio className="h-3.5 w-3.5 animate-pulse" />
            {isPolling ? t('live.pollingOn') : t('live.pollingOff')}
          </Badge>
          <Button
            variant="ghost"
            size="sm"
            onClick={() => {
              setGridKey((previous) => previous + 1);
              void refreshStatus();
            }}
            className="h-6 px-2 text-xs text-gray-600 hover:bg-black/5 hover:text-gray-900 dark:text-gray-300 dark:hover:bg-white/10 dark:hover:text-white"
            title={t('live.refreshFeed')}
          >
            <RefreshCcw className="mr-1 h-3 w-3" />
            {t('live.refreshFeed')}
          </Button>
          <span className="hidden sm:inline whitespace-nowrap font-mono text-[11px] text-gray-500 dark:text-gray-400">
            {t('live.lastUpdate')}: {lastUpdate.slice(0, 19).replace('T', ' ')}
          </span>
        </div>

        <div className="flex items-center gap-2">
          <span className="hidden md:inline font-mono text-[11px] text-gray-500 dark:text-gray-400">
            {displayedCameraCount}/{cameras.length} shown
            {selectedCamera ? ` • ${selectedCamera}` : ''}
          </span>
          <div className="flex items-center gap-0.5 rounded border border-gray-300 bg-gray-100/80 p-0.5 dark:border-gray-700 dark:bg-black/40">
            <Button
              variant={gridLayout === '2x2' ? 'default' : 'ghost'}
              size="sm"
              onClick={() => setGridLayout('2x2')}
              className="h-6 w-6 p-0"
              title="2x2 Grid (4 cameras)"
            >
              <Grid2x2 className="h-3 w-3" />
            </Button>
            <Button
              variant={gridLayout === '2x3' ? 'default' : 'ghost'}
              size="sm"
              onClick={() => setGridLayout('2x3')}
              className="h-6 w-6 p-0"
              title="2x3 Grid (6 cameras)"
            >
              <Grid3x3 className="h-3 w-3" />
            </Button>
            <Button
              variant={gridLayout === '3x3' ? 'default' : 'ghost'}
              size="sm"
              onClick={() => setGridLayout('3x3')}
              className="hidden h-6 w-6 p-0 md:flex"
              title="3x3 Grid (9 cameras)"
            >
              <Grid3x3 className="h-3 w-3" />
            </Button>
            <Button
              variant={gridLayout === '4x4' ? 'default' : 'ghost'}
              size="sm"
              onClick={() => setGridLayout('4x4')}
              className="hidden h-6 w-6 p-0 lg:flex"
              title="4x4 Grid (All cameras)"
            >
              <Rows3 className="h-3 w-3" />
            </Button>
          </div>
        </div>
      </div>

      {videoModalCamera && (
        <VideoModal
          isOpen={Boolean(videoModalCamera)}
          onClose={() => setVideoModalCamera(null)}
          videoUrl={videoModalCamera.videoUrl}
          cameraId={videoModalCamera.cameraId}
          location={videoModalCamera.location}
          timestamp={new Date().toISOString()}
          offlineMode={offlineMode}
          controls={
            <div className="pointer-events-none relative z-50 -mt-12 flex w-full items-center justify-between px-4">
              <div className="pointer-events-auto">
                <Button
                  variant="outline"
                  className="flex h-16 w-16 -translate-y-4 items-center justify-center rounded-full border-2 border-cyan-400 bg-black text-cyan-400 shadow-[0_0_20px_rgba(6,182,212,0.6)] transition-all hover:scale-110 hover:border-cyan-300 hover:bg-cyan-600 hover:text-white"
                  disabled={modalIndex <= 0}
                  onClick={() => {
                    const previousCamera = cameras[modalIndex - 1];
                    if (previousCamera) openCameraModal(previousCamera, modalIndex - 1);
                  }}
                >
                  <ChevronLeft className="h-10 w-10" />
                </Button>
              </div>

              <div className="pointer-events-auto -translate-y-4 rounded-full border-2 border-cyan-500 bg-black px-6 py-2 shadow-[0_0_15px_rgba(6,182,212,0.4)]">
                <span className="font-mono text-lg font-bold text-cyan-400">
                  {modalIndex + 1} <span className="mx-1 text-gray-400">/</span> {cameras.length}
                </span>
              </div>

              <div className="pointer-events-auto">
                <Button
                  variant="outline"
                  className="flex h-16 w-16 -translate-y-4 items-center justify-center rounded-full border-2 border-cyan-400 bg-black text-cyan-400 shadow-[0_0_20px_rgba(6,182,212,0.6)] transition-all hover:scale-110 hover:border-cyan-300 hover:bg-cyan-600 hover:text-white"
                  disabled={modalIndex >= cameras.length - 1}
                  onClick={() => {
                    const nextCamera = cameras[modalIndex + 1];
                    if (nextCamera) openCameraModal(nextCamera, modalIndex + 1);
                  }}
                >
                  <ChevronRight className="h-10 w-10" />
                </Button>
              </div>
            </div>
          }
        />
      )}

      <div className="grid grid-cols-1 items-stretch gap-3 xl:flex-1 xl:min-h-0 xl:grid-cols-12">
        {/* Left: Live Playing Camera Feeds (fills full available height) */}
        <div className="flex flex-col xl:col-span-7 xl:h-full xl:min-h-0">
          {cameras.length === 0 ? (
            <div className="rounded-lg border-2 border-gray-800 bg-black/40 p-10 text-center">
              <Camera className="mx-auto h-12 w-12 text-cyan-500/40" />
              <p className="mt-4 text-lg font-semibold text-white">{t('live.noCamerasConfigured')}</p>
              <p className="mt-2 text-sm text-gray-300">
                {t('live.noCamerasDesc')}
              </p>
            </div>
          ) : (
            <div
              key={gridKey}
              className={`grid ${gridCols[gridLayout]} gap-1.5 overflow-visible rounded-lg border-2 border-gray-800 bg-black/50 p-1.5 xl:min-h-0 xl:flex-1 xl:auto-rows-fr`}
            >
              {visibleCameras.map((camera, index) => {
                const liveStatus = getCameraStatus(camera.id);
                const currentStatus = liveStatus?.status || camera.status;
                const latestGroq = latestGroqByCamera[camera.id];
                const effectiveTracking = trackingByCamera[camera.id] || liveStatus?.tracking || camera.tracking || null;

                return (
                  <CameraFeedTile
                    key={camera.id}
                    camera={camera}
                    index={index}
                    currentStatus={currentStatus}
                    offlineMode={offlineMode}
                    gridLayout={gridLayout}
                    isSelected={selectedCamera === camera.id}
                    isAnalyzingNow={analyzingCameraId === camera.id}
                    latestGroq={latestGroq}
                    tracking={effectiveTracking}
                    offlineLabel={t('live.offline')}
                    recordingLabel={t('live.recording')}
                    onSelect={handleSelectCamera}
                    onOpenModal={openCameraModal}
                    onScreenshot={handleScreenshot}
                    onDownload={handleDownloadCamera}
                  />
                );
              })}
            </div>
          )}

        </div>

        {/* Right: Single-Viewport Incident Monitor, Nearby Dispatch & Report Download */}
        <div className="xl:col-span-5 xl:h-full xl:min-h-0">
          <GroqIncidentPanel
            cameras={cameras}
            reports={groqReports}
            latestReportsByCamera={latestGroqByCamera}
            hasServiceKey={hasCameras}
            analyzingCameraId={analyzingCameraId}
            scanProgress={scanProgress}
            cycleCount={cycleCount}
            nextScanInSeconds={nextScanInSeconds}
            voiceAlertsEnabled={voiceAlertsEnabled}
            onToggleVoiceAlerts={handleToggleVoiceAlerts}
            onAdvanceDispatchStatus={handleAdvanceDispatchStatus}
            onClearReports={handleClearGroqReports}
          />
        </div>
      </div>
    </div>
  );
}
