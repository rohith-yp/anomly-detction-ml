import jsPDF from 'jspdf';
import autoTable from 'jspdf-autotable';

import { apiFetch } from './api';
import type { CameraTrackingData } from '../providers/VigilRealtimeProvider';

export type GroqSeverity = 'critical' | 'high' | 'medium' | 'low' | 'normal';

export interface GroqCameraInput {
  id: string;
  name: string;
  location: string;
  status: string;
  sourceId?: string | null;
  hasAlert?: boolean;
  alertType?: string;
  confidence?: number;
}

export interface BackendDetectionSignal {
  event: string;
  confidence: number;
  isIncident: boolean;
  peopleCount?: number | null;
  vehicleCount?: number | null;
  model?: string;
  tracking?: CameraTrackingData | null;
}

export interface DispatchedOfficerUnit {
  unitId: string;
  officerName: string;
  role: string;
  distanceKm: number;
  etaMinutes: number;
  status: 'Dispatched' | 'En Route' | 'On Scene';
}

export interface GroqCameraReport {
  id: string;
  cameraId: string;
  cameraName: string;
  location: string;
  timestamp: string;
  model: string;
  incidentDetected: boolean;
  needsAttention: boolean;
  severity: GroqSeverity;
  category: string;
  prediction: string;
  confidencePercent: number;
  title: string;
  summary: string;
  recommendedAction: string;
  recommendedUnits: string;
  dispatchedOfficers: DispatchedOfficerUnit[];
  analyzedFromFrame: boolean;
  snapshotDataUrl?: string;
}

export type GroqReportFormat = 'pdf' | 'csv' | 'json' | 'txt';
export type GroqReportScope = 'all' | 'alerts_only';

export interface GroqReportDownloadOptions {
  title: string;
  cameraFilter: string;
  scope: GroqReportScope;
  format: GroqReportFormat;
}

export const GROQ_DEFAULT_MODEL = 'qwen/qwen3.8-27b';
export const GROQ_TEXT_FALLBACK_MODEL = 'openai/gpt-oss-120b';
export const GROQ_SUPPORTED_MODELS = [
  { id: 'qwen/qwen3.8-27b', label: 'Qwen 3.8 27B (Vision + Video Frames)' },
] as const;

const GROQ_API_KEY_STORAGE = 'vigil_groq_api_key';
const GROQ_MODEL_STORAGE = 'vigil_groq_model';
const GROQ_REPORTS_STORAGE = 'vigil_groq_reports';
const GROQ_CHAT_COMPLETIONS_URL = 'https://api.groq.com/openai/v1/chat/completions';

let visionCooldownUntilMs = 0;

export function getEnvGroqApiKey(): string {
  const envKey = import.meta.env.VITE_GROQ_API_KEY;
  if (typeof envKey !== 'string') return '';
  const trimmed = envKey.trim();
  if (!trimmed || trimmed === 'your_groq_api_key_here' || trimmed.startsWith('replace-')) {
    return '';
  }
  return trimmed;
}

export function getCustomStoredGroqApiKey(): string {
  try {
    const saved = localStorage.getItem(GROQ_API_KEY_STORAGE);
    return saved && saved.trim() ? saved.trim() : '';
  } catch {
    return '';
  }
}

export function getStoredGroqApiKey(): string {
  return getCustomStoredGroqApiKey() || getEnvGroqApiKey();
}

export function isUsingEnvGroqApiKey(): boolean {
  return !getCustomStoredGroqApiKey() && Boolean(getEnvGroqApiKey());
}

export function saveGroqApiKey(apiKey: string): void {
  try {
    const trimmed = apiKey.trim();
    if (trimmed) {
      localStorage.setItem(GROQ_API_KEY_STORAGE, trimmed);
    } else {
      localStorage.removeItem(GROQ_API_KEY_STORAGE);
    }
  } catch {
    // localStorage unavailable
  }
}

export function getStoredGroqModel(): string {
  try {
    const saved = localStorage.getItem(GROQ_MODEL_STORAGE);
    if (saved && GROQ_SUPPORTED_MODELS.some((m) => m.id === saved.trim())) {
      return saved.trim();
    }
  } catch {
    // ignore
  }
  return GROQ_DEFAULT_MODEL;
}

export function saveGroqModel(model: string): void {
  try {
    const valid = GROQ_SUPPORTED_MODELS.some((m) => m.id === model) ? model : GROQ_DEFAULT_MODEL;
    localStorage.setItem(GROQ_MODEL_STORAGE, valid);
  } catch {
    // ignore
  }
}

export function loadStoredGroqReports(): GroqCameraReport[] {
  try {
    const raw = localStorage.getItem(GROQ_REPORTS_STORAGE);
    if (!raw) return [];
    const parsed = JSON.parse(raw);
    if (!Array.isArray(parsed)) return [];
    return parsed.map((item: Partial<GroqCameraReport>) => ({
      ...(item as GroqCameraReport),
      needsAttention: Boolean(item.needsAttention ?? item.incidentDetected),
      prediction: item.prediction || item.title || 'Normal Activity',
      confidencePercent: typeof item.confidencePercent === 'number' ? item.confidencePercent : 85,
      recommendedUnits: item.recommendedUnits || 'None',
      dispatchedOfficers: Array.isArray(item.dispatchedOfficers) ? item.dispatchedOfficers : [],
    }));
  } catch {
    return [];
  }
}

