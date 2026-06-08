import { useState, useEffect } from 'react';
import {
    Dialog,
    DialogContent,
    DialogHeader,
    DialogTitle,
    DialogFooter,
    DialogDescription
} from './ui/dialog';
import { Tabs, TabsContent, TabsList, TabsTrigger } from './ui/tabs';
import { Button } from './ui/button';
import { Label } from './ui/label';
import { Input } from './ui/input';
import {
    Select,
    SelectContent,
    SelectItem,
    SelectTrigger,
    SelectValue
} from './ui/select';
import { Checkbox } from './ui/checkbox';
import {
    FileText,
    BarChart3,
    Camera,
    TrendingUp,
    Flame,
    Calendar as CalendarIcon,
    Download,
    Loader2,
    FileSpreadsheet
} from 'lucide-react';
import { toast } from 'sonner';
import { saveReport } from '../utils/reportsApi';
import { useI18n } from '../i18n/I18nProvider';

interface ReportGenerationModalProps {
    isOpen: boolean;
    onClose: () => void;
    role: 'admin' | 'officer';
    defaultTab?: 'incidents' | 'analytics' | 'cameras' | 'fire';
    onGenerate: (report: any) => void;
}

export function ReportGenerationModal({
    isOpen,
    onClose,
    role,
    defaultTab = 'incidents',
    onGenerate
}: ReportGenerationModalProps) {
    const { t } = useI18n();
    const [activeTab, setActiveTab] = useState(defaultTab);
    const [isGenerating, setIsGenerating] = useState(false);

    // Form State
    const [reportName, setReportName] = useState('');
    const [dateRange, setDateRange] = useState('7days');
    const [format, setFormat] = useState('pdf');
    const [includeCharts, setIncludeCharts] = useState(true);
    const [includeRawData, setIncludeRawData] = useState(false);

    // Reset tab when modal opens with a new default
    useEffect(() => {
        if (isOpen) {
            setActiveTab(defaultTab);
            // Auto-generate a name based on tab
            const dateStr = new Date().toISOString().slice(0, 10);
            const typeStr = defaultTab.charAt(0).toUpperCase() + defaultTab.slice(1);
            setReportName(`${typeStr}_Report_${dateStr}`);
        }
    }, [isOpen, defaultTab]);

    const handleGenerate = async () => {
        if (!reportName.trim()) {
            toast.error(t('reports.enterName'));
            return;
        }

        setIsGenerating(true);
        try {
            if (!['incidents', 'analytics', 'cameras', 'fire'].includes(activeTab)) {
                toast.error(t('reports.onlyTypes'));
                return;
            }

            const reportData: Record<string, unknown> = {
                role,
                dateRange,
                includeCharts,
                includeRawData,
                generatedBy: role === 'admin' ? 'Admin' : 'Officer',
                tab: activeTab,
                generatedAt: new Date().toISOString(),
            };

            const generated = await saveReport({
                name: reportName,
                type: activeTab,
                format,
                data: reportData,
            });

            onGenerate(generated);
            onClose();
            toast.success(t('reports.genSuccess', { format: generated.format, name: reportName }));
        } catch {
            toast.error(t('reports.genFail'));
        } finally {
            setIsGenerating(false);
        }
    };

    return (
        <Dialog open={isOpen} onOpenChange={(open: boolean) => !open && onClose()}>
            <DialogContent className="sm:max-w-[560px] lg:max-w-[640px] max-h-[90vh] overflow-y-auto bg-card text-card-foreground border-border">
                <DialogHeader>
                    <DialogTitle className="flex items-center gap-2 text-xl">
                        <FileText className="w-5 h-5 text-amber-500" />
                        {t('reports.generateNew')}
                    </DialogTitle>
                    <DialogDescription>
                        {t('reports.genDesc')}
                    </DialogDescription>
                </DialogHeader>

                <div className="py-4">
                    <Tabs defaultValue={activeTab} value={activeTab} onValueChange={(val: string) => setActiveTab(val as any)} className="w-full">
                        <TabsList className="grid grid-cols-4 mb-2">
                            <TabsTrigger value="incidents">{t('reports.typeIncidents')}</TabsTrigger>
                            <TabsTrigger value="fire">{t('reports.typeFire')}</TabsTrigger>
                            <TabsTrigger value="analytics">{t('reports.typeAnalytics')}</TabsTrigger>
                            <TabsTrigger value="cameras">{t('reports.typeCameras')}</TabsTrigger>
                        </TabsList>

                        {/* Common Fields Area */}
                        <div className="grid gap-3 py-2">
                            <div className="grid gap-2">
                                <Label htmlFor="name">{t('reports.reportName')}</Label>
                                <Input
                                    id="name"
                                    value={reportName}
                                    onChange={(e) => setReportName(e.target.value)}
                                    placeholder={t('reports.reportNamePlaceholder')}
                                />
                            </div>

                            <div className="grid grid-cols-2 gap-4">
                                <div className="grid gap-2">
                                    <Label>{t('reports.dateRangeLabel')}</Label>
                                    <Select value={dateRange} onValueChange={setDateRange}>
                                        <SelectTrigger>
                                            <SelectValue placeholder={t('reports.selectRange')} />
                                        </SelectTrigger>
                                        <SelectContent>
                                            <SelectItem value="today">{t('reports.rangeToday')}</SelectItem>
                                            <SelectItem value="yesterday">{t('reports.rangeYesterday')}</SelectItem>
                                            <SelectItem value="7days">{t('reports.range7')}</SelectItem>
                                            <SelectItem value="30days">{t('reports.range30')}</SelectItem>
                                            <SelectItem value="this_month">{t('reports.rangeThisMonth')}</SelectItem>
                                            <SelectItem value="last_month">{t('reports.rangeLastMonth')}</SelectItem>
                                            <SelectItem value="custom">{t('reports.rangeCustom')}</SelectItem>
                                        </SelectContent>
                                    </Select>
                                </div>

                                <div className="grid gap-2">
                                    <Label>{t('reports.formatLabel')}</Label>
                                    <div className="flex bg-muted p-1 rounded-md">
                                        <button
                                            className={`flex-1 flex items-center justify-center text-sm py-1.5 rounded-sm transition-all ${format === 'pdf' ? 'bg-background shadow text-foreground' : 'text-muted-foreground hover:bg-background/50'}`}
                                            onClick={() => setFormat('pdf')}
                                        >
                                            <FileText className="w-4 h-4 mr-1.5" /> PDF
                                        </button>
                                        <button
                                            className={`flex-1 flex items-center justify-center text-sm py-1.5 rounded-sm transition-all ${format === 'csv' ? 'bg-background shadow text-foreground' : 'text-muted-foreground hover:bg-background/50'}`}
                                            onClick={() => setFormat('csv')}
                                        >
                                            <FileSpreadsheet className="w-4 h-4 mr-1.5" /> CSV
                                        </button>
                                        <button
                                            className={`flex-1 flex items-center justify-center text-sm py-1.5 rounded-sm transition-all ${format === 'xls' ? 'bg-background shadow text-foreground' : 'text-muted-foreground hover:bg-background/50'}`}
                                            onClick={() => setFormat('xls')}
                                        >
                                            <FileSpreadsheet className="w-4 h-4 mr-1.5" /> XLS
                                        </button>
                                    </div>
                                </div>
                            </div>
                        </div>

                        {/* Tab Specific Content */}
                        <div className="mt-4 bg-muted/30 p-4 rounded-lg border border-border/50 min-h-[220px]">
                            <TabsContent value="incidents" className="mt-0">
                                <div className="space-y-3">
                                    <h4 className="text-sm font-medium flex items-center gap-2">
                                        <TrendingUp className="w-4 h-4 text-red-500" />
                                        {t('reports.incidentDetails')}
                                    </h4>
                                    <div className="grid gap-2">
                                        <div className="flex items-center space-x-2">
                                            <Checkbox id="inc_details" defaultChecked />
                                            <Label htmlFor="inc_details" className="text-sm font-normal">{t('reports.includeConfidence')}</Label>
                                        </div>
                                        <div className="flex items-center space-x-2">
                                            <Checkbox id="inc_snaps" defaultChecked />
                                            <Label htmlFor="inc_snaps" className="text-sm font-normal">{t('reports.includeThumbnails')}</Label>
                                        </div>
                                    </div>
                                </div>
                            </TabsContent>

                            <TabsContent value="analytics" className="mt-0">
                                <div className="space-y-3">
                                    <h4 className="text-sm font-medium flex items-center gap-2">
                                        <BarChart3 className="w-4 h-4 text-amber-500" />
                                        {t('reports.analyticsOverview')}
                                    </h4>
                                    <div className="grid gap-2">
                                        <div className="flex items-center space-x-2">
                                            <Checkbox
                                                id="include_charts"
                                                checked={includeCharts}
                                                onCheckedChange={(c: boolean) => setIncludeCharts(!!c)}
                                            />
                                            <Label htmlFor="include_charts" className="text-sm font-normal">{t('reports.includeCharts')}</Label>
                                        </div>
                                        <div className="flex items-center space-x-2">
                                            <Checkbox
                                                id="raw_data"
                                                checked={includeRawData}
                                                onCheckedChange={(c: boolean) => setIncludeRawData(!!c)}
                                            />
                                            <Label htmlFor="raw_data" className="text-sm font-normal">{t('reports.includeRawTables')}</Label>
                                        </div>
                                    </div>
                                </div>
                            </TabsContent>

                            <TabsContent value="fire" className="mt-0">
                                <div className="space-y-3">
                                    <h4 className="text-sm font-medium flex items-center gap-2">
                                        <Flame className="w-4 h-4 text-orange-500" />
                                        {t('reports.fireCoverage')}
                                    </h4>
                                    <div className="grid gap-2">
                                        <div className="flex items-center space-x-2">
                                            <Checkbox id="fire_artifacts" defaultChecked />
                                            <Label htmlFor="fire_artifacts" className="text-sm font-normal">{t('reports.includeFireClips')}</Label>
                                        </div>
                                        <div className="flex items-center space-x-2">
                                            <Checkbox id="fire_health" defaultChecked />
                                            <Label htmlFor="fire_health" className="text-sm font-normal">{t('reports.includeFireHealth')}</Label>
                                        </div>
                                    </div>
                                </div>
                            </TabsContent>

                            <TabsContent value="cameras" className="mt-0">
                                <div className="space-y-3">
                                    <h4 className="text-sm font-medium flex items-center gap-2">
                                        <Camera className="w-4 h-4 text-cyan-500" />
                                        {t('reports.cameraHealthUptime')}
                                    </h4>
                                    <p className="text-xs text-muted-foreground">
                                        {t('reports.cameraReportDesc')}
                                    </p>
                                </div>
                            </TabsContent>
                        </div>

                    </Tabs>
                </div>

                <DialogFooter className="sm:justify-between gap-2">
                    <div className="flex items-center text-xs text-muted-foreground">
                        <CalendarIcon className="w-4 h-4 mr-2" />
                        {t('reports.genFooterNote')}
                    </div>
                    <div className="flex gap-2">
                        <Button variant="outline" onClick={onClose} disabled={isGenerating}>{t('common.cancel')}</Button>
                        <Button onClick={handleGenerate} disabled={isGenerating} className="bg-amber-600 hover:bg-amber-700 text-white min-w-[120px]">
                            {isGenerating ? (
                                <>
                                    <Loader2 className="w-4 h-4 mr-2 animate-spin" />
                                    {t('reports.generating')}
                                </>
                            ) : (
                                <>
                                    <Download className="w-4 h-4 mr-2" />
                                    {t('reports.generate')}
                                </>
                            )}
                        </Button>
                    </div>
                </DialogFooter>
            </DialogContent>
        </Dialog>
    );
}
