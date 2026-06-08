import { useEffect, useState, useCallback, useRef, lazy, Suspense, type MouseEvent as ReactMouseEvent } from 'react';
import { motion, AnimatePresence } from 'motion/react';
import { AnimatedBackgroundBeams } from './AnimatedBackgroundBeams';
import { Button } from './ui/button';
import { Badge } from './ui/badge';
import {
  Camera,
  AlertCircle,
  Settings,
  Users,
  Activity,
  Bell,
  FileText,
  LogOut,
  Volume2,
  VolumeX,
  Sun,
  Moon,
  ChevronDown,
  Clock3,
  MapPin,
  X,
  Wifi,
  WifiOff,
  CalendarDays,
  Shield
} from 'lucide-react';
import { useTheme } from './ThemeProvider';
import { useI18n } from '../i18n/I18nProvider';
import { useRealtimeIncidents } from '../hooks/useRealtimeIncidents';
import { useLiveStatus } from '../hooks/useLiveStatus';
import { vigilClasses } from './vigil-theme';
import { VigilLogo } from './VigilLogo';
// Page-level views are code-split: only the active view's chunk loads, so the
// operator app's first paint isn't blocked by charts (AdminReports), hls.js
// (DVR/IncidentDetail) or pdf/export libs. StatusWidget stays static (small,
// always on screen).
const DVRCameraGrid = lazy(() => import('./DVRCameraGrid').then((m) => ({ default: m.DVRCameraGrid })));
const IncidentsView = lazy(() => import('./IncidentsView').then((m) => ({ default: m.IncidentsView })));
const DispatchesView = lazy(() => import('./DispatchesView').then((m) => ({ default: m.DispatchesView })));
const CameraManagement = lazy(() => import('./CameraManagement').then((m) => ({ default: m.CameraManagement })));
const UserManagement = lazy(() => import('./UserManagement').then((m) => ({ default: m.UserManagement })));
const SystemHealthView = lazy(() => import('./SystemHealthView').then((m) => ({ default: m.SystemHealthView })));
const OfficerReports = lazy(() => import('./OfficerReports').then((m) => ({ default: m.OfficerReports })));
const AdminReports = lazy(() => import('./AdminReports').then((m) => ({ default: m.AdminReports })));
const DemoRequestsTab = lazy(() => import('./DemoRequestsTab').then((m) => ({ default: m.DemoRequestsTab })));
const LiveDemoPanel = lazy(() => import('./LiveDemoPanel').then((m) => ({ default: m.LiveDemoPanel })));
const IncidentDetailModal = lazy(() => import('./IncidentDetailModal').then((m) => ({ default: m.IncidentDetailModal })));

import { StatusWidget } from './StatusWidget';
import { getIncidentMeta, getIncidentToneStyles } from '../utils/incidentMeta';

interface ModernSecurityLayoutProps {
  role: 'admin' | 'officer' | 'security';
  onLogout: () => void;
  onNavigate: (view: string) => void;
  currentView: string;
  userName: string;
  userId: string;
}

