import { useEffect, useState, type MouseEvent as ReactMouseEvent } from 'react';
import { motion, AnimatePresence } from 'motion/react';
import {
  Shield,
  Clock,
  MapPin,
  CheckCircle,
  XCircle,
  Radio,
  User,
  Navigation,
  ChevronRight,
  AlertCircle,
} from 'lucide-react';

import { Card, CardContent } from './ui/card';
import { Button } from './ui/button';
import { Badge } from './ui/badge';
import type { Incident } from '../hooks/useRealtimeIncidents';
import { getIncidentMeta, getIncidentToneStyles } from '../utils/incidentMeta';
import { useI18n } from '../i18n/I18nProvider';

interface DispatchesViewProps {
  role: 'admin' | 'officer' | 'security';
  incidents: Incident[];
  resolvedIncidents?: Incident[];
  title?: string;
  onResolve?: (id: string, type: 'resolved' | 'rejected') => void;
  onDismiss?: (id: string) => void;
  onDispatch?: (id: string, securityId: string) => void;
  onConfirm?: (id: string) => void;
  onReject?: (id: string) => void;
  onDismissAll?: () => void;
  onIncidentClick?: (id: string) => void;
}

type MissionCardProps = {
  incident: Incident;
  role: 'admin' | 'officer' | 'security';
  onConfirm?: (id: string) => void;
  onReject?: (id: string) => void;
  onResolve?: (id: string, type: 'resolved' | 'rejected') => void;
  onClick?: () => void;
  isDisabled?: boolean;
};

export function DispatchesView({
  role,
  incidents,
  resolvedIncidents = [],
  title,
  onResolve,
  onConfirm,
  onReject,
  onDismissAll,
  onIncidentClick,
}: DispatchesViewProps) {
  const { t } = useI18n();
  const resolvedTitle = title ?? t('incidents.activeMissions');
  const sortIncidents = (list: Incident[]) => [...list].sort((a, b) => {
    if (a.severity === 'critical' && b.severity !== 'critical') return -1;
    if (b.severity === 'critical' && a.severity !== 'critical') return 1;
    return new Date(b.timestamp).getTime() - new Date(a.timestamp).getTime();
  });

  const sortedActive = sortIncidents(incidents);
  const sortedResolved = sortIncidents(resolvedIncidents);
  const showSplitView = sortedResolved.length > 0;

  return (
    <div className="space-y-8">
      <section>
        <div className="mb-6 flex items-center justify-between">
          <div className="flex items-center gap-3">
            <div className="rounded-lg border border-blue-500/30 bg-blue-500/20 p-2">
              <Shield className="h-6 w-6 text-blue-400" />
            </div>
            <div>
              <h1 className="text-2xl font-bold tracking-tight">{resolvedTitle}</h1>
              {showSplitView && (
                <p className="mt-1 text-sm font-semibold uppercase tracking-wider text-blue-400">
                  {t('incidents.activeMissions')}
                </p>
              )}
            </div>
          </div>
          {role === 'admin' && onDismissAll && (
            <Button
              variant="outline"
              size="sm"
              onClick={onDismissAll}
              className="border-red-200 text-red-500 hover:bg-red-50 dark:border-red-900/30 dark:hover:bg-red-950/20"
            >
              <XCircle className="mr-2 h-4 w-4" />
              {t('incidents.dismissAll')}
            </Button>
          )}
        </div>

        <div className="grid grid-cols-1 gap-6 lg:grid-cols-2 xl:grid-cols-3">
          <AnimatePresence mode="popLayout">
            {sortedActive.map((incident) => (
              <MissionCard
                key={incident.id}
                incident={incident}
                role={role}
                onConfirm={onConfirm}
                onReject={onReject}
                onResolve={onResolve}
                onClick={() => onIncidentClick?.(incident.id)}
              />
            ))}
          </AnimatePresence>

          {sortedActive.length === 0 && (
            <div className="col-span-full flex flex-col items-center justify-center rounded-xl border-2 border-dashed border-gray-200 bg-white/50 p-12 text-center backdrop-blur-sm dark:border-gray-800 dark:bg-black/20">
              <Shield className="mb-4 h-12 w-12 text-gray-300 dark:text-gray-700" />
              <h3 className="text-lg font-medium text-gray-500">{t('dispatches.noActive')}</h3>
              <p className="text-gray-400">{t('dispatches.noActiveDesc')}</p>
            </div>
          )}
        </div>
      </section>

      {sortedResolved.length > 0 && (
        <section className="border-t border-gray-200 pt-8 dark:border-gray-800">
          <div className="mb-6 flex items-center gap-3 opacity-80">
            <div className="rounded-lg border border-green-500/20 bg-green-500/10 p-2">
              <CheckCircle className="h-5 w-5 text-green-500" />
            </div>
            <h2 className="text-xl font-bold tracking-tight text-gray-700 dark:text-gray-300">
              {t('dispatches.closedMissions')}
            </h2>
          </div>

          <div className="grid grid-cols-1 gap-6 opacity-75 transition-opacity hover:opacity-100 lg:grid-cols-2 xl:grid-cols-3">
            {sortedResolved.map((incident) => (
              <MissionCard
                key={incident.id}
                incident={incident}
                role={role}
                onConfirm={onConfirm}
                onReject={onReject}
                onResolve={onResolve}
                isDisabled
                onClick={() => onIncidentClick?.(incident.id)}
              />
            ))}
          </div>
        </section>
      )}
    </div>
  );
}

