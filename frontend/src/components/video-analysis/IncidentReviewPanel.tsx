import { Check, HelpCircle, ShieldCheck, ShieldOff, X } from 'lucide-react';

import { Card, CardContent, CardDescription, CardHeader, CardTitle } from '../ui/card';
import { Badge } from '../ui/badge';
import { Button } from '../ui/button';
import { Textarea } from '../ui/textarea';
import { Label } from '../ui/label';
import { vigilClasses } from '../vigil-theme';
import { formatTimestampSeconds } from '../../services/videoAnalysisApi';
import { reviewStatusBadgeClass, reviewStatusLabel } from './VideoSegmentTimeline';
import type { IncidentReview, VideoSegmentReviewStatus } from '../../types/videoAnalysis';

interface IncidentReviewPanelProps {
  reviews: IncidentReview[];
  onDecisionChange: (reviewId: string, status: VideoSegmentReviewStatus) => void;
  onCommentChange: (reviewId: string, comment: string) => void;
  onJumpToTimestamp?: (seconds: number) => void;
}

export function IncidentReviewPanel({
  reviews,
  onDecisionChange,
  onCommentChange,
  onJumpToTimestamp,
}: IncidentReviewPanelProps) {
  return (
    <Card className={`${vigilClasses.card} border`}>
      <CardHeader className="pb-3">
        <CardTitle className={`text-base font-semibold ${vigilClasses.textPrimary}`}>
          Incident Review &amp; Human Approval
        </CardTitle>
        <CardDescription className="text-xs">
          Model predictions never trigger dispatch automatically. An administrator must review the footage and approve an incident before dispatch authorization.
        </CardDescription>
      </CardHeader>

      <CardContent className="space-y-4">
        {/* Explicit 3-Stage Separation Banner */}
        <div className="grid grid-cols-1 gap-2 rounded-md border border-gray-200 bg-gray-50 p-3 text-xs dark:border-gray-800 dark:bg-black/25 md:grid-cols-3">
          <div className="rounded border border-gray-200 bg-white p-2.5 dark:border-gray-800 dark:bg-black/30">
            <div className="font-semibold text-blue-600 dark:text-cyan-400">
              1. AI Detection
            </div>
            <p className={`mt-1 text-[11px] ${vigilClasses.textMuted}`}>
              Flags candidate timestamps with probability scores for human review.
            </p>
          </div>
          <div className="rounded border border-gray-200 bg-white p-2.5 dark:border-gray-800 dark:bg-black/30">
            <div className="font-semibold text-amber-600 dark:text-amber-400">
              2. Administrator Approval
            </div>
            <p className={`mt-1 text-[11px] ${vigilClasses.textMuted}`}>
              Admin inspects video evidence and sets Confirmed, Rejected, or Needs Investigation.
            </p>
          </div>
          <div className="rounded border border-gray-200 bg-white p-2.5 dark:border-gray-800 dark:bg-black/30">
            <div className="flex items-center gap-1 font-semibold text-gray-700 dark:text-gray-300">
              <ShieldOff className="h-3.5 w-3.5" />
              3. Officer Dispatch
            </div>
            <p className={`mt-1 text-[11px] ${vigilClasses.textMuted}`}>
              Separate backend-authorized step. Disabled in this frontend-only phase.
            </p>
          </div>
        </div>

        {reviews.length === 0 ? (
          <div className="rounded-md border border-dashed border-gray-300 bg-gray-50 p-5 text-center text-xs dark:border-gray-700 dark:bg-black/25">
            <ShieldCheck className="mx-auto mb-2 h-6 w-6 text-gray-400" />
            <p className={`font-medium ${vigilClasses.textSecondary}`}>
              No candidate incidents queued for review
            </p>
            <p className={`mt-1 ${vigilClasses.textMuted}`}>
              Candidate incidents identified by backend model inference will appear here for administrator confirmation or rejection.
            </p>
          </div>
        ) : (
          <div className="space-y-3">
            {reviews.map((review) => (
              <div
                key={review.id}
                className="space-y-3 rounded-md border border-gray-200 bg-white p-3 dark:border-gray-800 dark:bg-black/20"
              >
                <div className="flex flex-wrap items-center justify-between gap-2">
                  <div className="flex flex-wrap items-center gap-2 text-xs">
                    <button
                      type="button"
                      onClick={() => onJumpToTimestamp?.(review.timestampSeconds)}
                      className="rounded border border-gray-300 px-2 py-0.5 font-mono font-semibold text-blue-600 hover:bg-blue-50 dark:border-gray-700 dark:text-cyan-400 dark:hover:bg-cyan-950/30"
                    >
                      {formatTimestampSeconds(review.timestampSeconds)}
                    </button>
                    <span className={`font-semibold ${vigilClasses.textPrimary}`}>
                      {review.prediction}
                    </span>
                    <span className={`font-mono ${vigilClasses.textMuted}`}>
                      Confidence: {(review.confidence * 100).toFixed(1)}%
                    </span>
                  </div>

                  <Badge
                    variant="outline"
                    className={reviewStatusBadgeClass(review.reviewStatus)}
                  >
                    {reviewStatusLabel(review.reviewStatus)}
                  </Badge>
                </div>

                <div className="space-y-1">
                  <Label htmlFor={`review-comment-${review.id}`} className={`text-xs ${vigilClasses.textSecondary}`}>
                    Administrator Comments
                  </Label>
                  <Textarea
                    id={`review-comment-${review.id}`}
                    value={review.comments}
                    onChange={(event) => onCommentChange(review.id, event.target.value)}
                    placeholder="Record verification notes before approving or rejecting..."
                    rows={2}
                    className="text-xs"
                  />
                </div>

                <div className="flex flex-wrap items-center justify-between gap-2 border-t border-gray-200 pt-2.5 dark:border-gray-800">
                  <div className="flex flex-wrap items-center gap-2">
                    <Button
                      type="button"
                      size="sm"
                      variant={review.reviewStatus === 'confirmed' ? 'default' : 'outline'}
                      onClick={() => onDecisionChange(review.id, 'confirmed')}
                    >
                      <Check className="mr-1 h-3.5 w-3.5" />
                      Approve / Confirm
                    </Button>
                    <Button
                      type="button"
                      size="sm"
                      variant={review.reviewStatus === 'rejected' ? 'destructive' : 'outline'}
                      onClick={() => onDecisionChange(review.id, 'rejected')}
                    >
                      <X className="mr-1 h-3.5 w-3.5" />
                      Reject
                    </Button>
                    <Button
                      type="button"
                      size="sm"
                      variant={review.reviewStatus === 'needs_investigation' ? 'secondary' : 'outline'}
                      onClick={() => onDecisionChange(review.id, 'needs_investigation')}
                    >
                      <HelpCircle className="mr-1 h-3.5 w-3.5" />
                      Needs Investigation
                    </Button>
                  </div>

                  <div className="flex items-center gap-2">
                    <Badge variant="outline" className="text-[11px]">
                      {review.eligibleForDispatch
                        ? 'Approved — Eligible for Separate Dispatch'
                        : 'Not Eligible for Dispatch'}
                    </Badge>
                    <Button
                      type="button"
                      size="sm"
                      variant="outline"
                      disabled
                      title="Officer dispatch requires backend authorization and is disabled in this frontend-only phase."
                    >
                      Authorize Dispatch (Backend Required)
                    </Button>
                  </div>
                </div>
              </div>
            ))}
          </div>
        )}
      </CardContent>
    </Card>
  );
}
