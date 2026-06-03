import { useEffect, useState } from 'react';
import { toast } from 'sonner';
import { Card, CardContent, CardDescription, CardHeader, CardTitle } from './ui/card';
import { Badge } from './ui/badge';
import { Progress } from './ui/progress';
import { Button } from './ui/button';
import { vigilClasses } from './vigil-theme';
import {
  Activity,
  Cpu,
  Database,
  Flame,
  HardDrive,
  RefreshCw,
  RotateCcw,
  Server,
  ShieldAlert,
  Wifi,
  WifiOff,
} from 'lucide-react';
import { apiFetch, buildAuthHeaders } from '../utils/api';
import { getIncidentMeta, getIncidentToneStyles } from '../utils/incidentMeta';

interface SystemMetric {
  name: string;
  value: number;
  unit: string;
  status: 'healthy' | 'warning' | 'critical';
  icon: React.ComponentType<{ className?: string }>;
}

interface ModelHealthItem {
  id: string;
  task: string;
  name: string;
  runtime: string;
  threshold: number | null;
  enabled: boolean;
  health_state: string;
  status?: string;
  validation_errors?: string[];
  benchmark_report?: string | null;
  loadable?: boolean;
  supported?: boolean;
}

interface SystemHealthViewProps {
  role?: 'admin' | 'officer' | 'security' | null;
}

