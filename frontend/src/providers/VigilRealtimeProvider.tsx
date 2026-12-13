import {
  createContext,
  useCallback,
  useContext,
  useEffect,
  useMemo,
  useRef,
  useState,
  type ReactNode,
} from 'react';
import { toast } from 'sonner';
import { X } from 'lucide-react';
import { io, type Socket } from 'socket.io-client';

import { apiFetch, buildAuthHeaders, getAuthToken, socketBaseUrl } from '@/utils/api';
import { getIncidentMeta, getIncidentToneStyles } from '../utils/incidentMeta';

export interface TrackedObjectBox {
  track_id: number;
  class_id?: number;
  label: string;
  confidence: number;
  severity: 'normal' | 'suspicious' | 'high' | 'critical' | 'medium' | 'low' | string;
  bbox: [number, number, number, number];
  bbox_norm: [number, number, number, number];
}

export interface TrackedVideoFrame {
  frame_index: number;
  time_s: number;
  width: number;
  height: number;
  objects: TrackedObjectBox[];
}

export interface CameraTrackingData {
  source?: string;
  width: number;
  height: number;
  fps?: number;
  duration_s?: number;
  frames: TrackedVideoFrame[];
  latest_objects?: TrackedObjectBox[];
}

export interface LiveCamera {
  id: string;
  camera_id?: string;
  name?: string;
  location: string;
  enabled?: boolean;
  status: string;
  stream_url?: string | null;
  video?: string;
  source_id?: string | null;
  source_kind?: string | null;
  source_state?: string;
  active_source_id?: string | null;
  health_status?: string;
  health_summary?: Record<string, unknown>;
  detection_profile?: string;
  site_id?: string | null;
  owner_user_id?: string | null;
  event?: string;
  confidence?: number;
  last_update?: string;
  last_frame_at?: string | null;
  last_error?: string | null;
  degraded?: boolean;
  tracking?: CameraTrackingData | null;
}

export interface IncidentActionRecord {
  id: string;
  incident_id: string;
  actor_user_id?: string | null;
  actor_name?: string | null;
  action_type: string;
  target_user_id?: string | null;
  target_user_name?: string | null;
  note?: string | null;
  details?: Record<string, unknown>;
  created_at: string;
}

export interface Incident {
  id: string;
  type: 'violence' | 'crash' | string;
  severity: 'critical' | 'high' | 'medium' | 'low';
  location: string;
  cameraId: string;
  timestamp: string;
  status: 'detected' | 'active' | 'acknowledged' | 'dispatched' | 'resolved' | 'rejected' | string;
  confidence: number;
  thumbnail?: string;
  thumbnail_url?: string;
  description?: string;
  people_count?: number;
  people_peak_count?: number;
  people_unique_count?: number;
  people_confidence?: number;
  vehicle_count?: number;
  vehicle_peak_count?: number;
  vehicle_unique_count?: number;
  vehicle_confidence?: number;
  extra?: Record<string, unknown>;
  ack_by_id?: string;
  assigned_security?: string;
  assigned_security_id?: string;
  acknowledged?: boolean;
  dispatched_to?: Array<{
    user_id?: string;
    user_name?: string | null;
    dispatched_at?: string | null;
  }>;
  ack_by?: string;
  resolution_type?: 'resolved' | 'rejected';
  video_url?: string;
  videoUrl?: string;
  video_public_url?: string;
  evidence_clip_url?: string;
  pre_clip_url?: string;
  post_clip_url?: string;
  actions?: IncidentActionRecord[];
  artifacts?: Array<{
    id?: string;
    artifact_kind?: string;
    storage_path?: string;
    public_url?: string;
    mime_type?: string;
  }>;
}

