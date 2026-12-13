export type SupportedVideoFormat = 'MP4' | 'AVI' | 'MOV' | 'MKV';

export type AnalysisStatus =
  | 'no_video_selected'
  | 'video_selected'
  | 'ready_for_analysis'
  | 'uploading'
  | 'processing'
  | 'completed'
  | 'failed';

export type ProcessingStage =
  | 'validation'
  | 'upload'
  | 'preprocessing'
  | 'frame_extraction'
  | 'model_inference'
  | 'result_generation';

export type VideoAnalysisClassification =
  | 'violence_detected'
  | 'no_violence_detected'
  | 'requires_review'
  | 'analysis_failed';

export type VideoSegmentReviewStatus =
  | 'pending_review'
  | 'confirmed'
  | 'rejected'
  | 'needs_investigation';

export interface VideoMetadata {
  durationSeconds: number | null;
  width: number | null;
  height: number | null;
  browserPreviewSupported: boolean;
}

export interface UploadedVideo {
  id: string;
  file: File;
  filename: string;
  sizeBytes: number;
  mimeType: string;
  format: SupportedVideoFormat;
  objectUrl: string;
  metadata: VideoMetadata;
}

export interface VideoSegment {
  id: string;
  startTime: number;
  endTime: number;
  prediction: string;
  confidence: number;
  reviewStatus: VideoSegmentReviewStatus;
}

export interface IncidentReview {
  id: string;
  segmentId: string;
  timestampSeconds: number;
  prediction: string;
  confidence: number;
  reviewStatus: VideoSegmentReviewStatus;
  comments: string;
  eligibleForDispatch: boolean;
  updatedAt: string | null;
}

export interface ViolenceModelSpec {
  checkpointPath: string;
  architecture: string;
  configPath: string;
  inputFrames: number;
  inputResolution: string;
  balancedThreshold: number;
  computeDeviceDefault: string;
}

export interface VideoAnalysisResult {
  jobId: string;
  classification: VideoAnalysisClassification;
  violenceProbability: number;
  modelThreshold: number;
  flaggedSegmentCount: number;
  totalDurationSeconds: number | null;
  processingTimeMs: number | null;
  completedAt: string;
  segments: VideoSegment[];
  isMockData?: boolean;
}

export interface VideoAnalysisJob {
  jobId: string;
  status: AnalysisStatus;
  stage: ProcessingStage | null;
  uploadProgress: number;
  processingProgress: number;
  elapsedMs: number;
  errorMessage: string | null;
  backendPendingNotice: string | null;
  result: VideoAnalysisResult | null;
}
