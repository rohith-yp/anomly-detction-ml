import type { GroqCameraReport, GroqSeverity } from './groqReporter';

export const SEVERITY_ORDER: readonly GroqSeverity[] = [
  'critical',
  'high',
  'medium',
  'low',
  'normal',
];

export const SEVERITY_RANK: Record<GroqSeverity, number> = {
  critical: 4,
  high: 3,
  medium: 2,
  low: 1,
  normal: 0,
};

export interface SeverityVisualTheme {
  severity: GroqSeverity;
  label: string;
  isAnomaly: boolean;
  cardBorderClass: string;
  panelContainerClass: string;
  badgeClass: string;
  titleTextClass: string;
  gridOuterRingClass: string;
  gridInnerFrameClass: string;
  gridOverlayBarClass: string;
}

const SEVERITY_THEMES: Record<GroqSeverity, SeverityVisualTheme> = {
  critical: {
    severity: 'critical',
    label: 'CRITICAL',
    isAnomaly: true,
    cardBorderClass:
      'border-2 border-red-500/80 bg-red-500/10 shadow-[0_0_16px_rgba(239,68,68,0.22)]',
    panelContainerClass:
      'border-2 border-red-500/80 bg-red-500/10 shadow-[0_0_18px_rgba(239,68,68,0.22)]',
    badgeClass: 'bg-red-600 text-white border-red-500',
    titleTextClass: 'text-red-700 dark:text-red-300',
    gridOuterRingClass: 'ring-4 ring-red-500/90 shadow-[0_0_24px_rgba(239,68,68,0.9)] z-10',
    gridInnerFrameClass: 'from-red-950/60 to-red-900/60 border-2 border-red-500',
    gridOverlayBarClass: 'bg-red-600/95 text-white border border-red-400/70',
  },
  high: {
    severity: 'high',
    label: 'HIGH',
    isAnomaly: true,
    cardBorderClass:
      'border-2 border-orange-500/80 bg-orange-500/10 shadow-[0_0_14px_rgba(249,115,22,0.18)]',
    panelContainerClass:
      'border-2 border-orange-500/80 bg-orange-500/10 shadow-[0_0_16px_rgba(249,115,22,0.2)]',
    badgeClass: 'bg-orange-500 text-white border-orange-400',
    titleTextClass: 'text-orange-700 dark:text-orange-300',
    gridOuterRingClass: 'ring-4 ring-orange-500/90 shadow-[0_0_20px_rgba(249,115,22,0.8)] z-10',
    gridInnerFrameClass: 'from-orange-950/55 to-gray-900 border-2 border-orange-500',
    gridOverlayBarClass: 'bg-orange-600/95 text-white border border-orange-400/70',
  },
  medium: {
    severity: 'medium',
    label: 'MEDIUM',
    isAnomaly: true,
    cardBorderClass: 'border-2 border-amber-500/75 bg-amber-500/10',
    panelContainerClass: 'border-2 border-amber-500/75 bg-amber-500/10',
    badgeClass: 'bg-amber-500 text-slate-950 border-amber-400',
    titleTextClass: 'text-amber-800 dark:text-amber-300',
    gridOuterRingClass: 'ring-2 ring-amber-400/90 shadow-[0_0_14px_rgba(245,158,11,0.65)] z-10',
    gridInnerFrameClass: 'from-amber-950/45 to-gray-900 border-2 border-amber-400',
    gridOverlayBarClass: 'bg-amber-500/95 text-slate-950 border border-amber-300/70',
  },
  low: {
    severity: 'low',
    label: 'LOW',
    isAnomaly: true,
    cardBorderClass: 'border border-sky-500/70 bg-sky-500/10',
    panelContainerClass: 'border border-sky-500/70 bg-sky-500/10',
    badgeClass: 'bg-sky-600 text-white border-sky-400',
    titleTextClass: 'text-sky-700 dark:text-sky-300',
    gridOuterRingClass: 'ring-2 ring-sky-400/80 shadow-[0_0_12px_rgba(56,189,248,0.55)] z-10',
    gridInnerFrameClass: 'from-sky-950/40 to-gray-900 border-2 border-sky-400',
    gridOverlayBarClass: 'bg-sky-600/90 text-white border border-sky-400/60',
  },
  normal: {
    severity: 'normal',
    label: 'NORMAL',
    isAnomaly: false,
    cardBorderClass: 'border border-emerald-500/35 bg-emerald-500/5',
    panelContainerClass: 'border border-emerald-500/45 bg-emerald-500/10',
    badgeClass: 'bg-emerald-500/15 text-emerald-700 border-emerald-500/40 dark:text-emerald-300',
    titleTextClass: 'text-emerald-700 dark:text-emerald-300',
    gridOuterRingClass: '',
    gridInnerFrameClass: 'from-gray-950 to-gray-900 border border-gray-800',
    gridOverlayBarClass: 'bg-emerald-950/85 text-emerald-200 border border-emerald-500/40',
  },
};

export function resolveReportSeverity(
  report: Pick<GroqCameraReport, 'severity' | 'incidentDetected' | 'needsAttention'> | null | undefined,
  backendAlertActive = false,
): GroqSeverity {
  if (!report) {
    return backendAlertActive ? 'high' : 'normal';
  }
  const hasAnomaly = Boolean(report.incidentDetected || report.needsAttention || backendAlertActive);
  if (!hasAnomaly) {
    return 'normal';
  }
  if (report.severity === 'normal') {
    return 'high';
  }
  return report.severity;
}

export function getSeverityTheme(severity: GroqSeverity): SeverityVisualTheme {
  return SEVERITY_THEMES[severity] || SEVERITY_THEMES.normal;
}