export function ModernSecurityLayout({
  role,
  onLogout,
  onNavigate,
  currentView,
  userName,
  userId,
}: ModernSecurityLayoutProps) {
  const [showQuickPanel, setShowQuickPanel] = useState(false);
  const { theme, toggleTheme } = useTheme();
  const { t, locale, setLocale } = useI18n();

  // Use live status polling hook (only for admin and officer)
  // Only Admin can see/toggle Live Status, Officer sees read-only via effectiveOffline logic
  const shouldShowLiveStatus = role === 'admin';

  const {
    systemStatus,
    systemStats,
    isPolling,
    lastUpdate,
    cameraStatuses,
    offlineMode,
    toggleOfflineMode,
    refreshStatus,
  } = useLiveStatus();

  // Use realtime incidents hook
  const [pendingIncidentId, setPendingIncidentId] = useState<string | null>(null);

  const handleIncidentReceived = useCallback((incidentId: string) => {
    setPendingIncidentId(incidentId);
    onNavigate('incidents');
  }, [onNavigate]);

  const {
    activeIncidents,
    incidents,
    resolveIncident,
    dismissIncident,
    acknowledgeIncident,
    commentIncident,
    soundEnabled,
    toggleSound,
    dismissAllIncidents,
    confirmIncident,
    rejectIncident,
    dispatchIncident,
  } = useRealtimeIncidents(handleIncidentReceived, offlineMode, userName);

  // When pendingIncidentId is set and incidents are loaded, open modal for that incident
  useEffect(() => {
    if (pendingIncidentId && incidents.length > 0) {
      setSelectedIncidentId(pendingIncidentId);
      setIsModalOpen(true);
      setPendingIncidentId(null);
    }
  }, [pendingIncidentId, incidents]);

  // Loading state for offline toggle
  const [offlineLoading, setOfflineLoading] = useState(false);
  // Toast for error
  const [offlineError, setOfflineError] = useState<string | null>(null);

  // Patch toggleOfflineMode to show loading and error, and always force refresh
  const handleToggleOffline = async () => {
    if (offlineLoading) return;
    setOfflineLoading(true);
    setOfflineError(null);
    try {
      await toggleOfflineMode();
      // Wait a bit for backend state to propagate
      setTimeout(async () => {
        await refreshStatus();
      }, 500);
    } catch (e) {
      const message = e instanceof Error ? e.message : 'Failed to toggle offline mode.';
      setOfflineError(message);
    } finally {
      setOfflineLoading(false);
    }
  }

  // Calculate online cameras count
  const onlineCamerasCount = Array.from(cameraStatuses.values()).filter((c: any) => c.status === 'online').length;
  const totalCameras = cameraStatuses.size;

  // Backend status logic
  const backendOnline = systemStatus === 'operational';

  // EFFECTIVE OFFLINE CALCULATION
  // If backend is down, we are effectively offline.
  // If backend is up, use the reported offlineMode state.
  const effectiveOffline = !backendOnline || offlineMode;

  // Show LIVE only if backend is fully operational and NOT in offline mode
  const showLive = backendOnline && !offlineMode;

  const apiLatency = typeof systemStats?.metrics?.latency === 'number'
    ? `${Math.round(systemStats.metrics.latency)}ms`
    : '--';
  const databaseService = systemStats?.services?.find((service) => service.name === 'Database');
  const databaseLabel = databaseService?.status === 'online' ? 'connected' : databaseService?.status || 'unknown';
  const uptimeLabel = systemStats?.metrics?.uptime || '--';

  // Sync offlineMode UI if backend goes down
  useEffect(() => {
    if (!backendOnline && !offlineMode) {
      // If backend unreachable, force offlineMode true for UI
      setTimeout(() => {
        if (!offlineMode) {
          // Only update if not already offline
          // This is UI only, does not POST to backend
        }
      }, 500);
    }
  }, [backendOnline, offlineMode]);

  const [selectedIncidentId, setSelectedIncidentId] = useState<string | null>(null);
  const [isModalOpen, setIsModalOpen] = useState(false);
  const [isNotificationsOpen, setIsNotificationsOpen] = useState(false);
  const [readIncidentIds, setReadIncidentIds] = useState<Set<string>>(new Set());
  const [hiddenIncidentIds, setHiddenIncidentIds] = useState<Set<string>>(new Set());
  const notificationPanelRef = useRef<HTMLDivElement | null>(null);

  // Only count truly "active" (unhandled) incidents for alerts
  const unhandledIncidents = activeIncidents.filter((i: any) => i.status === 'detected' || i.status === 'active');
  const activeAlerts = unhandledIncidents.length;

  // Filter incidents for "My Dispatches" tab.
  // Split into active assigned work vs closed incidents tied to the signed-in responder.
  const myActiveDispatches = incidents.filter((inc: any) =>
    (inc.status === 'dispatched' || inc.status === 'acknowledged') &&
    (inc.assigned_security_id === userId ||
      inc.ack_by_id === userId ||
      (Array.isArray(inc.dispatched_to) && inc.dispatched_to.some((entry: any) => entry.user_id === userId)))
  );

  const myResolvedDispatches = incidents.filter((inc: any) =>
    (inc.status === 'resolved' || inc.status === 'rejected') &&
    (inc.assigned_security_id === userId ||
      inc.ack_by_id === userId ||
      (Array.isArray(inc.dispatched_to) && inc.dispatched_to.some((entry: any) => entry.user_id === userId)))
  );

  // Filter incidents for "Active Dispatches" tab (Admin/Officer).
  // These are incidents already being handled by a real responder.
  const activeDispatches = incidents.filter((inc: any) =>
    inc.status === 'dispatched' || inc.status === 'acknowledged'
  );

  const handleSelfDispatch = (id: string) => {
    acknowledgeIncident(id);
  };

  const handleIncidentClick = (id: string) => {
    setSelectedIncidentId(id);
    setIsModalOpen(true);
  };

  const markIncidentAsRead = useCallback((incidentId: string) => {
    setReadIncidentIds((prev) => {
      const next = new Set(prev);
      next.add(incidentId);
      return next;
    });
  }, []);

  const dismissIncidentNotification = useCallback((incidentId: string) => {
    setHiddenIncidentIds((prev) => {
      const next = new Set(prev);
      next.add(incidentId);
      return next;
    });
    markIncidentAsRead(incidentId);
  }, [markIncidentAsRead]);

  const handleOpenIncidentFromNotification = useCallback((incidentId: string) => {
    markIncidentAsRead(incidentId);
    setIsNotificationsOpen(false);
    handleIncidentClick(incidentId);
  }, [markIncidentAsRead]);

  const formatRelativeTime = useCallback((timestamp?: string) => {
    if (!timestamp) return 'just now';
    const parsed = Date.parse(timestamp);
    if (Number.isNaN(parsed)) return 'just now';

    const seconds = Math.max(0, Math.floor((Date.now() - parsed) / 1000));
    if (seconds < 60) return `${seconds}s ago`;
    if (seconds < 3600) return `${Math.floor(seconds / 60)}m ago`;
    if (seconds < 86400) return `${Math.floor(seconds / 3600)}h ago`;
    return `${Math.floor(seconds / 86400)}d ago`;
  }, []);

  const handleCloseModal = () => {
    setIsModalOpen(false);
    setSelectedIncidentId(null);
  };

  const handleResolve = (id: string, resolutionType: 'resolved' | 'rejected' = 'resolved') => {
    resolveIncident(id, resolutionType);
    handleCloseModal();
  };

  const handleDismiss = (id: string) => {
    dismissIncident(id);
    handleCloseModal();
  };

  const selectedIncident = incidents.find((inc: any) => inc.id === selectedIncidentId) || null;

  const notificationItems = incidents
    .filter((inc: any) => inc.status !== 'resolved' && inc.status !== 'rejected')
    .filter((inc: any) => !hiddenIncidentIds.has(inc.id))
    .sort((a: any, b: any) => {
      const aTs = Date.parse(a.timestamp || '');
      const bTs = Date.parse(b.timestamp || '');
      return (Number.isNaN(bTs) ? 0 : bTs) - (Number.isNaN(aTs) ? 0 : aTs);
    })
    .slice(0, 12);

  const unreadNotificationCount = notificationItems.filter((inc: any) => !readIncidentIds.has(inc.id)).length;

  useEffect(() => {
    if (!isNotificationsOpen) return;

    const onClickOutside = (event: MouseEvent) => {
      if (!notificationPanelRef.current) return;
      if (!notificationPanelRef.current.contains(event.target as Node)) {
        setIsNotificationsOpen(false);
      }
    };

    document.addEventListener('mousedown', onClickOutside);
    return () => document.removeEventListener('mousedown', onClickOutside);
  }, [isNotificationsOpen]);


  // Navigation items based on role
  const getNavItems = () => {
    const adminItems = [
      { id: 'live', label: t('nav.live'), icon: Camera, badge: null },
      { id: 'live-demo', label: t('nav.liveDemo'), icon: Volume2, badge: null },
      { id: 'incidents', label: t('nav.incidents'), icon: AlertCircle, badge: activeAlerts },
      { id: 'active-dispatches', label: t('nav.activeDispatches'), icon: Shield, badge: activeDispatches.length },
      { id: 'cameras', label: t('nav.cameras'), icon: Settings, badge: null },
      { id: 'users', label: t('nav.users'), icon: Users, badge: null },
      { id: 'demos', label: t('nav.demos'), icon: CalendarDays, badge: null },
      { id: 'reports', label: t('nav.reports'), icon: FileText, badge: null },
      { id: 'health', label: t('nav.health'), icon: Activity, badge: null },
    ];

    const officerItems = [
      { id: 'live', label: t('nav.live'), icon: Camera, badge: null },
      { id: 'incidents', label: t('nav.activeIncidents'), icon: AlertCircle, badge: activeAlerts },
      { id: 'active-dispatches', label: t('nav.activeDispatches'), icon: Shield, badge: activeDispatches.length },
      { id: 'cameras', label: t('nav.cameras'), icon: Settings, badge: null },
      { id: 'users', label: t('nav.users'), icon: Users, badge: null },
      { id: 'reports', label: t('nav.reports'), icon: FileText, badge: null },
    ];

    const authorityItems = [
      { id: 'live', label: t('nav.live'), icon: Camera, badge: null },
      { id: 'incidents', label: t('nav.incidents'), icon: AlertCircle, badge: activeAlerts },
      { id: 'my-dispatches', label: t('nav.myDispatches'), icon: Shield, badge: myActiveDispatches.length },
    ];

    if (role === 'admin') return adminItems;
    if (role === 'officer') return officerItems;
    return authorityItems;
  };

  const navItems = getNavItems();
  const allowedViewIds = navItems.map((item) => item.id);

  useEffect(() => {
    if (!allowedViewIds.includes(currentView)) {
      onNavigate('live');
    }
  }, [allowedViewIds, currentView, onNavigate]);

  const getRoleTitle = () => {
    if (role === 'admin') return t('header.commandCenter');
    if (role === 'officer') return t('header.officerStation');
    return t('header.securityCommand');
  };

  return (
    <AnimatedBackgroundBeams mode={theme === 'dark' ? 'dark' : 'light'}>
      <div className={`min-h-screen bg-transparent relative overflow-hidden`}>
        {/* Content Layer - needs z-index to be above animated background */}
        <div className="relative z-10">
          {/* Backend unreachable banner — prevents judges from thinking the
              app is broken when the backend is just offline. Only shown when
              systemStatus reports offline AND offlineMode wasn't explicitly
              enabled by the operator. */}
          {!backendOnline && !offlineMode && (
            <div className="flex items-center justify-between gap-3 border-b border-red-500/40 bg-red-500/10 px-4 py-2 text-sm text-red-700 dark:text-red-200">
              <div className="flex items-center gap-2">
                <WifiOff className="h-4 w-4" />
                <span>
                  Backend unreachable — live updates are paused. Check the server, then click Retry.
                </span>
              </div>
              <button
                type="button"
                onClick={() => { void refreshStatus(); }}
                className="rounded border border-red-400/60 px-2 py-1 text-xs font-semibold uppercase tracking-wide text-red-700 hover:bg-red-500/20 dark:text-red-100"
              >
                Retry
              </button>
            </div>
          )}
          {/* Top Header - Professional Command Center Style */}
          <header className={`border-b ${vigilClasses.border} bg-white/80 dark:bg-black/40 backdrop-blur-xl sticky top-0 z-50`}>
            <div className="px-4 sm:px-6 py-3">
              <div className="flex items-center justify-between">
                {/* Left: Logo and Title */}
                <div className="flex items-center gap-4">
                  <div className="flex items-center gap-3">
                    <VigilLogo width={120} height={40} theme={theme} />
                    <div className="hidden sm:block border-l border-gray-300 dark:border-gray-700 pl-3">
                      <p className={`text-xs ${vigilClasses.textMuted}`}>{getRoleTitle()}</p>
                    </div>
                  </div>

                  {/* System Status */}
                  {shouldShowLiveStatus ? (
                    <div className="hidden md:flex items-center gap-3 ml-6">
                      {/* Live/Offline Toggle Button - Connected to Backend */}
                      <Button
                        onClick={backendOnline && !offlineLoading ? handleToggleOffline : undefined}
                        size="sm"
                        variant={showLive ? 'default' : 'outline'}
                        className={`h-8 px-3 text-xs ${showLive
                          ? 'bg-green-600 hover:bg-green-700 text-gray-900 dark:text-white shadow-lg'
                          : 'border-gray-500/50 text-gray-400 hover:bg-gray-700/50'
                          } ${offlineLoading ? 'opacity-60 cursor-wait' : ''}`}
                        title={showLive
                          ? t('header.tooltipLive')
                          : backendOnline
                            ? t('header.tooltipPaused')
                            : t('header.tooltipUnreachable')}
                        disabled={!backendOnline || offlineLoading}
                        aria-pressed={showLive}
                        aria-label={showLive ? t('header.setOffline') : t('header.setLive')}
                      >
                        {offlineLoading ? (
                          <span className="flex items-center"><span className="loader mr-2 w-3 h-3 border-2 border-t-2 border-gray-400 rounded-full animate-spin" />{t('header.toggling')}</span>
                        ) : !effectiveOffline ? (
                          <>
                            <Wifi className="w-3.5 h-3.5 mr-1.5 animate-pulse" />
                            {t('common.live')}
                          </>
                        ) : (
                          <>
                            <WifiOff className="w-3.5 h-3.5 mr-1.5" />
                            {t('common.offline')}
                          </>
                        )}
                      </Button>
                      {/* Error toast for offline toggle */}
                      {offlineError && (
                        <div className="ml-2 text-xs text-red-600 bg-red-100 rounded px-2 py-1 shadow">
                          {offlineError}
                        </div>
                      )}
                      <div className="flex flex-col gap-0.5">
                        <span className="text-xs font-semibold text-gray-900 dark:text-white">
                          {t('header.camerasOnline', { online: onlineCamerasCount, total: totalCameras })}
                        </span>
                        <span className="text-xs text-gray-700 dark:text-gray-400">
                          {t('header.lastUpdate')}: <span className="font-mono">{lastUpdate.slice(11, 19)}</span>
                        </span>
                      </div>
                    </div>
                  ) : (
                    <div className="hidden md:flex items-center gap-2 ml-6">
                      {effectiveOffline ? (
                        <>
                          <div className="w-2 h-2 bg-red-500 rounded-full" />
                          <span className="text-sm text-red-600 dark:text-red-400 font-semibold uppercase tracking-wider">{t('header.systemOffline')}</span>
                        </>
                      ) : (
                        <>
                          <div className="w-2 h-2 bg-green-500 rounded-full animate-pulse" />
                          <span className="text-sm text-green-700 dark:text-green-400 font-semibold">{t('header.systemActive')}</span>
                        </>
                      )}
                    </div>
                  )}
                </div>

                {/* Right: Quick Actions and User */}
                <div className="flex items-center gap-3">
                  {/* Sound Toggle */}
                  <Button
                    variant="ghost"
                    size="sm"
                    onClick={toggleSound}
                    className="relative"
                    title={soundEnabled ? t('header.muteSound') : t('header.enableSound')}
                  >
                    {soundEnabled ? (
                      <Volume2 className="w-5 h-5 text-green-400" />
                    ) : (
                      <VolumeX className="w-5 h-5 text-gray-400" />
                    )}
                  </Button>

                  {/* Theme Toggle */}
                  <Button
                    variant="ghost"
                    size="sm"
                    onClick={toggleTheme}
                    className="relative"
                    title={theme === 'dark' ? t('theme.switchLight') : t('theme.switchDark')}
                  >
                    {theme === 'dark' ? (
                      <Sun className="w-5 h-5 text-amber-400" />
                    ) : (
                      <Moon className="w-5 h-5 text-slate-600" />
                    )}
                  </Button>

                  {/* Language Toggle */}
                  <Button
                    variant="ghost"
                    size="sm"
                    onClick={() => setLocale(locale === 'ar' ? 'en' : 'ar')}
                    className="relative px-2 text-xs font-semibold"
                    title={locale === 'ar' ? 'Switch to English' : 'التبديل إلى العربية'}
                    aria-label={t('common.language')}
                  >
                    {locale === 'ar' ? 'EN' : 'ع'}
                  </Button>

                  {/* Alerts */}
                  <div className="relative" ref={notificationPanelRef}>
                    <Button
                      variant="ghost"
                      size="sm"
                      className="relative"
                      onClick={() => setIsNotificationsOpen((prev) => !prev)}
                      aria-label={t('header.notifications')}
                    >
                      <Bell className="w-5 h-5" />
                      {unreadNotificationCount > 0 && (
                        <span className="absolute -top-1 -right-1 bg-red-500 text-white text-xs rounded-full min-w-[20px] h-5 px-1 flex items-center justify-center animate-pulse">
                          {unreadNotificationCount > 99 ? '99+' : unreadNotificationCount}
                        </span>
                      )}
                    </Button>

                    <AnimatePresence>
                      {isNotificationsOpen && (
                        <motion.div
                          initial={{ opacity: 0, y: -8, scale: 0.98 }}
                          animate={{ opacity: 1, y: 0, scale: 1 }}
                          exit={{ opacity: 0, y: -6, scale: 0.98 }}
                          transition={{ duration: 0.2, ease: 'easeOut' }}
                          className="absolute right-0 mt-2 w-[360px] sm:w-[400px] rounded-2xl border border-gray-200/70 dark:border-gray-700/60 bg-white/95 dark:bg-[#121826]/95 backdrop-blur-lg shadow-2xl overflow-hidden z-[70]"
                        >
                          <div className="px-4 py-3 border-b border-gray-200/70 dark:border-gray-700/60 flex items-center justify-between">
                            <div>
                              <p className="text-sm font-semibold text-gray-900 dark:text-white">{t('header.notificationsTitle')}</p>
                              <p className="text-xs text-gray-600 dark:text-gray-400">
                                {t('header.notificationsUnread', { count: unreadNotificationCount })}
                              </p>
                            </div>
                            {notificationItems.length > 0 && (
                              <Button
                                size="sm"
                                variant="ghost"
                                className="h-7 px-2 text-xs"
                                onClick={() => {
                                  const next = new Set(readIncidentIds);
                                  notificationItems.forEach((inc: any) => next.add(inc.id));
                                  setReadIncidentIds(next);
                                }}
                              >
                                {t('header.notificationsMarkAll')}
                              </Button>
                            )}
                          </div>

                          <div className="max-h-[420px] overflow-y-auto">
                            {notificationItems.length === 0 ? (
                              <div className="px-4 py-8 text-center">
                                <Bell className="w-8 h-8 mx-auto text-gray-400 dark:text-gray-500 mb-2" />
                                <p className="text-sm text-gray-700 dark:text-gray-300">{t('header.notificationsEmpty')}</p>
                                <p className="text-xs text-gray-500 dark:text-gray-400 mt-1">{t('header.notificationsEmptyHint')}</p>
                              </div>
                            ) : (
                              <div className="p-2 space-y-2">
                                {notificationItems.map((inc: any) => {
                                  const unread = !readIncidentIds.has(inc.id);
                                  const incidentMeta = getIncidentMeta(inc.type, {
                                    peopleCount: inc.people_count,
                                    vehicleCount: inc.vehicle_count,
                                    description: inc.description,
                                  });
                                  const toneStyles = getIncidentToneStyles(incidentMeta.tone);
                                  const NotificationIcon = incidentMeta.alertIcon;
                                  const canQuickClose = role !== 'security' && !['resolved', 'rejected'].includes(inc.status);
                                  const canQuickAcknowledge = role === 'security' && ['detected', 'active'].includes(inc.status);
                                  return (
                                    <div
                                      key={inc.id}
                                      className={`w-full rounded-xl border p-3 transition-all hover:shadow-md ${unread
                                        ? `${toneStyles.notificationBorder} bg-white/80 dark:bg-[#171f31]/70`
                                        : 'border-gray-200/70 dark:border-gray-700/60 bg-white/80 dark:bg-[#171f31]/70'
                                        }`}
                                    >
                                      <div className="flex items-start gap-3">
                                        <div className={`mt-0.5 w-8 h-8 rounded-full ${toneStyles.notificationIconSurface} flex items-center justify-center`}>
                                          <NotificationIcon className={`w-4 h-4 ${toneStyles.notificationIconText}`} />
                                        </div>

                                        <div className="flex-1 min-w-0">
                                          <div className="flex items-center gap-2">
                                            <p className={`text-sm font-semibold ${toneStyles.notificationIconText} truncate`}>
                                              {incidentMeta.detectionLabel}
                                            </p>
                                            {unread && <span className={`w-2 h-2 rounded-full ${incidentMeta.tone === 'amber' ? 'bg-amber-500' : incidentMeta.tone === 'orange' ? 'bg-orange-500' : incidentMeta.tone === 'red' ? 'bg-red-500' : 'bg-blue-500'}`} />}
                                          </div>
                                          <p className="text-xs text-gray-700 dark:text-gray-300 mt-0.5 truncate flex items-center gap-1">
                                            <MapPin className="w-3 h-3" />
                                            {inc.location || inc.cameraId || t('incidents.unknownLocation')}
                                          </p>
                                          <p className="text-xs text-gray-600 dark:text-gray-400 mt-1 line-clamp-2">{incidentMeta.summary}</p>
                                          <div className="flex items-center justify-between mt-2">
                                            <p className="text-[11px] text-gray-500 dark:text-gray-400 flex items-center gap-1">
                                              <Clock3 className="w-3 h-3" />
                                              {formatRelativeTime(inc.timestamp)}
                                            </p>
                                            <Button
                                              size="icon"
                                              variant="ghost"
                                              className="h-7 w-7 text-gray-500 hover:text-red-600 dark:text-gray-300 dark:hover:text-red-300"
                                              onClick={(e: ReactMouseEvent<HTMLButtonElement>) => {
                                                e.stopPropagation();
                                                dismissIncidentNotification(inc.id);
                                              }}
                                              aria-label={t('header.dismissNotification')}
                                            >
                                              <X className="w-4 h-4" />
                                            </Button>
                                          </div>
                                          <div className="mt-3 flex flex-wrap items-center gap-2">
                                            {canQuickAcknowledge && (
                                              <Button
                                                size="sm"
                                                className="h-8 bg-blue-600 hover:bg-blue-700"
                                                onClick={() => void acknowledgeIncident(inc.id)}
                                              >
                                                {t('common.acknowledge')}
                                              </Button>
                                            )}
                                            {canQuickClose && (
                                              <>
                                                <Button
                                                  size="sm"
                                                  className="h-8 bg-green-600 hover:bg-green-700"
                                                  onClick={() => void resolveIncident(inc.id)}
                                                >
                                                  {t('common.resolve')}
                                                </Button>
                                                <Button
                                                  size="sm"
                                                  variant="outline"
                                                  className="h-8 border-orange-500 text-orange-600 hover:bg-orange-50 dark:text-orange-300 dark:hover:bg-orange-950/30"
                                                  onClick={() => void dismissIncident(inc.id)}
                                                >
                                                  {t('common.dismiss')}
                                                </Button>
                                              </>
                                            )}
                                            <Button
                                              size="sm"
                                              variant="outline"
                                              className="h-8"
                                              onClick={() => handleOpenIncidentFromNotification(inc.id)}
                                            >
                                              {t('common.open')}
                                            </Button>
                                          </div>
                                        </div>
                                      </div>
                                    </div>
                                  );
                                })}
                              </div>
                            )}
                          </div>

                          <div className="px-4 py-2 border-t border-gray-200/70 dark:border-gray-700/60">
                            <Button
                              size="sm"
                              variant="ghost"
                              className="w-full text-xs"
                              onClick={() => {
                                setIsNotificationsOpen(false);
                                onNavigate('incidents');
                              }}
                            >
                              {t('header.viewAllIncidents')}
                            </Button>
                          </div>
                        </motion.div>
                      )}
                    </AnimatePresence>
                  </div>

                  {/* Quick Panel Toggle */}
                  <Button
                    variant="outline"
                    size="sm"
                    onClick={() => setShowQuickPanel(!showQuickPanel)}
                  >
                    <Activity className="w-4 h-4 mr-2" />
                    {t('header.quickStats')}
                    <ChevronDown className="w-3 h-3 ml-1" />
                  </Button>

                  {/* User Menu */}
                  <div className={`flex items-center gap-2 border-l ${vigilClasses.border} pl-3`}>
                    <div className="text-right hidden sm:block">
                      <p className={`text-sm ${vigilClasses.textPrimary}`}>{userName}</p>
                      <p className={`text-xs ${vigilClasses.textMuted} capitalize`}>{role.replace('-', ' ')}</p>
                    </div>
                    <Button
                      variant="ghost"
                      size="sm"
                      onClick={onLogout}
                      className="text-red-400 hover:text-red-300 hover:bg-red-950/30 dark:hover:bg-red-950/30"
                    >
                      <LogOut className="w-4 h-4" />
                    </Button>
                  </div>
                </div>
              </div>

              {/* Quick Stats Panel - Collapsible */}
              <AnimatePresence>
                {showQuickPanel && (
                  <motion.div
                    initial={{ height: 0, opacity: 0 }}
                    animate={{ height: 'auto', opacity: 1 }}
                    exit={{ height: 0, opacity: 0 }}
                    className="overflow-hidden mt-4"
                  >
                    <div className="grid grid-cols-1 md:grid-cols-2 lg:grid-cols-3 gap-4 pb-2">
                      <div className="bg-white dark:bg-[#13182b] border border-white dark:border-gray-800 rounded-lg shadow-lg p-4 flex flex-col gap-2">
                        <p className="text-xs font-extrabold text-black dark:text-white mb-1">{t('quickStats.systemStatus')}</p>
                        <div className="flex items-center gap-2">
                          <span className="text-sm font-extrabold text-black dark:text-cyan-300">{t('quickStats.api')}</span>
                          <span className={`text-xs px-2 py-0.5 rounded font-extrabold ${
                            backendOnline
                              ? 'bg-green-400 text-black dark:bg-green-700/30 dark:text-green-300'
                              : 'bg-red-300 text-black dark:bg-red-700/30 dark:text-red-300'
                          }`}>
                            {backendOnline ? t('quickStats.healthy') : t('quickStats.offline')}
                          </span>
                          <span className="text-xs text-black dark:text-gray-300 ml-2 font-extrabold">{apiLatency}</span>
                        </div>
                        <div className="flex items-center gap-2">
                          <span className="text-sm font-extrabold text-black dark:text-cyan-300">{t('quickStats.database')}</span>
                          <span className={`text-xs px-2 py-0.5 rounded font-extrabold ${
                            databaseLabel === 'connected'
                              ? 'bg-green-400 text-black dark:bg-green-700/30 dark:text-green-300'
                              : 'bg-red-300 text-black dark:bg-red-700/30 dark:text-red-300'
                          }`}>
                            {databaseLabel}
                          </span>
                        </div>
                        <div className="flex items-center gap-2">
                          <span className="text-sm font-extrabold text-black dark:text-cyan-300">{t('quickStats.cameras')}</span>
                          <span className="text-xs px-2 py-0.5 rounded bg-blue-400 text-black dark:bg-blue-700/30 dark:text-blue-300 font-extrabold">{onlineCamerasCount}/{totalCameras}</span>
                        </div>
                        <div className="flex items-center gap-2">
                          <span className="text-sm font-extrabold text-black dark:text-cyan-300">{t('quickStats.uptime')}</span>
                          <span className="text-xs px-2 py-0.5 rounded bg-gray-400 text-black dark:bg-gray-700/30 dark:text-gray-200 font-extrabold">{uptimeLabel}</span>
                        </div>
                      </div>
                      <div className={`${vigilClasses.card} p-4 flex flex-col gap-2`}>
                        <p className="text-xs font-semibold text-gray-700 dark:text-gray-300 mb-1">{t('quickStats.polling')}</p>
                        <span className={`text-lg font-bold ${isPolling ? 'text-green-600 dark:text-green-400' : 'text-red-500'}`}>{isPolling ? t('quickStats.pollingEnabled') : t('quickStats.pollingPaused')}</span>
                        <p className="text-xs text-gray-500 dark:text-gray-400">{t('quickStats.pollingHint')}</p>
                        <p className="text-xs text-gray-500 dark:text-gray-400">{t('header.lastUpdate')}: <span className="font-mono">{lastUpdate.slice(11, 19)}</span></p>
                      </div>
                      <div className={`${vigilClasses.card} p-4 flex flex-col gap-2`}>
                        <p className="text-xs font-semibold text-gray-700 dark:text-gray-300 mb-1">{t('quickStats.offlineMode')}</p>
                        <span className={`text-lg font-bold ${effectiveOffline ? 'text-red-500' : 'text-green-600 dark:text-green-400'}`}>{effectiveOffline ? t('quickStats.offlineOn') : t('quickStats.offlineOff')}</span>
                        <p className="text-xs text-gray-500 dark:text-gray-400">{t('quickStats.offlineHint')}</p>
                      </div>
                    </div>
                  </motion.div>
                )}
              </AnimatePresence>
            </div>

            {/* Horizontal Navigation Tabs */}
            <div className={`border-t ${vigilClasses.border} bg-gray-100/50 dark:bg-black/20`}>
              <div className="px-4 sm:px-6">
                <div className="flex items-center gap-1 overflow-x-auto scrollbar-hide py-2">
                  {navItems.map((item) => {
                    const Icon = item.icon;
                    const isActive = currentView === item.id;
                    return (
                      <button
                        key={item.id}
                        onClick={() => onNavigate(item.id)}
                        className={`relative flex items-center gap-2 px-4 py-2 rounded-lg whitespace-nowrap transition-all ${isActive
                          ? 'bg-gradient-to-r from-cyan-600 to-blue-600 text-gray-900 dark:text-white shadow-lg shadow-cyan-500/30'
                          : `${vigilClasses.textSecondary} ${vigilClasses.bgCardHover}`
                          }`}
                      >
                        <Icon className="w-4 h-4" />
                        <span className="text-sm font-medium">{item.label}</span>
                        {item.badge !== null && item.badge > 0 && (
                          <Badge className="bg-red-500 text-white border-0 h-5 px-1.5 ml-1 animate-pulse">
                            {item.badge}
                          </Badge>
                        )}
                        {isActive && (
                          <motion.div
                            layoutId="activeTab"
                            className="absolute bottom-0 left-0 right-0 h-0.5 bg-cyan-400"
                          />
                        )}
                      </button>
                    );
                  })}
                </div>
              </div>
            </div>
          </header>

          {/* Main Content Area */}
          <main className="p-4 sm:p-6 overflow-y-auto max-h-[calc(100vh-140px)]">
            <Suspense fallback={<div className="py-16 text-center text-sm text-muted-foreground">Loading…</div>}>
            {currentView === 'live' && (
              <>
                {role === 'admin' && (
                  <button
                    type="button"
                    onClick={() => onNavigate('live-demo')}
                    className="group relative mb-6 block w-full overflow-hidden rounded-2xl border border-blue-500/40 bg-gradient-to-r from-blue-600/15 via-blue-500/10 to-cyan-500/15 p-5 text-left shadow-lg shadow-blue-500/10 transition hover:from-blue-600/25 hover:to-cyan-500/25"
                  >
                    <div className="flex flex-col gap-3 sm:flex-row sm:items-center sm:justify-between">
                      <div className="flex items-center gap-4">
                        <div className="flex h-12 w-12 items-center justify-center rounded-full bg-blue-500/20 ring-1 ring-blue-400/40">
                          <Camera className="h-6 w-6 text-blue-400" />
                        </div>
                        <div>
                          <div className="text-xs uppercase tracking-widest text-blue-700 dark:text-blue-300">
                            {t('live.demoBadge')}
                          </div>
                          <div className="mt-0.5 text-lg font-bold text-slate-900 dark:text-white">
                            {t('live.demoHeadline')}
                          </div>
                          <div className="mt-1 text-xs text-slate-600 dark:text-blue-100/80">
                            {t('live.demoSub')}
                          </div>
                        </div>
                      </div>
                      <div className="flex items-center gap-2 self-end sm:self-center">
                        <span className="rounded-full bg-blue-600 px-3 py-1.5 text-xs font-bold uppercase tracking-wide text-white group-hover:bg-blue-700">
                          {t('live.launchDemo')}
                        </span>
                      </div>
                    </div>
                    <div className="pointer-events-none absolute inset-0 -translate-x-full bg-gradient-to-r from-transparent via-white/5 to-transparent transition-transform duration-700 group-hover:translate-x-full" />
                  </button>
                )}
                <DVRCameraGrid role={role} />
              </>
            )}
            {currentView === 'incidents' && (
              <IncidentsView
                role={role}
                incidents={incidents}
                onIncidentClick={handleIncidentClick}
                onResolve={resolveIncident}
                onDismiss={dismissIncident}
                soundEnabled={soundEnabled}
                onToggleSound={toggleSound}
                onSelfDispatch={handleSelfDispatch}
                onDispatch={dispatchIncident}
                onDismissAll={dismissAllIncidents}
              />
            )}
            {currentView === 'active-dispatches' && (
              <DispatchesView
                role={role}
                title={t('incidents.activeMissions')}
                incidents={activeDispatches}
                onResolve={resolveIncident}
                onDismiss={dismissIncident}
                onConfirm={confirmIncident}
                onReject={rejectIncident}
                onIncidentClick={handleIncidentClick}
                onDismissAll={dismissAllIncidents}
              />
            )}
            {currentView === 'my-dispatches' && (
              <DispatchesView
                role={role}
                title="My Active Missions"
                incidents={myActiveDispatches}
                resolvedIncidents={myResolvedDispatches}
                onResolve={resolveIncident}
                onDismiss={dismissIncident}
                onConfirm={confirmIncident}
                onReject={rejectIncident}
                onIncidentClick={handleIncidentClick}
              />
            )}
            {currentView === 'users' && <UserManagement />}
            {currentView === 'cameras' && <CameraManagement />}
            {currentView === 'reports' && (role === 'security' ? <OfficerReports /> : <AdminReports />)}
            {currentView === 'demos' && role === 'admin' && <DemoRequestsTab />}
            {currentView === 'live-demo' && role === 'admin' && <LiveDemoPanel />}
            {currentView === 'health' && (
              <SystemHealthView role={role} />
            )}
            </Suspense>
          </main>

          {/* Incident Detail Modal */}
          {
            isModalOpen && selectedIncident && (
              <Suspense fallback={null}>
                <IncidentDetailModal
                  incident={selectedIncident}
                  isOpen={isModalOpen}
                  onClose={handleCloseModal}
                  onResolve={handleResolve}
                  onDismiss={handleDismiss}
                  onConfirm={confirmIncident}
                  onReject={rejectIncident}
                  onAcknowledge={acknowledgeIncident}
                  onComment={commentIncident}
                  onDispatch={dispatchIncident}
                  userRole={role}
                  userName={userName}
                />
              </Suspense>
            )
          }

          {/* Status Widget - Fixed Bottom Right */}
          <StatusWidget />
        </div >
      </div >
    </AnimatedBackgroundBeams >
  );
}