export interface SystemStats {
  metrics?: {
    cpu?: number;
    memory?: number;
    disk?: number;
    latency?: number;
    dbLatency?: number;
    networkMbps?: number;
    uptime?: string;
    inferenceLatency?: number;
    inferenceLatencyMax?: number;
  };
  db?: {
    ok?: boolean;
    latencyMs?: number;
    driver?: string | null;
    error?: string | null;
  };
  services?: Array<{
    name?: string;
    status?: string;
    uptime?: string;
    responseTime?: string;
  }>;
  sources?: {
    total?: number;
    enabled?: number;
    active?: number;
    degraded?: number;
    restartCountTotal?: number;
    errorCountTotal?: number;
    byState?: Record<string, number>;
    byKind?: Record<string, number>;
  };
  incidents?: {
    total?: number;
    active?: number;
    activeByType?: Record<string, number>;
    byStatus?: Record<string, number>;
  };
  inference?: {
    averageLatencyMs?: number;
    maxLatencyMs?: number;
    sampleCount?: number;
    cameraLatencyMs?: {
      average?: number;
      max?: number;
      sampleCount?: number;
    };
    modelLatencyMs?: {
      average?: number;
      max?: number;
      byTask?: Record<string, number>;
    };
  };
  modelHealth?: {
    total?: number;
    enabled?: number;
    degraded?: number;
    failed?: number;
    byHealthState?: Record<string, number>;
  };
  counts?: {
    activeStreams?: number;
    incidentsTotal?: number;
    activeIncidents?: number;
    degradedSources?: number;
    enabledModels?: number;
    failedModels?: number;
  };
  historyCount?: number;
  sampledAt?: string;
}

interface VigilRealtimeContextValue {
  cameraStatuses: Map<string, LiveCamera>;
  systemStatus: string;
  systemStats: SystemStats | null;
  lastUpdate: string;
  isPolling: boolean;
  offlineMode: boolean;
  incidents: Incident[];
  activeIncidents: Incident[];
  soundEnabled: boolean;
  lastIncomingIncidentId: string | null;
  getCameraStatus: (cameraId: string) => LiveCamera | undefined;
  togglePolling: () => void;
  refreshStatus: () => Promise<void>;
  toggleOfflineMode: () => Promise<void>;
  resolveIncident: (id: string, resolutionType?: 'resolved' | 'rejected') => Promise<void>;
  dismissIncident: (id: string) => Promise<void>;
  acknowledgeIncident: (id: string) => Promise<void>;
  dispatchIncident: (id: string, securityId: string) => Promise<void>;
  commentIncident: (id: string, comment: string) => Promise<void>;
  toggleSound: () => void;
  dismissAllIncidents: () => Promise<void>;
  confirmIncident: (id: string) => Promise<void>;
  rejectIncident: (id: string) => Promise<void>;
}

const VigilRealtimeContext = createContext<VigilRealtimeContextValue | null>(null);

function normalizeCamera(camera: Partial<LiveCamera>): LiveCamera {
  const id = String(camera.id || camera.camera_id || '');
  return {
    id,
    camera_id: id,
    name: camera.name || id,
    location: camera.location || 'Unknown',
    enabled: camera.enabled !== false,
    status: camera.status || 'offline',
    stream_url: camera.stream_url || camera.video || '',
    video: camera.stream_url || camera.video || '',
    source_id: camera.source_id || camera.active_source_id || null,
    source_kind: camera.source_kind || null,
    source_state: camera.source_state || 'idle',
    active_source_id: camera.active_source_id || camera.source_id || null,
    health_status: camera.health_status || camera.status || 'unknown',
    health_summary: camera.health_summary || {},
    detection_profile: camera.detection_profile || 'all',
    site_id: camera.site_id ?? null,
    owner_user_id: camera.owner_user_id ?? null,
    event: camera.event || 'none',
    confidence: camera.confidence ?? 0,
    last_update: camera.last_update || new Date().toISOString(),
    last_frame_at: camera.last_frame_at || null,
    last_error: camera.last_error || null,
    degraded: Boolean(camera.degraded),
    tracking: camera.tracking ?? null,
  };
}