export function saveStoredGroqReports(reports: GroqCameraReport[]): void {
  try {
    const compact = reports.slice(0, 80).map(({ snapshotDataUrl: _snap, ...rest }) => rest);
    localStorage.setItem(GROQ_REPORTS_STORAGE, JSON.stringify(compact));
  } catch {
    // ignore storage quota errors
  }
}

function sleep(ms: number, signal?: AbortSignal): Promise<void> {
  return new Promise((resolve, reject) => {
    if (signal?.aborted) {
      reject(new DOMException('Aborted', 'AbortError'));
      return;
    }
    const timer = window.setTimeout(() => {
      signal?.removeEventListener('abort', onAbort);
      resolve();
    }, ms);
    const onAbort = () => {
      window.clearTimeout(timer);
      reject(new DOMException('Aborted', 'AbortError'));
    };
    signal?.addEventListener('abort', onAbort, { once: true });
  });
}

export async function detectCameraSourceOnBackend(
  sourceId?: string | null,
  signal?: AbortSignal,
): Promise<BackendDetectionSignal | null> {
  if (!sourceId) return null;
  try {
    const response = await apiFetch(`/api/sources/${encodeURIComponent(sourceId)}/detect`, {
      method: 'POST',
      headers: { 'Content-Type': 'application/json' },
      body: JSON.stringify({ persist_incident: false }),
      signal,
    });
    if (!response.ok) {
      return null;
    }
    const payload = await response.json();
    const res = payload?.result;
    if (!res || typeof res !== 'object') return null;

    const event = String(res.event || 'normal').trim().toLowerCase();
    const confidence = Number(res.confidence || 0);
    return {
      event,
      confidence: Number.isFinite(confidence) ? confidence : 0,
      isIncident: Boolean(res.is_incident),
      peopleCount: typeof res.people_count === 'number' ? res.people_count : null,
      vehicleCount: typeof res.vehicle_count === 'number' ? res.vehicle_count : null,
      model: typeof res.model === 'string' ? res.model : undefined,
      tracking: res.tracking && typeof res.tracking === 'object' ? (res.tracking as CameraTrackingData) : null,
    };
  } catch (error) {
    if ((error as Error)?.name === 'AbortError') {
      throw error;
    }
    return null;
  }
}

function captureSingleVideoCanvas(video: HTMLVideoElement, width: number, height: number): HTMLCanvasElement | null {
  try {
    const canvas = document.createElement('canvas');
    canvas.width = width;
    canvas.height = height;
    const ctx = canvas.getContext('2d');
    if (!ctx) return null;
    ctx.drawImage(video, 0, 0, width, height);
    canvas.toDataURL('image/jpeg', 0.5);
    return canvas;
  } catch {
    return null;
  }
}

export interface CapturedVideoFrames {
  storyboardDataUrl: string | null;
  snapshotDataUrl: string | null;
  frameCount: number;
}

/**
 * Captures up to 4 sequential frames (~350ms apart) from a live playing camera
 * video element and stitches them into a 2x2 grid JPEG so Vision can observe
 * full motion and impact/altercation clarity at crisp resolution.
 */
export async function captureCameraVideoClipFrames(
  cameraId: string,
  signal?: AbortSignal,
): Promise<CapturedVideoFrames> {
  const container = document.getElementById(`camera-feed-${cameraId}`);
  const video = container?.querySelector('video');
  if (!video || video.readyState < 2 || video.videoWidth <= 0 || video.videoHeight <= 0) {
    return { storyboardDataUrl: null, snapshotDataUrl: null, frameCount: 0 };
  }

  const tileWidth = 240;
  const tileHeight = Math.max(120, Math.min(160, Math.round((video.videoHeight / video.videoWidth) * tileWidth)));
  const captured: HTMLCanvasElement[] = [];

  for (let i = 0; i < 4; i += 1) {
    if (signal?.aborted) break;
    const frameCanvas = captureSingleVideoCanvas(video, tileWidth, tileHeight);
    if (frameCanvas) {
      captured.push(frameCanvas);
    }
    if (i < 3 && !video.paused) {
      try {
        await sleep(320, signal);
      } catch {
        break;
      }
    }
  }

  if (captured.length === 0) {
    return { storyboardDataUrl: null, snapshotDataUrl: null, frameCount: 0 };
  }

  const snapshotCanvas = captured[Math.min(1, captured.length - 1)];
  let snapshotDataUrl: string | null = null;
  try {
    snapshotDataUrl = snapshotCanvas.toDataURL('image/jpeg', 0.78);
  } catch {
    snapshotDataUrl = null;
  }

  if (captured.length === 1) {
    return {
      storyboardDataUrl: snapshotDataUrl,
      snapshotDataUrl,
      frameCount: 1,
    };
  }

  try {
    const cols = 2;
    const rows = Math.ceil(captured.length / cols);
    const gridCanvas = document.createElement('canvas');
    gridCanvas.width = tileWidth * cols;
    gridCanvas.height = tileHeight * rows;
    const ctx = gridCanvas.getContext('2d');
    if (!ctx) {
      return { storyboardDataUrl: snapshotDataUrl, snapshotDataUrl, frameCount: 1 };
    }

    captured.forEach((tile, idx) => {
      const col = idx % cols;
      const row = Math.floor(idx / cols);
      const offsetX = col * tileWidth;
      const offsetY = row * tileHeight;
      ctx.drawImage(tile, offsetX, offsetY, tileWidth, tileHeight);
      ctx.fillStyle = 'rgba(0, 0, 0, 0.7)';
      ctx.fillRect(offsetX + 4, offsetY + 4, 34, 15);
      ctx.fillStyle = '#22d3ee';
      ctx.font = 'bold 10px sans-serif';
      ctx.fillText(`F${idx + 1}`, offsetX + 10, offsetY + 15);
    });

    return {
      storyboardDataUrl: gridCanvas.toDataURL('image/jpeg', 0.76),
      snapshotDataUrl,
      frameCount: captured.length,
    };
  } catch {
    return { storyboardDataUrl: snapshotDataUrl, snapshotDataUrl, frameCount: 1 };
  }
}

