import type { GroqCameraReport } from './groqReporter';

const ANNOUNCEMENT_COOLDOWN_MS = 90_000;
const lastAnnouncedAtByCamera = new Map<string, number>();

let sharedAudioCtx: AudioContext | null = null;

function getAudioContext(): AudioContext | null {
  if (typeof window === 'undefined') return null;
  const AudioCtx =
    window.AudioContext ||
    (window as unknown as { webkitAudioContext?: typeof AudioContext }).webkitAudioContext;
  if (!AudioCtx) return null;
  if (!sharedAudioCtx) {
    sharedAudioCtx = new AudioCtx();
  }
  if (sharedAudioCtx.state === 'suspended') {
    void sharedAudioCtx.resume().catch(() => undefined);
  }
  return sharedAudioCtx;
}

export function playSecurityAlertChime(): void {
  try {
    const ctx = getAudioContext();
    if (!ctx) return;

    const now = ctx.currentTime;
    const notes = [880, 1174.66, 880, 1174.66];
    notes.forEach((freq, idx) => {
      const osc = ctx.createOscillator();
      const gain = ctx.createGain();
      const start = now + idx * 0.14;
      osc.type = 'triangle';
      osc.frequency.setValueAtTime(freq, start);
      gain.gain.setValueAtTime(0.001, start);
      gain.gain.exponentialRampToValueAtTime(0.18, start + 0.02);
      gain.gain.exponentialRampToValueAtTime(0.001, start + 0.12);
      osc.connect(gain);
      gain.connect(ctx.destination);
      osc.start(start);
      osc.stop(start + 0.13);
    });
  } catch {
    // Browser autoplay policies may block audio until first gesture.
  }
}

export function isTtsSupported(): boolean {
  return typeof window !== 'undefined' && 'speechSynthesis' in window && typeof SpeechSynthesisUtterance !== 'undefined';
}

export function speakAnnouncement(text: string, options?: { interrupt?: boolean }): void {
  if (!isTtsSupported()) return;
  try {
    const synth = window.speechSynthesis;
    if (options?.interrupt) {
      synth.cancel();
    } else if (synth.pending) {
      // Avoid building a huge backlog when multiple cameras alert in one cycle.
      synth.cancel();
    }
    const utterance = new SpeechSynthesisUtterance(text);
    utterance.rate = 1.02;
    utterance.pitch = 1.0;
    utterance.volume = 1.0;
    synth.speak(utterance);
  } catch {
    // Ignore speech synthesis errors on restricted browsers.
  }
}

function formatCameraSpokenName(cameraId: string, location: string): string {
  const numeric = cameraId.replace(/^CAM-?/i, '');
  const camLabel = numeric ? `Camera ${numeric}` : cameraId;
  const cleanLocation = location && location !== `Camera ${cameraId}` ? `, at ${location}` : '';
  return `${camLabel}${cleanLocation}`;
}

export function buildDispatchAnnouncement(report: GroqCameraReport): string {
  const where = formatCameraSpokenName(report.cameraId, report.location);
  const what = report.title ? `${report.title}.` : 'Security attention needed.';

  const units = report.dispatchedOfficers || [];
  if (units.length > 0) {
    const roles = Array.from(new Set(units.map((u) => u.role))).join(' and ');
    const unitNames = units.map((u) => u.unitId.replace('-', ' ')).join(', ');
    return `Security alert at ${where}. ${what} Dispatching ${roles}, ${unitNames}.`;
  }

  if (report.recommendedUnits && report.recommendedUnits !== 'None') {
    return `Security alert at ${where}. ${what} Alerting ${report.recommendedUnits}.`;
  }

  return `Security alert at ${where}. ${what} Security response alerted.`;
}

export function announceCameraIncidentAlert(
  report: GroqCameraReport,
  options?: { enabled?: boolean; force?: boolean },
): boolean {
  if (options?.enabled === false) return false;
  if (!report.incidentDetected && !report.needsAttention) return false;

  const now = Date.now();
  const lastAt = lastAnnouncedAtByCamera.get(report.cameraId) || 0;
  if (!options?.force && now - lastAt < ANNOUNCEMENT_COOLDOWN_MS) {
    return false;
  }

  lastAnnouncedAtByCamera.set(report.cameraId, now);
  playSecurityAlertChime();
  const message = buildDispatchAnnouncement(report);
  window.setTimeout(() => {
    speakAnnouncement(message);
  }, 550);
  return true;
}

export function stopAllVoiceAlerts(): void {
  if (!isTtsSupported()) return;
  try {
    window.speechSynthesis.cancel();
  } catch {
    // ignore
  }
}
