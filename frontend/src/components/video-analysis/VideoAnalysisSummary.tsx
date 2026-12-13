import { AlertTriangle, Cpu, Info } from 'lucide-react';

import { Card, CardContent, CardHeader, CardTitle } from '../ui/card';
import { Badge } from '../ui/badge';
import { vigilClasses } from '../vigil-theme';
import {
  VIGIL_VIOLENCE_MODEL_SPEC,
  formatTimestampSeconds,
} from '../../services/videoAnalysisApi';
import type {
  VideoAnalysisClassification,
  VideoAnalysisResult,
} from '../../types/videoAnalysis';

interface VideoAnalysisSummaryProps {
  result: VideoAnalysisResult | null;
}

function classificationLabel(classification: VideoAnalysisClassification): string {
  switch (classification) {
    case 'violence_detected':
      return 'Violence detected';
    case 'no_violence_detected':
      return 'No violence detected';
    case 'requires_review':
      return 'Requires review';
    case 'analysis_failed':
      return 'Analysis failed';
  }
}

function classificationBadgeClass(classification: VideoAnalysisClassification): string {
  switch (classification) {
    case 'violence_detected':
      return vigilClasses.badgeDanger;
    case 'no_violence_detected':
      return vigilClasses.badgeSuccess;
    case 'requires_review':
      return vigilClasses.badgeWarning;
    case 'analysis_failed':
      return vigilClasses.badgeDanger;
  }
}

export function VideoAnalysisSummary({ result }: VideoAnalysisSummaryProps) {
  return (
    <Card className={`${vigilClasses.card} border`}>
      <CardHeader className="pb-3">
        <div className="flex flex-wrap items-center justify-between gap-2">
          <CardTitle className={`text-base font-semibold ${vigilClasses.textPrimary}`}>
            Analysis Results
          </CardTitle>
          {result?.isMockData && (
            <Badge variant="outline" className={vigilClasses.badgeWarning}>
              Development Mock Data
            </Badge>
          )}
        </div>
      </CardHeader>

      <CardContent className="space-y-4">
        {!result ? (
          <div className="rounded-md border border-dashed border-gray-300 bg-gray-50 p-4 text-xs dark:border-gray-700 dark:bg-black/25">
            <div className="flex items-start gap-2">
              <Info className="mt-0.5 h-4 w-4 shrink-0 text-blue-500 dark:text-cyan-400" />
              <div className="space-y-1">
                <p className={`font-semibold ${vigilClasses.textPrimary}`}>
                  No analysis results available yet
                </p>
                <p className={vigilClasses.textSecondary}>
                  Analysis results will appear here after backend integration with the Python{' '}
                  <code className="font-mono">{VIGIL_VIOLENCE_MODEL_SPEC.checkpointPath}</code>{' '}
                  service is completed.
                </p>
              </div>
            </div>
          </div>
        ) : (
          <>
            <div className="flex flex-wrap items-center justify-between gap-2 rounded-md border border-gray-200 bg-gray-50 p-3 dark:border-gray-800 dark:bg-black/25">
              <div>
                <div className={`text-xs ${vigilClasses.textMuted}`}>Overall Classification</div>
                <div className="mt-1">
                  <Badge variant="outline" className={classificationBadgeClass(result.classification)}>
                    {classificationLabel(result.classification)}
                  </Badge>
                </div>
              </div>
              <div className="text-right">
                <div className={`text-xs ${vigilClasses.textMuted}`}>Violence Probability Score</div>
                <div className={`font-mono text-lg font-bold ${vigilClasses.textPrimary}`}>
                  {(result.violenceProbability * 100).toFixed(1)}%
                </div>
              </div>
            </div>

            <div className="grid grid-cols-2 gap-2 text-xs sm:grid-cols-3">
              <div className="rounded border border-gray-200 bg-white p-2.5 dark:border-gray-800 dark:bg-black/20">
                <div className={vigilClasses.textMuted}>Model Threshold</div>
                <div className={`mt-0.5 font-mono font-semibold ${vigilClasses.textPrimary}`}>
                  {result.modelThreshold.toFixed(2)}
                </div>
              </div>
              <div className="rounded border border-gray-200 bg-white p-2.5 dark:border-gray-800 dark:bg-black/20">
                <div className={vigilClasses.textMuted}>Flagged Segments</div>
                <div className={`mt-0.5 font-mono font-semibold ${vigilClasses.textPrimary}`}>
                  {result.flaggedSegmentCount}
                </div>
              </div>
              <div className="rounded border border-gray-200 bg-white p-2.5 dark:border-gray-800 dark:bg-black/20">
                <div className={vigilClasses.textMuted}>Video Duration</div>
                <div className={`mt-0.5 font-mono font-semibold ${vigilClasses.textPrimary}`}>
                  {formatTimestampSeconds(result.totalDurationSeconds)}
                </div>
              </div>
              <div className="rounded border border-gray-200 bg-white p-2.5 dark:border-gray-800 dark:bg-black/20">
                <div className={vigilClasses.textMuted}>Processing Time</div>
                <div className={`mt-0.5 font-mono font-semibold ${vigilClasses.textPrimary}`}>
                  {result.processingTimeMs !== null ? `${(result.processingTimeMs / 1000).toFixed(2)}s` : '--'}
                </div>
              </div>
              <div className="col-span-2 rounded border border-gray-200 bg-white p-2.5 dark:border-gray-800 dark:bg-black/20">
                <div className={vigilClasses.textMuted}>Completed At</div>
                <div className={`mt-0.5 font-mono font-semibold ${vigilClasses.textPrimary}`}>
                  {new Date(result.completedAt).toLocaleString()}
                </div>
              </div>
            </div>
          </>
        )}

        {/* Model Configuration Reference & Uncertainty Disclaimer */}
        <div className="rounded-md border border-gray-200 bg-gray-50/70 p-3 text-xs dark:border-gray-800 dark:bg-black/20">
          <div className={`flex items-center gap-1.5 font-semibold ${vigilClasses.textPrimary}`}>
            <Cpu className="h-3.5 w-3.5 text-blue-500 dark:text-cyan-400" />
            Target Backend Model Configuration
          </div>
          <div className={`mt-1.5 grid grid-cols-2 gap-x-4 gap-y-1 sm:grid-cols-3 ${vigilClasses.textSecondary}`}>
            <span>Architecture: {VIGIL_VIOLENCE_MODEL_SPEC.architecture}</span>
            <span>Input frames: {VIGIL_VIOLENCE_MODEL_SPEC.inputFrames}</span>
            <span>Resolution: {VIGIL_VIOLENCE_MODEL_SPEC.inputResolution}</span>
            <span>Balanced threshold: {VIGIL_VIOLENCE_MODEL_SPEC.balancedThreshold}</span>
            <span>Default device: {VIGIL_VIOLENCE_MODEL_SPEC.computeDeviceDefault}</span>
            <span className="truncate font-mono" title={VIGIL_VIOLENCE_MODEL_SPEC.checkpointPath}>
              {VIGIL_VIOLENCE_MODEL_SPEC.checkpointPath}
            </span>
          </div>
          <div className={`mt-2 flex items-start gap-1.5 border-t border-gray-200 pt-2 text-[11px] dark:border-gray-800 ${vigilClasses.textMuted}`}>
            <AlertTriangle className="mt-0.5 h-3.5 w-3.5 shrink-0 text-amber-500" />
            <span>
              A model confidence score is not proof of a real-world incident and the detector is not 100% accurate. Human administrator review is required before any operational action.
            </span>
          </div>
        </div>
      </CardContent>
    </Card>
  );
}
