import { useEffect, useState, type RefObject } from 'react';
import { AlertTriangle, Clock, Film, Maximize2, RefreshCw, Trash2 } from 'lucide-react';

import { Card, CardContent, CardHeader, CardTitle } from '../ui/card';
import { Button } from '../ui/button';
import { Badge } from '../ui/badge';
import { vigilClasses } from '../vigil-theme';
import { formatFileSize, formatTimestampSeconds } from '../../services/videoAnalysisApi';
import type { UploadedVideo, VideoMetadata } from '../../types/videoAnalysis';

interface VideoPreviewProps {
  video: UploadedVideo | null;
  videoRef: RefObject<HTMLVideoElement>;
  disabled?: boolean;
  onMetadataLoaded: (metadata: Partial<VideoMetadata>) => void;
  onRemoveVideo: () => void;
  onReplaceClick?: () => void;
}

export function VideoPreview({
  video,
  videoRef,
  disabled = false,
  onMetadataLoaded,
  onRemoveVideo,
  onReplaceClick,
}: VideoPreviewProps) {
  const [playbackError, setPlaybackError] = useState<string | null>(null);

  useEffect(() => {
    setPlaybackError(null);
  }, [video?.id]);

  const canAttemptPlayback = Boolean(video && video.metadata.browserPreviewSupported && !playbackError);

  return (
    <Card className={`${vigilClasses.card} border`}>
      <CardHeader className="pb-3">
        <div className="flex flex-wrap items-center justify-between gap-2">
          <CardTitle className={`text-base font-semibold ${vigilClasses.textPrimary}`}>
            Video Preview
          </CardTitle>
          {video && (
            <div className="flex items-center gap-2">
              {onReplaceClick && (
                <Button
                  type="button"
                  size="sm"
                  variant="outline"
                  disabled={disabled}
                  onClick={onReplaceClick}
                >
                  <RefreshCw className="mr-1.5 h-3.5 w-3.5" />
                  Replace
                </Button>
              )}
              <Button
                type="button"
                size="sm"
                variant="outline"
                disabled={disabled}
                onClick={onRemoveVideo}
                className="text-red-600 hover:bg-red-50 dark:text-red-400 dark:hover:bg-red-950/30"
              >
                <Trash2 className="mr-1.5 h-3.5 w-3.5" />
                Remove
              </Button>
            </div>
          )}
        </div>
      </CardHeader>

      <CardContent className="space-y-3">
        {!video ? (
          <div className="flex aspect-video flex-col items-center justify-center rounded-md border border-dashed border-gray-300 bg-gray-50 p-6 text-center dark:border-gray-700 dark:bg-black/25">
            <Film className="mb-2 h-8 w-8 text-gray-400" />
            <p className={`text-sm font-medium ${vigilClasses.textSecondary}`}>
              No video selected
            </p>
            <p className={`mt-1 text-xs ${vigilClasses.textMuted}`}>
              Upload an MP4, AVI, MOV, or MKV file to inspect preview metadata before submitting.
            </p>
          </div>
        ) : (
          <>
            {canAttemptPlayback ? (
              <div className="overflow-hidden rounded-md border border-gray-200 bg-black dark:border-gray-800">
                <video
                  key={video.id}
                  ref={videoRef}
                  src={video.objectUrl}
                  controls
                  playsInline
                  preload="metadata"
                  className="aspect-video w-full bg-black object-contain"
                  onLoadedMetadata={(event) => {
                    const el = event.currentTarget;
                    onMetadataLoaded({
                      durationSeconds: Number.isFinite(el.duration) ? el.duration : null,
                      width: el.videoWidth > 0 ? el.videoWidth : null,
                      height: el.videoHeight > 0 ? el.videoHeight : null,
                      browserPreviewSupported: true,
                    });
                  }}
                  onError={() => {
                    setPlaybackError(
                      `Your browser cannot decode ${video.format} (${video.filename}) natively.`,
                    );
                    onMetadataLoaded({ browserPreviewSupported: false });
                  }}
                />
              </div>
            ) : (
              <div className="flex aspect-video flex-col items-center justify-center rounded-md border border-amber-300 bg-amber-50 p-5 text-center dark:border-amber-800/70 dark:bg-amber-950/20">
                <AlertTriangle className="mb-2 h-7 w-7 text-amber-500" />
                <p className={`text-sm font-semibold ${vigilClasses.textPrimary}`}>
                  Browser preview unavailable for {video.format}
                </p>
                <p className={`mt-1 max-w-md text-xs ${vigilClasses.textSecondary}`}>
                  {playbackError ||
                    `This browser does not support native ${video.format} playback. You can still submit this file to the Python backend once integrated.`}
                </p>
              </div>
            )}

            <div className="grid grid-cols-2 gap-2 rounded-md border border-gray-200 bg-gray-50 p-2.5 text-xs dark:border-gray-800 dark:bg-black/25 sm:grid-cols-4">
              <div className="min-w-0">
                <div className={vigilClasses.textMuted}>Filename</div>
                <div className={`truncate font-medium ${vigilClasses.textPrimary}`} title={video.filename}>
                  {video.filename}
                </div>
              </div>
              <div>
                <div className={vigilClasses.textMuted}>Format / Size</div>
                <div className="flex items-center gap-1.5 font-medium">
                  <Badge variant="outline" className="px-1.5 py-0 text-[10px]">
                    {video.format}
                  </Badge>
                  <span className={vigilClasses.textPrimary}>{formatFileSize(video.sizeBytes)}</span>
                </div>
              </div>
              <div>
                <div className={`flex items-center gap-1 ${vigilClasses.textMuted}`}>
                  <Clock className="h-3 w-3" />
                  Duration
                </div>
                <div className={`font-mono font-medium ${vigilClasses.textPrimary}`}>
                  {formatTimestampSeconds(video.metadata.durationSeconds)}
                </div>
              </div>
              <div>
                <div className={`flex items-center gap-1 ${vigilClasses.textMuted}`}>
                  <Maximize2 className="h-3 w-3" />
                  Dimensions
                </div>
                <div className={`font-mono font-medium ${vigilClasses.textPrimary}`}>
                  {video.metadata.width && video.metadata.height
                    ? `${video.metadata.width} × ${video.metadata.height}`
                    : 'Unavailable'}
                </div>
              </div>
            </div>
          </>
        )}
      </CardContent>
    </Card>
  );
}
