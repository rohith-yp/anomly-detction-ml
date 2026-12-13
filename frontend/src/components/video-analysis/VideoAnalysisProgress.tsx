import { AlertCircle, CheckCircle2, Circle, Clock, Info, Loader2 } from 'lucide-react';

import { Card, CardContent, CardHeader, CardTitle } from '../ui/card';
import { Badge } from '../ui/badge';
import { Progress } from '../ui/progress';
import { vigilClasses } from '../vigil-theme';
import type { AnalysisStatus, ProcessingStage, VideoAnalysisJob } from '../../types/videoAnalysis';

interface VideoAnalysisProgressProps {
  job: VideoAnalysisJob;
}

const PROCESSING_STAGES: Array<{ id: ProcessingStage; label: string }> = [
  { id: 'validation', label: '1. Video validation' },
  { id: 'upload', label: '2. Video upload' },
  { id: 'preprocessing', label: '3. Video preprocessing' },
  { id: 'frame_extraction', label: '4. Frame extraction' },
  { id: 'model_inference', label: '5. Violence model inference' },
  { id: 'result_generation', label: '6. Result generation' },
];

export function formatAnalysisStatusLabel(status: AnalysisStatus): string {
  switch (status) {
    case 'no_video_selected':
      return 'No video selected';
    case 'video_selected':
      return 'Video selected';
    case 'ready_for_analysis':
      return 'Ready for analysis';
    case 'uploading':
      return 'Uploading';
    case 'processing':
      return 'Processing';
    case 'completed':
      return 'Analysis completed';
    case 'failed':
      return 'Analysis failed';
  }
}

function statusBadgeStyle(status: AnalysisStatus): string {
  switch (status) {
    case 'completed':
      return vigilClasses.badgeSuccess;
    case 'failed':
      return vigilClasses.badgeDanger;
    case 'uploading':
    case 'processing':
      return vigilClasses.badgeInfo;
    case 'ready_for_analysis':
    case 'video_selected':
      return vigilClasses.badgeWarning;
    default:
      return 'bg-gray-100 dark:bg-gray-800 text-gray-600 dark:text-gray-300 border-gray-200 dark:border-gray-700';
  }
}

export function VideoAnalysisProgress({ job }: VideoAnalysisProgressProps) {
  const activeStageIndex = job.stage
    ? PROCESSING_STAGES.findIndex((stage) => stage.id === job.stage)
    : -1;

  const isActiveRun = job.status === 'uploading' || job.status === 'processing';
  const elapsedSeconds = (job.elapsedMs / 1000).toFixed(1);

  return (
    <Card className={`${vigilClasses.card} border`}>
      <CardHeader className="pb-3">
        <div className="flex flex-wrap items-center justify-between gap-2">
          <CardTitle className={`text-base font-semibold ${vigilClasses.textPrimary}`}>
            Analysis Progress
          </CardTitle>
          <Badge variant="outline" className={statusBadgeStyle(job.status)}>
            {formatAnalysisStatusLabel(job.status)}
          </Badge>
        </div>
      </CardHeader>

      <CardContent className="space-y-4">
        <div className="grid grid-cols-1 gap-3 sm:grid-cols-2">
          <div className="space-y-1.5">
            <div className="flex items-center justify-between text-xs">
              <span className={vigilClasses.textSecondary}>Upload progress</span>
              <span className={`font-mono ${vigilClasses.textPrimary}`}>{job.uploadProgress}%</span>
            </div>
            <Progress value={job.uploadProgress} />
          </div>

          <div className="space-y-1.5">
            <div className="flex items-center justify-between text-xs">
              <span className={vigilClasses.textSecondary}>Processing progress</span>
              <span className={`font-mono ${vigilClasses.textPrimary}`}>{job.processingProgress}%</span>
            </div>
            <Progress value={job.processingProgress} />
          </div>
        </div>

        <div className="flex flex-wrap items-center justify-between gap-2 rounded-md border border-gray-200 bg-gray-50 px-3 py-2 text-xs dark:border-gray-800 dark:bg-black/25">
          <span className={vigilClasses.textSecondary}>
            Current stage:{' '}
            <strong className={vigilClasses.textPrimary}>
              {activeStageIndex >= 0
                ? PROCESSING_STAGES[activeStageIndex].label
                : 'Awaiting user action'}
            </strong>
          </span>
          <span className={`flex items-center gap-1 font-mono ${vigilClasses.textMuted}`}>
            <Clock className="h-3.5 w-3.5" />
            Elapsed: {elapsedSeconds}s
          </span>
        </div>

        <div className="grid grid-cols-1 gap-1.5 sm:grid-cols-2">
          {PROCESSING_STAGES.map((stage, index) => {
            const isCompleted =
              job.status === 'completed' ||
              (activeStageIndex > index) ||
              (stage.id === 'validation' && job.status === 'ready_for_analysis' && job.backendPendingNotice !== null);
            const isCurrent = isActiveRun && activeStageIndex === index;

            return (
              <div
                key={stage.id}
                className={`flex items-center gap-2 rounded border px-2.5 py-1.5 text-xs ${
                  isCurrent
                    ? 'border-blue-400 bg-blue-50/70 dark:border-cyan-500 dark:bg-cyan-950/30'
                    : 'border-gray-200 bg-white dark:border-gray-800 dark:bg-black/20'
                }`}
              >
                {isCompleted ? (
                  <CheckCircle2 className="h-3.5 w-3.5 shrink-0 text-emerald-500" />
                ) : isCurrent ? (
                  <Loader2 className="h-3.5 w-3.5 shrink-0 animate-spin text-blue-500 dark:text-cyan-400" />
                ) : (
                  <Circle className="h-3.5 w-3.5 shrink-0 text-gray-400" />
                )}
                <span className={isCompleted || isCurrent ? vigilClasses.textPrimary : vigilClasses.textMuted}>
                  {stage.label}
                </span>
              </div>
            );
          })}
        </div>

        {job.backendPendingNotice && (
          <div className="flex items-start gap-2 rounded-md border border-blue-200 bg-blue-50 p-3 text-xs text-blue-800 dark:border-cyan-800/70 dark:bg-cyan-950/30 dark:text-cyan-200">
            <Info className="mt-0.5 h-4 w-4 shrink-0" />
            <div>
              <p className="font-semibold">Backend Integration Required</p>
              <p className="mt-0.5 leading-relaxed">{job.backendPendingNotice}</p>
            </div>
          </div>
        )}

        {job.errorMessage && (
          <div
            role="alert"
            className="flex items-start gap-2 rounded-md border border-red-300 bg-red-50 p-3 text-xs text-red-700 dark:border-red-800 dark:bg-red-950/30 dark:text-red-300"
          >
            <AlertCircle className="mt-0.5 h-4 w-4 shrink-0" />
            <span>{job.errorMessage}</span>
          </div>
        )}
      </CardContent>
    </Card>
  );
}
