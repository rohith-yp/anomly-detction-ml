import { Clock, Play } from 'lucide-react';

import { Card, CardContent, CardDescription, CardHeader, CardTitle } from '../ui/card';
import { Badge } from '../ui/badge';
import { Button } from '../ui/button';
import {
  Table,
  TableBody,
  TableCell,
  TableHead,
  TableHeader,
  TableRow,
} from '../ui/table';
import { vigilClasses } from '../vigil-theme';
import { formatTimestampSeconds } from '../../services/videoAnalysisApi';
import type { VideoSegment, VideoSegmentReviewStatus } from '../../types/videoAnalysis';

interface VideoSegmentTimelineProps {
  segments: VideoSegment[];
  selectedSegmentId: string | null;
  canSeekPreview: boolean;
  onSelectSegment: (segment: VideoSegment) => void;
}

export function reviewStatusLabel(status: VideoSegmentReviewStatus): string {
  switch (status) {
    case 'pending_review':
      return 'Pending review';
    case 'confirmed':
      return 'Confirmed';
    case 'rejected':
      return 'Rejected';
    case 'needs_investigation':
      return 'Needs further investigation';
  }
}

export function reviewStatusBadgeClass(status: VideoSegmentReviewStatus): string {
  switch (status) {
    case 'confirmed':
      return vigilClasses.badgeSuccess;
    case 'rejected':
      return vigilClasses.badgeDanger;
    case 'needs_investigation':
      return vigilClasses.badgeWarning;
    default:
      return vigilClasses.badgeInfo;
  }
}

export function VideoSegmentTimeline({
  segments,
  selectedSegmentId,
  canSeekPreview,
  onSelectSegment,
}: VideoSegmentTimelineProps) {
  return (
    <Card className={`${vigilClasses.card} border`}>
      <CardHeader className="pb-3">
        <div className="flex flex-wrap items-center justify-between gap-2">
          <div>
            <CardTitle className={`text-base font-semibold ${vigilClasses.textPrimary}`}>
              Detected Segment Timeline
            </CardTitle>
            <CardDescription className="text-xs">
              Select any detected segment to seek the video player to that timestamp for verification.
            </CardDescription>
          </div>
          <Badge variant="outline" className="font-mono text-xs">
            {segments.length} segments
          </Badge>
        </div>
      </CardHeader>

      <CardContent>
        {segments.length === 0 ? (
          <div className="flex flex-col items-center justify-center rounded-md border border-dashed border-gray-300 bg-gray-50 p-6 text-center text-xs dark:border-gray-700 dark:bg-black/25">
            <Clock className="mb-2 h-6 w-6 text-gray-400" />
            <p className={`font-medium ${vigilClasses.textSecondary}`}>
              No detected segments available
            </p>
            <p className={`mt-1 max-w-md ${vigilClasses.textMuted}`}>
              Segment-level timestamps, predictions, and confidence scores will populate here once backend model inference returns results.
            </p>
          </div>
        ) : (
          <div className="overflow-x-auto rounded-md border border-gray-200 dark:border-gray-800">
            <Table>
              <TableHeader>
                <TableRow>
                  <TableHead className="text-xs">Start</TableHead>
                  <TableHead className="text-xs">End</TableHead>
                  <TableHead className="text-xs">Prediction</TableHead>
                  <TableHead className="text-xs">Confidence</TableHead>
                  <TableHead className="text-xs">Review Status</TableHead>
                  <TableHead className="text-right text-xs">Seek</TableHead>
                </TableRow>
              </TableHeader>
              <TableBody>
                {segments.map((segment) => {
                  const isSelected = segment.id === selectedSegmentId;
                  return (
                    <TableRow
                      key={segment.id}
                      onClick={() => onSelectSegment(segment)}
                      className={`cursor-pointer ${
                        isSelected ? 'bg-blue-50/70 dark:bg-cyan-950/30' : ''
                      }`}
                    >
                      <TableCell className="font-mono text-xs">
                        {formatTimestampSeconds(segment.startTime)}
                      </TableCell>
                      <TableCell className="font-mono text-xs">
                        {formatTimestampSeconds(segment.endTime)}
                      </TableCell>
                      <TableCell className="text-xs font-medium">
                        {segment.prediction}
                      </TableCell>
                      <TableCell className="font-mono text-xs">
                        {(segment.confidence * 100).toFixed(1)}%
                      </TableCell>
                      <TableCell>
                        <Badge
                          variant="outline"
                          className={`text-[11px] ${reviewStatusBadgeClass(segment.reviewStatus)}`}
                        >
                          {reviewStatusLabel(segment.reviewStatus)}
                        </Badge>
                      </TableCell>
                      <TableCell className="text-right">
                        <Button
                          type="button"
                          size="sm"
                          variant="ghost"
                          disabled={!canSeekPreview}
                          onClick={(event) => {
                            event.stopPropagation();
                            onSelectSegment(segment);
                          }}
                          title={
                            canSeekPreview
                              ? `Jump to ${formatTimestampSeconds(segment.startTime)}`
                              : 'Video preview unavailable for this format'
                          }
                        >
                          <Play className="h-3.5 w-3.5" />
                        </Button>
                      </TableCell>
                    </TableRow>
                  );
                })}
              </TableBody>
            </Table>
          </div>
        )}
      </CardContent>
    </Card>
  );
}
