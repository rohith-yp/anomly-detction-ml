import { useEffect, useMemo, useState } from 'react';
import { motion } from 'motion/react';
import { toast } from 'sonner';
import {
  AlertCircle,
  CheckCircle,
  Clock,
  Eye,
  FileText,
  MapPin,
  UserPlus,
  User,
  Users,
  XCircle,
} from 'lucide-react';

import { Badge } from './ui/badge';
import { Button } from './ui/button';
import { Dialog, DialogContent, DialogDescription, DialogHeader, DialogTitle } from './ui/dialog';
import { Select, SelectContent, SelectItem, SelectTrigger, SelectValue } from './ui/select';
import { Tabs, TabsContent, TabsList, TabsTrigger } from './ui/tabs';
import { Textarea } from './ui/textarea';
import { vigilClasses } from './vigil-theme';
import { HlsVideoPlayer } from './HlsVideoPlayer';
import { apiFetch, withApiBase } from '../utils/api';
import { getIncidentMeta, getIncidentToneStyles } from '../utils/incidentMeta';
import { useI18n } from '../i18n/I18nProvider';

import type { Incident } from '../hooks/useRealtimeIncidents';

interface IncidentDetailModalProps {
  incident: Incident | null;
  isOpen: boolean;
  onClose: () => void;
  onDismiss?: (id: string) => void;
  onConfirm?: (id: string) => void;
  onReject?: (id: string) => void;
  onDispatch?: (id: string, userId: string) => Promise<void> | void;
  onAcknowledge?: (id: string) => Promise<void> | void;
  onComment?: (id: string, comment: string) => Promise<void> | void;
  onResolve?: (id: string, type?: 'resolved' | 'rejected') => Promise<void> | void;
  userRole?: string;
  userName?: string;
}

type IncidentAction = NonNullable<Incident['actions']>[number];
type ResponderOption = {
  id: string;
  name: string;
  role: string;
  status: string;
  phone?: string;
};

const getSeverityColor = (severity: string) => {
  if (severity === 'critical') return 'bg-red-600 text-white';
  if (severity === 'high') return 'bg-orange-600 text-white';
  if (severity === 'medium') return 'bg-amber-600 text-white';
  return 'bg-blue-600 text-white';
};

const getStatusBadgeClass = (status: string) => {
  if (status === 'detected') return 'bg-amber-500/20 text-amber-400 border-amber-500/30';
  if (status === 'active') return 'bg-red-500/20 text-red-400 border-red-500/30';
  if (status === 'acknowledged') return 'bg-purple-500/20 text-purple-300 border-purple-500/30';
  if (status === 'dispatched') return 'bg-blue-500/20 text-blue-300 border-blue-500/30';
  if (status === 'resolved') return 'bg-green-500/20 text-green-400 border-green-500/30';
  if (status === 'rejected') return 'bg-slate-500/20 text-slate-300 border-slate-500/30';
  return 'bg-gray-500/20 text-gray-300 border-gray-500/30';
};

const formatRelativeTime = (timestamp?: string) => {
  if (!timestamp) return 'just now';
  const parsed = Date.parse(timestamp);
  if (Number.isNaN(parsed)) return timestamp;

  const diffSeconds = Math.max(0, Math.floor((Date.now() - parsed) / 1000));
  if (diffSeconds < 60) return `${diffSeconds}s ago`;
  if (diffSeconds < 3600) return `${Math.floor(diffSeconds / 60)}m ago`;
  if (diffSeconds < 86400) return `${Math.floor(diffSeconds / 3600)}h ago`;
  return `${Math.floor(diffSeconds / 86400)}d ago`;
};

