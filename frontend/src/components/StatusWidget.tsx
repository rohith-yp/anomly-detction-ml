import { useMemo, useState } from 'react';
import { Activity, Database, Wifi, Video, ChevronUp, ChevronDown } from 'lucide-react';
import { motion, AnimatePresence } from 'motion/react';
import { useLiveStatus } from '../hooks/useLiveStatus';
import { useI18n } from '../i18n/I18nProvider';

export default function StatusWidget() {
  const { t } = useI18n();
  const [isExpanded, setIsExpanded] = useState(false);
  const { cameraStatuses, offlineMode, systemStats, systemStatus } = useLiveStatus();

  const totalCameras = cameraStatuses.size;
  let activeCameras = 0;
  cameraStatuses.forEach((cam) => {
    if (cam.status === 'online') activeCameras++;
  });

  const status = useMemo(() => {
    const databaseService = systemStats?.services?.find((service) => service.name === 'Database');
    const databaseStatus = databaseService?.status === 'online' ? 'connected' : 'disconnected';
    const apiLatency = typeof systemStats?.metrics?.latency === 'number'
      ? Math.round(systemStats.metrics.latency)
      : 0;

    if (offlineMode || systemStatus !== 'operational') {
      return {
        apiStatus: 'down' as const,
        apiResponseTime: 0,
        databaseStatus,
        systemUptime: systemStats?.metrics?.uptime || '--',
      };
    }

    return {
      apiStatus: databaseService?.status === 'offline' ? 'degraded' as const : 'healthy' as const,
      apiResponseTime: apiLatency,
      databaseStatus,
      systemUptime: systemStats?.metrics?.uptime || '--',
    };
  }, [offlineMode, systemStats, systemStatus]);

  const getStatusColor = () => {
    switch (status.apiStatus) {
      case 'healthy':
        return 'text-green-500';
      case 'degraded':
        return 'text-yellow-500';
      case 'down':
        return 'text-red-500';
      default:
        return 'text-gray-500';
    }
  };

  const getStatusDot = () => {
    switch (status.apiStatus) {
      case 'healthy':
        return 'bg-green-500';
      case 'degraded':
        return 'bg-yellow-500';
      case 'down':
        return 'bg-red-500';
      default:
        return 'bg-gray-500';
    }
  };

  return (
    <motion.div
      initial={{ opacity: 0, y: 20 }}
      animate={{ opacity: 1, y: 0 }}
      className="fixed bottom-6 right-6 z-50"
    >
      <div className="bg-[var(--vigil-card-bg)] border border-[var(--vigil-border)] rounded-lg shadow-lg overflow-hidden backdrop-blur-sm bg-opacity-95">
        {/* Header - Always Visible */}
        <button
          onClick={() => setIsExpanded(!isExpanded)}
          className="w-full px-4 py-3 flex items-center justify-between hover:bg-[var(--vigil-border)] transition-colors"
        >
          <div className="flex items-center space-x-3">
            <Activity className={`w-5 h-5 ${getStatusColor()}`} />
            <div className="flex items-center space-x-2">
              <span className="text-sm font-medium text-gray-900 dark:text-white">{t('status.systemStatus')}</span>
              <div className={`w-2 h-2 rounded-full ${getStatusDot()} animate-pulse`}></div>
            </div>
          </div>
          {isExpanded ? (
            <ChevronDown className="w-4 h-4 text-[var(--vigil-text-secondary)]" />
          ) : (
            <ChevronUp className="w-4 h-4 text-[var(--vigil-text-secondary)]" />
          )}
        </button>

        {/* Expanded Details */}
        <AnimatePresence>
          {isExpanded && (
            <motion.div
              initial={{ height: 0, opacity: 0 }}
              animate={{ height: 'auto', opacity: 1 }}
              exit={{ height: 0, opacity: 0 }}
              transition={{ duration: 0.2 }}
              className="overflow-hidden"
            >
              <div className="px-4 py-3 space-y-3 border-t border-[var(--vigil-border)]">
                {/* API Status */}
                <div className="flex items-center justify-between">
                  <div className="flex items-center space-x-2">
                    <Wifi className="w-4 h-4 text-[var(--vigil-text-secondary)]" />
                    <span className="text-sm text-[var(--vigil-text-secondary)]">API</span>
                  </div>
                  <div className="flex items-center space-x-2">
                    <span className={`text-sm font-medium ${getStatusColor()}`}>
                      {status.apiStatus}
                    </span>
                    <span className="text-xs text-[var(--vigil-text-muted)]">
                      {status.apiResponseTime}ms
                    </span>
                  </div>
                </div>

                {/* Database Status */}
                <div className="flex items-center justify-between">
                  <div className="flex items-center space-x-2">
                    <Database className="w-4 h-4 text-[var(--vigil-text-secondary)]" />
                    <span className="text-sm text-[var(--vigil-text-secondary)]">{t('status.database')}</span>
                  </div>
                  <span className={`text-sm font-medium ${status.databaseStatus === 'connected' ? 'text-green-500' : 'text-red-500'}`}>
                    {status.databaseStatus}
                  </span>
                </div>

                {/* Active Cameras */}
                <div className="flex items-center justify-between">
                  <div className="flex items-center space-x-2">
                    <Video className="w-4 h-4 text-[var(--vigil-text-secondary)]" />
                    <span className="text-sm text-[var(--vigil-text-secondary)]">{t('status.cameras')}</span>
                  </div>
                  <span className="text-sm font-medium text-gray-900 dark:text-white">
                    {totalCameras > 0 ? `${activeCameras}/${totalCameras}` : '0/0'}
                  </span>
                </div>

                {/* System Uptime */}
                <div className="flex items-center justify-between pt-2 border-t border-[var(--vigil-border)]">
                  <span className="text-xs text-[var(--vigil-text-muted)]">{t('status.uptime')}</span>
                  <span className="text-xs font-medium text-[var(--vigil-text-secondary)]">
                    {status.systemUptime}
                  </span>
                </div>
              </div>
            </motion.div>
          )}
        </AnimatePresence>
      </div>
    </motion.div>
  );
}

// Also export as named export for flexibility
export { StatusWidget };
