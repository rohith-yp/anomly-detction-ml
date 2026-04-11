import { useEffect, useMemo, useState } from 'react';
import { Card, CardContent, CardHeader, CardTitle } from './ui/card';
import { Badge } from './ui/badge';
import { Select, SelectContent, SelectItem, SelectTrigger, SelectValue } from './ui/select';
import { Area, AreaChart, CartesianGrid, Cell, Pie, PieChart, ResponsiveContainer, Tooltip, XAxis, YAxis } from 'recharts';
import { Activity, AlertCircle, Calendar, CheckCircle } from 'lucide-react';

type Incident = {
  id: string;
  type?: string;
  status?: string;
  timestamp?: string;
  confidence?: number;
  camera_id?: string;
  camera?: string;
};

const API_URL = (import.meta as any).env.VITE_API_URL || '';

const daysForRange: Record<string, number> = {
  '7days': 7,
  '30days': 30,
  '90days': 90,
};

export function AnalyticsView() {
  const [timeRange, setTimeRange] = useState('7days');
  const [incidents, setIncidents] = useState<Incident[]>([]);

  useEffect(() => {
    let mounted = true;
    const fetchIncidents = async () => {
      try {
        const res = await fetch(`${API_URL}/api/incidents?limit=1000`);
        if (!res.ok) return;
        const data = await res.json();
        if (mounted && Array.isArray(data)) {
          setIncidents(data);
        }
      } catch {
        if (mounted) setIncidents([]);
      }
    };

    fetchIncidents();
    const interval = setInterval(fetchIncidents, 10000);
    return () => {
      mounted = false;
      clearInterval(interval);
    };
  }, []);

  const filtered = useMemo(() => {
    const days = daysForRange[timeRange] ?? 7;
    const now = Date.now();
    const threshold = now - days * 24 * 60 * 60 * 1000;
    return incidents.filter((inc) => {
      const ts = Date.parse(inc.timestamp || '');
      return Number.isFinite(ts) && ts >= threshold;
    });
  }, [incidents, timeRange]);

  const stats = useMemo(() => {
    const total = filtered.length;
    const active = filtered.filter((i) => !['resolved', 'dismissed'].includes((i.status || '').toLowerCase())).length;
    const resolved = filtered.filter((i) => (i.status || '').toLowerCase() === 'resolved').length;
    const avgConfidence = total
      ? (filtered.reduce((sum, i) => sum + Number(i.confidence || 0), 0) / total) * 100
      : 0;
    const resolutionRate = total ? (resolved / total) * 100 : 0;
    return { total, active, resolved, avgConfidence, resolutionRate };
  }, [filtered]);

  const trendData = useMemo(() => {
    const buckets = new Map<string, { date: string; total: number; violence: number; crash: number }>();
    for (const inc of filtered) {
      const d = new Date(inc.timestamp || '');
      if (Number.isNaN(d.getTime())) continue;
      const key = d.toISOString().slice(0, 10);
      if (!buckets.has(key)) {
        buckets.set(key, { date: key, total: 0, violence: 0, crash: 0 });
      }
      const row = buckets.get(key)!;
      row.total += 1;
      const t = (inc.type || '').toLowerCase();
      if (t.includes('violence')) row.violence += 1;
      if (t.includes('crash') || t.includes('car')) row.crash += 1;
    }
    return Array.from(buckets.values()).sort((a, b) => a.date.localeCompare(b.date));
  }, [filtered]);

  const typeData = useMemo(() => {
    const violence = filtered.filter((i) => (i.type || '').toLowerCase().includes('violence')).length;
    const crash = filtered.filter((i) => {
      const t = (i.type || '').toLowerCase();
      return t.includes('crash') || t.includes('car');
    }).length;
    const other = Math.max(0, filtered.length - violence - crash);
    return [
      { name: 'Violence', value: violence, color: '#ef4444' },
      { name: 'Crash', value: crash, color: '#f59e0b' },
      { name: 'Other', value: other, color: '#3b82f6' },
    ];
  }, [filtered]);

  return (
    <div className="space-y-6 text-foreground">
      <div className="flex flex-col gap-4 md:flex-row md:items-center md:justify-between">
        <div>
          <h2 className="text-2xl font-bold mb-1">Analytics</h2>
          <p className="text-muted-foreground">Live analytics from incident database records</p>
        </div>
        <div className="flex items-center gap-3">
          <Badge variant="outline" className="h-9 px-3 flex items-center gap-2 border-dashed">
            <Calendar className="w-3 h-3 text-muted-foreground" />
            <span>{new Date().getFullYear()}</span>
          </Badge>
          <Select value={timeRange} onValueChange={setTimeRange}>
            <SelectTrigger className="w-48 bg-card border-border text-foreground">
              <SelectValue />
            </SelectTrigger>
            <SelectContent className="bg-card border-border text-foreground">
              <SelectItem value="7days">Last 7 Days</SelectItem>
              <SelectItem value="30days">Last 30 Days</SelectItem>
              <SelectItem value="90days">Last 90 Days</SelectItem>
            </SelectContent>
          </Select>
        </div>
      </div>

      <div className="grid grid-cols-1 md:grid-cols-2 lg:grid-cols-3 gap-4">
        <Card><CardContent className="p-6"><div className="flex items-center justify-between"><Activity className="w-7 h-7 text-cyan-500" /><span className="text-2xl">{stats.total}</span></div><p className="text-sm text-muted-foreground mt-2">Total Incidents</p></CardContent></Card>
        <Card><CardContent className="p-6"><div className="flex items-center justify-between"><AlertCircle className="w-7 h-7 text-red-500" /><span className="text-2xl">{stats.active}</span></div><p className="text-sm text-muted-foreground mt-2">Open Incidents</p></CardContent></Card>
        <Card><CardContent className="p-6"><div className="flex items-center justify-between"><CheckCircle className="w-7 h-7 text-green-500" /><span className="text-2xl">{stats.resolutionRate.toFixed(1)}%</span></div><p className="text-sm text-muted-foreground mt-2">Resolution Rate</p></CardContent></Card>
      </div>

      <div className="grid grid-cols-1 xl:grid-cols-2 gap-6">
        <Card>
          <CardHeader><CardTitle>Incidents Trend</CardTitle></CardHeader>
          <CardContent>
            <div className="h-[300px]">
              <ResponsiveContainer width="100%" height="100%">
                <AreaChart data={trendData}>
                  <CartesianGrid strokeDasharray="3 3" strokeOpacity={0.2} />
                  <XAxis dataKey="date" />
                  <YAxis />
                  <Tooltip />
                  <Area dataKey="total" stroke="#06b6d4" fill="#06b6d4" fillOpacity={0.2} />
                  <Area dataKey="violence" stroke="#ef4444" fill="#ef4444" fillOpacity={0.1} />
                  <Area dataKey="crash" stroke="#f59e0b" fill="#f59e0b" fillOpacity={0.1} />
                </AreaChart>
              </ResponsiveContainer>
            </div>
          </CardContent>
        </Card>

        <Card>
          <CardHeader><CardTitle>Incidents by Type</CardTitle></CardHeader>
          <CardContent>
            <div className="h-[300px]">
              <ResponsiveContainer width="100%" height="100%">
                <PieChart>
                  <Pie data={typeData} dataKey="value" nameKey="name" cx="50%" cy="50%" outerRadius={95} label>
                    {typeData.map((entry, i) => <Cell key={`cell-${i}`} fill={entry.color} />)}
                  </Pie>
                  <Tooltip />
                </PieChart>
              </ResponsiveContainer>
            </div>
          </CardContent>
        </Card>
      </div>
    </div>
  );
}