function normalizeIncident(rawIncident: Incident): Incident {
  const normalizedCameraId = (rawIncident as Incident & { camera_id?: string }).cameraId
    || (rawIncident as Incident & { camera_id?: string }).camera_id
    || '';
  const dispatchedTo = Array.isArray(rawIncident.dispatched_to)
    ? rawIncident.dispatched_to
    : [];
  const assignedSecurity = rawIncident.assigned_security
    || dispatchedTo[dispatchedTo.length - 1]?.user_name
    || '';
  const extra = rawIncident.extra && typeof rawIncident.extra === 'object' ? rawIncident.extra : {};

  const positiveNumber = (value: unknown): number | undefined => {
    const parsed = Number(value || 0);
    return Number.isFinite(parsed) && parsed > 0 ? parsed : undefined;
  };

  const peakPeople = positiveNumber(rawIncident.people_peak_count ?? extra.people_peak_count);
  const uniquePeople = positiveNumber(rawIncident.people_unique_count ?? extra.people_unique_count);
  const avgPeople = positiveNumber(rawIncident.people_count ?? extra.people_count);
  const peopleHeadline = peakPeople ?? uniquePeople ?? avgPeople;

  const peakVehicles = positiveNumber(rawIncident.vehicle_peak_count ?? extra.vehicle_peak_count);
  const uniqueVehicles = positiveNumber(rawIncident.vehicle_unique_count ?? extra.vehicle_unique_count);
  const avgVehicles = positiveNumber(rawIncident.vehicle_count ?? extra.vehicle_count);
  const vehicleHeadline = uniqueVehicles ?? peakVehicles ?? avgVehicles;

  return {
    ...rawIncident,
    cameraId: normalizedCameraId,
    assigned_security: assignedSecurity || undefined,
    people_count: peopleHeadline,
    people_peak_count: peakPeople,
    people_unique_count: uniquePeople,
    people_confidence: positiveNumber(rawIncident.people_confidence ?? extra.people_confidence),
    vehicle_count: vehicleHeadline,
    vehicle_peak_count: peakVehicles,
    vehicle_unique_count: uniqueVehicles,
    vehicle_confidence: positiveNumber(rawIncident.vehicle_confidence ?? extra.vehicle_confidence),
    extra,
    actions: Array.isArray(rawIncident.actions) ? rawIncident.actions : [],
    dispatched_to: dispatchedTo,
  };
}

function upsertIncident(previous: Incident[], nextIncident: Incident): Incident[] {
  return previous.some((current) => current.id === nextIncident.id)
    ? previous.map((current) => current.id === nextIncident.id ? nextIncident : current)
    : [nextIncident, ...previous];
}

async function extractErrorMessage(response: Response, fallback: string): Promise<string> {
  try {
    const data = await response.json();
    const message = typeof data?.message === 'string'
      ? data.message
      : typeof data?.error === 'string'
        ? data.error
        : '';
    if (message) return message;
  } catch {
    // Ignore parse errors and fall back to the provided string.
  }
  return `${fallback} (HTTP ${response.status})`;
}