export function captureCameraFrameDataUrl(cameraId: string): string | null {
  const container = document.getElementById(`camera-feed-${cameraId}`);
  const video = container?.querySelector('video');
  if (!video || video.readyState < 2 || video.videoWidth <= 0 || video.videoHeight <= 0) {
    return null;
  }
  const tileWidth = 480;
  const tileHeight = Math.max(120, Math.round((video.videoHeight / video.videoWidth) * tileWidth));
  const canvas = captureSingleVideoCanvas(video, tileWidth, tileHeight);
  return canvas ? canvas.toDataURL('image/jpeg', 0.75) : null;
}

function extractJsonPayload(rawContent: string): Record<string, unknown> {
  const withoutThinking = rawContent.replace(/<think>[\s\S]*?<\/think>/gi, '').trim();
  try {
    return JSON.parse(withoutThinking) as Record<string, unknown>;
  } catch {
    const fenced = withoutThinking.match(/```(?:json)?\s*([\s\S]*?)```/i);
    if (fenced && fenced[1]) {
      return JSON.parse(fenced[1].trim()) as Record<string, unknown>;
    }
    const braceStart = withoutThinking.indexOf('{');
    const braceEnd = withoutThinking.lastIndexOf('}');
    if (braceStart >= 0 && braceEnd > braceStart) {
      return JSON.parse(withoutThinking.slice(braceStart, braceEnd + 1)) as Record<string, unknown>;
    }
    throw new Error('Groq returned a non-JSON response');
  }
}

function normalizeSeverity(value: unknown, incidentDetected: boolean): GroqSeverity {
  const raw = String(value || '').trim().toLowerCase();
  if (raw === 'critical' || raw === 'high' || raw === 'medium' || raw === 'low' || raw === 'normal') {
    return raw;
  }
  return incidentDetected ? 'high' : 'normal';
}

function parseRateLimitDelayMs(errorMessage: string, retryAfterHeader: string | null): number {
  if (retryAfterHeader) {
    const secs = Number(retryAfterHeader);
    if (Number.isFinite(secs) && secs > 0) {
      return Math.min(10000, Math.ceil(secs * 1000) + 300);
    }
  }
  const match = errorMessage.match(/try again in\s+([0-9]+(?:\.[0-9]+)?)s/i);
  if (match && match[1]) {
    const secs = Number(match[1]);
    if (Number.isFinite(secs) && secs > 0) {
      return Math.min(10000, Math.ceil(secs * 1000) + 300);
    }
  }
  return 4000;
}

function defaultUnitsForCategory(category: string, severity: GroqSeverity): string {
  const cat = category.toLowerCase();
  if (cat.includes('fire') || cat.includes('smoke')) {
    return '1 Fire Rescue + 1 Patrol Officer';
  }
  if (cat.includes('crash') || cat.includes('traffic') || cat.includes('vehicle')) {
    return severity === 'critical' ? '2 Traffic Units + 1 Medical Unit' : '1 Traffic Unit + 1 Patrol Officer';
  }
  if (cat.includes('violence') || cat.includes('assault') || cat.includes('fight') || cat.includes('weapon')) {
    return severity === 'critical' ? '2 Rapid Response Officers + Backup' : '2 Patrol Officers';
  }
  return '1 Nearby Patrol Officer';
}

