import {
  AlertCircle,
  AlertTriangle,
  Car,
  Flame,
  ShieldAlert,
  Siren,
  Users,
  type LucideIcon,
} from 'lucide-react';

export type IncidentTone = 'red' | 'orange' | 'amber' | 'blue';
export type IncidentKind = 'violence' | 'crash' | 'fire' | 'other';

export interface IncidentMetaOptions {
  peopleCount?: number | null;
  vehicleCount?: number | null;
  description?: string | null;
}

export interface IncidentMeta {
  kind: IncidentKind;
  tone: IncidentTone;
  label: string;
  listTitle: string;
  detectionLabel: string;
  summary: string;
  listIcon: LucideIcon;
  alertIcon: LucideIcon;
}

export interface IncidentToneStyles {
  badge: string;
  iconSurface: string;
  iconText: string;
  notificationBorder: string;
  notificationIconSurface: string;
  notificationIconText: string;
}

function toTitleCase(value: string): string {
  return value
    .split(/[\s_-]+/)
    .filter(Boolean)
    .map((part) => part.charAt(0).toUpperCase() + part.slice(1))
    .join(' ');
}

export function normalizeIncidentKind(type?: string): IncidentKind {
  const normalized = String(type || '').trim().toLowerCase();
  if (normalized === 'violence') return 'violence';
  if (normalized === 'crash' || normalized === 'car_crash' || normalized === 'traffic') return 'crash';
  if (normalized === 'fire') return 'fire';
  return 'other';
}

export function isAlertIncident(type?: string): boolean {
  return normalizeIncidentKind(type) !== 'other';
}

export function getIncidentMeta(type?: string, options: IncidentMetaOptions = {}): IncidentMeta {
  const kind = normalizeIncidentKind(type);
  const peopleCount = Number(options.peopleCount || 0);
  const description = String(options.description || '').trim();
  const peopleLabel = peopleCount === 1 ? '1 person' : `${peopleCount} people`;

  if (kind === 'violence') {
    const summary = peopleCount > 0
      ? description
        ? /people|person/i.test(description)
          ? description
          : `${description} involving ${peopleLabel}`
        : `Violence detected involving ${peopleLabel}`
      : description || 'Violence detected';
    return {
      kind,
      tone: 'red',
      label: 'Violence',
      listTitle: peopleCount > 0 ? `Violence (${peopleLabel})` : 'Violence',
      detectionLabel: 'VIOLENCE DETECTED',
      summary,
      listIcon: Users,
      alertIcon: Siren,
    };
  }

  if (kind === 'crash') {
    const vehicleCount = Number(options.vehicleCount || 0);
    const vehicleLabel = vehicleCount === 1 ? '1 vehicle' : `${vehicleCount} vehicles`;
    const summary = vehicleCount > 0
      ? description
        ? /vehicle|car/i.test(description)
          ? description
          : `${description} involving ${vehicleLabel}`
        : `Vehicle crash involving ${vehicleLabel}`
      : description || 'Car crash detected';
    return {
      kind,
      tone: 'orange',
      label: 'Car Crash',
      listTitle: vehicleCount > 0 ? `Car Crash (${vehicleLabel})` : 'Car Crash',
      detectionLabel: 'CRASH DETECTED',
      summary,
      listIcon: Car,
      alertIcon: AlertTriangle,
    };
  }

  if (kind === 'fire') {
    return {
      kind,
      tone: 'amber',
      label: 'Fire',
      listTitle: 'Fire',
      detectionLabel: 'FIRE DETECTED',
      summary: description || 'Possible fire detected',
      listIcon: Flame,
      alertIcon: Flame,
    };
  }

  const label = toTitleCase(String(type || 'Incident').trim() || 'Incident');
  return {
    kind,
    tone: 'blue',
    label,
    listTitle: label,
    detectionLabel: `${label.toUpperCase()} DETECTED`,
    summary: description || `${label} detected`,
    listIcon: ShieldAlert,
    alertIcon: AlertCircle,
  };
}

export function getIncidentToneStyles(tone: IncidentTone): IncidentToneStyles {
  switch (tone) {
    case 'red':
      return {
        badge: 'bg-red-500/20 text-red-400 border-red-500/30',
        iconSurface: 'bg-red-500/20',
        iconText: 'text-red-400',
        notificationBorder: 'border-red-300/60 dark:border-red-500/30',
        notificationIconSurface: 'bg-red-100 dark:bg-red-900/35',
        notificationIconText: 'text-red-600 dark:text-red-300',
      };
    case 'orange':
      return {
        badge: 'bg-orange-500/20 text-orange-400 border-orange-500/30',
        iconSurface: 'bg-orange-500/20',
        iconText: 'text-orange-400',
        notificationBorder: 'border-orange-300/60 dark:border-orange-500/30',
        notificationIconSurface: 'bg-orange-100 dark:bg-orange-900/35',
        notificationIconText: 'text-orange-600 dark:text-orange-300',
      };
    case 'amber':
      return {
        badge: 'bg-amber-500/20 text-amber-400 border-amber-500/30',
        iconSurface: 'bg-amber-500/20',
        iconText: 'text-amber-400',
        notificationBorder: 'border-amber-300/60 dark:border-amber-500/30',
        notificationIconSurface: 'bg-amber-100 dark:bg-amber-900/35',
        notificationIconText: 'text-amber-600 dark:text-amber-300',
      };
    default:
      return {
        badge: 'bg-blue-500/20 text-blue-400 border-blue-500/30',
        iconSurface: 'bg-blue-500/20',
        iconText: 'text-blue-400',
        notificationBorder: 'border-blue-300/60 dark:border-blue-500/30',
        notificationIconSurface: 'bg-blue-100 dark:bg-blue-900/35',
        notificationIconText: 'text-blue-600 dark:text-blue-300',
      };
  }
}