function MissionCard({
  incident,
  role,
  onConfirm,
  onReject,
  onResolve,
  onClick,
  isDisabled = false,
}: MissionCardProps) {
  const { t } = useI18n();
  const isCritical = incident.severity === 'critical';
  const isClosed = incident.status === 'resolved' || incident.status === 'rejected';
  const isAwaitingReview = incident.status === 'detected' || incident.status === 'active';
  const isAssigned = incident.status === 'dispatched' || incident.status === 'acknowledged';
  const incidentMeta = getIncidentMeta(incident.type, {
    peopleCount: incident.people_count,
    description: incident.description,
  });
  const toneStyles = getIncidentToneStyles(incidentMeta.tone);
  const AlertIcon = incidentMeta.alertIcon;
  const assignedResponder =
    incident.assigned_security
    || incident.dispatched_to?.[incident.dispatched_to.length - 1]?.user_name
    || incident.ack_by
    || t('dispatches.unassigned');

  const statusBadge = isDisabled
    ? incident.status === 'rejected'
      ? { label: t('incidents.rejected'), className: 'border-slate-500/50 bg-slate-500/10 text-slate-300' }
      : { label: t('incidents.resolved'), className: 'border-green-500/50 bg-green-500/10 text-green-400' }
    : incident.status === 'acknowledged'
      ? { label: t('incidents.acknowledged'), className: 'border-purple-500/50 bg-purple-500/10 text-purple-300' }
      : incident.status === 'dispatched'
        ? { label: t('incidents.dispatched'), className: 'border-blue-500/50 bg-blue-500/10 text-blue-300' }
        : incident.status === 'active'
          ? { label: t('incidents.active'), className: 'border-red-500/50 bg-red-500/10 text-red-400' }
          : { label: t('incidents.detected'), className: 'border-amber-500/50 bg-amber-500/10 text-amber-400' };

  return (
    <motion.div
      layout
      initial={{ opacity: 0, scale: 0.95 }}
      animate={{ opacity: 1, scale: 1 }}
      exit={{ opacity: 0, scale: 0.95 }}
      transition={{ duration: 0.2 }}
    >
      <Card
        className={`cursor-pointer overflow-hidden border-t-4 transition-all hover:shadow-lg ${
          isDisabled
            ? 'border-t-gray-400 bg-gray-50/50 grayscale-[0.5] dark:bg-gray-900/20'
            : isCritical
              ? 'border-t-red-500 shadow-red-500/10'
              : 'border-t-blue-500 shadow-blue-500/10'
        }`}
        onClick={onClick}
      >
        <div className="relative">
          <div
            className={`flex items-center justify-between px-4 py-2 ${
              isDisabled
                ? 'border-b border-gray-200 bg-gray-100 dark:border-gray-700 dark:bg-gray-800'
                : incident.status === 'acknowledged'
                  ? 'border-b border-purple-500/20 bg-purple-500/10'
                  : incident.status === 'dispatched'
                    ? 'border-b border-blue-500/20 bg-blue-500/10'
                    : incident.status === 'active'
                      ? 'border-b border-red-500/20 bg-red-500/10'
                      : 'border-b border-amber-500/20 bg-amber-500/10'
            }`}
          >
            <div className="flex items-center gap-2">
              <Badge variant="outline" className={`font-mono uppercase tracking-wider ${statusBadge.className}`}>
                {statusBadge.label}
              </Badge>
              {isCritical && !isDisabled && (
                <Badge variant="destructive" className="animate-pulse">
                  {t('severity.critical')}
                </Badge>
              )}
            </div>
            <div className="flex items-center gap-1 font-mono text-xs opacity-80">
              <Clock className="h-3 w-3" />
              <TimeCounter timestamp={incident.timestamp} />
            </div>
          </div>

          <CardContent className="p-5">
            <div className="mb-4 flex items-start justify-between">
              <div>
                <h3 className="flex items-center gap-2 text-lg font-bold">
                  <span className={`${toneStyles.iconText} flex items-center gap-1`}>
                    <AlertIcon className="h-5 w-5" /> {incidentMeta.label}
                  </span>
                </h3>
                <p className="mt-1 flex items-center gap-1 text-sm text-muted-foreground">
                  <MapPin className="h-3 w-3" /> {incident.location} | {incident.cameraId}
                </p>
              </div>
              <div className="text-right">
                <div className="text-2xl font-black text-gray-200">{incident.confidence}%</div>
                <div className="text-[10px] uppercase tracking-widest text-muted-foreground">{t('dispatches.confidence')}</div>
              </div>
            </div>

            <div className="mb-6 flex items-center gap-3 rounded-lg bg-secondary/30 p-3">
              <div className="flex h-10 w-10 items-center justify-center rounded-full border border-slate-600 bg-slate-700">
                <User className="h-5 w-5 text-slate-300" />
              </div>
              <div>
                <p className="text-xs uppercase tracking-wider text-muted-foreground">{t('dispatches.assignedUnit')}</p>
                <p className="text-sm font-semibold">{assignedResponder}</p>
              </div>
              {incident.status === 'dispatched' && (
                <Radio className="ml-auto h-4 w-4 animate-pulse text-blue-500" />
              )}
              {incident.status === 'acknowledged' && (
                <Navigation className="ml-auto h-4 w-4 text-purple-500" />
              )}
              {(incident.status === 'active' || incident.status === 'detected') && (
                <AlertCircle className="ml-auto h-4 w-4 text-amber-500" />
              )}
            </div>

            <div className="flex gap-3">
              {role === 'security' ? (
                isClosed ? (
                  <Button
                    disabled
                    className={`w-full cursor-default ${
                      incident.status === 'rejected'
                        ? 'border border-slate-500/20 bg-slate-500/10 text-slate-300 hover:bg-slate-500/10'
                        : 'border border-green-500/20 bg-green-500/10 text-green-500 hover:bg-green-500/10'
                    }`}
                  >
                    {incident.status === 'rejected' ? (
                      <>
                        <XCircle className="mr-2 h-4 w-4" />
                        {t('dispatches.incidentRejected')}
                      </>
                    ) : (
                      <>
                        <CheckCircle className="mr-2 h-4 w-4" />
                        {t('dispatches.incidentResolved')}
                      </>
                    )}
                  </Button>
                ) : (
                  <>
                    <Button
                      className="flex-1 bg-green-600 text-white shadow-lg shadow-green-900/20 hover:bg-green-700"
                      onClick={(event: ReactMouseEvent<HTMLButtonElement>) => {
                        event.stopPropagation();
                        onResolve?.(incident.id, 'resolved');
                      }}
                    >
                      <CheckCircle className="mr-2 h-4 w-4" />
                      {t('common.resolve')}
                    </Button>
                    <Button
                      variant="outline"
                      className="flex-1 border-red-500/50 text-red-500 hover:bg-red-500/10"
                      onClick={(event: ReactMouseEvent<HTMLButtonElement>) => {
                        event.stopPropagation();
                        onResolve?.(incident.id, 'rejected');
                      }}
                    >
                      <XCircle className="mr-2 h-4 w-4" />
                      {t('common.reject')}
                    </Button>
                  </>
                )
              ) : (
                <>
                  <Button
                    variant="secondary"
                    className={!isClosed && (isAwaitingReview || isAssigned) ? 'flex-1' : 'w-full'}
                    size="sm"
                    onClick={(event: ReactMouseEvent<HTMLButtonElement>) => {
                      event.stopPropagation();
                      onClick?.();
                    }}
                  >
                    {t('dispatches.viewIncident')} <ChevronRight className="ml-1 h-4 w-4" />
                  </Button>
                  {!isClosed && isAwaitingReview && onConfirm && (
                    <Button
                      className="flex-1 bg-blue-600 text-white hover:bg-blue-700"
                      size="sm"
                      onClick={(event: ReactMouseEvent<HTMLButtonElement>) => {
                        event.stopPropagation();
                        onConfirm(incident.id);
                      }}
                    >
                      <CheckCircle className="mr-2 h-4 w-4" />
                      {t('common.verify')}
                    </Button>
                  )}
                  {!isClosed && isAwaitingReview && onReject && (
                    <Button
                      variant="outline"
                      className="flex-1 border-amber-500/50 text-amber-500 hover:bg-amber-500/10"
                      size="sm"
                      onClick={(event: ReactMouseEvent<HTMLButtonElement>) => {
                        event.stopPropagation();
                        onReject(incident.id);
                      }}
                    >
                      <XCircle className="mr-2 h-4 w-4" />
                      {t('common.falseAlarm')}
                    </Button>
                  )}
                  {!isClosed && isAssigned && onResolve && (
                    <Button
                      className="flex-1 bg-green-600 text-white hover:bg-green-700"
                      size="sm"
                      onClick={(event: ReactMouseEvent<HTMLButtonElement>) => {
                        event.stopPropagation();
                        onResolve(incident.id, 'resolved');
                      }}
                    >
                      <CheckCircle className="mr-2 h-4 w-4" />
                      {t('common.resolve')}
                    </Button>
                  )}
                  {!isClosed && isAssigned && onResolve && (
                    <Button
                      variant="outline"
                      className="flex-1 border-red-500/50 text-red-500 hover:bg-red-500/10"
                      size="sm"
                      onClick={(event: ReactMouseEvent<HTMLButtonElement>) => {
                        event.stopPropagation();
                        onResolve(incident.id, 'rejected');
                      }}
                    >
                      <XCircle className="mr-2 h-4 w-4" />
                      {t('common.reject')}
                    </Button>
                  )}
                </>
              )}
            </div>
          </CardContent>
        </div>
      </Card>
    </motion.div>
  );
}

function TimeCounter({ timestamp }: { timestamp: string }) {
  const [elapsed, setElapsed] = useState('');

  useEffect(() => {
    const update = () => {
      const diff = Math.floor((Date.now() - new Date(timestamp).getTime()) / 1000);
      if (diff < 60) setElapsed(`${diff}s`);
      else {
        const minutes = Math.floor(diff / 60);
        setElapsed(`${minutes}m ${diff % 60}s`);
      }
    };

    update();
    const interval = setInterval(update, 1000);
    return () => clearInterval(interval);
  }, [timestamp]);

  return <span>{elapsed}</span>;
}