const NEARBY_OFFICER_ROSTER = [
  { unitId: 'UNIT-A1', officerName: 'Sgt. Marcus Vance', role: 'Rapid Response Patrol' },
  { unitId: 'UNIT-B2', officerName: 'Off. Elena Rostova', role: 'Sector Security Officer' },
  { unitId: 'UNIT-T4', officerName: 'Off. Devon Brooks', role: 'Traffic & Collision Unit' },
  { unitId: 'UNIT-F1', officerName: 'Lt. Priya Nair', role: 'Fire & Emergency Safety' },
  { unitId: 'UNIT-C3', officerName: 'Off. Tariq Al-Mansoor', role: 'Perimeter Patrol' },
  { unitId: 'UNIT-M2', officerName: 'Medic Squad 2', role: 'Emergency Medical Support' },
];

function assignNearbyOfficersForCamera(
  camera: GroqCameraInput,
  category: string,
  severity: GroqSeverity,
): DispatchedOfficerUnit[] {
  const cat = category.toLowerCase();
  const seed = camera.id.split('').reduce((acc, ch) => acc + ch.charCodeAt(0), 0);

  const selected: DispatchedOfficerUnit[] = [];
  if (cat.includes('fire') || cat.includes('smoke')) {
    selected.push({
      ...NEARBY_OFFICER_ROSTER[3],
      distanceKm: 0.4,
      etaMinutes: 2,
      status: 'En Route',
    });
    selected.push({
      ...NEARBY_OFFICER_ROSTER[seed % 2],
      distanceKm: 0.6,
      etaMinutes: 3,
      status: 'Dispatched',
    });
  } else if (cat.includes('crash') || cat.includes('traffic')) {
    selected.push({
      ...NEARBY_OFFICER_ROSTER[2],
      distanceKm: 0.3,
      etaMinutes: 2,
      status: 'En Route',
    });
    selected.push({
      ...NEARBY_OFFICER_ROSTER[5],
      distanceKm: 0.8,
      etaMinutes: 4,
      status: 'Dispatched',
    });
  } else if (cat.includes('violence') || cat.includes('assault') || cat.includes('fight') || cat.includes('weapon')) {
    selected.push({
      ...NEARBY_OFFICER_ROSTER[0],
      distanceKm: 0.3,
      etaMinutes: 2,
      status: 'En Route',
    });
    selected.push({
      ...NEARBY_OFFICER_ROSTER[1],
      distanceKm: 0.5,
      etaMinutes: 3,
      status: 'Dispatched',
    });
    if (severity === 'critical') {
      selected.push({
        ...NEARBY_OFFICER_ROSTER[4],
        distanceKm: 0.9,
        etaMinutes: 5,
        status: 'Dispatched',
      });
    }
  } else {
    selected.push({
      ...NEARBY_OFFICER_ROSTER[seed % NEARBY_OFFICER_ROSTER.length],
      distanceKm: 0.5,
      etaMinutes: 3,
      status: 'Dispatched',
    });
  }

  return selected;
}

function severityFromBackendSignal(signal?: BackendDetectionSignal | null): GroqSeverity {
  if (!signal) return 'normal';
  const event = signal.event.toLowerCase();
  const isEvent = event === 'violence' || event === 'crash' || event === 'fire';
  if (!isEvent && !signal.isIncident) return 'normal';
  if (signal.confidence >= 0.78) return 'critical';
  if (signal.confidence >= 0.55) return 'high';
  if (signal.confidence >= 0.40 || signal.isIncident) return 'medium';
  return 'low';
}

function isBackendIncidentSignal(signal?: BackendDetectionSignal | null): boolean {
  if (!signal) return false;
  const event = signal.event.toLowerCase();
  if (signal.isIncident) return true;
  return (event === 'violence' || event === 'crash' || event === 'fire') && signal.confidence >= 0.40;
}

function severityRank(severity: GroqSeverity): number {
  switch (severity) {
    case 'critical':
      return 4;
    case 'high':
      return 3;
    case 'medium':
      return 2;
    case 'low':
      return 1;
    default:
      return 0;
  }
}

async function callGroqCompletion(params: {
  apiKey: string;
  model: string;
  messages: unknown[];
  useJsonResponseFormat: boolean;
  maxTokens: number;
  signal?: AbortSignal;
}): Promise<{ parsed: Record<string, unknown>; modelUsed: string }> {
  const { apiKey, model, messages, useJsonResponseFormat, maxTokens, signal } = params;
  const bodyPayload: Record<string, unknown> = {
    model,
    messages,
    temperature: 0.1,
    max_tokens: maxTokens,
  };
  if (useJsonResponseFormat) {
    bodyPayload.response_format = { type: 'json_object' };
  }

  let response: Response | null = null;
  for (let attempt = 0; attempt < 2; attempt += 1) {
    response = await fetch(GROQ_CHAT_COMPLETIONS_URL, {
      method: 'POST',
      headers: {
        'Content-Type': 'application/json',
        Authorization: `Bearer ${apiKey}`,
      },
      body: JSON.stringify(bodyPayload),
      signal,
    });

    if (response.status !== 429) break;

    let rateMsg = '';
    try {
      const errBody = await response.json();
      rateMsg = String(errBody?.error?.message || errBody?.message || '');
    } catch {
      // ignore
    }

    // If daily token limit (TPD) is hit, fail immediately so caller falls back to text/detector.
    if (rateMsg.toLowerCase().includes('tokens per day') || rateMsg.toLowerCase().includes('tpd')) {
      if (model === GROQ_DEFAULT_MODEL) {
        visionCooldownUntilMs = Date.now() + 180_000;
      }
      throw new Error(rateMsg || 'Daily token limit reached');
    }

    if (attempt === 0) {
      const delayMs = parseRateLimitDelayMs(rateMsg, response.headers.get('retry-after'));
      await sleep(delayMs, signal);
    } else {
      throw new Error(rateMsg || 'Rate limit reached');
    }
  }

  if (!response || !response.ok) {
    let errorDetail = `Groq API error (HTTP ${response?.status ?? 'unknown'})`;
    if (response) {
      try {
        const errBody = await response.json();
        const msg = errBody?.error?.message || errBody?.message;
        if (typeof msg === 'string' && msg.trim()) {
          errorDetail = msg.trim();
        }
      } catch {
        // ignore
      }
    }
    throw new Error(errorDetail);
  }

  const data = await response.json();
  const rawContent = String(data?.choices?.[0]?.message?.content || '');
  return {
    parsed: extractJsonPayload(rawContent),
    modelUsed: model,
  };
}

