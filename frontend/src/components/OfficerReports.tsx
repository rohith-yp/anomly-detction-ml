import { useEffect, useState } from 'react';
import { vigilClasses } from './vigil-theme';
import { Button } from './ui/button';
import { Card } from './ui/card';
import { Badge } from './ui/badge';
import {
  FileText,
  BarChart3,
  Camera,
  Flame,
  Download,
  Eye,
  Share2,
  Trash2,
  FileBarChart,
  Filter,
  RefreshCw,
  Wifi,
  WifiOff,
} from 'lucide-react';
import { motion, AnimatePresence } from 'motion/react';
import { toast } from 'sonner';
import { ReportGenerationModal } from './ReportGenerationModal';
import { ReportViewer } from './ReportViewer';

import { Report } from '../data/reportsData';
import { deleteReport, downloadReportFile, fetchReportById, fetchReports } from '../utils/reportsApi';
import { useI18n } from '../i18n/I18nProvider';

function parseReportDate(value: string): Date | null {
  const parsed = new Date(value);
  return Number.isNaN(parsed.getTime()) ? null : parsed;
}

export function OfficerReports() {
  const { t } = useI18n();
  const typeLabel = (type: string) => t(`reports.type${type.charAt(0).toUpperCase()}${type.slice(1)}`) || type;
  const [reports, setReports] = useState<Report[]>([]);
  const [isLoading, setIsLoading] = useState(false);
  const [backendConnected, setBackendConnected] = useState(true);
  const [lastSuccessAt, setLastSuccessAt] = useState<string | null>(null);
  const [reportType, setReportType] = useState('all');
  const [dateFrom, setDateFrom] = useState('');
  const [dateTo, setDateTo] = useState('');
  const [statusFilter, setStatusFilter] = useState('all');

  // Modal State
  const [isModalOpen, setIsModalOpen] = useState(false);
  const [modalDefaultTab, setModalDefaultTab] = useState<'incidents' | 'analytics' | 'cameras' | 'fire'>('incidents');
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

  const reportTypes = [
    {
      id: 'incidents',
      title: t('reports.cardIncidentsTitle'),
      description: t('reports.cardIncidentsDesc'),
      icon: FileText,
      count: reports.filter(r => r.type === 'incidents' || r.type === 'fire').length,
      color: 'text-red-500 dark:text-red-400',
      bgColor: 'bg-red-500/20',
      modalTab: 'incidents'
    },
    {
      id: 'fire',
      title: t('reports.cardFireTitle'),
      description: t('reports.cardFireDesc'),
      icon: Flame,
      count: reports.filter(r => r.type === 'fire').length,
      color: 'text-orange-600 dark:text-orange-400',
      bgColor: 'bg-orange-500/20',
      modalTab: 'fire'
    },
    {
      id: 'analytics',
      title: t('reports.cardAnalyticsTitle'),
      description: t('reports.cardAnalyticsDesc'),
      icon: BarChart3,
      count: reports.filter(r => r.type === 'analytics').length,
      color: 'text-amber-600 dark:text-amber-400',
      bgColor: 'bg-amber-500/20',
      modalTab: 'analytics'
    },
    {
      id: 'cameras',
      title: t('reports.cardCamerasTitle'),
      description: t('reports.cardCamerasDesc'),
      icon: Camera,
      count: reports.filter(r => r.type === 'cameras').length,
      color: 'text-blue-600 dark:text-blue-400',
      bgColor: 'bg-blue-500/20',
      modalTab: 'cameras'
    },
  ];

  // Filter logic
  const filteredReports = reports.filter(report => {
    // Type Filter
    if (reportType !== 'all') {
      if (reportType === 'incidents') {
        if (!['incidents', 'fire'].includes(report.type)) return false;
      } else {
        if (report.type !== reportType) return false;
      }
    }
    // Status Filter
    if (statusFilter !== 'all' && report.status !== statusFilter) return false;

    // Date Filter (Basic string comparison for demo)
    const generatedDate = parseReportDate(report.generatedDate);
    if (dateFrom) {
      const fromDate = new Date(`${dateFrom}T00:00:00`);
      if (!generatedDate || generatedDate < fromDate) return false;
    }
    if (dateTo) {
      const toDate = new Date(`${dateTo}T23:59:59`);
      if (!generatedDate || generatedDate > toDate) return false;
    }

    return true;
  });

  const handleOpenGenerateModal = (tab: 'incidents' | 'analytics' | 'cameras' | 'fire' = 'incidents') => {
    setModalDefaultTab(tab);
    setIsModalOpen(true);
  };

  const mapIdToTab = (id: string) => {
    if (id === 'incidents') return 'incidents';
    if (id === 'fire') return 'fire';
    if (id === 'analytics') return 'analytics';
    if (id === 'cameras') return 'cameras';
    return 'incidents';
  }

  const handleDeleteReport = async (id: string) => {
    try {
      await deleteReport(id);
      setReports((previous) => previous.filter((report) => report.id !== id));
      toast.success(t('reports.deletedOk'));
    } catch {
      toast.error(t('reports.deleteFail'));
    }
  };

  const handleDownloadReport = async (report: Report) => {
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

  const handleViewReport = async (report: Report) => {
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

  const handleShareReport = (report: Report) => {
    const shareText = `${report.title} (${report.id})`;
    navigator.clipboard?.writeText(shareText).catch(() => undefined);
    toast.success(t('reports.shareCopied'));
  };

  const handleExportReports = () => {
    if (filteredReports.length === 0) {
      toast.error(t('reports.noExport'));
      return;
    }

    const rows = [
      ['Report ID', 'Title', 'Type', 'Status', 'Generated', 'Format', 'Incidents', 'Cameras'],
      ...filteredReports.map((report) => [
        report.id,
        report.title,
        report.type,
        report.status,
        report.generatedDate,
        report.format,
        String(report.incidentsCount || 0),
        String(report.camerasCount || 0),
      ]),
    ];

    const csv = rows
      .map((row) => row.map((cell) => `"${String(cell).replace(/"/g, '""')}"`).join(','))
      .join('\n');

    const blob = new Blob([csv], { type: 'text/csv;charset=utf-8' });
    const url = URL.createObjectURL(blob);
    const link = document.createElement('a');
    link.href = url;
    link.download = `vigil-reports-${new Date().toISOString().slice(0, 10)}.csv`;
    document.body.appendChild(link);
    link.click();
    document.body.removeChild(link);
    URL.revokeObjectURL(url);
    toast.success(t('reports.exportOk'));
  };

  const resetFilters = () => {
    setReportType('all');
    setDateFrom('');
    setDateTo('');
    setStatusFilter('all');
  };

  const getTypeIcon = (type: string) => {
    switch (type) {
      case 'incidents':
      case 'fire':
        return FileText;
      case 'analytics':
        return BarChart3;
      case 'cameras':
        return Camera;
      default:
        return FileText;
    }
  };

  const getTypeBadgeColor = (type: string) => {
    switch (type) {
      case 'incidents':
        return 'bg-red-500/20 text-red-600 dark:text-red-400 border-red-500/30';
      case 'fire':
        return 'bg-orange-500/20 text-orange-600 dark:text-orange-400 border-orange-500/30';
      case 'analytics':
        return 'bg-amber-500/20 text-amber-600 dark:text-amber-400 border-amber-500/30';
      case 'cameras':
        return 'bg-blue-500/20 text-blue-600 dark:text-blue-400 border-blue-500/30';
      default:
        return 'bg-gray-500/20 text-gray-600 dark:text-gray-400 border-gray-500/30';
    }
  };

  const handleReportGenerated = (newReport: Report) => {
    setReports((previous) => [newReport, ...previous]);
  };

  return (
    <div className="space-y-6">
      <ReportGenerationModal
        isOpen={isModalOpen}
        onClose={() => setIsModalOpen(false)}
        role="officer"
        defaultTab={modalDefaultTab}
        onGenerate={handleReportGenerated}
      />

      <ReportViewer
        isOpen={viewerOpen}
        onClose={() => setViewerOpen(false)}
        report={viewedReport}
        data={viewedReportData}
        isLoading={isLoadingReportData}
      />

      <div className="flex flex-col gap-4 lg:flex-row lg:items-center lg:justify-between">
        <div>
          <h2 className={`text-3xl mb-2 ${vigilClasses.textPrimary}`}>{t('reports.officerTitle')}</h2>
          <p className={vigilClasses.textMuted}>{t('reports.officerHeaderSub')}</p>
          <div className="mt-2 flex items-center gap-3 text-xs">
            <span className={`inline-flex items-center gap-1.5 ${backendConnected ? 'text-green-600 dark:text-green-400' : 'text-amber-600 dark:text-amber-400'}`}>
              {backendConnected ? <Wifi className="w-3.5 h-3.5" /> : <WifiOff className="w-3.5 h-3.5" />}
              {backendConnected ? t('reports.apiConnected') : t('reports.apiDegraded')}
            </span>
            <span className={vigilClasses.textMuted}>{t('reports.lastSync')}: {lastSuccessAt || t('reports.notSynced')}</span>
          </div>
        </div>

        <div className="flex gap-3">
          <Button variant="outline" className="px-4 gap-2" onClick={() => loadReports(true)} disabled={isLoading}>
            <RefreshCw className={`w-4 h-4 ${isLoading ? 'animate-spin' : ''}`} />
            {t('reports.retrySync')}
          </Button>
          <Button className="bg-green-600 hover:bg-green-700 text-white px-6" onClick={handleExportReports}>
            <Download className="w-4 h-4 mr-2" />
            {t('reports.exportReports')}
          </Button>
          <Button className="bg-amber-600 hover:bg-amber-700 text-white px-6" onClick={() => handleOpenGenerateModal('incidents')}>
            <FileBarChart className="w-4 h-4 mr-2" />
            {t('reports.generateReport')}
          </Button>
        </div>
      </div>

      <Card className={`p-6 ${vigilClasses.card}`}>
        <div className="flex flex-col gap-4">
          <div className="flex items-center gap-2 mb-2">
            <Filter className="w-5 h-5 text-amber-600 dark:text-amber-400" />
            <h3 className={`text-lg ${vigilClasses.textPrimary}`}>{t('reports.filters')}</h3>
          </div>

          <div className="grid grid-cols-1 md:grid-cols-5 gap-4">
            <div>
              <label className={`text-sm mb-2 block ${vigilClasses.textMuted}`}>{t('reports.reportType')}</label>
              <select value={reportType} onChange={(e) => setReportType(e.target.value)} className={`w-full px-3 py-2 rounded-lg border ${vigilClasses.border} ${vigilClasses.bgCard} ${vigilClasses.textPrimary} focus:outline-none focus:ring-2 focus:ring-amber-500`}>
                <option value="all">{t('reports.allReports')}</option>
                <option value="incidents">{t('reports.typeIncidents')}</option>
                <option value="fire">{t('reports.typeFire')}</option>
                <option value="analytics">{t('reports.typeAnalytics')}</option>
                <option value="cameras">{t('reports.typeCameras')}</option>
              </select>
            </div>

            <div>
              <label className={`text-sm mb-2 block ${vigilClasses.textMuted}`}>{t('reports.dateFrom')}</label>
              <input type="date" value={dateFrom} onChange={(e) => setDateFrom(e.target.value)} className={`w-full px-3 py-2 rounded-lg border ${vigilClasses.border} ${vigilClasses.bgCard} ${vigilClasses.textPrimary} focus:outline-none focus:ring-2 focus:ring-amber-500`} />
            </div>

            <div>
              <label className={`text-sm mb-2 block ${vigilClasses.textMuted}`}>{t('reports.dateTo')}</label>
              <input type="date" value={dateTo} onChange={(e) => setDateTo(e.target.value)} className={`w-full px-3 py-2 rounded-lg border ${vigilClasses.border} ${vigilClasses.bgCard} ${vigilClasses.textPrimary} focus:outline-none focus:ring-2 focus:ring-amber-500`} />
            </div>

            <div>
              <label className={`text-sm mb-2 block ${vigilClasses.textMuted}`}>{t('reports.statusFilter')}</label>
              <select value={statusFilter} onChange={(e) => setStatusFilter(e.target.value)} className={`w-full px-3 py-2 rounded-lg border ${vigilClasses.border} ${vigilClasses.bgCard} ${vigilClasses.textPrimary} focus:outline-none focus:ring-2 focus:ring-amber-500`}>
                <option value="all">{t('reports.statusAll')}</option>
                <option value="completed">{t('reports.statusCompleted')}</option>
                <option value="processing">{t('reports.statusProcessing')}</option>
              </select>
            </div>

            <div className="flex items-end">
              <Button className="w-full bg-amber-600 hover:bg-amber-700 text-white" onClick={resetFilters}>
                {t('reports.resetFilters')}
              </Button>
            </div>
          </div>
        </div>
      </Card>

      <div>
        <h3 className={`text-xl mb-4 ${vigilClasses.textPrimary}`}>{t('reports.reportTypes')}</h3>
        <div className="grid grid-cols-1 md:grid-cols-2 lg:grid-cols-4 gap-4">
          {reportTypes.map((rt, index) => {
            const Icon = rt.icon;
            return (
              <motion.div key={rt.id} initial={{ opacity: 0, y: 20 }} animate={{ opacity: 1, y: 0 }} transition={{ delay: index * 0.1 }} onClick={() => setReportType(rt.id)}>
                <Card className={`${vigilClasses.card} p-5 hover:border-amber-500/50 dark:hover:border-amber-500/50 transition-all cursor-pointer group h-full flex flex-col ${reportType === rt.id ? 'ring-2 ring-amber-500' : ''}`}>
                  <div className="flex items-start justify-between mb-4">
                    <div className={`w-12 h-12 rounded-full ${rt.bgColor} flex items-center justify-center group-hover:scale-110 transition-transform`}>
                      <Icon className={`w-6 h-6 ${rt.color}`} />
                    </div>
                    <Badge className={getTypeBadgeColor(rt.id)}>{rt.count}</Badge>
                  </div>
                  <h4 className={`mb-2 ${vigilClasses.textPrimary}`}>{rt.title}</h4>
                  <p className={`text-sm ${vigilClasses.textMuted} mb-4 flex-1`}>{rt.description}</p>
                  <Button size="sm" className="w-full bg-amber-600 hover:bg-amber-700 text-white" onClick={(e: React.MouseEvent) => {
                    e.stopPropagation();
                    setReportType(rt.id);
                    handleOpenGenerateModal(mapIdToTab(rt.id));
                  }}>
                    {t('reports.generateReport')}
                  </Button>
                </Card>
              </motion.div>
            );
          })}
        </div>
      </div>

      {isLoading && <p className={`text-sm mb-3 ${vigilClasses.textMuted}`}>{t('reports.loading')}</p>}

      <Card className={`${vigilClasses.card} overflow-hidden`}>
        <div className="overflow-x-auto">
          <table className="w-full">
            <thead>
              <tr className={`border-b ${vigilClasses.border}`}>
                <th className={`text-left p-4 ${vigilClasses.textMuted}`}>{t('reports.thReport')}</th>
                <th className={`text-left p-4 ${vigilClasses.textMuted}`}>{t('reports.thType')}</th>
                <th className={`text-left p-4 ${vigilClasses.textMuted}`}>{t('reports.thStatus')}</th>
                <th className={`text-left p-4 ${vigilClasses.textMuted}`}>{t('reports.thGenerated')}</th>
                <th className={`text-left p-4 ${vigilClasses.textMuted}`}>{t('reports.thSize')}</th>
                <th className={`text-left p-4 ${vigilClasses.textMuted}`}>{t('reports.thActions')}</th>
              </tr>
            </thead>
            <tbody>
              <AnimatePresence>
                {filteredReports.length === 0 ? (
                  <tr>
                    <td colSpan={6} className="p-8 text-center">
                      <FileText className={`w-12 h-12 mx-auto mb-3 ${vigilClasses.textMuted}`} />
                      <p className={`text-lg ${vigilClasses.textPrimary}`}>{t('reports.none')}</p>
                      <p className={`text-sm ${vigilClasses.textMuted}`}>{t('reports.officerNoneHint')}</p>
                    </td>
                  </tr>
                ) : (
                  filteredReports.map((report, index) => {
                    const TypeIcon = getTypeIcon(report.type);
                    return (
                      <motion.tr key={report.id} initial={{ opacity: 0, x: -20 }} animate={{ opacity: 1, x: 0 }} exit={{ opacity: 0, height: 0 }} transition={{ delay: index * 0.05 }} className={`border-b ${vigilClasses.border} ${vigilClasses.bgCardHover} transition-colors`}>
                        <td className="p-4">
                          <div className="flex items-center gap-3">
                            <div className={`w-10 h-10 rounded ${vigilClasses.bgCard} flex items-center justify-center`}>
                              <TypeIcon className="w-5 h-5 text-amber-600 dark:text-amber-400" />
                            </div>
                            <div>
                              <p className={vigilClasses.textPrimary}>{report.title}</p>
                              <p className={`text-sm ${vigilClasses.textMuted}`}>{report.id} | {report.format}</p>
                            </div>
                          </div>
                        </td>
                        <td className="p-4"><Badge className={getTypeBadgeColor(report.type)}>{typeLabel(report.type)}</Badge></td>
                        <td className="p-4">
                          {report.status === 'completed' ? (
                            <Badge className="bg-green-500/20 text-green-600 dark:text-green-400 border-green-500/30">{t('reports.statusCompleted')}</Badge>
                          ) : (
                            <Badge className="bg-amber-500/20 text-amber-600 dark:text-amber-400 border-amber-500/30">
                              <div className="w-2 h-2 bg-amber-600 dark:bg-amber-400 rounded-full animate-pulse mr-1.5" />
                              {t('reports.statusProcessing')}
                            </Badge>
                          )}
                        </td>
                        <td className="p-4"><p className={vigilClasses.textPrimary}>{report.generatedDate}</p></td>
                        <td className="p-4"><p className={vigilClasses.textPrimary}>{report.size}</p></td>
                        <td className="p-4">
                          <div className="flex items-center gap-2">
                            {report.status === 'completed' && (
                              <>
                                <Button size="sm" variant="outline" className="border-amber-600 text-amber-600 dark:text-amber-400 hover:bg-amber-50 dark:hover:bg-amber-950/30" onClick={() => handleDownloadReport(report)}>
                                  <Download className="w-3 h-3 mr-1" />
                                  {t('reports.download')}
                                </Button>
                                <Button variant="outline" className={vigilClasses.border + ' hover:' + vigilClasses.bgCard} onClick={() => handleViewReport(report)}>
                                  <Eye className="w-3 h-3 mr-1" />
                                  {t('reports.view')}
                                </Button>
                                <Button size="sm" variant="outline" className={vigilClasses.border + ' hover:' + vigilClasses.bgCard} onClick={() => handleShareReport(report)}>
                                  <Share2 className="w-3 h-3" />
                                </Button>
                                <Button size="sm" variant="outline" className="border-red-600 text-red-600 dark:text-red-400 hover:bg-red-50 dark:hover:bg-red-950/30" onClick={() => handleDeleteReport(report.id)}>
                                  <Trash2 className="w-3 h-3" />
                                </Button>
                              </>
                            )}
                            {report.status === 'processing' && <span className={`text-sm ${vigilClasses.textMuted}`}>{t('reports.generating')}</span>}
                          </div>
                        </td>
                      </motion.tr>
                    );
                  })
                )}
              </AnimatePresence>
            </tbody>
          </table>
        </div>
      </Card>
    </div>
  );
}
