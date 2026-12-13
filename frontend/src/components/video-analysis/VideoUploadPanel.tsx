import { useRef, useState, type ChangeEvent, type DragEvent } from 'react';
import { AlertCircle, FileVideo, RefreshCw, Trash2, Upload } from 'lucide-react';

import { Card, CardContent, CardDescription, CardHeader, CardTitle } from '../ui/card';
import { Button } from '../ui/button';
import { Badge } from '../ui/badge';
import { Label } from '../ui/label';
import { vigilClasses } from '../vigil-theme';
import {
  SUPPORTED_VIDEO_FORMATS,
  formatFileSize,
} from '../../services/videoAnalysisApi';
import type { UploadedVideo } from '../../types/videoAnalysis';

interface VideoUploadPanelProps {
  selectedVideo: UploadedVideo | null;
  maxFileSizeMb: number;
  onMaxFileSizeMbChange: (sizeMb: number) => void;
  validationError: string | null;
  disabled?: boolean;
  onFileSelected: (file: File) => void;
  onRemoveVideo: () => void;
}

const SIZE_LIMIT_OPTIONS_MB = [100, 250, 500, 1000] as const;

export function VideoUploadPanel({
  selectedVideo,
  maxFileSizeMb,
  onMaxFileSizeMbChange,
  validationError,
  disabled = false,
  onFileSelected,
  onRemoveVideo,
}: VideoUploadPanelProps) {
  const inputRef = useRef<HTMLInputElement | null>(null);
  const [isDragging, setIsDragging] = useState(false);

  const handleBrowseClick = () => {
    if (disabled) return;
    inputRef.current?.click();
  };

  const handleInputChange = (event: ChangeEvent<HTMLInputElement>) => {
    const file = event.target.files?.[0];
    event.target.value = '';
    if (file) {
      onFileSelected(file);
    }
  };

  const handleDragOver = (event: DragEvent<HTMLDivElement>) => {
    event.preventDefault();
    if (!disabled) {
      setIsDragging(true);
    }
  };

  const handleDragLeave = (event: DragEvent<HTMLDivElement>) => {
    event.preventDefault();
    setIsDragging(false);
  };

  const handleDrop = (event: DragEvent<HTMLDivElement>) => {
    event.preventDefault();
    setIsDragging(false);
    if (disabled) return;
    const file = event.dataTransfer.files?.[0];
    if (file) {
      onFileSelected(file);
    }
  };

  return (
    <Card className={`${vigilClasses.card} border`}>
      <CardHeader className="pb-3">
        <div className="flex flex-wrap items-start justify-between gap-2">
          <div>
            <CardTitle className={`text-base font-semibold ${vigilClasses.textPrimary}`}>
              Upload Surveillance Footage
            </CardTitle>
            <CardDescription className="text-xs">
              Select a local video file. Files are validated locally and are not uploaded until you start analysis.
            </CardDescription>
          </div>
          <div className="flex items-center gap-2">
            <Label htmlFor="video-max-size-select" className={`text-xs ${vigilClasses.textMuted}`}>
              Frontend limit:
            </Label>
            <select
              id="video-max-size-select"
              value={maxFileSizeMb}
              disabled={disabled}
              onChange={(event) => onMaxFileSizeMbChange(Number(event.target.value))}
              className={`h-7 rounded border px-2 text-xs ${vigilClasses.input}`}
            >
              {SIZE_LIMIT_OPTIONS_MB.map((limit) => (
                <option key={limit} value={limit}>
                  {limit} MB
                </option>
              ))}
            </select>
          </div>
        </div>
      </CardHeader>

      <CardContent className="space-y-3">
        <input
          ref={inputRef}
          type="file"
          accept=".mp4,.avi,.mov,.mkv,video/mp4,video/x-msvideo,video/quicktime,video/x-matroska"
          onChange={handleInputChange}
          className="hidden"
          aria-label="Select surveillance video file"
        />

        <div
          role="button"
          tabIndex={disabled ? -1 : 0}
          onClick={handleBrowseClick}
          onKeyDown={(event) => {
            if ((event.key === 'Enter' || event.key === ' ') && !disabled) {
              event.preventDefault();
              handleBrowseClick();
            }
          }}
          onDragOver={handleDragOver}
          onDragLeave={handleDragLeave}
          onDrop={handleDrop}
          aria-label="Drag and drop video upload area"
          className={`flex flex-col items-center justify-center rounded-lg border-2 border-dashed p-5 text-center transition-colors ${
            disabled
              ? 'cursor-not-allowed opacity-60 border-gray-300 dark:border-gray-700'
              : isDragging
                ? 'cursor-pointer border-blue-500 bg-blue-50/70 dark:border-cyan-400 dark:bg-cyan-950/25'
                : 'cursor-pointer border-gray-300 hover:border-blue-400 hover:bg-gray-50 dark:border-gray-700 dark:hover:border-cyan-500 dark:hover:bg-white/5'
          }`}
        >
          <Upload className="mb-2 h-7 w-7 text-blue-500 dark:text-cyan-400" />
          <p className={`text-sm font-medium ${vigilClasses.textPrimary}`}>
            Drag and drop surveillance video here
          </p>
          <p className={`mt-1 text-xs ${vigilClasses.textMuted}`}>
            Supported formats: {SUPPORTED_VIDEO_FORMATS.join(', ')} • Configurable frontend check: up to {maxFileSizeMb} MB
          </p>
          <p className={`mt-0.5 text-[11px] ${vigilClasses.textMuted}`}>
            Note: Server-side upload limits will be enforced by the backend when integrated.
          </p>
          <Button
            type="button"
            variant="outline"
            size="sm"
            disabled={disabled}
            onClick={(event) => {
              event.stopPropagation();
              handleBrowseClick();
            }}
            className="mt-3"
          >
            Browse Files
          </Button>
        </div>

        {validationError && (
          <div
            role="alert"
            className="flex items-start gap-2 rounded-md border border-red-300 bg-red-50 p-3 text-xs text-red-700 dark:border-red-800 dark:bg-red-950/30 dark:text-red-300"
          >
            <AlertCircle className="mt-0.5 h-4 w-4 shrink-0" />
            <span>{validationError}</span>
          </div>
        )}

        {selectedVideo && (
          <div className="flex flex-wrap items-center justify-between gap-3 rounded-md border border-gray-200 bg-gray-50 p-3 dark:border-gray-800 dark:bg-black/25">
            <div className="flex min-w-0 items-center gap-2.5">
              <FileVideo className="h-5 w-5 shrink-0 text-blue-500 dark:text-cyan-400" />
              <div className="min-w-0">
                <p className={`truncate text-sm font-medium ${vigilClasses.textPrimary}`}>
                  {selectedVideo.filename}
                </p>
                <div className="mt-0.5 flex flex-wrap items-center gap-2 text-xs">
                  <Badge variant="outline" className="px-1.5 py-0 text-[11px]">
                    {selectedVideo.format}
                  </Badge>
                  <span className={vigilClasses.textMuted}>
                    {formatFileSize(selectedVideo.sizeBytes)}
                  </span>
                </div>
              </div>
            </div>

            <div className="flex items-center gap-2">
              <Button
                type="button"
                size="sm"
                variant="outline"
                disabled={disabled}
                onClick={handleBrowseClick}
              >
                <RefreshCw className="mr-1.5 h-3.5 w-3.5" />
                Replace
              </Button>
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
          </div>
        )}
      </CardContent>
    </Card>
  );
}