function buildFallbackParsedFromBackend(
  camera: GroqCameraInput,
  backendDetection?: BackendDetectionSignal | null,
): Record<string, unknown> {
  const signalIncident = isBackendIncidentSignal(backendDetection);
  const event = (backendDetection?.event || camera.alertType || 'normal').toLowerCase();
  const confPct = Math.round((backendDetection?.confidence || camera.confidence || 0) * 100);
  const severity = severityFromBackendSignal(backendDetection);

  if (!signalIncident) {
    const countInfo = backendDetection?.peopleCount
      ? `${backendDetection.peopleCount} people detected`
      : backendDetection?.vehicleCount
        ? `${backendDetection.vehicleCount} vehicles detected`
        : 'routine scene activity';
    return {
      incident_detected: false,
      needs_attention: false,
      severity: 'normal',
      category: 'normal',
      prediction: `Normal activity (${countInfo})`,
      confidence: Math.max(70, confPct || 85),
      title: 'Normal Activity Observed',
      summary: `${camera.id} (${camera.location}) shows ${countInfo} with no active emergency threshold breached.`,
      recommended_action: 'Continue routine monitoring.',
      recommended_units: 'None',
    };
  }

  const label =
    event === 'violence'
      ? 'Physical Violence / Altercation'
      : event === 'crash'
        ? 'Vehicle Crash / Impact'
        : event === 'fire'
          ? 'Fire / Smoke Hazard'
          : 'Suspicious Incident';

  const countClause = backendDetection?.peopleCount
    ? ` involving ${backendDetection.peopleCount} people`
    : backendDetection?.vehicleCount
      ? ` involving ${backendDetection.vehicleCount} vehicles`
      : '';

  return {
    incident_detected: true,
    needs_attention: true,
    severity,
    category: event,
    prediction: `${label} (${confPct}% model confidence)`,
    confidence: confPct || 75,
    title: `${label} Detected`,
    summary: `Full-video analysis on ${camera.id} (${camera.location}) detected ${label.toLowerCase()}${countClause} at ${confPct}% confidence.`,
    recommended_action: 'Dispatch nearby security units and verify live camera feed immediately.',
    recommended_units: defaultUnitsForCategory(event, severity),
  };
}

