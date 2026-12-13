import { apiFetch } from '../utils/api';
import type {
  SupportedVideoFormat,
  UploadedVideo,
  VideoAnalysisJob,
  VideoAnalysisResult,
  ViolenceModelSpec,
} from '../types/videoAnalysis';

export const DEFAULT_MAX_FRONTEND_FILE_SIZE_MB = 500;

export const SUPPORTED_VIDEO_FORMATS: readonly SupportedVideoFormat[] = [
  'MP4',
  'AVI',
  'MOV',
  'MKV',
] as const;

const EXTENSION_TO_FORMAT: Record<string, SupportedVideoFormat> = {
  '.mp4': 'MP4',
  '.avi': 'AVI',
  '.mov': 'MOV',
  '.mkv': 'MKV',
};

const FORMAT_MIME_CANDIDATES: Record<SupportedVideoFormat, string[]> = {
  MP4: ['video/mp4; codecs="avc1.42E01E, mp4a.40.2"', 'video/mp4'],
  MOV: ['video/quicktime', 'video/mp4'],
  AVI: ['video/x-msvideo', 'video/avi'],
  MKV: ['video/x-matroska', 'video/webm'],
};

/**
 * Target model specification matching backend/models/Violence_config.json.
 * Kept as declarative metadata only — no inference runs in the browser.
 */
export const VIGIL_VIOLENCE_MODEL_SPEC: ViolenceModelSpec = {
  checkpointPath: 'backend/models/Violence.pt',
  architecture: 'MobileNetV2_BiLSTM_Attn',
  configPath: 'backend/models/Violence_config.json',
  inputFrames: 16,
  inputResolution: '224 x 224',
  balancedThreshold: 0.44,
  computeDeviceDefault: 'CPU',
};

// Future backend endpoints (to be connected in the backend integration phase).
const VIDEO_ANALYSIS_ENDPOINTS = {
  submitJob: '/api/video-analysis/jobs',
  jobStatus: (jobId: string) => `/api/video-analysis/jobs/${encodeURIComponent(jobId)}`,
  exportReport: (jobId: string, format: 'pdf' | 'csv' | 'json') =>
    `/api/video-analysis/jobs/${encodeURIComponent(jobId)}/export?format=${format}`,
} as const;

/**
 * Frontend-only toggle indicating whether the dedicated Violence.pt upload
 * analysis backend routes have been implemented. Remains false until the
 * backend phase is completed.
 */
export const VIDEO_ANALYSIS_BACKEND_INTEGRATED = false;

export interface VideoValidationResult {
  valid: boolean;
  format?: SupportedVideoFormat;
  error?: string;
}

export function extractVideoExtension(filename: string): string {
  const dotIndex = filename.lastIndexOf('.');
  if (dotIndex < 0) return '';
  return filename.slice(dotIndex).toLowerCase();
}

export function probeBrowserPlaybackSupport(
  format: SupportedVideoFormat,
  fileMimeType?: string,
): boolean {
  if (typeof document === 'undefined') return format === 'MP4';
  try {
    const probeVideo = document.createElement('video');
    if (typeof probeVideo.canPlayType !== 'function') {
      return format === 'MP4';
    }
    const candidates = [
      ...(fileMimeType ? [fileMimeType] : []),
      ...FORMAT_MIME_CANDIDATES[format],
    ];
    return candidates.some((mime) => {
      const support = probeVideo.canPlayType(mime);
      return support === 'probably' || support === 'maybe';
    });
  } catch {
    return format === 'MP4';
  }
}

export function validateVideoFile(
  file: File,
  maxSizeMb: number = DEFAULT_MAX_FRONTEND_FILE_SIZE_MB,
): VideoValidationResult {
  const ext = extractVideoExtension(file.name);
  const format = EXTENSION_TO_FORMAT[ext];
  if (!format) {
    return {
      valid: false,
      error: `Unsupported video format (${ext || 'unknown'}). Supported formats: ${SUPPORTED_VIDEO_FORMATS.join(', ')}.`,
    };
  }

  if (file.size <= 0) {
    return {
      valid: false,
      error: 'The selected file is empty (0 bytes).',
    };
  }

  const maxBytes = Math.max(1, maxSizeMb) * 1024 * 1024;
  if (file.size > maxBytes) {
    return {
      valid: false,
      error: `File exceeds the configurable frontend limit of ${maxSizeMb} MB.`,
    };
  }

  return { valid: true, format };
}

