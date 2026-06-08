import { useEffect, useMemo, useState } from 'react';
import { Card, CardContent } from './ui/card';
import { Button } from './ui/button';
import { Input } from './ui/input';
import { Badge } from './ui/badge';
import {
  FileText,
  Download,
  Search,
  Eye,
  Trash2,
  TrendingUp,
  Users,
  Camera,
  AlertCircle,
  RefreshCw,
  Wifi,
  WifiOff
} from 'lucide-react';
import { toast } from 'sonner';
import { vigilClasses } from './vigil-theme';
import { ReportGenerationModal } from './ReportGenerationModal';
import { ReportViewer } from './ReportViewer';

import { Report } from '../data/reportsData';
import { deleteReport, downloadReportFile, fetchReportById, fetchReports } from '../utils/reportsApi';
import { useI18n } from '../i18n/I18nProvider';

function parseReportDate(value: string): Date | null {
  const parsed = new Date(value);
  return Number.isNaN(parsed.getTime()) ? null : parsed;
}

function matchesDateRange(date: Date | null, range: string): boolean {
  if (!date) return range === 'all-time';

  const now = new Date();
  const startOfToday = new Date(now.getFullYear(), now.getMonth(), now.getDate());
  const startOfMonth = new Date(now.getFullYear(), now.getMonth(), 1);

  if (range === 'last-7-days') {
    const threshold = new Date(startOfToday);
    threshold.setDate(threshold.getDate() - 7);
    return date >= threshold;
  }
  if (range === 'last-30-days') {
    const threshold = new Date(startOfToday);
    threshold.setDate(threshold.getDate() - 30);
    return date >= threshold;
  }
  if (range === 'last-90-days') {
    const threshold = new Date(startOfToday);
    threshold.setDate(threshold.getDate() - 90);
    return date >= threshold;
  }
  if (range === 'this-month') {
    return date >= startOfMonth;
  }
  return true;
}