export async function analyzeCameraWithGroq(params: {
  apiKey: string;
  model: string;
  camera: GroqCameraInput;
  frameDataUrl: string | null;
  snapshotDataUrl?: string | null;
  frameCount?: number;
  backendDetection?: BackendDetectionSignal | null;
  useVision?: boolean;
  signal?: AbortSignal;
}): Promise<GroqCameraReport> {
  const {
    apiKey,
    model,
    camera,
    frameDataUrl,
    snapshotDataUrl,
    frameCount = frameDataUrl ? 1 : 0,
    backendDetection,
    useVision = true,
    signal,
  } = params;
  const trimmedKey = apiKey.trim();
  const chosenModel = GROQ_SUPPORTED_MODELS.some((m) => m.id === model) ? model : GROQ_DEFAULT_MODEL;
  const nowIso = new Date().toISOString();

  const backendEventLabel = backendDetection
    ? `${backendDetection.event} (${Math.round(backendDetection.confidence * 100)}% confidence, is_incident=${backendDetection.isIncident}` +
      `${backendDetection.peopleCount != null ? `, people=${backendDetection.peopleCount}` : ''}` +
      `${backendDetection.vehicleCount != null ? `, vehicles=${backendDetection.vehicleCount}` : ''})`
    : camera.hasAlert && camera.alertType
      ? `${camera.alertType} (${Math.round((camera.confidence || 0) * 100)}%)`
      : 'none';

  const telemetryNote = [
    `Camera ID: ${camera.id}`,
    `Camera Name: ${camera.name}`,
    `Location: ${camera.location}`,
    `Stream Status: ${camera.status}`,
    `Timestamp: ${nowIso}`,
    `Trained Full-Video Detector Output: ${backendEventLabel}`,
  ].join('\n');

  const frameContext = frameCount > 1
    ? `This 2x2 grid (F1 top-left, F2 top-right, F3 bottom-left, F4 bottom-right) shows ${frameCount} sequential frames from camera ${camera.id}. Inspect ALL frames closely for fighting/punching/brawling (even in crowds or sports/hockey rinks), vehicle crashes/collisions/swerving, fire/smoke, fallen people, or suspicious aggression.`
    : `Inspect this live video frame from surveillance camera ${camera.id}.`;

  const schemaInstruction =
    'Respond ONLY with valid JSON matching this schema:\n' +
    '{\n' +
    '  "incident_detected": boolean,\n' +
    '  "needs_attention": boolean,\n' +
    '  "severity": "critical" | "high" | "medium" | "low" | "normal",\n' +
    '  "category": "violence" | "crash" | "fire" | "suspicious" | "crowd" | "normal",\n' +
    '  "prediction": "concise prediction label e.g. Active Physical Altercation (88%) or Normal Traffic Flow",\n' +
    '  "confidence": number,\n' +
    '  "title": "short 3-8 word headline",\n' +
    '  "summary": "1-2 clear sentences describing exactly what is happening in this camera video",\n' +
    '  "recommended_action": "1 short actionable step for the admin",\n' +
    '  "recommended_units": "e.g. 2 Patrol Officers, 1 Traffic + Medical Unit, or None"\n' +
    '}\n' +
    'Important: If the Trained Full-Video Detector Output indicates violence, crash, or fire, factor that full-video evidence into your assessment and do NOT mark it normal unless clearly benign.';

  let parsed: Record<string, unknown> | null = null;
  let modelUsed = chosenModel;

  const canTryVision = Boolean(trimmedKey && useVision && frameDataUrl && Date.now() >= visionCooldownUntilMs);
  if (canTryVision && frameDataUrl) {
    try {
      const visionPrompt = `You are a strict surveillance analyst for VIGIL.\n${frameContext}\n\n${telemetryNote}\n\n${schemaInstruction}`;
      const result = await callGroqCompletion({
        apiKey: trimmedKey,
        model: chosenModel,
        messages: [
          {
            role: 'system',
            content: 'You are VIGIL Incident Reporter. Output strictly valid JSON with no markdown or extra text.',
          },
          {
            role: 'user',
            content: [
              { type: 'text', text: visionPrompt },
              { type: 'image_url', image_url: { url: frameDataUrl } },
            ],
          },
        ],
        useJsonResponseFormat: true,
        maxTokens: 350,
        signal,
      });
      parsed = result.parsed;
      modelUsed = result.modelUsed;
    } catch (error) {
      if ((error as Error)?.name === 'AbortError') throw error;
      // Fall through to text fallback model or deterministic backend report.
    }
  }

  if (!parsed && trimmedKey && backendDetection) {
    try {
      const textPrompt = `You are a surveillance analyst for VIGIL.\nSummarize the full-video detector analysis and predict the risk level for this camera.\n\n${telemetryNote}\n\n${schemaInstruction}`;
      const result = await callGroqCompletion({
        apiKey: trimmedKey,
        model: GROQ_TEXT_FALLBACK_MODEL,
        messages: [
          {
            role: 'system',
            content: 'Output strictly valid JSON only.',
          },
          {
            role: 'user',
            content: textPrompt,
          },
        ],
        useJsonResponseFormat: false,
        maxTokens: 500,
        signal,
      });
      parsed = result.parsed;
      modelUsed = result.modelUsed;
    } catch (error) {
      if ((error as Error)?.name === 'AbortError') throw error;
    }
  }

  if (!parsed) {
    parsed = buildFallbackParsedFromBackend(camera, backendDetection);
    modelUsed = backendDetection?.model || 'vigil-local-detectors';
  }

  const backendIncident = isBackendIncidentSignal(backendDetection);
  const incidentDetected = Boolean(parsed.incident_detected) || Boolean(camera.hasAlert) || backendIncident;

  let severity = normalizeSeverity(parsed.severity, incidentDetected);
  const backendSeverity = severityFromBackendSignal(backendDetection);
  if (severityRank(backendSeverity) > severityRank(severity)) {
    severity = backendSeverity;
  }

  const isActionableSeverity = severity === 'critical' || severity === 'high' || severity === 'medium';
  const needsAttention =
    isActionableSeverity &&
    (backendIncident ||
      (typeof parsed.needs_attention === 'boolean'
        ? parsed.needs_attention || incidentDetected
        : incidentDetected));

  const category = String(
    parsed.category && String(parsed.category).toLowerCase() !== 'normal'
      ? parsed.category
      : backendIncident && backendDetection
        ? backendDetection.event
        : camera.alertType || 'normal',
  ).trim();

  const rawConfidence = Number(parsed.confidence);
  const backendConfPct = backendDetection ? Math.round(backendDetection.confidence * 100) : 0;
  const confidencePercent = Math.max(
    1,
    Math.min(
      100,
      Number.isFinite(rawConfidence) && rawConfidence > 0
        ? Math.round(rawConfidence <= 1 ? rawConfidence * 100 : rawConfidence)
        : backendConfPct || (needsAttention ? 85 : 90),
    ),
  );

  const fallbackInfo = buildFallbackParsedFromBackend(camera, backendDetection);
  const title = String(
    backendIncident && String(parsed.severity || '').toLowerCase() === 'normal'
      ? fallbackInfo.title
      : parsed.title || fallbackInfo.title,
  ).trim();
  const prediction = String(
    backendIncident && String(parsed.severity || '').toLowerCase() === 'normal'
      ? fallbackInfo.prediction
      : parsed.prediction || `${title} (${confidencePercent}%)`,
  ).trim();
  const summary = String(
    backendIncident && String(parsed.severity || '').toLowerCase() === 'normal'
      ? fallbackInfo.summary
      : parsed.summary || fallbackInfo.summary,
  ).trim();
  const recommendedAction = String(
    parsed.recommended_action || (needsAttention ? 'Review live feed immediately and verify incident.' : 'Continue routine monitoring.'),
  ).trim();
  const recommendedUnits = needsAttention
    ? String(
        parsed.recommended_units && String(parsed.recommended_units).toLowerCase() !== 'none'
          ? parsed.recommended_units
          : defaultUnitsForCategory(category, severity),
      ).trim()
    : 'None';
  const dispatchedOfficers = needsAttention
    ? assignNearbyOfficersForCamera(camera, category, severity)
    : [];

  return {
    id: `GROQ-${camera.id}-${Date.now()}`,
    cameraId: camera.id,
    cameraName: camera.name,
    location: camera.location,
    timestamp: nowIso,
    model: modelUsed,
    incidentDetected,
    needsAttention,
    severity,
    category,
    prediction,
    confidencePercent,
    title,
    summary,
    recommendedAction,
    recommendedUnits,
    dispatchedOfficers,
    analyzedFromFrame: Boolean(frameDataUrl || backendDetection),
    snapshotDataUrl: snapshotDataUrl || frameDataUrl || undefined,
  };
}