export function SystemHealthView({ role }: SystemHealthViewProps = {}) {
  const [stats, setStats] = useState<any>(null);
  const [models, setModels] = useState<ModelHealthItem[]>([]);
  const [isLoading, setIsLoading] = useState(true);
  const [loadError, setLoadError] = useState<string | null>(null);
  const [lastSuccessAt, setLastSuccessAt] = useState<string | null>(null);
  const [isConnected, setIsConnected] = useState(true);
  const [updatingModelId, setUpdatingModelId] = useState<string | null>(null);
  const [resettingDemo, setResettingDemo] = useState(false);
  const [runtimeMode, setRuntimeMode] = useState<string | null>(null);
  // Show the Reset Demo control only for admins running demo_local. The
  // backend enforces the same rule, so this is a UX gate, not a security one.
  const canResetDemo = role === 'admin' && runtimeMode === 'demo_local';

  useEffect(() => {
    let cancelled = false;
    void (async () => {
      try {
        const response = await apiFetch('/api/health');
        if (!response.ok || cancelled) return;
        const payload = await response.json();
        if (!cancelled) setRuntimeMode(payload?.runtime_mode || null);
      } catch {
        // health endpoint failure is surfaced elsewhere; just leave runtimeMode null.
      }
    })();
    return () => { cancelled = true; };
  }, []);

  const handleResetDemo = async () => {
    if (resettingDemo) return;
    const confirmed = window.confirm(
      'Reset all demo state? This clears every incident, dispatch, and action so the next rehearsal starts clean. On-disk evidence is preserved.',
    );
    if (!confirmed) return;
    setResettingDemo(true);
    try {
      const response = await apiFetch('/api/demo/reset', {
        method: 'POST',
        headers: buildAuthHeaders({ 'Content-Type': 'application/json' }),
        body: JSON.stringify({}),
      });
      if (!response.ok) {
        const text = await response.text().catch(() => '');
        throw new Error(text || `HTTP ${response.status}`);
      }
      toast.success('Demo state reset — incidents and dispatches cleared.');
      await fetchStats(false);
    } catch (err) {
      const message = err instanceof Error ? err.message : 'Reset failed';
      toast.error(`Demo reset failed: ${message}`);
    } finally {
      setResettingDemo(false);
    }
  };

  const fetchStats = async (_showFailureToast = false) => {
    try {
      setLoadError(null);
      const [statsResponse, modelsResponse] = await Promise.all([
        apiFetch('/api/system-stats', { cache: 'no-store' }),
        apiFetch('/api/models', { cache: 'no-store' }),
      ]);

      if (!statsResponse.ok) {
        throw new Error(`HTTP ${statsResponse.status}`);
      }

      const statsData = await statsResponse.json();
      setStats(statsData);

      if (modelsResponse.ok) {
        const modelsData = await modelsResponse.json();
        setModels(Array.isArray(modelsData) ? modelsData : []);
      } else {
        setModels([]);
      }

      setIsConnected(true);
      setLastSuccessAt(new Date().toLocaleTimeString());
    } catch {
      setIsConnected(false);
      setLoadError('Unable to load live system stats. Showing latest available data.');
    } finally {
      setIsLoading(false);
    }
  };

  const toggleFireModel = async (model: ModelHealthItem) => {
    try {
      setUpdatingModelId(model.id);
      const response = await apiFetch(`/api/models/${model.id}`, {
        method: 'PATCH',
        headers: { 'Content-Type': 'application/json' },
        body: JSON.stringify({ enabled: !model.enabled }),
      });
      if (!response.ok) {
        throw new Error(`HTTP ${response.status}`);
      }
      const updated = await response.json();
      setModels((previous) => previous.map((item) => item.id === updated.id ? updated : item));
      await fetchStats(false);
    } catch {
      setLoadError('Unable to update fire model state. Check permissions and artifact readiness.');
    } finally {
      setUpdatingModelId(null);
    }
  };

  useEffect(() => {
    let mounted = true;

    const safeFetch = async () => {
      if (!mounted) return;
      await fetchStats(false);
    };

    void safeFetch();
    const interval = setInterval(() => {
      void safeFetch();
    }, 6000);

    return () => {
      mounted = false;
      clearInterval(interval);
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
  const sourceSummary = stats?.sources || {};
  const incidentSummary = stats?.incidents || {};
  const inferenceSummary = stats?.inference || {};
  const statsModels = new Map(
    ((stats?.models || []) as Array<Record<string, unknown>>).map((model: any) => [
      String(model.task || model.id || ''),
      model,
    ])
  );
  const operationalHighlights = [
    {
      label: 'Active Sources',
      value: `${Number(sourceSummary.active || 0)}/${Number(sourceSummary.total || 0)}`,
      detail: `${Number(sourceSummary.degraded || 0)} degraded`,
      icon: Server,
      tone: 'text-blue-600 dark:text-blue-400',
    },
    {
      label: 'Inference Avg',
      value: `${Number(inferenceSummary.averageLatencyMs || 0)}ms`,
      detail: `${Number(inferenceSummary.sampleCount || 0)} live samples`,
      icon: Activity,
      tone: 'text-cyan-600 dark:text-cyan-400',
    },
    {
      label: 'Active Incidents',
      value: String(Number(incidentSummary.active || 0)),
      detail: `${Number(stats?.counts?.incidentsTotal || 0)} total incidents`,
      icon: ShieldAlert,
      tone: 'text-red-600 dark:text-red-400',
    },
    {
      label: 'DB Driver',
      value: String(stats?.db?.driver || 'unknown'),
      detail: stats?.db?.ok ? 'Database reachable' : String(stats?.db?.error || 'Database unavailable'),
      icon: Database,
      tone: stats?.db?.ok ? 'text-green-600 dark:text-green-400' : 'text-red-600 dark:text-red-400',
    },
  ];

  const getStatusColor = (status: string) => {
    switch (status) {
      case 'healthy':
      case 'online':
      case 'active':
        return vigilClasses.badgeSuccess;
      case 'warning':
      case 'degraded':
      case 'disabled':
        return vigilClasses.badgeWarning;
      case 'critical':
      case 'offline':
      case 'failed':
        return vigilClasses.badgeDanger;
      case 'loaded':
      case 'warming':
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
      <div className="flex items-center gap-2">
        <Activity className="w-7 h-7 text-blue-600 dark:text-blue-400" />
        <h1 className="text-2xl font-bold tracking-tight text-blue-900 dark:text-blue-400">System Health</h1>
      </div>
      <p className="text-base text-muted-foreground">Monitor system performance, service uptime, and model registry state in real time.</p>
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
        {canResetDemo && (
          <Button
            variant="outline"
            size="sm"
            onClick={handleResetDemo}
            disabled={resettingDemo}
            className="gap-2 border-amber-400/60 text-amber-700 hover:bg-amber-100/30 dark:text-amber-300 dark:hover:bg-amber-500/10"
            title="Clear all incidents/dispatches so the next demo run starts clean."
          >
            <RotateCcw className={`w-4 h-4 ${resettingDemo ? 'animate-spin' : ''}`} />
            {resettingDemo ? 'Resetting…' : 'Reset Demo'}
          </Button>
        )}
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

      <div className="grid grid-cols-1 md:grid-cols-2 xl:grid-cols-4 gap-4">
        {operationalHighlights.map((item) => {
          const Icon = item.icon;
          return (
            <Card key={item.label} className={vigilClasses.card}>
              <CardContent className="p-5">
                <div className="flex items-start justify-between gap-3">
                  <div>
                    <p className={`text-xs ${vigilClasses.textMuted}`}>{item.label}</p>
                    <p className={`text-2xl font-bold mt-1 ${item.tone}`}>{item.value}</p>
                    <p className={`text-xs mt-2 ${vigilClasses.textMuted}`}>{item.detail}</p>
                  </div>
                  <div className="rounded-lg bg-muted p-2">
                    <Icon className={`w-5 h-5 ${item.tone}`} />
                  </div>
                </div>
              </CardContent>
            </Card>
          );
        })}
      </div>

      <Card className={vigilClasses.card}>
        <CardHeader>
          <CardTitle className={vigilClasses.textPrimary}>Backend Services</CardTitle>
          <CardDescription>Real-time status of runtime services</CardDescription>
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
                    <ShieldAlert className="w-4 h-4 text-green-600 dark:text-green-400" />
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

      <div className="grid grid-cols-1 xl:grid-cols-2 gap-4">
        <Card className={vigilClasses.card}>
          <CardHeader>
            <CardTitle className={vigilClasses.textPrimary}>Source Health</CardTitle>
            <CardDescription>Real source states, restart counts, and error totals from the backend runtime.</CardDescription>
          </CardHeader>
          <CardContent className="space-y-4">
            <div className="grid grid-cols-2 md:grid-cols-4 gap-3">
              <div className={`rounded-lg border ${vigilClasses.border} p-3`}>
                <p className={`text-xs ${vigilClasses.textMuted}`}>Enabled</p>
                <p className={`text-lg ${vigilClasses.textPrimary}`}>{Number(sourceSummary.enabled || 0)}</p>
              </div>
              <div className={`rounded-lg border ${vigilClasses.border} p-3`}>
                <p className={`text-xs ${vigilClasses.textMuted}`}>Running</p>
                <p className={`text-lg text-green-600 dark:text-green-400`}>{Number(sourceSummary.active || 0)}</p>
              </div>
              <div className={`rounded-lg border ${vigilClasses.border} p-3`}>
                <p className={`text-xs ${vigilClasses.textMuted}`}>Restarts</p>
                <p className={`text-lg text-amber-600 dark:text-amber-400`}>{Number(sourceSummary.restartCountTotal || 0)}</p>
              </div>
              <div className={`rounded-lg border ${vigilClasses.border} p-3`}>
                <p className={`text-xs ${vigilClasses.textMuted}`}>Errors</p>
                <p className={`text-lg text-red-600 dark:text-red-400`}>{Number(sourceSummary.errorCountTotal || 0)}</p>
              </div>
            </div>

            <div>
              <p className={`text-xs mb-2 ${vigilClasses.textMuted}`}>By State</p>
              <div className="flex flex-wrap gap-2">
                {Object.entries(sourceSummary.byState || {}).length === 0 ? (
                  <Badge className={vigilClasses.badgeInfo}>No sources</Badge>
                ) : (
                  Object.entries(sourceSummary.byState || {}).map(([state, count]) => (
                    <Badge key={state} className={state === 'running' ? vigilClasses.badgeSuccess : state === 'degraded' || state === 'error' ? vigilClasses.badgeWarning : vigilClasses.badgeInfo}>
                      {state}: {Number(count)}
                    </Badge>
                  ))
                )}
              </div>
            </div>

            <div>
              <p className={`text-xs mb-2 ${vigilClasses.textMuted}`}>By Kind</p>
              <div className="flex flex-wrap gap-2">
                {Object.entries(sourceSummary.byKind || {}).length === 0 ? (
                  <Badge className={vigilClasses.badgeInfo}>No source kinds recorded</Badge>
                ) : (
                  Object.entries(sourceSummary.byKind || {}).map(([kind, count]) => (
                    <Badge key={kind} className={vigilClasses.badgeInfo}>
                      {kind}: {Number(count)}
                    </Badge>
                  ))
                )}
              </div>
            </div>
          </CardContent>
        </Card>

        <Card className={vigilClasses.card}>
          <CardHeader>
            <CardTitle className={vigilClasses.textPrimary}>Incident Activity</CardTitle>
            <CardDescription>Active incident mix and inference latency samples currently reported by the backend.</CardDescription>
          </CardHeader>
          <CardContent className="space-y-4">
            <div className="grid grid-cols-2 md:grid-cols-3 gap-3">
              <div className={`rounded-lg border ${vigilClasses.border} p-3`}>
                <p className={`text-xs ${vigilClasses.textMuted}`}>Active</p>
                <p className={`text-lg text-red-600 dark:text-red-400`}>{Number(incidentSummary.active || 0)}</p>
              </div>
              <div className={`rounded-lg border ${vigilClasses.border} p-3`}>
                <p className={`text-xs ${vigilClasses.textMuted}`}>Inference Avg</p>
                <p className={`text-lg text-cyan-600 dark:text-cyan-400`}>{Number(inferenceSummary.averageLatencyMs || 0)}ms</p>
              </div>
              <div className={`rounded-lg border ${vigilClasses.border} p-3`}>
                <p className={`text-xs ${vigilClasses.textMuted}`}>Inference Max</p>
                <p className={`text-lg ${vigilClasses.textPrimary}`}>{Number(inferenceSummary.maxLatencyMs || 0)}ms</p>
              </div>
            </div>

            <div>
              <p className={`text-xs mb-2 ${vigilClasses.textMuted}`}>Active Incidents By Type</p>
              <div className="flex flex-wrap gap-2">
                {Object.entries(incidentSummary.activeByType || {}).length === 0 ? (
                  <Badge className={vigilClasses.badgeInfo}>No active incidents</Badge>
                ) : (
                  Object.entries(incidentSummary.activeByType || {}).map(([type, count]) => (
                    <Badge key={type} className={type === 'fire' ? vigilClasses.badgeWarning : vigilClasses.badgeDanger}>
                      {type}: {Number(count)}
                    </Badge>
                  ))
                )}
              </div>
            </div>

            <div>
              <p className={`text-xs mb-2 ${vigilClasses.textMuted}`}>Inference Samples</p>
              <p className={`text-sm ${vigilClasses.textSecondary}`}>
                Camera samples: {Number(inferenceSummary.cameraLatencyMs?.sampleCount || 0)}
                {' '}| Model tasks: {Number(Object.keys(inferenceSummary.modelLatencyMs?.byTask || {}).length)}
              </p>
            </div>
          </CardContent>
        </Card>
      </div>

      <Card className={vigilClasses.card}>
        <CardHeader>
          <CardTitle className={vigilClasses.textPrimary}>Detector Registry</CardTitle>
          <CardDescription>Live model health, artifact readiness, and fire enablement controls.</CardDescription>
        </CardHeader>
        <CardContent>
          <div className="grid grid-cols-1 lg:grid-cols-2 gap-4">
            {models.map((model) => {
              const modelStats = statsModels.get(model.task);
              const meta = getIncidentMeta(model.task);
              const styles = getIncidentToneStyles(meta.tone);
              const status = model.enabled ? (model.status || model.health_state) : 'disabled';
              const Icon = model.task === 'fire' ? Flame : meta.alertIcon;

              return (
                <div
                  key={model.id}
                  className={`p-4 rounded-lg border ${vigilClasses.border} hover:bg-gray-50 dark:hover:bg-gray-800/50 transition-colors`}
                >
                  <div className="flex items-start justify-between gap-3">
                    <div className="flex items-start gap-3">
                      <div className={`p-2 rounded-lg ${styles.iconSurface}`}>
                        <Icon className={`w-5 h-5 ${styles.iconText}`} />
                      </div>
                      <div>
                        <div className="flex flex-wrap items-center gap-2">
                          <p className={vigilClasses.textPrimary}>{model.name}</p>
                          <Badge className={styles.badge}>{meta.label}</Badge>
                          <Badge className={getStatusColor(status)}>{status}</Badge>
                        </div>
                        <p className={`text-xs ${vigilClasses.textMuted} mt-1`}>
                          Runtime: {model.runtime}
                          {typeof model.threshold === 'number' ? ` | Threshold ${model.threshold.toFixed(2)}` : ''}
                        </p>
                      </div>
                    </div>

                    {model.task === 'fire' && (
                      <Button
                        size="sm"
                        variant={model.enabled ? 'outline' : 'default'}
                        onClick={() => toggleFireModel(model)}
                        disabled={updatingModelId === model.id}
                        className={model.enabled ? 'border-orange-500/40 text-orange-500 hover:bg-orange-500/10' : 'bg-orange-600 hover:bg-orange-700 text-white'}
                      >
                        {updatingModelId === model.id ? 'Updating...' : model.enabled ? 'Disable Fire' : 'Enable Fire'}
                      </Button>
                    )}
                  </div>

                  <div className="grid grid-cols-2 gap-3 mt-4">
                    <div>
                      <p className={`text-xs ${vigilClasses.textMuted}`}>Predictions</p>
                      <p className={`text-sm ${vigilClasses.textSecondary}`}>{Number(modelStats?.totalPredictions || 0)}</p>
                    </div>
                    <div>
                      <p className={`text-xs ${vigilClasses.textMuted}`}>Loadable</p>
                      <p className={`text-sm ${vigilClasses.textSecondary}`}>{model.loadable ? 'Yes' : 'No'}</p>
                    </div>
                    <div>
                      <p className={`text-xs ${vigilClasses.textMuted}`}>Enabled</p>
                      <p className={`text-sm ${vigilClasses.textSecondary}`}>{model.enabled ? 'Yes' : 'No'}</p>
                    </div>
                    <div>
                      <p className={`text-xs ${vigilClasses.textMuted}`}>Benchmark</p>
                      <p className={`text-sm ${vigilClasses.textSecondary}`}>{model.benchmark_report || 'n/a'}</p>
                    </div>
                  </div>

                  {Array.isArray(model.validation_errors) && model.validation_errors.length > 0 && (
                    <div className={`mt-4 rounded-lg p-3 border ${styles.notificationBorder}`}>
                      <p className={`text-xs font-semibold ${styles.notificationIconText}`}>Validation Notes</p>
                      <p className={`text-xs ${vigilClasses.textMuted} mt-1`}>
                        {String(model.validation_errors[0])}
                      </p>
                    </div>
                  )}
                </div>
              );
            })}
          </div>
        </CardContent>
      </Card>
    </div>
  );
}
