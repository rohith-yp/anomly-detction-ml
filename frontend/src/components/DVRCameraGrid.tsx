/// <reference types="vite/client" />

import { useMemo, useState } from 'react';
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
import { downloadVideoClip, captureScreenshot } from '../utils/exportUtils';
import { useLiveStatus } from '../hooks/useLiveStatus';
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
  hasAlert: boolean;
  alertType?: string;
  videoUrl: string;
  confidence?: number;
};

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
        .sort((left, right) => left.id.localeCompare(right.id))
        .map((camera) => ({
          id: camera.id,
          name: camera.name || camera.id,
          location: camera.location || 'Unknown',
          status: camera.status || 'offline',
          hasAlert: isAlertIncident(camera.event),
          alertType: camera.event,
          videoUrl: camera.stream_url || camera.video || '',
          confidence: camera.confidence,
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

  const openCameraModal = (camera: CameraGridItem, index?: number) => {
    if (!camera.videoUrl) {
      toast.error(`No live stream is available for ${camera.id}`);
      return;
    }
    setVideoModalCamera({
      cameraId: camera.id,
      location: camera.location,
      videoUrl: camera.videoUrl,
    });
    setModalIndex(index !== undefined ? index : cameras.findIndex((current) => current.id === camera.id));
  };

  const handleDownloadCamera = async (camera: CameraGridItem) => {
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
  };

  const handleScreenshot = async (camera: CameraGridItem) => {
    try {
      await captureScreenshot(`camera-feed-${camera.id}`, `vigil_snap_${camera.id}_${Date.now()}.png`);
      toast.success(`Screenshot captured from ${camera.id}`);
    } catch {
      toast.error('Failed to capture screenshot');
    }
  };

  const onlineCount = cameras.filter((camera) => {
    const liveStatus = getCameraStatus(camera.id);
    return (liveStatus?.status || camera.status) === 'online';
  }).length;

  return (
    <div className="space-y-2">
      <div className="mb-2 flex flex-wrap items-center gap-2 rounded-lg bg-transparent px-2 py-1">
        <Badge className="flex items-center gap-1 bg-blue-100 px-2 py-1 text-xs font-semibold text-blue-700 border-blue-200 dark:bg-cyan-900/30 dark:border-cyan-800 dark:text-cyan-400">
          <CameraIcon className="mr-1 h-4 w-4" />
          {t('live.camerasCount', { count: cameras.length })}
        </Badge>
        <Badge
          className={`flex items-center gap-1 px-2 py-1 text-xs font-semibold ${
            systemStatus === 'operational'
              ? 'bg-green-100 text-green-700 border-green-200 dark:bg-green-900/30 dark:border-green-800 dark:text-green-400'
              : 'bg-red-100 text-red-700 border-red-200 dark:bg-red-900/30 dark:border-red-800 dark:text-red-400'
          }`}
        >
          <Wifi className="mr-1 h-4 w-4" />
          {systemStatus === 'operational' ? t('live.systemOperational') : t('live.systemDown')}
        </Badge>
        <Badge
          className={`flex items-center gap-1 px-2 py-1 text-xs font-semibold ${
            isPolling
              ? 'bg-green-100 text-green-700 border-green-200 dark:bg-green-900/30 dark:border-green-800 dark:text-green-400'
              : 'bg-red-100 text-red-700 border-red-200 dark:bg-red-900/30 dark:border-red-800 dark:text-red-400'
          }`}
        >
          <Radio className="mr-1 h-4 w-4 animate-pulse" />
          {isPolling ? t('live.pollingOn') : t('live.pollingOff')}
        </Badge>
        <Button
          variant="ghost"
          size="sm"
          onClick={() => {
            setGridKey((previous) => previous + 1);
            void refreshStatus();
          }}
          className="h-6 px-2 text-xs text-gray-500 hover:bg-black/5 hover:text-gray-900 dark:text-gray-400 dark:hover:bg-white/10 dark:hover:text-white"
          title={t('live.refreshFeed')}
        >
          <RefreshCcw className="mr-1 h-3.5 w-3.5" />
          {t('live.refreshFeed')}
        </Button>
        <span className="ml-2 whitespace-nowrap font-mono text-xs text-gray-500 dark:text-gray-400">
          {t('live.lastUpdate')}: {lastUpdate.slice(0, 19).replace('T', ' ')}
        </span>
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

      <div className="flex items-center justify-between px-2">
        <div className="flex items-center gap-2">
          <Badge className="border-green-500/30 bg-green-500/20 text-xs text-green-600 dark:text-green-400">
            <Radio className="mr-1 h-3 w-3 animate-pulse" />
            {onlineCount}/{cameras.length}
          </Badge>
        </div>

        <div className="flex items-center gap-1">
          <div className="flex items-center gap-0.5 rounded border border-gray-700 bg-black/30 p-0.5">
            <Button
              variant={gridLayout === '2x2' ? 'default' : 'ghost'}
              size="sm"
              onClick={() => setGridLayout('2x2')}
              className="h-6 w-6 p-0"
            >
              <Grid2x2 className="h-3 w-3" />
            </Button>
            <Button
              variant={gridLayout === '2x3' ? 'default' : 'ghost'}
              size="sm"
              onClick={() => setGridLayout('2x3')}
              className="h-6 w-6 p-0"
            >
              <Grid3x3 className="h-3 w-3" />
            </Button>
            <Button
              variant={gridLayout === '3x3' ? 'default' : 'ghost'}
              size="sm"
              onClick={() => setGridLayout('3x3')}
              className="hidden h-6 w-6 p-0 md:flex"
            >
              <Grid3x3 className="h-3 w-3" />
            </Button>
            <Button
              variant={gridLayout === '4x4' ? 'default' : 'ghost'}
              size="sm"
              onClick={() => setGridLayout('4x4')}
              className="hidden h-6 w-6 p-0 lg:flex"
            >
              <Rows3 className="h-3 w-3" />
            </Button>
          </div>
        </div>
      </div>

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
          className={`grid ${gridCols[gridLayout]} gap-[2px] overflow-hidden rounded-lg border-2 border-gray-800 bg-black/50 p-[2px]`}
        >
          {visibleCameras.map((camera, index) => {
            const liveStatus = getCameraStatus(camera.id);
            const currentStatus = liveStatus?.status || camera.status;

            return (
              <motion.div
                key={camera.id}
                initial={{ opacity: 0 }}
                animate={{ opacity: 1 }}
                transition={{ delay: index * 0.03 }}
                onClick={() => setSelectedCamera(selectedCamera === camera.id ? null : camera.id)}
                id={`camera-feed-${camera.id}`}
                className={`relative cursor-pointer group ${selectedCamera === camera.id ? 'ring-2 ring-cyan-500' : ''}`}
              >
                <div
                  className={`relative aspect-video overflow-hidden bg-gradient-to-br ${
                    camera.hasAlert
                      ? 'from-red-950/60 to-red-900/60 border-2 border-red-500'
                      : 'from-gray-950 to-gray-900 border border-gray-800'
                  }`}
                >
                  <div className="pointer-events-none absolute inset-0">
                    <div className="h-full w-full animate-scanline bg-[linear-gradient(rgba(255,255,255,0.03)_1px,transparent_1px)] bg-[size:100%_4px]" />
                  </div>

                  <div className="absolute inset-0 opacity-5">
                    <div className="h-full w-full bg-[linear-gradient(rgba(6,182,212,0.3)_1px,transparent_1px),linear-gradient(90deg,rgba(6,182,212,0.3)_1px,transparent_1px)] bg-[size:30px_30px]" />
                  </div>

                  {currentStatus === 'online' && !offlineMode && camera.videoUrl ? (
                    <HlsVideoPlayer
                      key={camera.videoUrl}
                      src={camera.videoUrl}
                      className="absolute inset-0 h-full w-full object-cover"
                      autoPlay
                      muted
                      playsInline
                      loop
                      controls
                    />
                  ) : (
                    <div className="absolute inset-0 flex flex-col items-center justify-center bg-black/80">
                      {offlineMode ? (
                        <>
                          <WifiOff
                            className={`mb-2 text-red-500/50 ${
                              gridLayout === '4x4' ? 'h-8 w-8' : gridLayout === '3x3' ? 'h-10 w-10' : 'h-12 w-12'
                            }`}
                          />
                          <span className="font-mono text-sm font-bold tracking-widest text-red-500/70">{t('live.offline')}</span>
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

                  <div className="absolute left-0 right-0 top-0 bg-gradient-to-b from-black/80 to-transparent p-1.5">
                    <div className="flex items-center justify-between">
                      <div className="flex items-center gap-1.5">
                        <div
                          className={`h-1.5 w-1.5 rounded-full ${
                            currentStatus === 'online'
                              ? 'bg-green-500 animate-pulse shadow-lg shadow-green-500/50'
                              : currentStatus === 'offline'
                                ? 'bg-red-500'
                                : 'bg-amber-500'
                          }`}
                        />
                        <span className="font-mono text-xs text-white">{camera.id}</span>
                      </div>
                    </div>
                  </div>

                  <div className="absolute bottom-0 left-0 right-0 bg-gradient-to-t from-black/80 to-transparent p-1.5">
                    <div className="flex items-center justify-between text-xs">
                      <span className="truncate text-xs font-medium text-white/80">{camera.location}</span>
                      <span className="ml-1 font-mono text-xs text-cyan-400">
                        {new Date().toLocaleTimeString('en-US', {
                          hour: '2-digit',
                          minute: '2-digit',
                          second: '2-digit',
                          hour12: false,
                        })}
                      </span>
                    </div>
                  </div>

                  <div
                    className="absolute inset-0 flex items-center justify-center gap-2 bg-black/70 p-2 opacity-0 transition-opacity duration-200 group-hover:opacity-100"
                    onClick={(event) => event.stopPropagation()}
                  >
                    <Button
                      size="sm"
                      className="h-7 bg-blue-600 text-xs text-white shadow-lg hover:bg-blue-700"
                      onClick={() => openCameraModal(camera, index)}
                    >
                      <Maximize2 className="mr-1 h-3 w-3" />
                      Full Screen
                    </Button>
                    <Button
                      size="sm"
                      variant="outline"
                      className="h-7 border-cyan-500/50 text-xs text-cyan-400 shadow-lg hover:bg-cyan-500/10"
                      onClick={() => handleScreenshot(camera)}
                    >
                      <CameraIcon className="mr-1 h-3 w-3" />
                      Screenshot
                    </Button>
                    <Button
                      size="sm"
                      className="h-7 bg-green-600 text-xs text-white shadow-lg hover:bg-green-700"
                      onClick={() => handleDownloadCamera(camera)}
                    >
                      <Download className="mr-1 h-3 w-3" />
                      Download
                    </Button>
                  </div>

                  {currentStatus === 'online' && (
                    <div className="absolute right-1.5 top-1.5">
                      <div className="flex items-center gap-1 rounded bg-red-600/90 px-1.5 py-0.5">
                        <div className="h-1.5 w-1.5 animate-pulse rounded-full bg-white" />
                        <span className="text-xs text-white">{t('live.recording')}</span>
                      </div>
                    </div>
                  )}
                </div>
              </motion.div>
            );
          })}
        </div>
      )}

      <div className="flex items-center justify-between rounded border border-gray-800 bg-black/30 px-2 py-1 text-xs">
        <div className="flex items-center gap-3">
          <span className="text-gray-500">
            Displaying {displayedCameraCount} of {cameras.length} cameras
          </span>
          {selectedCamera && (
            <>
              <span className="text-gray-600">|</span>
              <span className="text-cyan-400">Selected: {selectedCamera}</span>
            </>
          )}
        </div>
        <div className="font-mono text-gray-500">
          {new Date().toLocaleDateString('en-US', {
            month: 'short',
            day: 'numeric',
            year: 'numeric',
          })}
        </div>
      </div>
    </div>
  );
}
