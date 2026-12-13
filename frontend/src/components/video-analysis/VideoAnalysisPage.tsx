import { useCallback, useEffect, useRef, useState } from 'react';
import { FileVideo, Play } from 'lucide-react';
import { toast } from 'sonner';

import { Button } from '../ui/button';
import { Badge } from '../ui/badge';
import { vigilClasses } from '../vigil-theme';
import {
  DEFAULT_MAX_FRONTEND_FILE_SIZE_MB,
  createUploadedVideoRecord,
  revokeUploadedVideoUrl,
  submitVideoForAnalysis,
  validateVideoFile,
} from '../../services/videoAnalysisApi';
import type {
  IncidentReview,
  UploadedVideo,
  VideoAnalysisJob,
  VideoMetadata,
  VideoSegment,
  VideoSegmentReviewStatus,
} from '../../types/videoAnalysis';
import { VideoUploadPanel } from './VideoUploadPanel';
import { VideoPreview } from './VideoPreview';
import {
  VideoAnalysisProgress,
  formatAnalysisStatusLabel,
} from './VideoAnalysisProgress';
import { VideoAnalysisSummary } from './VideoAnalysisSummary';
import { VideoSegmentTimeline } from './VideoSegmentTimeline';
import { IncidentReviewPanel } from './IncidentReviewPanel';
import { AnalysisReportPanel } from './AnalysisReportPanel';

function createEmptyJob(): VideoAnalysisJob {
  return {
    jobId: '',
    status: 'no_video_selected',
    stage: null,
    uploadProgress: 0,
    processingProgress: 0,
    elapsedMs: 0,
    errorMessage: null,
    backendPendingNotice: null,
    result: null,
  };
}

