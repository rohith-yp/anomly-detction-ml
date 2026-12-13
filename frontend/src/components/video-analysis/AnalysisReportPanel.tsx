import { Download, Eye, FileSpreadsheet, FileText, FileCode } from 'lucide-react';

import { Card, CardContent, CardDescription, CardHeader, CardTitle } from '../ui/card';
import { Button } from '../ui/button';
import { Badge } from '../ui/badge';
import { vigilClasses } from '../vigil-theme';
import type { VideoAnalysisResult } from '../../types/videoAnalysis';

interface AnalysisReportPanelProps {
  result: VideoAnalysisResult | null;
}

export function AnalysisReportPanel({ result }: AnalysisReportPanelProps) {
  const hasRealResults = Boolean(result && !result.isMockData);

  return (
    <Card className={`${vigilClasses.card} border`}>
      <CardHeader className="pb-3">
        <div className="flex flex-wrap items-center justify-between gap-2">
          <div>
            <CardTitle className={`text-base font-semibold ${vigilClasses.textPrimary}`}>
              Report &amp; Export
            </CardTitle>
            <CardDescription className="text-xs">
              Report generation becomes available only after verified backend analysis results are returned.
            </CardDescription>
          </div>
          <Badge variant="outline" className="text-xs">
            {hasRealResults ? 'Ready for Export' : 'Unavailable Until Backend Results Exist'}
          </Badge>
        </div>
      </CardHeader>

      <CardContent className="space-y-3">
        <div className="grid grid-cols-1 gap-2 sm:grid-cols-2 lg:grid-cols-4">
          <Button
            type="button"
            variant="outline"
            disabled={!hasRealResults}
            title="Unavailable until real backend analysis results exist"
          >
            <Eye className="mr-2 h-4 w-4" />
            View Analysis Report
          </Button>
          <Button
            type="button"
            variant="outline"
            disabled={!hasRealResults}
            title="Unavailable until real backend analysis results exist"
          >
            <FileText className="mr-2 h-4 w-4" />
            Export PDF
          </Button>
          <Button
            type="button"
            variant="outline"
            disabled={!hasRealResults}
            title="Unavailable until real backend analysis results exist"
          >
            <FileSpreadsheet className="mr-2 h-4 w-4" />
            Export CSV
          </Button>
          <Button
            type="button"
            variant="outline"
            disabled={!hasRealResults}
            title="Unavailable until real backend analysis results exist"
          >
            <FileCode className="mr-2 h-4 w-4" />
            Export JSON
          </Button>
        </div>

        {!hasRealResults && (
          <div className={`flex items-center gap-2 rounded border border-gray-200 bg-gray-50 px-3 py-2 text-xs dark:border-gray-800 dark:bg-black/25 ${vigilClasses.textMuted}`}>
            <Download className="h-3.5 w-3.5 shrink-0" />
            <span>
              Export controls are disabled because no real backend analysis results exist yet. Fabricated reports are never generated.
            </span>
          </div>
        )}
      </CardContent>
    </Card>
  );
}
