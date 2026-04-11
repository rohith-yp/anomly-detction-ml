import { useState, useEffect } from 'react';
import { Card, CardContent, CardDescription, CardHeader, CardTitle } from './ui/card';
import { Badge } from './ui/badge';
import { Progress } from './ui/progress';
import { Button } from './ui/button';
import { vigilClasses } from './vigil-theme';
import {
  Activity,
  Database,
  Cpu,
  HardDrive,
  Wifi,
  Server,
  CheckCircle,
  RefreshCw,
  WifiOff,
} from 'lucide-react';

interface SystemMetric {
  name: string;
  value: number;
  unit: string;
  status: 'healthy' | 'warning' | 'critical';
  icon: React.ComponentType<{ className?: string }>;
}

export function SystemHealthView() {
  const [stats, setStats] = useState<any>(null);
  const [isLoading, setIsLoading] = useState(true);
  const [loadError, setLoadError] = useState<string | null>(null);
  const [lastSuccessAt, setLastSuccessAt] = useState<string | null>(null);
  const [isConnected, setIsConnected] = useState(true);

  const fetchStats = async (showFailureToast = false) => {
    try {
      setLoadError(null);
      const url = import.meta.env.VITE_API_URL
        ? `${import.meta.env.VITE_API_URL.replace(/\/$/, '')}/api/system-stats`
        : '/api/system-stats';
      const res = await fetch(url, { cache: 'no-store' });
      if (!res.ok) throw new Error(`HTTP ${res.status}`);
      const data = await res.json();
      setStats(data);
      setIsConnected(true);
      setLastSuccessAt(new Date().toLocaleTimeString());
    } catch (e) {
      console.error('Failed to fetch system stats', e);
      setIsConnected(false);
      setLoadError('Unable to load live system stats. Showing latest available data.');
      if (showFailureToast) {
        // Avoid noisy toasts during auto polling.
      }
    } finally {
      setIsLoading(false);
    }
  };

  useEffect(() => {
    let mounted = true;

    const safeFetch = async () => {
      if (!mounted) return;
      await fetchStats(false);
    };

    safeFetch();
    const int = setInterval(safeFetch, 6000);
    return () => {
      mounted = false;
      clearInterval(int);
    };
  }, []);

  const systemMetrics: SystemMetric[] = [
    { name: 'CPU Usage', value: stats?.metrics?.cpu || 0, unit: '%', status: (stats?.metrics?.cpu || 0) > 80 ? 'warning' : 'healthy', icon: Cpu },
    { name: 'Memory Usage', value: stats?.metrics?.memory || 0, unit: '%', status: (stats?.metrics?.memory || 0) > 85 ? 'warning' : 'healthy', icon: HardDrive },
    { name: 'Database Latency', value: stats?.metrics?.dbLatency || 0, unit: 'ms', status: (stats?.metrics?.dbLatency || 0) > 250 ? 'warning' : 'healthy', icon: Database },
    { name: 'API Latency', value: stats?.metrics?.latency || 0, unit: 'ms', status: (stats?.metrics?.latency || 0) > 350 ? 'warning' : 'healthy', icon: Activity },
    { name: 'Storage Used', value: stats?.metrics?.disk || 0, unit: '%', status: (stats?.metrics?.disk || 0) > 90 ? 'warning' : 'healthy', icon: Server },
    { name: 'Network Traffic', value: stats?.metrics?.networkMbps || 0, unit: 'Mbps', status: (stats?.metrics?.networkMbps || 0) > 200 ? 'warning' : 'healthy', icon: Wifi },
  ];

  const services = (stats?.services || [
    { name: 'API Gateway', status: 'offline', uptime: '-', responseTime: '0ms' },
  ]).map((service: any) => ({
    ...service,
    uptime: service.uptime || 'n/a',
    responseTime: service.responseTime || 'n/a',
  }));

  const getStatusColor = (status: string) => {
    switch (status) {
      case 'healthy':
      case 'online':
      case 'active':
        return vigilClasses.badgeSuccess;
      case 'warning':
        return vigilClasses.badgeWarning;
      case 'critical':
      case 'offline':
        return vigilClasses.badgeDanger;
      case 'training':
        return vigilClasses.badgeInfo;
      default:
        return vigilClasses.badgeInfo;
    }
  };

  const getProgressColor = (status: string) => {
    switch (status) {
      case 'healthy':
        return 'bg-green-500';
      case 'warning':
        return 'bg-amber-500';
      case 'critical':
        return 'bg-red-500';
      default:
        return 'bg-blue-500 dark:bg-cyan-500';
    }
  };

  return (
    <div className="space-y-6">
      {/* Header */}
      <div className="flex items-center gap-2">
        <Activity className="w-7 h-7 text-blue-600 dark:text-blue-400" />
        <h1 className="text-2xl font-bold tracking-tight text-blue-900 dark:text-blue-400">System Health</h1>
      </div>
      <p className="text-base text-muted-foreground">Monitor system performance, service uptime, and AI model status in real time.</p>
      <div className="flex flex-wrap items-center gap-3">
        <span className={`inline-flex items-center gap-1.5 text-xs ${isConnected ? 'text-green-600 dark:text-green-400' : 'text-amber-600 dark:text-amber-400'}`}>
          {isConnected ? <Wifi className="w-3.5 h-3.5" /> : <WifiOff className="w-3.5 h-3.5" />}
          {isConnected ? 'Health API Connected' : 'Health API Degraded'}
        </span>
        <span className={`text-xs ${vigilClasses.textMuted}`}>
          Last sync: {lastSuccessAt || 'Not synced yet'}
        </span>
        <span className={`text-xs ${vigilClasses.textMuted}`}>
          Sampled: {stats?.sampledAt ? new Date(stats.sampledAt).toLocaleTimeString() : 'n/a'}
        </span>
        <Button
          variant="outline"
          size="sm"
          onClick={() => fetchStats(true)}
          disabled={isLoading}
          className="gap-2"
        >
          <RefreshCw className={`w-4 h-4 ${isLoading ? 'animate-spin' : ''}`} />
          Retry Sync
        </Button>
      </div>

      {isLoading && !stats && (
        <Card className={vigilClasses.card}>
          <CardContent className="p-4">
            <p className={vigilClasses.textMuted}>Loading system health metrics...</p>
          </CardContent>
        </Card>
      )}

      {loadError && (
        <Card className={vigilClasses.card}>
          <CardContent className="p-4">
            <p className="text-amber-600 dark:text-amber-400 text-sm">{loadError}</p>
          </CardContent>
        </Card>
      )}

      {/* System Metrics Grid */}
      <div className="grid grid-cols-1 md:grid-cols-2 lg:grid-cols-3 gap-4">
        {systemMetrics.map((metric) => {
          const Icon = metric.icon;
          return (
            <Card key={metric.name} className={vigilClasses.card}>
              <CardContent className="p-6">
                <div className="flex items-start justify-between mb-4">
                  <div className="flex items-center gap-3">
                    <div className={`p-2 rounded-lg ${
                      metric.status === 'healthy' 
                        ? 'bg-green-100 dark:bg-green-900/30' 
                        : metric.status === 'warning'
                        ? 'bg-amber-100 dark:bg-amber-900/30'
                        : 'bg-red-100 dark:bg-red-900/30'
                    }`}>
                      <Icon className={`w-5 h-5 ${
                        metric.status === 'healthy' 
                          ? 'text-green-600 dark:text-green-400' 
                          : metric.status === 'warning'
                          ? 'text-amber-600 dark:text-amber-400'
                          : 'text-red-600 dark:text-red-400'
                      }`} />
                    </div>
                    <div>
                      <p className={`text-sm ${vigilClasses.textSecondary}`}>{metric.name}</p>
                      <div className="flex items-baseline gap-1 mt-1">
                        <span className={`text-2xl ${vigilClasses.textPrimary}`}>{metric.value}</span>
                        <span className={`text-sm ${vigilClasses.textMuted}`}>{metric.unit}</span>
                      </div>
                    </div>
                  </div>
                  <Badge className={getStatusColor(metric.status)}>
                    {metric.status}
                  </Badge>
                </div>
                <Progress value={metric.value} className="h-2" indicatorClassName={getProgressColor(metric.status)} />
              </CardContent>
            </Card>
          );
        })}
      </div>

      {/* Services Status */}
      <Card className={vigilClasses.card}>
        <CardHeader>
          <CardTitle className={vigilClasses.textPrimary}>Backend Services</CardTitle>
          <CardDescription>Real-time status of all microservices</CardDescription>
        </CardHeader>
        <CardContent>
          <div className="grid grid-cols-1 md:grid-cols-2 gap-4">
            {services.map((service: any) => (
              <div
                key={service.name}
                className={`p-4 rounded-lg border ${vigilClasses.border} hover:bg-gray-50 dark:hover:bg-gray-800/50 transition-colors`}
              >
                <div className="flex items-center justify-between mb-2">
                  <div className="flex items-center gap-2">
                    <CheckCircle className="w-4 h-4 text-green-600 dark:text-green-400" />
                    <span className={vigilClasses.textPrimary}>{service.name}</span>
                  </div>
                  <Badge className={getStatusColor(service.status)}>{service.status}</Badge>
                </div>
                <div className="grid grid-cols-2 gap-4 mt-3">
                  <div>
                    <p className={`text-xs ${vigilClasses.textMuted}`}>Uptime</p>
                    <p className={`text-sm ${vigilClasses.textSecondary}`}>{service.uptime}</p>
                  </div>
                  <div>
                    <p className={`text-xs ${vigilClasses.textMuted}`}>Response Time</p>
                    <p className={`text-sm ${vigilClasses.textSecondary}`}>{service.responseTime}</p>
                  </div>
                </div>
              </div>
            ))}
          </div>
        </CardContent>
      </Card>

    </div>
  );
}