export function filterGroqReportsForExport(
  reports: GroqCameraReport[],
  options: Pick<GroqReportDownloadOptions, 'cameraFilter' | 'scope'>,
): GroqCameraReport[] {
  return reports.filter((report) => {
    if (options.cameraFilter !== 'all' && report.cameraId !== options.cameraFilter) {
      return false;
    }
    if (options.scope === 'alerts_only' && !report.incidentDetected && !report.needsAttention) {
      return false;
    }
    return true;
  });
}

function triggerBlobDownload(blob: Blob, filename: string): void {
  const url = URL.createObjectURL(blob);
  const link = document.createElement('a');
  link.href = url;
  link.download = filename;
  link.style.display = 'none';
  document.body.appendChild(link);
  link.click();
  document.body.removeChild(link);
  setTimeout(() => URL.revokeObjectURL(url), 100);
}

function sanitizeFileSlug(text: string): string {
  return text
    .toLowerCase()
    .replace(/[^a-z0-9]+/g, '_')
    .replace(/^_+|_+$/g, '')
    .slice(0, 48) || 'vigil_incident_report';
}

export function downloadGroqReport(
  reports: GroqCameraReport[],
  options: GroqReportDownloadOptions,
): { filename: string; count: number } {
  const filtered = filterGroqReportsForExport(reports, options);
  const safeTitle = options.title.trim() || 'VIGIL Incident & Dispatch Report';
  const baseSlug = sanitizeFileSlug(safeTitle);
  const stamp = new Date().toISOString().replace(/[:.]/g, '-').slice(0, 19);

  if (options.format === 'csv') {
    const headers = [
      'Report ID',
      'Timestamp',
      'Camera ID',
      'Camera Name',
      'Location',
      'Needs Attention',
      'Severity',
      'Prediction',
      'Confidence (%)',
      'Category',
      'Headline',
      'What Is Happening',
      'Dispatched Nearby Officers',
      'Recommended Action',
    ];
    const escapeCell = (value: unknown) => `"${String(value ?? '').replace(/"/g, '""')}"`;
    const rows = filtered.map((item) => [
      item.id,
      item.timestamp,
      item.cameraId,
      item.cameraName,
      item.location,
      item.incidentDetected || item.needsAttention ? 'YES' : 'NO',
      item.severity.toUpperCase(),
      item.prediction || item.title,
      item.confidencePercent ?? '',
      item.category,
      item.title,
      item.summary,
      (item.dispatchedOfficers || [])
        .map((u) => `${u.unitId} ${u.officerName} (${u.distanceKm}km, ETA ${u.etaMinutes}m)`)
        .join('; ') || item.recommendedUnits || 'None',
      item.recommendedAction,
    ]);
    const csv = [headers.map(escapeCell).join(','), ...rows.map((r) => r.map(escapeCell).join(','))].join('\n');
    const filename = `${baseSlug}_${stamp}.csv`;
    triggerBlobDownload(new Blob([csv], { type: 'text/csv;charset=utf-8;' }), filename);
    return { filename, count: filtered.length };
  }

  if (options.format === 'json') {
    const payload = {
      title: safeTitle,
      generatedAt: new Date().toISOString(),
      cameraFilter: options.cameraFilter,
      scope: options.scope,
      totalReports: filtered.length,
      incidentsCount: filtered.filter((item) => item.incidentDetected || item.needsAttention).length,
      reports: filtered.map(({ snapshotDataUrl: _snap, ...rest }) => rest),
    };
    const filename = `${baseSlug}_${stamp}.json`;
    triggerBlobDownload(new Blob([JSON.stringify(payload, null, 2)], { type: 'application/json;charset=utf-8;' }), filename);
    return { filename, count: filtered.length };
  }

  if (options.format === 'txt') {
    const lines = [
      safeTitle,
      '='.repeat(safeTitle.length),
      `Generated: ${new Date().toLocaleString()}`,
      `Camera Filter: ${options.cameraFilter === 'all' ? 'All Cameras' : options.cameraFilter}`,
      `Scope: ${options.scope === 'alerts_only' ? 'Incidents / Alerts Only' : 'All Camera Activity'}`,
      `Total Entries: ${filtered.length}`,
      `Alerts Detected: ${filtered.filter((item) => item.incidentDetected || item.needsAttention).length}`,
      '',
      ...filtered.flatMap((item, idx) => [
        `[${idx + 1}] ${item.cameraId} (${item.location}) — ${item.needsAttention ? 'ATTENTION NEEDED' : 'NORMAL'} [${item.severity.toUpperCase()}]`,
        `    Time: ${new Date(item.timestamp).toLocaleString()}`,
        `    Prediction: ${item.prediction || item.title} (${item.confidencePercent ?? 0}%)`,
        `    What is happening: ${item.summary}`,
        `    Dispatched Officers: ${(item.dispatchedOfficers || []).map((u) => `${u.unitId} (${u.officerName}, ${u.distanceKm}km, ETA ${u.etaMinutes}m)`).join('; ') || 'None'}`,
        `    Recommended Action: ${item.recommendedAction}`,
        '',
      ]),
    ];
    const filename = `${baseSlug}_${stamp}.txt`;
    triggerBlobDownload(new Blob([lines.join('\n')], { type: 'text/plain;charset=utf-8;' }), filename);
    return { filename, count: filtered.length };
  }

  const doc = new jsPDF({ orientation: 'landscape' });
  doc.setFontSize(18);
  doc.setTextColor(15, 23, 42);
  doc.text(safeTitle, 14, 18);

  doc.setFontSize(9);
  doc.setTextColor(80, 90, 110);
  doc.text(
    `Generated: ${new Date().toLocaleString()}  |  Camera: ${options.cameraFilter === 'all' ? 'All Cameras' : options.cameraFilter}  |  Entries: ${filtered.length}  |  Attention Needed: ${filtered.filter((r) => r.incidentDetected || r.needsAttention).length}`,
    14,
    25,
  );

  autoTable(doc, {
    head: [['Camera', 'Location', 'Time', 'Severity', 'Prediction', 'What Is Happening', 'Dispatched Nearby Officers']],
    body: filtered.map((item) => [
      item.cameraId,
      item.location,
      new Date(item.timestamp).toLocaleTimeString(),
      item.severity.toUpperCase(),
      `${item.prediction || item.title} (${item.confidencePercent ?? 0}%)`,
      item.summary,
      (item.dispatchedOfficers || [])
        .map((u) => `${u.unitId} ${u.officerName} (${u.distanceKm}km, ${u.etaMinutes}m)`)
        .join('\n') || 'None',
    ]),
    startY: 31,
    styles: { fontSize: 8, cellPadding: 2.5, overflow: 'linebreak' },
    headStyles: { fillColor: [8, 145, 178], textColor: 255 },
    alternateRowStyles: { fillColor: [245, 248, 250] },
    columnStyles: {
      0: { cellWidth: 22 },
      1: { cellWidth: 28 },
      2: { cellWidth: 22 },
      3: { cellWidth: 20 },
      4: { cellWidth: 46 },
      5: { cellWidth: 78 },
      6: { cellWidth: 54 },
    },
  });

  const pageCount = (doc as unknown as { internal: { getNumberOfPages: () => number } }).internal.getNumberOfPages();
  doc.setFontSize(8);
  doc.setTextColor(140);
  for (let i = 1; i <= pageCount; i += 1) {
    doc.setPage(i);
    doc.text(
      `VIGIL Incident & Dispatch Report — Page ${i} of ${pageCount}`,
      doc.internal.pageSize.getWidth() / 2,
      doc.internal.pageSize.getHeight() - 8,
      { align: 'center' },
    );
  }

  const filename = `${baseSlug}_${stamp}.pdf`;
  doc.save(filename);
  return { filename, count: filtered.length };
}
