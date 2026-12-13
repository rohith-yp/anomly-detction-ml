import { fireEvent, render, screen, waitFor } from '@testing-library/react';
import { beforeEach, afterEach, describe, expect, it, vi } from 'vitest';

import { VideoAnalysisPage } from './VideoAnalysisPage';
import { VideoSegmentTimeline } from './VideoSegmentTimeline';
import { IncidentReviewPanel } from './IncidentReviewPanel';
import { validateVideoFile } from '../../services/videoAnalysisApi';
import type { IncidentReview, VideoSegment } from '../../types/videoAnalysis';

vi.mock('sonner', () => ({
  toast: {
    info: vi.fn(),
    success: vi.fn(),
    error: vi.fn(),
    warning: vi.fn(),
  },
}));

describe('VideoAnalysisPage & modular components', () => {
  const createObjectUrlMock = vi.fn((_blob: Blob) => `blob:mock-${Math.random()}`);
  const revokeObjectUrlMock = vi.fn();

  beforeEach(() => {
    createObjectUrlMock.mockClear();
    revokeObjectUrlMock.mockClear();
    vi.stubGlobal('URL', {
      ...URL,
      createObjectURL: createObjectUrlMock,
      revokeObjectURL: revokeObjectUrlMock,
    });
  });

  afterEach(() => {
    vi.unstubAllGlobals();
  });

  it('renders honest empty states with disabled report exports and no fake model results', () => {
    render(<VideoAnalysisPage />);

    expect(screen.getByRole('heading', { name: 'Video Analysis' })).toBeInTheDocument();
    expect(screen.getByText(/No analysis results available yet/i)).toBeInTheDocument();
    expect(screen.getByText(/No detected segments available/i)).toBeInTheDocument();
    expect(screen.getByText(/No candidate incidents queued for review/i)).toBeInTheDocument();

    expect(screen.getByRole('button', { name: /ANALYZE VIDEO/i })).toBeDisabled();
    expect(screen.getByRole('button', { name: /View Analysis Report/i })).toBeDisabled();
    expect(screen.getByRole('button', { name: /Export PDF/i })).toBeDisabled();
    expect(screen.getByRole('button', { name: /Export CSV/i })).toBeDisabled();
    expect(screen.getByRole('button', { name: /Export JSON/i })).toBeDisabled();
  });

  it('validates supported formats (MP4/AVI/MOV/MKV) and configurable frontend file size limit', () => {
    const mp4 = new File(['abc'], 'sample.mp4', { type: 'video/mp4' });
    const avi = new File(['abc'], 'sample.avi', { type: 'video/x-msvideo' });
    const mov = new File(['abc'], 'sample.mov', { type: 'video/quicktime' });
    const mkv = new File(['abc'], 'sample.mkv', { type: 'video/x-matroska' });
    const txt = new File(['abc'], 'notes.txt', { type: 'text/plain' });

    expect(validateVideoFile(mp4).valid).toBe(true);
    expect(validateVideoFile(avi).valid).toBe(true);
    expect(validateVideoFile(mov).valid).toBe(true);
    expect(validateVideoFile(mkv).valid).toBe(true);
    expect(validateVideoFile(txt).valid).toBe(false);

    const oversized = { name: 'huge.mp4', size: 200 * 1024 * 1024, type: 'video/mp4' } as File;
    expect(validateVideoFile(oversized, 100).valid).toBe(false);
  });

  it('handles video selection, preview, replacement, object URL cleanup, and explicit analyze initiation', async () => {
    const { unmount } = render(<VideoAnalysisPage />);

    const fileInput = screen.getByLabelText('Select surveillance video file') as HTMLInputElement;
    const firstFile = new File(['video-bytes-1'], 'gate_clip.mp4', { type: 'video/mp4' });

    fireEvent.change(fileInput, { target: { files: [firstFile] } });

    expect(screen.getAllByText('gate_clip.mp4').length).toBeGreaterThan(0);
    expect(createObjectUrlMock).toHaveBeenCalledTimes(1);
    expect(screen.getByText(/Status: Ready for analysis/i)).toBeInTheDocument();
    // Must not auto-trigger backend analysis on selection
    expect(screen.queryByText(/Backend Integration Required/i)).not.toBeInTheDocument();

    // Explicit click on ANALYZE VIDEO triggers isolated service without fabricating results
    fireEvent.click(screen.getByRole('button', { name: /ANALYZE VIDEO/i }));
    await waitFor(() => {
      expect(screen.getByText(/Backend Integration Required/i)).toBeInTheDocument();
    });
    expect(screen.getByText(/No analysis results available yet/i)).toBeInTheDocument();

    // Replace video and verify previous object URL is revoked
    const secondFile = new File(['video-bytes-2'], 'lobby_clip.mov', { type: 'video/quicktime' });
    fireEvent.change(fileInput, { target: { files: [secondFile] } });
    expect(revokeObjectUrlMock).toHaveBeenCalledTimes(1);
    expect(createObjectUrlMock).toHaveBeenCalledTimes(2);
    expect(screen.getAllByText('lobby_clip.mov').length).toBeGreaterThan(0);

    unmount();
    expect(revokeObjectUrlMock).toHaveBeenCalledTimes(2);
  });

  it('supports segment timeline seek and human-in-the-loop review without triggering dispatch', () => {
    const onSelectSegment = vi.fn();
    const segments: VideoSegment[] = [
      {
        id: 'seg-1',
        startTime: 12,
        endTime: 18,
        prediction: 'Violence candidate',
        confidence: 0.72,
        reviewStatus: 'pending_review',
      },
    ];

    render(
      <VideoSegmentTimeline
        segments={segments}
        selectedSegmentId={null}
        canSeekPreview={true}
        onSelectSegment={onSelectSegment}
      />,
    );

    fireEvent.click(screen.getByText('Violence candidate'));
    expect(onSelectSegment).toHaveBeenCalledWith(segments[0]);

    const onDecisionChange = vi.fn();
    const onCommentChange = vi.fn();
    const reviews: IncidentReview[] = [
      {
        id: 'rev-1',
        segmentId: 'seg-1',
        timestampSeconds: 12,
        prediction: 'Violence candidate',
        confidence: 0.72,
        reviewStatus: 'pending_review',
        comments: '',
        eligibleForDispatch: false,
        updatedAt: null,
      },
    ];

    render(
      <IncidentReviewPanel
        reviews={reviews}
        onDecisionChange={onDecisionChange}
        onCommentChange={onCommentChange}
      />,
    );

    fireEvent.click(screen.getByRole('button', { name: /Approve \/ Confirm/i }));
    expect(onDecisionChange).toHaveBeenCalledWith('rev-1', 'confirmed');
    expect(screen.getByRole('button', { name: /Authorize Dispatch/i })).toBeDisabled();
  });
});