export function AdminReports() {
  const { t } = useI18n();
  const typeLabel = (type: string) => t(`reports.type${type.charAt(0).toUpperCase()}${type.slice(1)}`) || type;
  const statusLabel = (status: string) => t(`reports.status${status.charAt(0).toUpperCase()}${status.slice(1)}`) || status;
  const [searchQuery, setSearchQuery] = useState('');
  const [selectedFilter, setSelectedFilter] = useState<'all' | 'incidents' | 'fire' | 'analytics' | 'cameras'>('all');
  const [dateRange, setDateRange] = useState('last-30-days');
  const [reports, setReports] = useState<Report[]>([]);
  const [isLoading, setIsLoading] = useState(false);
  const [backendConnected, setBackendConnected] = useState(true);
  const [lastSuccessAt, setLastSuccessAt] = useState<string | null>(null);

  // Modal State
  const [isModalOpen, setIsModalOpen] = useState(false);
  const [viewerOpen, setViewerOpen] = useState(false);
  const [viewedReport, setViewedReport] = useState<Report | null>(null);
  const [viewedReportData, setViewedReportData] = useState<Record<string, unknown> | null>(null);
  const [isLoadingReportData, setIsLoadingReportData] = useState(false);

  const loadReports = async (showFailureToast = false) => {
    setIsLoading(true);
    try {
      const realReports = await fetchReports();
      setReports(realReports);
      setBackendConnected(true);
      setLastSuccessAt(new Date().toLocaleTimeString());
    } catch {
      setBackendConnected(false);
      if (showFailureToast) {
        toast.error(t('reports.apiUnavailable'));
      }
    } finally {
      setIsLoading(false);
    }
  };

  useEffect(() => {
    let mounted = true;

    const safeLoad = async () => {
      if (!mounted) return;
      await loadReports(false);
    };

    safeLoad();
    return () => {
      mounted = false;
    };
  }, []);

  const reportsThisMonth = useMemo(() => {
    const now = new Date();
    return reports.filter((report) => {
      const generated = parseReportDate(report.generatedDate);
      return generated !== null
        && generated.getFullYear() === now.getFullYear()
        && generated.getMonth() === now.getMonth();
    }).length;
  }, [reports]);

  const generatorCount = useMemo(
    () => new Set(reports.map((report) => report.generatedBy).filter(Boolean)).size,
    [reports],
  );

  const stats = [
    { label: t('reports.statTotal'), value: reports.length.toString(), icon: FileText, color: 'text-blue-400' },
    { label: t('reports.statThisMonth'), value: reportsThisMonth.toString(), icon: TrendingUp, color: 'text-green-400' },
    { label: t('reports.statGenerators'), value: generatorCount.toString(), icon: Users, color: 'text-purple-400' },
    { label: t('reports.statIncidents'), value: reports.reduce((acc, r) => acc + (r.incidentsCount || 0), 0).toString(), icon: AlertCircle, color: 'text-red-400' },
  ];

  const filteredReports = reports.filter((report) => {
    const matchesSearch = report.title.toLowerCase().includes(searchQuery.toLowerCase())
      || report.id.toLowerCase().includes(searchQuery.toLowerCase());
    const matchesFilter = selectedFilter === 'all' || report.type === selectedFilter;
    const matchesDate = matchesDateRange(parseReportDate(report.generatedDate), dateRange);
    return matchesSearch && matchesFilter && matchesDate;
  });

  const handleGenerateReport = () => {
    setIsModalOpen(true);
  };

  const handleDeleteReport = async (id: string) => {
    try {
      await deleteReport(id);
      setReports((previous) => previous.filter((report) => report.id !== id));
      toast.success(t('reports.deletedOk'));
    } catch {
      toast.error(t('reports.deleteFail'));
    }
  };

  const handleDownload = async (report: Report) => {
    try {
      const blob = await downloadReportFile(report.id);
      const url = URL.createObjectURL(blob);
      const link = document.createElement('a');
      link.href = url;
      const ext = (report.format || 'json').toLowerCase();
      link.download = `${report.id}.${ext === 'xlsx' ? 'xls' : ext}`;
      document.body.appendChild(link);
      link.click();
      document.body.removeChild(link);
      URL.revokeObjectURL(url);
      toast.success(t('reports.downloadedOk', { title: report.title }));
    } catch {
      toast.error(t('reports.downloadFail'));
    }
  };

  const handleView = async (report: Report) => {
    setViewedReport(report);
    setViewerOpen(true);
    setIsLoadingReportData(true);
    try {
      const data = await fetchReportById(report.id);
      setViewedReportData(data);
    } catch {
      toast.error(t('reports.openFail'));
      setViewedReportData(null);
    } finally {
      setIsLoadingReportData(false);
    }
  };

  const getTypeColor = (type: string) => {
    switch (type) {
      case 'incidents':
        return 'bg-red-500/20 text-red-400 border-red-500/30';
      case 'fire':
        return 'bg-orange-500/20 text-orange-400 border-orange-500/30';
      case 'analytics':
        return 'bg-amber-500/20 text-amber-400 border-amber-500/30';
      case 'cameras':
        return 'bg-blue-500/20 text-blue-400 border-blue-500/30';
      default:
        return 'bg-gray-500/20 text-gray-400 border-gray-500/30';
    }
  };

  const getStatusColor = (status: string) => {
    switch (status) {
      case 'completed':
        return 'bg-green-500/20 text-green-400 border-green-500/30';
      case 'processing':
        return 'bg-amber-500/20 text-amber-400 border-amber-500/30';
      case 'failed':
        return 'bg-red-500/20 text-red-400 border-red-500/30';
      default:
        return 'bg-gray-500/20 text-gray-400 border-gray-500/30';
    }
  };

  const handleReportGenerated = (newReport: Report) => {
    setReports((previous) => [newReport, ...previous]);
  };

  return (
    <div className="space-y-6">
      {/* Report Generation Modal */}
      <ReportGenerationModal
        isOpen={isModalOpen}
        onClose={() => setIsModalOpen(false)}
        role="admin"
        defaultTab="incidents"
        onGenerate={handleReportGenerated}
      />

      {/* Report Viewer Modal */}
      <ReportViewer
        isOpen={viewerOpen}
        onClose={() => setViewerOpen(false)}
        report={viewedReport}
        data={viewedReportData}
        isLoading={isLoadingReportData}
      />

      {/* Header */}
      <div className="flex items-center justify-between">
        <div>
          <h2 className={`text-2xl font-bold ${vigilClasses.textPrimary}`}>
            {t('reports.title')}
          </h2>
          <p className={vigilClasses.textMuted}>
            {t('reports.subtitle')}
          </p>
          <div className="mt-2 flex items-center gap-3 text-xs">
            <span className={`inline-flex items-center gap-1.5 ${backendConnected ? 'text-green-600 dark:text-green-400' : 'text-amber-600 dark:text-amber-400'}`}>
              {backendConnected ? <Wifi className="w-3.5 h-3.5" /> : <WifiOff className="w-3.5 h-3.5" />}
              {backendConnected ? t('reports.apiConnected') : t('reports.apiDegraded')}
            </span>
            <span className={vigilClasses.textMuted}>
              {t('reports.lastSync')}: {lastSuccessAt || t('reports.notSynced')}
            </span>
          </div>
        </div>
        <div className="flex items-center gap-2">
          <Button
            variant="outline"
            onClick={() => loadReports(true)}
            disabled={isLoading}
            className="gap-2"
          >
            <RefreshCw className={`w-4 h-4 ${isLoading ? 'animate-spin' : ''}`} />
            {t('reports.retrySync')}
          </Button>
          <Button
            className="bg-gradient-to-r from-cyan-600 to-blue-600 hover:from-cyan-700 hover:to-blue-700 text-gray-900 dark:text-white"
            onClick={handleGenerateReport}
          >
            <FileText className="w-4 h-4 mr-2" />
            {t('reports.generateNew')}
          </Button>
        </div>
      </div>

      {/* Stats Cards */}
      <div className="grid grid-cols-1 md:grid-cols-2 lg:grid-cols-4 gap-4">
        {stats.map((stat) => {
          const Icon = stat.icon;
          return (
            <Card key={stat.label} className={vigilClasses.card}>
              <CardContent className="p-4">
                <div className="flex items-center justify-between">
                  <div>
                    <p className={`text-xs ${vigilClasses.textMuted} mb-1`}>{stat.label}</p>
                    <p className={`text-2xl font-bold ${stat.color}`}>{stat.value}</p>
                  </div>
                  <Icon className={`w-8 h-8 ${stat.color} opacity-50`} />
                </div>
              </CardContent>
            </Card>
          );
        })}
      </div>

      {/* Filters and Search */}
      <Card className={vigilClasses.card}>
        <CardContent className="p-4">
          <div className="flex flex-col md:flex-row gap-4">
            {/* Search */}
            <div className="flex-1 relative">
              <Search className="absolute left-3 top-1/2 -translate-y-1/2 w-4 h-4 text-gray-400" />
              <Input
                placeholder={t('reports.searchPlaceholder')}
                value={searchQuery}
                onChange={(e) => setSearchQuery(e.target.value)}
                className="pl-10"
              />
            </div>

            {/* Type Filter */}
            <div className="flex gap-2">
              {['all', 'incidents', 'fire', 'analytics', 'cameras'].map((filter) => (
                <Button
                  key={filter}
                  variant={selectedFilter === filter ? 'default' : 'outline'}
                  size="sm"
                  onClick={() => setSelectedFilter(filter as typeof selectedFilter)}
                  className="capitalize"
                >
                  {filter === 'all' ? t('reports.allTypes') : typeLabel(filter)}
                </Button>
              ))}
            </div>

            {/* Date Range */}
            <select
              value={dateRange}
              onChange={(e) => setDateRange(e.target.value)}
              className={`px-3 py-2 rounded-lg border ${vigilClasses.border} ${vigilClasses.bgCard} ${vigilClasses.textPrimary} text-sm`}
            >
              <option value="last-7-days">{t('reports.range7')}</option>
              <option value="last-30-days">{t('reports.range30')}</option>
              <option value="last-90-days">{t('reports.range90')}</option>
              <option value="all-time">{t('reports.rangeAll')}</option>
            </select>
          </div>
        </CardContent>
      </Card>

      {/* Reports List */}
      <div className="space-y-3">
        {filteredReports.map((report) => (
          <Card key={report.id} className={`${vigilClasses.card} hover:border-cyan-500/30 transition-all`}>
            <CardContent className="p-4">
              <div className="flex items-start justify-between gap-4">
                {/* Report Info */}
                <div className="flex-1">
                  <div className="flex items-center gap-3 mb-2">
                    <FileText className="w-5 h-5 text-cyan-400" />
                    <h3 className={`font-semibold ${vigilClasses.textPrimary}`}>
                      {report.title}
                    </h3>
                    <Badge className={getTypeColor(report.type)}>
                      {typeLabel(report.type)}
                    </Badge>
                    <Badge className={getStatusColor(report.status)}>
                      {statusLabel(report.status)}
                    </Badge>
                  </div>

                  <div className="grid grid-cols-2 md:grid-cols-4 gap-3 mt-3">
                    <div>
                      <p className={`text-xs ${vigilClasses.textMuted}`}>{t('reports.colId')}</p>
                      <p className={`text-sm font-mono ${vigilClasses.textSecondary}`}>{report.id}</p>
                    </div>
                    <div>
                      <p className={`text-xs ${vigilClasses.textMuted}`}>{t('reports.colGeneratedBy')}</p>
                      <p className={`text-sm ${vigilClasses.textSecondary}`}>{report.generatedBy}</p>
                    </div>
                    <div>
                      <p className={`text-xs ${vigilClasses.textMuted}`}>{t('reports.colDate')}</p>
                      <p className={`text-sm ${vigilClasses.textSecondary}`}>{report.generatedDate}</p>
                    </div>
                    <div>
                      <p className={`text-xs ${vigilClasses.textMuted}`}>{t('reports.colSize')}</p>
                      <p className={`text-sm ${vigilClasses.textSecondary}`}>{report.size}</p>
                    </div>
                  </div>

                  <div className="flex items-center gap-4 mt-3">
                    <div className="flex items-center gap-1.5">
                      <AlertCircle className="w-4 h-4 text-red-400" />
                      <span className={`text-xs ${vigilClasses.textMuted}`}>
                        {t('reports.incidentsCount', { count: report.incidentsCount || 0 })}
                      </span>
                    </div>
                    <div className="flex items-center gap-1.5">
                      <Camera className="w-4 h-4 text-cyan-400" />
                      <span className={`text-xs ${vigilClasses.textMuted}`}>
                        {t('reports.camerasCount', { count: report.camerasCount || 0 })}
                      </span>
                    </div>
                  </div>
                </div>

                {/* Actions */}
                <div className="flex flex-col gap-2">
                  <Button
                    size="sm"
                    variant="outline"
                    className="border-cyan-500/50 text-cyan-400 hover:bg-cyan-500/10"
                    onClick={() => handleView(report)}
                  >
                    <Eye className="w-4 h-4 mr-1" />
                    {t('reports.view')}
                  </Button>
                  <Button
                    size="sm"
                    className="bg-green-600 hover:bg-green-700 text-gray-900 dark:text-white"
                    disabled={report.status === 'processing'}
                    onClick={() => handleDownload(report)}
                  >
                    <Download className="w-4 h-4 mr-1" />
                    {t('reports.download')}
                  </Button>
                  <Button
                    size="sm"
                    variant="outline"
                    className="border-red-500/50 text-red-400 hover:bg-red-500/10"
                    onClick={() => handleDeleteReport(report.id)}
                  >
                    <Trash2 className="w-4 h-4 mr-1" />
                    {t('common.delete')}
                  </Button>
                </div>
              </div>
            </CardContent>
          </Card>
        ))}
      </div>

      {isLoading && (
        <Card className={vigilClasses.card}>
          <CardContent className="p-4 text-center">
            <p className={vigilClasses.textMuted}>{t('reports.loading')}</p>
          </CardContent>
        </Card>
      )}

      {filteredReports.length === 0 && (
        <Card className={vigilClasses.card}>
          <CardContent className="p-12 text-center">
            <FileText className="w-16 h-16 mx-auto text-gray-400 mb-4" />
            <p className={`text-lg ${vigilClasses.textSecondary}`}>{t('reports.none')}</p>
            <p className={vigilClasses.textMuted}>
              {t('reports.noneHint')}
            </p>
          </CardContent>
        </Card>
      )}
    </div>
  );
}