export function VideoAnalysisPage() {
  const [selectedVideo, setSelectedVideo] = useState<UploadedVideo | null>(null);
  const [maxFileSizeMb, setMaxFileSizeMb] = useState<number>(DEFAULT_MAX_FRONTEND_FILE_SIZE_MB);
  const [validationError, setValidationError] = useState<string | null>(null);
  const [job, setJob] = useState<VideoAnalysisJob>(() => createEmptyJob());
  const [segments, setSegments] = useState<VideoSegment[]>([]);
  const [reviews, setReviews] = useState<IncidentReview[]>([]);
  const [selectedSegmentId, setSelectedSegmentId] = useState<string | null>(null);

  const videoRef = useRef<HTMLVideoElement | null>(null);
  const latestVideoRef = useRef<UploadedVideo | null>(null);
  latestVideoRef.current = selectedVideo;

  // Revoke any active object URL on unmount.
  useEffect(() => {
    return () => {
      revokeUploadedVideoUrl(latestVideoRef.current);
    };
  }, []);

  const isAnalyzing = job.status === 'uploading' || job.status === 'processing';

  const handleFileSelected = useCallback(
    (file: File) => {
      const validation = validateVideoFile(file, maxFileSizeMb);
      if (!validation.valid || !validation.format) {
        setValidationError(validation.error || 'Invalid video file.');
        toast.error(validation.error || 'Invalid video file.');
        return;
      }

      setValidationError(null);
      revokeUploadedVideoUrl(latestVideoRef.current);

      const nextVideo = createUploadedVideoRecord(file, validation.format);
      setSelectedVideo(nextVideo);
      setSegments([]);
      setReviews([]);
      setSelectedSegmentId(null);
      setJob({
        jobId: '',
        status: 'ready_for_analysis',
        stage: null,
        uploadProgress: 0,
        processingProgress: 0,
        elapsedMs: 0,
        errorMessage: null,
        backendPendingNotice: null,
        result: null,
      });
    },
    [maxFileSizeMb],
  );

  const handleRemoveVideo = useCallback(() => {
    revokeUploadedVideoUrl(latestVideoRef.current);
    setSelectedVideo(null);
    setValidationError(null);
    setSegments([]);
    setReviews([]);
    setSelectedSegmentId(null);
    setJob(createEmptyJob());
  }, []);

  const handleMetadataLoaded = useCallback((metadataPatch: Partial<VideoMetadata>) => {
    setSelectedVideo((prev) => {
      if (!prev) return prev;
      return {
        ...prev,
        metadata: {
          ...prev.metadata,
          ...metadataPatch,
        },
      };
    });
  }, []);

  const handleAnalyzeVideo = useCallback(async () => {
    if (!selectedVideo || isAnalyzing) return;

    setJob((prev) => ({
      ...prev,
      status: 'uploading',
      stage: 'validation',
      uploadProgress: 0,
      processingProgress: 0,
      errorMessage: null,
      backendPendingNotice: null,
    }));

    try {
      const response = await submitVideoForAnalysis(selectedVideo);
      setJob(response.job);

      if (!response.integrated) {
        toast.info('Backend video analysis endpoint is not connected yet.');
        return;
      }

      if (response.job.result) {
        const nextSegments = response.job.result.segments || [];
        setSegments(nextSegments);
        setReviews(
          nextSegments.map((seg) => ({
            id: `review-${seg.id}`,
            segmentId: seg.id,
            timestampSeconds: seg.startTime,
            prediction: seg.prediction,
            confidence: seg.confidence,
            reviewStatus: seg.reviewStatus,
            comments: '',
            eligibleForDispatch: seg.reviewStatus === 'confirmed',
            updatedAt: null,
          })),
        );
      }
    } catch (error) {
      const message = error instanceof Error ? error.message : 'Video analysis failed.';
      setJob((prev) => ({
        ...prev,
        status: 'failed',
        errorMessage: message,
      }));
      toast.error(message);
    }
  }, [isAnalyzing, selectedVideo]);

  const handleSeekToSeconds = useCallback((seconds: number) => {
    const el = videoRef.current;
    if (!el) return;
    try {
      el.currentTime = Math.max(0, seconds);
    } catch {
      // Ignore seek failures if metadata is not ready.
    }
  }, []);

  const handleSelectSegment = useCallback(
    (segment: VideoSegment) => {
      setSelectedSegmentId(segment.id);
      handleSeekToSeconds(segment.startTime);
    },
    [handleSeekToSeconds],
  );

  const handleReviewDecisionChange = useCallback(
    (reviewId: string, status: VideoSegmentReviewStatus) => {
      const nowIso = new Date().toISOString();
      let targetSegmentId: string | null = null;

      setReviews((prev) =>
        prev.map((item) => {
          if (item.id !== reviewId) return item;
          targetSegmentId = item.segmentId;
          return {
            ...item,
            reviewStatus: status,
            eligibleForDispatch: status === 'confirmed',
            updatedAt: nowIso,
          };
        }),
      );

      if (targetSegmentId) {
        setSegments((prev) =>
          prev.map((seg) =>
            seg.id === targetSegmentId ? { ...seg, reviewStatus: status } : seg,
          ),
        );
      }
    },
    [],
  );

  const handleReviewCommentChange = useCallback((reviewId: string, comment: string) => {
    setReviews((prev) =>
      prev.map((item) => (item.id === reviewId ? { ...item, comments: comment } : item)),
    );
  }, []);

  const canStartAnalysis = Boolean(selectedVideo) && !isAnalyzing;

  return (
    <div className="mx-auto max-w-7xl space-y-5 pb-6">
      {/* Page Header */}
      <div className="flex flex-wrap items-center justify-between gap-4 rounded-lg border border-gray-200 bg-white p-4 shadow-sm dark:border-gray-800 dark:bg-[#13182b]">
        <div className="flex items-start gap-3">
          <div className="rounded-lg border border-blue-200 bg-blue-50 p-2.5 dark:border-cyan-800 dark:bg-cyan-950/40">
            <FileVideo className="h-5 w-5 text-blue-600 dark:text-cyan-400" />
          </div>
          <div>
            <h1 className={`text-xl font-bold ${vigilClasses.textPrimary}`}>
              Video Analysis
            </h1>
            <p className={`mt-0.5 text-sm ${vigilClasses.textSecondary}`}>
              Upload surveillance footage and review AI-powered violence detection results.
            </p>
          </div>
        </div>

        <div className="flex flex-wrap items-center gap-3">
          <Badge variant="outline" className="px-2.5 py-1 text-xs">
            Status: {formatAnalysisStatusLabel(job.status)}
          </Badge>
          <Button
            type="button"
            disabled={!canStartAnalysis}
            onClick={() => void handleAnalyzeVideo()}
            className="bg-blue-600 text-white hover:bg-blue-700 dark:bg-cyan-600 dark:hover:bg-cyan-700"
          >
            <Play className="mr-2 h-4 w-4" />
            ANALYZE VIDEO
          </Button>
        </div>
      </div>

      {/* Main Two-Column Desktop / Stacked Mobile Workspace */}
      <div className="grid grid-cols-1 gap-5 lg:grid-cols-12">
        <div className="space-y-5 lg:col-span-6">
          <VideoUploadPanel
            selectedVideo={selectedVideo}
            maxFileSizeMb={maxFileSizeMb}
            onMaxFileSizeMbChange={setMaxFileSizeMb}
            validationError={validationError}
            disabled={isAnalyzing}
            onFileSelected={handleFileSelected}
            onRemoveVideo={handleRemoveVideo}
          />

          <VideoPreview
            video={selectedVideo}
            videoRef={videoRef}
            disabled={isAnalyzing}
            onMetadataLoaded={handleMetadataLoaded}
            onRemoveVideo={handleRemoveVideo}
          />
        </div>

        <div className="space-y-5 lg:col-span-6">
          <VideoAnalysisProgress job={job} />
          <VideoAnalysisSummary result={job.result} />
        </div>
      </div>

      {/* Timeline, Human Review, and Report Export */}
      <VideoSegmentTimeline
        segments={segments}
        selectedSegmentId={selectedSegmentId}
        canSeekPreview={Boolean(selectedVideo?.metadata.browserPreviewSupported)}
        onSelectSegment={handleSelectSegment}
      />

      <IncidentReviewPanel
        reviews={reviews}
        onDecisionChange={handleReviewDecisionChange}
        onCommentChange={handleReviewCommentChange}
        onJumpToTimestamp={handleSeekToSeconds}
      />

      <AnalysisReportPanel result={job.result} />
    </div>
  );
}
