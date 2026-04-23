import { Dialog, DialogContent, DialogHeader, DialogTitle } from './ui/dialog';
import { Button } from './ui/button';
import { ScrollArea } from './ui/scroll-area';
import { Download } from 'lucide-react';
import { ReactNode } from 'react';
import { toast } from 'sonner';
import { Report } from '../data/reportsData';
import { downloadReportFile } from '../utils/reportsApi';
import { getIncidentMeta, getIncidentToneStyles } from '../utils/incidentMeta';

interface ReportViewerProps {
  isOpen: boolean;
  onClose: () => void;
  report: Report | null;
  data: Record<string, unknown> | null;
  isLoading?: boolean;
}

function renderStatistics(stats: unknown): ReactNode {
  return (
    <div>
      <h3 className="text-lg font-semibold text-cyan-600 dark:text-cyan-400 mb-2">Statistics</h3>
      <div className="bg-muted rounded p-3 border border-border">
        <pre className="text-xs text-foreground overflow-auto max-h-64">
          {JSON.stringify(stats, null, 2)}
        </pre>
      </div>
    </div>
  );
}

function renderIncidents(incidents: unknown[]): ReactNode {
  return (
    <div>
      <h3 className="text-lg font-semibold text-cyan-600 dark:text-cyan-400 mb-2">
        Incidents ({incidents.length})
      </h3>
      <div className="space-y-2 max-h-96 overflow-y-auto">
        {incidents.map((incident: any, idx: number) => {
          const cameraLabel = incident.cameraId || incident.camera_id || 'Unknown Camera';
          const timeLabel = incident.timestamp_human || incident.created_at_human || incident.created_at || 'Unknown Date';
          const incidentMeta = getIncidentMeta(incident.type, {
            peopleCount: incident.people_count,
            description: incident.description,
          });
          const toneStyles = getIncidentToneStyles(incidentMeta.tone);
          return (
          <div
            key={idx}
            className="bg-muted rounded p-3 border border-border hover:border-border/80 transition"
          >
            <div className="flex justify-between items-start mb-1">
              <span className="text-sm font-mono text-cyan-600 dark:text-cyan-300">{incident.id || `Incident ${idx + 1}`}</span>
              <span className={`text-xs px-2 py-1 rounded ${toneStyles.badge}`}>
                {incidentMeta.label}
              </span>
            </div>
            <p className="text-xs text-muted-foreground mb-1">
              {cameraLabel} | {timeLabel}
            </p>
            {incident.description && (
              <p className="text-xs text-foreground">{incident.description}</p>
            )}
            </div>
          );
        })}
      </div>
    </div>
  );
}

function renderRawData(data: Record<string, unknown>): ReactNode {
  return (
    <div>
      <h3 className="text-lg font-semibold text-cyan-600 dark:text-cyan-400 mb-2">Full Report Data</h3>
      <div className="bg-muted rounded p-3 border border-border">
        <pre className="text-xs text-foreground overflow-auto max-h-80">
          {JSON.stringify(data, null, 2)}
        </pre>
      </div>
    </div>
  );
}

export function ReportViewer({ isOpen, onClose, report, data, isLoading }: ReportViewerProps) {
  if (!report) return null;

  const handleDownload = () => {
    downloadReportFile(report.id)
      .then((blob) => {
        const url = URL.createObjectURL(blob);
        const link = document.createElement('a');
        const ext = (report.format || 'json').toLowerCase();
        link.href = url;
        link.download = `${report.id}.${ext === 'xlsx' ? 'xls' : ext}`;
        document.body.appendChild(link);
        link.click();
        document.body.removeChild(link);
        URL.revokeObjectURL(url);
      })
      .catch(() => {
        toast.error('Failed to download report');
      });
  };

  return (
    <Dialog open={isOpen} onOpenChange={onClose}>
      <DialogContent className="w-[88vw] max-w-[88vw] lg:max-w-3xl xl:max-w-4xl max-h-[84vh] bg-card border-border text-card-foreground p-5 sm:p-6">
        <DialogHeader>
          <DialogTitle className="text-xl font-bold text-cyan-600 dark:text-cyan-400">
            {report.title}
          </DialogTitle>
        </DialogHeader>

        <ScrollArea className="h-[50vh] sm:h-[56vh] w-full rounded border border-border bg-muted/20 p-4">
          <div className="space-y-4 pr-4">
            {/* Report Metadata */}
            <div className="grid grid-cols-1 sm:grid-cols-2 lg:grid-cols-4 gap-4 pb-4 border-b border-slate-700">
              <div>
                <p className="text-xs text-muted-foreground mb-1">Report ID</p>
                <p className="text-sm font-mono text-cyan-600 dark:text-cyan-300">{report.id}</p>
              </div>
              <div>
                <p className="text-xs text-muted-foreground mb-1">Type</p>
                <p className="text-sm capitalize text-amber-600 dark:text-amber-300">{report.type}</p>
              </div>
              <div>
                <p className="text-xs text-muted-foreground mb-1">Generated</p>
                <p className="text-sm">{report.generatedDate}</p>
              </div>
              <div>
                <p className="text-xs text-muted-foreground mb-1">Status</p>
                <p className={`text-sm capitalize ${report.status === 'completed' ? 'text-green-400' : 'text-amber-400'}`}>
                  {report.status}
                </p>
              </div>
            </div>

            {/* Report Content */}
            {isLoading ? (
              <div className="flex items-center justify-center py-8">
                <p className="text-slate-400">Loading report data...</p>
              </div>
            ) : data ? (
              <div className="space-y-4">
                {data && data.statistics ? renderStatistics(data.statistics) : null}
                {data && data.incidents && Array.isArray(data.incidents) ? renderIncidents(data.incidents) : null}
                {data && (data.raw || Object.keys(data).length <= 12) ? renderRawData(data) : null}
              </div>
            ) : (
              <div className="flex items-center justify-center py-8">
                <p className="text-slate-400">No data available for this report</p>
              </div>
            )}
          </div>
        </ScrollArea>

        {/* Footer Actions */}
        <div className="flex justify-end gap-2 mt-4">
          <Button
            variant="outline"
            onClick={handleDownload}
            disabled={!report}
            className="border-cyan-500/50 text-cyan-400 hover:bg-cyan-500/10"
          >
            <Download className="w-4 h-4 mr-2" />
            Download {report.format || 'JSON'}
          </Button>
          <Button
            variant="outline"
            onClick={onClose}
            className="border-slate-600 text-slate-300 hover:bg-slate-700"
          >
            Close
          </Button>
        </div>
      </DialogContent>
    </Dialog>
  );
}