export function createUploadedVideoRecord(
  file: File,
  format: SupportedVideoFormat,
): UploadedVideo {
  const objectUrl = URL.createObjectURL(file);
  const browserPreviewSupported = probeBrowserPlaybackSupport(format, file.type);

  return {
    id: `upload-${Date.now()}-${Math.random().toString(36).slice(2, 8)}`,
    file,
    filename: file.name,
    sizeBytes: file.size,
    mimeType: file.type || 'application/octet-stream',
    format,
    objectUrl,
    metadata: {
      durationSeconds: null,
      width: null,
      height: null,
      browserPreviewSupported,
    },
  };
}

export function revokeUploadedVideoUrl(video: UploadedVideo | null | undefined): void {
  if (!video?.objectUrl) return;
  try {
    URL.revokeObjectURL(video.objectUrl);
  } catch {
    // Ignore invalid/already-revoked object URLs.
  }
}

export function formatFileSize(bytes: number): string {
  if (!Number.isFinite(bytes) || bytes <= 0) return '0 B';
  const units = ['B', 'KB', 'MB', 'GB'];
  const idx = Math.min(units.length - 1, Math.floor(Math.log(bytes) / Math.log(1024)));
  const value = bytes / Math.pow(1024, idx);
  return `${value >= 10 || idx === 0 ? value.toFixed(0) : value.toFixed(1)} ${units[idx]}`;
}

export function formatTimestampSeconds(seconds: number | null | undefined): string {
  if (seconds === null || seconds === undefined || !Number.isFinite(seconds) || seconds < 0) {
    return '--:--';
  }
  const total = Math.floor(seconds);
  const hrs = Math.floor(total / 3600);
  const mins = Math.floor((total % 3600) / 60);
  const secs = total % 60;
  if (hrs > 0) {
    return `${hrs}:${String(mins).padStart(2, '0')}:${String(secs).padStart(2, '0')}`;
  }
  return `${String(mins).padStart(2, '0')}:${String(secs).padStart(2, '0')}`;
}

export interface SubmitVideoAnalysisResponse {
  integrated: boolean;
  job: VideoAnalysisJob;
}

/**
 * Isolated API client abstraction for the future Python Violence.pt backend.
 * When VIDEO_ANALYSIS_BACKEND_INTEGRATED is false, returns an honest
 * awaiting-backend response without generating fake predictions.
 */
export async function submitVideoForAnalysis(
  video: UploadedVideo,
  signal?: AbortSignal,
): Promise<SubmitVideoAnalysisResponse> {
  const jobId = `job-${Date.now()}`;

  if (!VIDEO_ANALYSIS_BACKEND_INTEGRATED) {
    return {
      integrated: false,
      job: {
        jobId,
        status: 'ready_for_analysis',
        stage: 'validation',
        uploadProgress: 0,
        processingProgress: 0,
        elapsedMs: 0,
        errorMessage: null,
        backendPendingNotice:
          `Frontend validation complete for "${video.filename}". ` +
          `Backend endpoint (${VIDEO_ANALYSIS_ENDPOINTS.submitJob}) is not integrated in this frontend-only phase; ` +
          `no model inference was executed and no predictions were generated.`,
        result: null,
      },
    };
  }

  const formData = new FormData();
  formData.append('file', video.file, video.filename);

  const response = await apiFetch(VIDEO_ANALYSIS_ENDPOINTS.submitJob, {
    method: 'POST',
    body: formData,
    signal,
  });

  if (!response.ok) {
    let message = `Video analysis submission failed (HTTP ${response.status}).`;
    try {
      const payload = await response.json();
      if (typeof payload?.message === 'string' && payload.message.trim()) {
        message = payload.message.trim();
      }
    } catch {
      // Keep default HTTP message
    }
    throw new Error(message);
  }

  const data = (await response.json()) as {
    job_id?: string;
    result?: VideoAnalysisResult;
  };

  return {
    integrated: true,
    job: {
      jobId: data.job_id || jobId,
      status: data.result ? 'completed' : 'processing',
      stage: data.result ? 'result_generation' : 'upload',
      uploadProgress: 100,
      processingProgress: data.result ? 100 : 0,
      elapsedMs: data.result?.processingTimeMs || 0,
      errorMessage: null,
      backendPendingNotice: null,
      result: data.result || null,
    },
  };
}

export function getVideoAnalysisEndpointContract() {
  return {
    ...VIDEO_ANALYSIS_ENDPOINTS,
    integrated: VIDEO_ANALYSIS_BACKEND_INTEGRATED,
    modelSpec: VIGIL_VIOLENCE_MODEL_SPEC,
  };
}