const formatActionLabel = (action: IncidentAction) => {
  if (action.action_type === 'detect') {
    return action.note || 'Incident detected by the model';
  }
  if (action.action_type === 'acknowledge') {
    return 'Incident acknowledged';
  }
  if (action.action_type === 'dispatch') {
    return action.target_user_name
      ? `Dispatched to ${action.target_user_name}`
      : 'Incident dispatched';
  }
  if (action.action_type === 'resolve') {
    return 'Incident resolved';
  }
  if (action.action_type === 'reject') {
    return 'Incident rejected';
  }
  if (action.action_type === 'comment') {
    return action.note || 'Comment added';
  }
  if (action.action_type === 'feedback-label') {
    if (action.note === 'confirm') return 'Marked as verified';
    if (action.note === 'reject') return 'Marked as false alarm';
    return action.note ? `Feedback recorded: ${action.note}` : 'Feedback recorded';
  }
  return action.action_type.replace(/[-_]/g, ' ');
};

const formatActionActor = (action: IncidentAction) => {
  return action.actor_name || action.target_user_name || 'System';
};

export function IncidentDetailModal({
  incident,
  isOpen,
  onClose,
  onDismiss,
  onConfirm,
  onReject,
  onDispatch,
  onAcknowledge,
  onComment,
  onResolve,
  userRole = 'admin',
}: IncidentDetailModalProps) {
  const { t } = useI18n();
  const [notes, setNotes] = useState('');
  const [isSavingNote, setIsSavingNote] = useState(false);
  const [responders, setResponders] = useState<ResponderOption[]>([]);
  const [selectedResponderId, setSelectedResponderId] = useState('');
  const [isLoadingResponders, setIsLoadingResponders] = useState(false);
  const [isDispatching, setIsDispatching] = useState(false);

  useEffect(() => {
    if (!isOpen) {
      setNotes('');
      setIsSavingNote(false);
      setSelectedResponderId('');
      setIsDispatching(false);
    }
  }, [isOpen]);

  const videoUrl = useMemo(() => {
    if (!incident) return '';
    const artifactClip = incident.artifacts?.find((artifact) => ['clip', 'video'].includes(String(artifact?.artifact_kind || '')));
    const rawPath =
      incident.evidence_clip_url
      || artifactClip?.public_url
      || incident.video_public_url
      || (incident as Incident & { video_url?: string; videoUrl?: string; videoPath?: string; video?: string }).video_url
      || (incident as Incident & { video_url?: string; videoUrl?: string; videoPath?: string; video?: string }).videoUrl
      || (incident as Incident & { video_url?: string; videoUrl?: string; videoPath?: string; video?: string }).videoPath
      || (incident as Incident & { video_url?: string; videoUrl?: string; videoPath?: string; video?: string }).video
      || '';

    return withApiBase(rawPath);
  }, [incident]);

  const preClipUrl = useMemo(() => {
    if (!incident) return '';
    const artifactPre = incident.artifacts?.find((artifact) => artifact?.artifact_kind === 'pre_clip');
    const rawPath = incident.pre_clip_url || artifactPre?.public_url || '';
    return rawPath ? withApiBase(rawPath) : '';
  }, [incident]);

  const postClipUrl = useMemo(() => {
    if (!incident) return '';
    const artifactPost = incident.artifacts?.find((artifact) => artifact?.artifact_kind === 'post_clip');
    const rawPath = incident.post_clip_url || artifactPost?.public_url || '';
    return rawPath ? withApiBase(rawPath) : '';
  }, [incident]);

  const hasPrePost = Boolean(preClipUrl || postClipUrl);
  const [evidenceTab, setEvidenceTab] = useState<'combined' | 'pre' | 'post'>('combined');

  useEffect(() => {
    setEvidenceTab(hasPrePost ? 'pre' : 'combined');
  }, [incident?.id, hasPrePost]);

  const activeEvidenceUrl =
    evidenceTab === 'pre' && preClipUrl
      ? preClipUrl
      : evidenceTab === 'post' && postClipUrl
        ? postClipUrl
        : videoUrl;

  const activityLog = useMemo(() => {
    if (!incident?.actions?.length) return [];
    return [...incident.actions].map((action) => ({
      id: action.id,
      label: formatActionLabel(action),
      actor: formatActionActor(action),
      relativeTime: formatRelativeTime(action.created_at),
      createdAt: action.created_at,
      isSystem: !action.actor_user_id,
      note: action.note || '',
    }));
  }, [incident]);

  const role = userRole.toLowerCase();
  const isClosed = !incident || incident.status === 'resolved' || incident.status === 'rejected';
  const canDispatch = Boolean(incident) && role !== 'security' && !isClosed && incident.status !== 'dispatched' && Boolean(onDispatch);
  const activeResponders = responders.filter((responder) => responder.status === 'active');

  useEffect(() => {
    if (!isOpen || !canDispatch) {
      return;
    }

    let cancelled = false;
    setIsLoadingResponders(true);

    void apiFetch('/api/security')
      .then(async (response) => {
        if (!response.ok) {
          throw new Error('Failed to load responders');
        }
        const payload = await response.json();
        if (!cancelled) {
          setResponders(Array.isArray(payload) ? payload : []);
        }
      })
      .catch(() => {
        if (!cancelled) {
          setResponders([]);
        }
      })
      .finally(() => {
        if (!cancelled) {
          setIsLoadingResponders(false);
        }
      });

    return () => {
      cancelled = true;
    };
  }, [canDispatch, isOpen]);

  useEffect(() => {
    if (!canDispatch || selectedResponderId || activeResponders.length !== 1) {
      return;
    }
    setSelectedResponderId(activeResponders[0].id);
  }, [activeResponders, canDispatch, selectedResponderId]);

  if (!incident) return null;

  const isAwaitingReview = incident.status === 'detected' || incident.status === 'active';
  const isAssigned = incident.status === 'acknowledged' || incident.status === 'dispatched';
  const incidentMeta = getIncidentMeta(incident.type, {
    peopleCount: incident.people_count,
    vehicleCount: incident.vehicle_count,
    description: incident.description,
  });
  const violencePeopleCount = incidentMeta.kind === 'violence' ? Number(incident.people_count || 0) : 0;
  const crashVehicleCount = incidentMeta.kind === 'crash' ? Number(incident.vehicle_count || 0) : 0;
  const toneStyles = getIncidentToneStyles(incidentMeta.tone);
  const TypeIcon = incidentMeta.listIcon;
  const assignedResponder =
    incident.assigned_security
    || incident.dispatched_to?.[incident.dispatched_to.length - 1]?.user_name
    || incident.ack_by
    || 'Unassigned';
  const dispatchHelperText = isLoadingResponders
    ? 'Loading active responders...'
    : activeResponders.length === 0
      ? 'Dispatch needs an active officer or security user. Add one in Users first.'
      : 'Admins can assign responders, but only officer/security users can be dispatched.';

  const handleAcknowledge = async () => {
    if (!onAcknowledge) return;
    try {
      await onAcknowledge(incident.id);
      onClose();
    } catch (error) {
      toast.error(error instanceof Error ? error.message : 'Failed to acknowledge incident');
    }
  };

  const handleResolve = async (resolutionType: 'resolved' | 'rejected') => {
    if (!onResolve) return;
    try {
      await onResolve(incident.id, resolutionType);
      onClose();
    } catch (error) {
      toast.error(error instanceof Error ? error.message : 'Failed to update incident');
    }
  };

  const handleDismiss = async () => {
    if (!onDismiss && !onResolve) return;
    try {
      if (onDismiss) {
        await onDismiss(incident.id);
      } else if (onResolve) {
        await onResolve(incident.id, 'rejected');
      }
      onClose();
    } catch (error) {
      toast.error(error instanceof Error ? error.message : 'Failed to dismiss incident');
    }
  };

  const handleDispatch = async () => {
    if (!onDispatch) return;
    if (!selectedResponderId) {
      toast.error('Select a responder before dispatching.');
      return;
    }

    setIsDispatching(true);
    try {
      await onDispatch(incident.id, selectedResponderId);
      onClose();
    } catch (error) {
      toast.error(error instanceof Error ? error.message : 'Failed to dispatch incident');
    } finally {
      setIsDispatching(false);
    }
  };

  const handleSaveNote = async () => {
    const trimmed = notes.trim();
    if (!trimmed) {
      toast.error('Enter a note before saving.');
      return;
    }
    if (!onComment) {
      toast.error('Incident note support is not available.');
      return;
    }

    setIsSavingNote(true);
    try {
      await onComment(incident.id, trimmed);
      setNotes('');
    } catch (error) {
      toast.error(error instanceof Error ? error.message : 'Failed to save incident note');
    } finally {
      setIsSavingNote(false);
    }
  };

  return (
    <Dialog open={isOpen} onOpenChange={onClose}>
      <DialogContent
        className={`h-auto max-h-[92vh] w-full max-w-2xl overflow-y-auto border-2 border-cyan-500 bg-white p-4 shadow-2xl dark:bg-gray-950/95 md:max-w-3xl md:p-6 lg:max-w-4xl ${vigilClasses.card}`}
        >
          <DialogHeader>
            <div className="flex flex-col gap-4 lg:flex-row lg:items-start lg:justify-between">
              <div className="flex items-start gap-4">
              <div className={`flex h-16 w-16 items-center justify-center rounded-lg ${toneStyles.iconSurface} ${toneStyles.iconText}`}>
                <TypeIcon className="h-8 w-8" />
              </div>
              <div>
                <DialogTitle className={`flex items-center gap-3 text-3xl ${vigilClasses.textPrimary}`}>
                  {incident.id}
                  <Badge variant="destructive" className="text-xs uppercase tracking-wide">
                    {role}
                  </Badge>
                </DialogTitle>
                <DialogDescription className={`${vigilClasses.textMuted} mt-2`}>
                  {incidentMeta.summary || 'AI-detected incident requiring review.'}
                </DialogDescription>
                <div className="mt-3 flex flex-wrap items-center gap-2">
                  <Badge className={getSeverityColor(incident.severity)}>
                    {incident.severity.toUpperCase()}
                  </Badge>
                  <Badge className={toneStyles.badge}>
                    {incidentMeta.detectionLabel}
                  </Badge>
                  {violencePeopleCount > 0 && (
                    <Badge className="border-red-500/30 bg-red-500/10 text-red-400">
                      YOLO: {violencePeopleCount} {violencePeopleCount === 1 ? 'person' : 'people'}
                    </Badge>
                  )}
                  {crashVehicleCount > 0 && (
                    <Badge className="border-orange-500/30 bg-orange-500/10 text-orange-400">
                      YOLO: {crashVehicleCount} {crashVehicleCount === 1 ? 'vehicle' : 'vehicles'}
                    </Badge>
                  )}
                  <Badge className={getStatusBadgeClass(incident.status)}>
                    {incident.status.toUpperCase()}
                  </Badge>
                </div>
                </div>
              </div>

              {!isClosed && (
                <div className="flex min-w-[280px] flex-1 flex-col gap-3 lg:max-w-xl lg:items-end">
                  <div className="flex flex-wrap gap-2 lg:justify-end">
                    {role === 'security' && isAwaitingReview && (
                      <Button onClick={handleAcknowledge} className="bg-blue-600 hover:bg-blue-700">
                        <MapPin className="mr-2 h-4 w-4" />
                        Acknowledge
                      </Button>
                    )}
                    {role === 'security' && isAssigned && (
                      <>
                        <Button onClick={() => void handleResolve('resolved')} className="bg-green-600 hover:bg-green-700">
                          <CheckCircle className="mr-2 h-4 w-4" />
                          Resolve
                        </Button>
                        <Button onClick={() => void handleDismiss()} className="bg-orange-600 hover:bg-orange-700">
                          <AlertCircle className="mr-2 h-4 w-4" />
                          Dismiss
                        </Button>
                      </>
                    )}
                    {role !== 'security' && isAwaitingReview && onConfirm && (
                      <Button
                        onClick={() => {
                          onConfirm(incident.id);
                          onClose();
                        }}
                        className="bg-green-600 hover:bg-green-700"
                      >
                        <CheckCircle className="mr-2 h-4 w-4" />
                        Verify
                      </Button>
                    )}
                    {role !== 'security' && isAwaitingReview && onReject && (
                      <Button
                        onClick={() => {
                          onReject(incident.id);
                          onClose();
                        }}
                        className="bg-amber-600 hover:bg-amber-700"
                      >
                        <XCircle className="mr-2 h-4 w-4" />
                        False Alarm
                      </Button>
                    )}
                    {role !== 'security' && onResolve && (
                      <Button onClick={() => void handleResolve('resolved')} className="bg-cyan-600 hover:bg-cyan-700">
                        <CheckCircle className="mr-2 h-4 w-4" />
                        Resolve
                      </Button>
                    )}
                    {role !== 'security' && (onDismiss || onResolve) && (
                      <Button onClick={() => void handleDismiss()} className="bg-orange-600 hover:bg-orange-700">
                        <AlertCircle className="mr-2 h-4 w-4" />
                        Dismiss
                      </Button>
                    )}
                  </div>

                  {canDispatch && (
                    <div className="flex w-full flex-col gap-2 lg:items-end">
                      <div className="flex w-full flex-col gap-2 sm:flex-row lg:max-w-md">
                        <Select value={selectedResponderId} onValueChange={setSelectedResponderId}>
                          <SelectTrigger className="flex-1" disabled={isLoadingResponders || activeResponders.length === 0}>
                            <SelectValue placeholder={isLoadingResponders ? t('incidents.loadingResponders') : t('incidents.selectResponder')} />
                          </SelectTrigger>
                          <SelectContent>
                            {activeResponders.map((responder) => (
                              <SelectItem key={responder.id} value={responder.id}>
                                {responder.name} ({responder.role})
                              </SelectItem>
                            ))}
                          </SelectContent>
                        </Select>
                        <Button
                          onClick={() => void handleDispatch()}
                          disabled={isDispatching || isLoadingResponders || !selectedResponderId}
                          className="bg-blue-600 hover:bg-blue-700"
                        >
                          <UserPlus className="mr-2 h-4 w-4" />
                          {isDispatching ? t('incidents.dispatching') : t('common.dispatch')}
                        </Button>
                      </div>
                      <p className={`text-xs ${vigilClasses.textMuted}`}>
                        {dispatchHelperText}
                      </p>
                    </div>
                  )}
                </div>
              )}
            </div>
          </DialogHeader>

        <div className="mt-6">
          <Tabs defaultValue="video" className="w-full">
            <TabsList className="grid h-12 w-full grid-cols-3">
              <TabsTrigger value="video">{t('incidents.tabVideo')}</TabsTrigger>
              <TabsTrigger value="details">{t('incidents.tabDetails')}</TabsTrigger>
              <TabsTrigger value="activity">{t('incidents.tabActivity')}</TabsTrigger>
            </TabsList>

            <TabsContent value="video" className="mt-4 space-y-4">
              {hasPrePost && (
                <div className="flex flex-wrap gap-2">
                  <Button
                    size="sm"
                    variant={evidenceTab === 'pre' ? 'default' : 'outline'}
                    onClick={() => setEvidenceTab('pre')}
                    disabled={!preClipUrl}
                    className="h-8"
                  >
                    {t('incidents.moment')}
                  </Button>
                  <Button
                    size="sm"
                    variant={evidenceTab === 'post' ? 'default' : 'outline'}
                    onClick={() => setEvidenceTab('post')}
                    disabled={!postClipUrl}
                    className="h-8"
                  >
                    {t('incidents.aftermath')}
                  </Button>
                  {videoUrl && (
                    <Button
                      size="sm"
                      variant={evidenceTab === 'combined' ? 'default' : 'outline'}
                      onClick={() => setEvidenceTab('combined')}
                      className="h-8"
                    >
                      {t('incidents.combined')}
                    </Button>
                  )}
                </div>
              )}
              <div className="relative aspect-video overflow-hidden rounded-lg border border-gray-800 bg-black">
                {activeEvidenceUrl ? (
                  <HlsVideoPlayer
                    key={`${incident.id}-${evidenceTab}`}
                    src={activeEvidenceUrl}
                    className="h-full w-full object-contain"
                    controls
                    autoPlay
                  />
                ) : (
                  <div className="absolute inset-0 flex items-center justify-center text-gray-400">
                    <p>{t('incidents.videoUnavailable')}</p>
                  </div>
                )}
              </div>
              {hasPrePost && (
                <p className="text-xs text-muted-foreground">
                  Moment: pre-incident window. Aftermath: forward-recorded window after the detection.
                </p>
              )}
            </TabsContent>

            <TabsContent value="details" className="mt-4 space-y-4">
              <div className="grid grid-cols-1 gap-4 md:grid-cols-2">
                <div className={`rounded-lg p-4 ${vigilClasses.card}`}>
                  <h4 className={`mb-3 text-sm font-medium ${vigilClasses.textMuted}`}>Incident Information</h4>
                  <div className="space-y-3">
                    <div>
                      <p className={`text-xs ${vigilClasses.textMuted}`}>Description</p>
                      <p className={vigilClasses.textPrimary}>{incidentMeta.summary || 'No description available.'}</p>
                    </div>
                    <div className="grid grid-cols-2 gap-3">
                      <div>
                        <p className={`text-xs ${vigilClasses.textMuted}`}>Type</p>
                        <p className={`${vigilClasses.textPrimary} capitalize`}>{incident.type}</p>
                      </div>
                      <div>
                        <p className={`text-xs ${vigilClasses.textMuted}`}>Severity</p>
                        <p className={`${vigilClasses.textPrimary} capitalize`}>{incident.severity}</p>
                      </div>
                    </div>
                    {violencePeopleCount > 0 && (
                      <div className="flex items-start gap-2 rounded-md border border-red-500/20 bg-red-500/10 p-3">
                        <Users className="mt-0.5 h-4 w-4 text-red-400" />
                        <div>
                          <p className={`text-xs ${vigilClasses.textMuted}`}>YOLO People Count</p>
                          <p className={vigilClasses.textPrimary}>
                            {violencePeopleCount} {violencePeopleCount === 1 ? 'person' : 'people'} involved
                            {incident.people_unique_count
                              ? ` (${incident.people_unique_count} tracked unique)`
                              : ''}
                          </p>
                        </div>
                      </div>
                    )}
                    {crashVehicleCount > 0 && (
                      <div className="flex items-start gap-2 rounded-md border border-orange-500/20 bg-orange-500/10 p-3">
                        <Users className="mt-0.5 h-4 w-4 text-orange-400" />
                        <div>
                          <p className={`text-xs ${vigilClasses.textMuted}`}>YOLO Vehicle Count</p>
                          <p className={vigilClasses.textPrimary}>
                            {crashVehicleCount} {crashVehicleCount === 1 ? 'vehicle' : 'vehicles'} involved
                            {incident.vehicle_peak_count && incident.vehicle_peak_count !== crashVehicleCount
                              ? ` (peak ${incident.vehicle_peak_count})`
                              : ''}
                          </p>
                        </div>
                      </div>
                    )}
                    <div>
                      <p className={`mb-1 text-xs ${vigilClasses.textMuted}`}>AI Confidence</p>
                      <div className="flex items-center gap-2">
                        <div className="h-2 flex-1 overflow-hidden rounded-full bg-gray-200 dark:bg-gray-800">
                          <div
                            className={`h-full ${
                              incident.confidence > 90
                                ? 'bg-green-500'
                                : incident.confidence > 80
                                  ? 'bg-cyan-500'
                                  : 'bg-amber-500'
                            }`}
                            style={{ width: `${incident.confidence}%` }}
                          />
                        </div>
                        <span className={vigilClasses.textPrimary}>{incident.confidence}%</span>
                      </div>
                    </div>
                  </div>
                </div>

                <div className={`rounded-lg p-4 ${vigilClasses.card}`}>
                  <h4 className={`mb-3 text-sm font-medium ${vigilClasses.textMuted}`}>Operations</h4>
                  <div className="space-y-3">
                    <div className="flex items-start gap-2">
                      <MapPin className="mt-0.5 h-4 w-4 text-cyan-400" />
                      <div>
                        <p className={`text-xs ${vigilClasses.textMuted}`}>Location</p>
                        <p className={vigilClasses.textPrimary}>{incident.location}</p>
                      </div>
                    </div>
                    <div className="flex items-start gap-2">
                      <Eye className="mt-0.5 h-4 w-4 text-cyan-400" />
                      <div>
                        <p className={`text-xs ${vigilClasses.textMuted}`}>Camera</p>
                        <p className={vigilClasses.textPrimary}>{incident.cameraId}</p>
                      </div>
                    </div>
                    <div className="flex items-start gap-2">
                      <Clock className="mt-0.5 h-4 w-4 text-cyan-400" />
                      <div>
                        <p className={`text-xs ${vigilClasses.textMuted}`}>Detected</p>
                        <p className={vigilClasses.textPrimary}>{incident.timestamp}</p>
                      </div>
                    </div>
                    <div className="flex items-start gap-2">
                      <User className="mt-0.5 h-4 w-4 text-cyan-400" />
                      <div>
                        <p className={`text-xs ${vigilClasses.textMuted}`}>Assigned / Acknowledged By</p>
                        <p className={vigilClasses.textPrimary}>{assignedResponder}</p>
                      </div>
                    </div>
                  </div>
                </div>
              </div>

              <div className={`rounded-lg p-4 ${vigilClasses.card}`}>
                <h4 className={`mb-3 text-sm font-medium ${vigilClasses.textMuted}`}>
                  <FileText className="mr-2 inline h-4 w-4" />
                  Analyst Note
                </h4>
                <Textarea
                  value={notes}
                  onChange={(event) => setNotes(event.target.value)}
                  placeholder={t('incidents.commentPlaceholder')}
                  className="min-h-[100px]"
                />
                <div className="mt-2 flex justify-end">
                  <Button
                    size="sm"
                    className="bg-cyan-600 hover:bg-cyan-700"
                    onClick={() => void handleSaveNote()}
                    disabled={isSavingNote}
                  >
                    Save Note
                  </Button>
                </div>
              </div>
            </TabsContent>

            <TabsContent value="activity" className="mt-4 space-y-3">
              {activityLog.length === 0 ? (
                <div className={`rounded-lg p-6 text-sm ${vigilClasses.card} ${vigilClasses.textMuted}`}>
                  No action history has been recorded for this incident yet.
                </div>
              ) : (
                activityLog.map((entry, index) => (
                  <motion.div
                    key={entry.id}
                    initial={{ opacity: 0, x: -20 }}
                    animate={{ opacity: 1, x: 0 }}
                    transition={{ delay: index * 0.05 }}
                    className={`flex items-start gap-3 rounded-lg p-3 ${vigilClasses.card}`}
                  >
                    <div
                      className={`flex h-8 w-8 items-center justify-center rounded-full ${
                        entry.isSystem ? 'bg-cyan-500/20 text-cyan-400' : 'bg-blue-500/20 text-blue-400'
                      }`}
                    >
                      {entry.isSystem ? (
                        <AlertCircle className="h-4 w-4" />
                      ) : (
                        <User className="h-4 w-4" />
                      )}
                    </div>
                    <div className="flex-1">
                      <div className="flex items-center justify-between">
                        <p className={`text-sm ${vigilClasses.textPrimary}`}>{entry.label}</p>
                        <span className={`text-xs ${vigilClasses.textMuted}`}>{entry.relativeTime}</span>
                      </div>
                      <p className={`mt-0.5 text-xs ${vigilClasses.textMuted}`}>{entry.actor}</p>
                      {entry.note && entry.note !== entry.label && (
                        <p className={`mt-1 text-xs ${vigilClasses.textMuted}`}>{entry.note}</p>
                      )}
                    </div>
                  </motion.div>
                ))
              )}
            </TabsContent>
          </Tabs>
        </div>
      </DialogContent>
    </Dialog>
  );
}