export function VigilRealtimeProvider({ children }: { children: ReactNode }) {
  const [cameraStatuses, setCameraStatuses] = useState<Map<string, LiveCamera>>(new Map());
  const [systemStatus, setSystemStatus] = useState<string>('offline');
  const [systemStats, setSystemStats] = useState<SystemStats | null>(null);
  const [isPolling, setIsPolling] = useState(true);
  const [lastUpdate, setLastUpdate] = useState<string>(new Date().toISOString());
  const [offlineMode, setOfflineMode] = useState(false);
  const [incidents, setIncidents] = useState<Incident[]>([]);
  const [soundEnabled, setSoundEnabled] = useState(true);
  const [lastIncomingIncidentId, setLastIncomingIncidentId] = useState<string | null>(null);

  const socketRef = useRef<Socket | null>(null);
  const incidentsRef = useRef<Incident[]>([]);
  const alertedIncidentsRef = useRef(new Set<string>());
  const hasLoadedInitialIncidentsRef = useRef(false);
  const offlineModeRef = useRef(false);
  // Burst-protection: collapses multiple incidents in a short window into a
  // single "+N more" toast so a flurry doesn't spam the operator.
  const recentToastTimestampsRef = useRef<number[]>([]);

  const playAlertSound = useCallback(() => {
    if (!soundEnabled) return;
    try {
      const audio = new Audio('/alert.mp3');
      audio.volume = 0.5;
      void audio.play().catch(() => undefined);
    } catch {
      // Audio can be blocked by browser policy; this is not fatal.
    }
  }, [soundEnabled]);

  const showIncidentToast = useCallback((incident: Incident) => {
    const meta = getIncidentMeta(incident.type, {
      peopleCount: incident.people_count,
      vehicleCount: incident.vehicle_count,
      description: incident.description,
    });
    const styles = getIncidentToneStyles(meta.tone);
    const IconComponent = meta.alertIcon;

    toast.custom((t) => (
      <div className={`w-[360px] sm:w-[390px] relative overflow-hidden rounded-2xl border ${styles.notificationBorder} bg-white/95 dark:bg-[#1a1020]/95 backdrop-blur-md shadow-[0_14px_45px_rgba(0,0,0,0.18)] p-4 pr-12 flex gap-3 pointer-events-auto transition-all duration-300 animate-in slide-in-from-top-2 fade-in-0`}>
        <div className={`shrink-0 mt-0.5 w-9 h-9 rounded-full ${styles.notificationIconSurface} flex items-center justify-center`}>
          <IconComponent className={`w-5 h-5 ${styles.notificationIconText} animate-pulse`} />
        </div>

        <div className="flex-1 min-w-0">
          <p className={`text-sm font-semibold ${styles.notificationIconText}`}>
            New {meta.label.toUpperCase()} Incident
          </p>
          <p className="text-xs text-gray-700 dark:text-gray-300 mt-0.5 truncate">
            {incident.location || 'Unknown location'}
          </p>
          <p className="text-xs text-gray-600 dark:text-gray-400 mt-1 line-clamp-2">{meta.summary}</p>

          <div className="flex justify-end mt-2">
            <button
              onClick={(event) => {
                event.stopPropagation();
                toast.dismiss(t);
              }}
              className="h-8 px-3 rounded-lg bg-slate-900 hover:bg-slate-800 dark:bg-white/10 dark:hover:bg-white/15 text-white text-xs font-semibold transition-colors"
            >
              View
            </button>
          </div>
        </div>

        <button
          onClick={(event) => {
            event.stopPropagation();
            toast.dismiss(t);
          }}
          className="absolute top-2 right-2 p-1.5 text-gray-500 hover:text-red-600 dark:text-gray-300 dark:hover:text-red-300 rounded-full hover:bg-gray-100/80 dark:hover:bg-white/10 transition-colors"
          aria-label="Remove notification"
        >
          <X className="w-4 h-4" />
        </button>
      </div>
    ), { duration: 8000 });
  }, []);

  const processIncomingIncident = useCallback((rawIncident: Incident, shouldNotify: boolean) => {
    const incident = normalizeIncident(rawIncident);
    const exists = incidentsRef.current.some((current) => current.id === incident.id);

    if (shouldNotify && !exists && !['resolved', 'rejected'].includes(incident.status)) {
      if (!alertedIncidentsRef.current.has(incident.id)) {
        alertedIncidentsRef.current.add(incident.id);

        // Burst-protection: if more than 2 incident toasts have fired in the
        // last 2 seconds, suppress this one to a single rolling "+1 more"
        // toast. Keeps the demo from drowning the operator in pop-ups.
        const now = Date.now();
        const recent = recentToastTimestampsRef.current.filter(
          (timestamp) => now - timestamp < 2000,
        );
        if (recent.length >= 2) {
          toast.info(`+1 more incident — ${incident.location || 'unknown location'}`, {
            duration: 4000,
          });
        } else {
          playAlertSound();
          showIncidentToast(incident);
        }
        recent.push(now);
        recentToastTimestampsRef.current = recent;
      }
      setLastIncomingIncidentId(incident.id);
    }

    setIncidents((previous) => {
      const next = upsertIncident(previous, incident);
      incidentsRef.current = next;
      return next;
    });
  }, [playAlertSound, showIncidentToast]);

  const refreshStatus = useCallback(async () => {
    const [camerasResponse, offlineResponse, healthResponse, systemStatsResponse] = await Promise.all([
      apiFetch('/api/cameras'),
      apiFetch('/api/offline-mode'),
      apiFetch('/api/system/health'),
      apiFetch('/api/system-stats'),
    ]);

    if (!camerasResponse.ok) {
      throw new Error(await extractErrorMessage(camerasResponse, 'Failed to fetch cameras'));
    }

    const cameras = await camerasResponse.json();
    const nextMap = new Map<string, LiveCamera>();
    if (Array.isArray(cameras)) {
      cameras.forEach((camera) => {
        const normalized = normalizeCamera(camera);
        if (!normalized.enabled) {
          nextMap.delete(normalized.id);
          return;
        }
        nextMap.set(normalized.id, normalized);
      });
    }
    setCameraStatuses(nextMap);
    setLastUpdate(new Date().toISOString());

    if (offlineResponse.ok) {
      const data = await offlineResponse.json();
      setOfflineMode(Boolean(data.offline_mode));
    }

    if (healthResponse.ok) {
      const data = await healthResponse.json();
      setSystemStatus(data?.ok ? 'operational' : 'offline');
    } else {
      setSystemStatus('offline');
    }

    if (systemStatsResponse.ok) {
      const data = await systemStatsResponse.json();
      setSystemStats(data && typeof data === 'object' ? data as SystemStats : null);
    } else {
      setSystemStats(null);
    }
  }, []);

  const fetchIncidents = useCallback(async () => {
    const response = await apiFetch('/api/incidents');
    if (!response.ok) {
      throw new Error(await extractErrorMessage(response, 'Failed to fetch incidents'));
    }
    const data = await response.json();
    if (!Array.isArray(data)) return;

    const normalized = data.map((incident) => normalizeIncident(incident));
    incidentsRef.current = normalized;
    setIncidents(normalized);

    if (!hasLoadedInitialIncidentsRef.current) {
      normalized.forEach((incident) => alertedIncidentsRef.current.add(incident.id));
      hasLoadedInitialIncidentsRef.current = true;
    }
  }, []);

  useEffect(() => {
    const token = getAuthToken();
    if (!token) return;
    let cancelled = false;

    const bootstrap = async () => {
      try {
        await Promise.all([refreshStatus(), fetchIncidents()]);
      } catch {
        if (!cancelled) {
          setSystemStatus('offline');
          setCameraStatuses(new Map());
          setSystemStats(null);
        }
      }
    };

    void bootstrap();
    if (!isPolling) return () => {
      cancelled = true;
    };

    const interval = window.setInterval(() => {
      void Promise.all([refreshStatus(), fetchIncidents()]).catch(() => {
        setSystemStatus('offline');
      });
    }, 60000);

    return () => {
      cancelled = true;
      window.clearInterval(interval);
    };
  }, [fetchIncidents, isPolling, refreshStatus]);

  // Keep a ref in sync with offlineMode so the socket handler reads the
  // freshest value without forcing the socket effect to re-subscribe on every
  // toggle. Pre-fix, flipping offlineMode tore down + recreated the socket.
  useEffect(() => {
    offlineModeRef.current = offlineMode;
  }, [offlineMode]);

  useEffect(() => {
    const token = getAuthToken();
    if (!token) return;

    const socket = io(socketBaseUrl(), {
      transports: ['websocket', 'polling'],
      auth: { token },
    });
    socketRef.current = socket;

    socket.on('camera_update', (camera: LiveCamera) => {
      const normalized = normalizeCamera(camera);
      setCameraStatuses((previous) => {
        const next = new Map(previous);
        if (!normalized.enabled) {
          next.delete(normalized.id);
          return next;
        }
        next.set(normalized.id, normalized);
        return next;
      });
      setLastUpdate(new Date().toISOString());
      setSystemStatus('operational');
    });

    socket.on('incident_update', (incident: Incident) => {
      if (!offlineModeRef.current) {
        processIncomingIncident(incident, true);
      }
    });

    socket.on('incidents_cleared', () => {
      setIncidents([]);
      incidentsRef.current = [];
      setLastIncomingIncidentId(null);
    });

    socket.on('connect_error', () => {
      setSystemStatus('offline');
    });

    return () => {
      socket.disconnect();
      socketRef.current = null;
    };
    // processIncomingIncident is itself stable (memoised); leaving it in the
    // dep array is fine but offlineMode is now intentionally absent.
  }, [processIncomingIncident]);

  const toggleOfflineMode = useCallback(async () => {
    const response = await apiFetch('/api/offline-mode', {
      method: 'POST',
      headers: buildAuthHeaders({ 'Content-Type': 'application/json' }),
      body: JSON.stringify({ offline_mode: !offlineMode }),
    });
    if (!response.ok) {
      throw new Error(await extractErrorMessage(response, 'Failed to toggle offline mode'));
    }
    const data = await response.json();
    setOfflineMode(Boolean(data.offline_mode));
    await refreshStatus();
  }, [offlineMode, refreshStatus]);

  const resolveIncident = useCallback(async (id: string, resolutionType: 'resolved' | 'rejected' = 'resolved') => {
    const response = await apiFetch(`/api/incidents/${id}/resolve`, {
      method: 'POST',
      headers: buildAuthHeaders({ 'Content-Type': 'application/json' }),
      body: JSON.stringify({ resolution_type: resolutionType }),
    });

    if (response.status === 404) {
      setIncidents((previous) => {
        const next = previous.filter((incident) => incident.id !== id);
        incidentsRef.current = next;
        return next;
      });
      toast.info('Incident no longer exists — it may have been updated by someone else.');
      return;
    }
    if (!response.ok) {
      throw new Error(await extractErrorMessage(response, 'Failed to resolve incident'));
    }

    const data = await response.json();
    if (data?.incident) {
      const normalizedIncident = normalizeIncident(data.incident);
      setIncidents((previous) => {
        const next = upsertIncident(previous, normalizedIncident);
        incidentsRef.current = next;
        return next;
      });
    } else {
      setIncidents((previous) => previous.map((incident) => incident.id === id ? { ...incident, status: resolutionType, resolution_type: resolutionType } : incident));
    }
    toast.success(`Incident marked as ${resolutionType.replace('_', ' ')}`);
  }, []);

  const dismissIncident = useCallback(async (id: string) => {
    await resolveIncident(id, 'rejected');
  }, [resolveIncident]);

  const acknowledgeIncident = useCallback(async (id: string) => {
    const response = await apiFetch(`/api/incidents/${id}/ack`, {
      method: 'POST',
      headers: buildAuthHeaders({ 'Content-Type': 'application/json' }),
      body: JSON.stringify({}),
    });
    if (response.status === 404) {
      setIncidents((previous) => {
        const next = previous.filter((incident) => incident.id !== id);
        incidentsRef.current = next;
        return next;
      });
      toast.info('Incident no longer exists — it may have been updated by someone else.');
      return;
    }
    if (!response.ok) {
      throw new Error(await extractErrorMessage(response, 'Failed to acknowledge incident'));
    }

    const data = await response.json();
    if (data?.incident) {
      const normalizedIncident = normalizeIncident(data.incident);
      setIncidents((previous) => {
        const next = upsertIncident(previous, normalizedIncident);
        incidentsRef.current = next;
        return next;
      });
    }
    toast.success('Incident acknowledged');
  }, []);

  const confirmIncident = useCallback(async (id: string) => {
    const response = await apiFetch(`/api/incidents/${id}/feedback`, {
      method: 'POST',
      headers: buildAuthHeaders({ 'Content-Type': 'application/json' }),
      body: JSON.stringify({ feedback_type: 'confirm' }),
    });
    if (response.status === 404) {
      setIncidents((previous) => {
        const next = previous.filter((incident) => incident.id !== id);
        incidentsRef.current = next;
        return next;
      });
      toast.info('Incident no longer exists — it may have been updated by someone else.');
      return;
    }
    if (!response.ok) {
      throw new Error(await extractErrorMessage(response, 'Failed to submit feedback'));
    }

    const data = await response.json();
    if (data?.incident) {
      const normalizedIncident = normalizeIncident(data.incident);
      setIncidents((previous) => {
        const next = upsertIncident(previous, normalizedIncident);
        incidentsRef.current = next;
        return next;
      });
    }
    toast.success('Incident verified as True Positive');
  }, []);

  const rejectIncident = useCallback(async (id: string) => {
    const response = await apiFetch(`/api/incidents/${id}/feedback`, {
      method: 'POST',
      headers: buildAuthHeaders({ 'Content-Type': 'application/json' }),
      body: JSON.stringify({ feedback_type: 'reject' }),
    });
    if (response.status === 404) {
      setIncidents((previous) => {
        const next = previous.filter((incident) => incident.id !== id);
        incidentsRef.current = next;
        return next;
      });
      toast.info('Incident no longer exists — it may have been updated by someone else.');
      return;
    }
    if (!response.ok) {
      throw new Error(await extractErrorMessage(response, 'Failed to submit feedback'));
    }

    const data = await response.json();
    if (data?.incident) {
      const normalizedIncident = normalizeIncident(data.incident);
      setIncidents((previous) => {
        const next = upsertIncident(previous, normalizedIncident);
        incidentsRef.current = next;
        return next;
      });
    }
    toast.success('Incident rejected as False Positive');
  }, []);

  const dispatchIncident = useCallback(async (id: string, securityId: string) => {
    const response = await apiFetch(`/api/incidents/${id}/dispatch`, {
      method: 'POST',
      headers: buildAuthHeaders({ 'Content-Type': 'application/json' }),
      body: JSON.stringify({ security_id: securityId }),
    });
    if (response.status === 404) {
      setIncidents((previous) => {
        const next = previous.filter((incident) => incident.id !== id);
        incidentsRef.current = next;
        return next;
      });
      toast.info('Incident no longer exists — it may have been updated by someone else.');
      return;
    }
    if (!response.ok) {
      throw new Error(await extractErrorMessage(response, 'Failed to dispatch incident'));
    }

    const data = await response.json();
    if (data?.incident) {
      const normalizedIncident = normalizeIncident(data.incident);
      setIncidents((previous) => {
        const next = upsertIncident(previous, normalizedIncident);
        incidentsRef.current = next;
        return next;
      });
    }
    toast.success('Incident dispatched successfully');
  }, []);

  const commentIncident = useCallback(async (id: string, comment: string) => {
    const response = await apiFetch(`/api/incidents/${id}/comment`, {
      method: 'POST',
      headers: buildAuthHeaders({ 'Content-Type': 'application/json' }),
      body: JSON.stringify({ comment }),
    });
    if (response.status === 404) {
      setIncidents((previous) => {
        const next = previous.filter((incident) => incident.id !== id);
        incidentsRef.current = next;
        return next;
      });
      toast.info('Incident no longer exists — it may have been updated by someone else.');
      return;
    }
    if (!response.ok) {
      throw new Error(await extractErrorMessage(response, 'Failed to add incident comment'));
    }

    const data = await response.json();
    if (data?.incident) {
      const normalizedIncident = normalizeIncident(data.incident);
      setIncidents((previous) => {
        const next = upsertIncident(previous, normalizedIncident);
        incidentsRef.current = next;
        return next;
      });
    }
    toast.success('Incident note saved');
  }, []);

  const dismissAllIncidents = useCallback(async () => {
    const response = await apiFetch('/api/incidents/ack-all', {
      method: 'POST',
      headers: buildAuthHeaders({ 'Content-Type': 'application/json' }),
      body: JSON.stringify({}),
    });
    if (!response.ok) {
      throw new Error(await extractErrorMessage(response, 'Failed to dismiss all incidents'));
    }

    setIncidents((previous) => previous.map((incident) => ['detected', 'active', 'dispatched'].includes(incident.status) ? { ...incident, status: 'acknowledged' } : incident));
    toast.info('All open incidents acknowledged');
  }, []);

  const toggleSound = useCallback(() => {
    setSoundEnabled((previous) => {
      const next = !previous;
      toast.info(next ? 'Alert sounds enabled' : 'Alert sounds disabled');
      return next;
    });
  }, []);

  const value = useMemo<VigilRealtimeContextValue>(() => ({
    cameraStatuses,
    systemStatus,
    systemStats,
    lastUpdate,
    isPolling,
    offlineMode,
    incidents,
    activeIncidents: incidents.filter((incident) => ['detected', 'active', 'dispatched', 'acknowledged'].includes(incident.status)),
    soundEnabled,
    lastIncomingIncidentId,
    getCameraStatus: (cameraId: string) => cameraStatuses.get(cameraId),
    togglePolling: () => setIsPolling((previous) => !previous),
    refreshStatus,
    toggleOfflineMode,
    resolveIncident,
    dismissIncident,
    acknowledgeIncident,
    dispatchIncident,
    commentIncident,
    toggleSound,
    dismissAllIncidents,
    confirmIncident,
    rejectIncident,
  }), [
    cameraStatuses,
    systemStatus,
    systemStats,
    lastUpdate,
    isPolling,
    offlineMode,
    incidents,
    soundEnabled,
    lastIncomingIncidentId,
    refreshStatus,
    toggleOfflineMode,
    resolveIncident,
    dismissIncident,
    acknowledgeIncident,
    dispatchIncident,
    commentIncident,
    toggleSound,
    dismissAllIncidents,
    confirmIncident,
    rejectIncident,
  ]);

  return (
    <VigilRealtimeContext.Provider value={value}>
      {children}
    </VigilRealtimeContext.Provider>
  );
}

export function useVigilRealtime() {
  const context = useContext(VigilRealtimeContext);
  if (!context) {
    throw new Error('useVigilRealtime must be used inside VigilRealtimeProvider');
  }
  return context;
}
