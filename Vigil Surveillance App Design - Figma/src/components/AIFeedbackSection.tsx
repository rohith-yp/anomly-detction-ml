import { useEffect, useMemo, useState } from 'react';
import { Card, CardContent, CardHeader, CardTitle } from './ui/card';
import { Activity, Database } from 'lucide-react';
import {
  PieChart,
  Pie,
  Cell,
  BarChart,
  Bar,
  XAxis,
  YAxis,
  CartesianGrid,
  Tooltip,
  ResponsiveContainer,
} from 'recharts';
import { useTheme } from './ThemeProvider';

type FeedbackLog = {
  id: string;
  feedback_type?: 'confirm' | 'reject';
  created_at?: string;
};

const COLORS = {
  confirm: '#10b981',
  reject: '#ef4444',
};

export function AIFeedbackSection() {
  const { theme } = useTheme();
  const [feedbackLogs, setFeedbackLogs] = useState<FeedbackLog[]>([]);
  const API_URL = (import.meta as any).env.VITE_API_URL || '';

  const fetchData = async () => {
    try {
      const feedbackRes = await fetch(`${API_URL}/api/feedback`, { cache: 'no-store' });

      if (feedbackRes.ok) {
        const feedbackData = await feedbackRes.json();
        setFeedbackLogs(Array.isArray(feedbackData) ? feedbackData : []);
      } else {
        setFeedbackLogs([]);
      }
    } catch (error) {
      console.error('Failed to load AI feedback data:', error);
      setFeedbackLogs([]);
    }
  };

  useEffect(() => {
    fetchData();
    const interval = setInterval(fetchData, 10000);
    return () => clearInterval(interval);
  }, []);

  const confirmed = feedbackLogs.filter(item => item.feedback_type === 'confirm').length;
  const rejected = feedbackLogs.filter(item => item.feedback_type === 'reject').length;

  const feedbackByDay = useMemo(() => {
    const dayMap = new Map<string, { day: string; confirm: number; reject: number }>();
    [...feedbackLogs]
      .slice()
      .sort((a, b) => String(a.created_at || '').localeCompare(String(b.created_at || '')))
      .forEach((entry) => {
        const day = String(entry.created_at || '').slice(0, 10) || 'unknown';
        const current = dayMap.get(day) || { day, confirm: 0, reject: 0 };
        if (entry.feedback_type === 'confirm') current.confirm += 1;
        if (entry.feedback_type === 'reject') current.reject += 1;
        dayMap.set(day, current);
      });

    return Array.from(dayMap.values()).slice(-8);
  }, [feedbackLogs]);

  return (
    <div className="space-y-6">
      <div>
        <h2 className="text-2xl font-bold text-foreground mb-1">AI Feedback</h2>
        <p className="text-muted-foreground">Two live feedback graphs from system feedback data</p>
      </div>

      <div className="grid grid-cols-1 lg:grid-cols-2 gap-6">
        <Card className="bg-card/80 backdrop-blur border-border">
          <CardHeader>
            <CardTitle className="flex items-center gap-2 text-card-foreground">
              <Database className="w-4 h-4 text-blue-600 dark:text-blue-400" />
              Feedback Outcome Split
            </CardTitle>
          </CardHeader>
          <CardContent>
            <ResponsiveContainer width="100%" height={280}>
              <PieChart>
                <Pie
                  data={[
                    { name: 'Confirmed', value: confirmed, color: COLORS.confirm },
                    { name: 'Rejected', value: rejected, color: COLORS.reject },
                  ].filter(item => item.value > 0)}
                  dataKey="value"
                  nameKey="name"
                  innerRadius={70}
                  outerRadius={100}
                  paddingAngle={4}
                >
                  {[
                    { name: 'Confirmed', value: confirmed, color: COLORS.confirm },
                    { name: 'Rejected', value: rejected, color: COLORS.reject },
                  ].filter(item => item.value > 0).map((entry) => (
                    <Cell key={entry.name} fill={entry.color} />
                  ))}
                </Pie>
                <Tooltip />
              </PieChart>
            </ResponsiveContainer>
          </CardContent>
        </Card>

        <Card className="bg-card/80 backdrop-blur border-border">
          <CardHeader>
            <CardTitle className="flex items-center gap-2 text-card-foreground">
              <Activity className="w-4 h-4 text-blue-600 dark:text-blue-400" />
              Feedback Trend
            </CardTitle>
          </CardHeader>
          <CardContent>
            <ResponsiveContainer width="100%" height={280}>
              <BarChart data={feedbackByDay}>
                <CartesianGrid strokeDasharray="3 3" stroke={theme === 'dark' ? '#374151' : '#e5e7eb'} />
                <XAxis dataKey="day" stroke={theme === 'dark' ? '#9ca3af' : '#6b7280'} />
                <YAxis stroke={theme === 'dark' ? '#9ca3af' : '#6b7280'} />
                <Tooltip />
                <Bar dataKey="confirm" fill={COLORS.confirm} name="Confirmed" />
                <Bar dataKey="reject" fill={COLORS.reject} name="Rejected" />
              </BarChart>
            </ResponsiveContainer>
          </CardContent>
        </Card>
      </div>

      {!feedbackLogs.length && (
        <p className="text-sm text-muted-foreground">No feedback entries yet. Graphs will populate after confirm/reject actions are recorded.</p>
      )}
    </div>
  );
}