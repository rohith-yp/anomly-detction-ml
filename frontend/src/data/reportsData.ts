export interface Report {
    id: string;
    title: string;
    type: 'incidents' | 'analytics' | 'cameras' | 'fire';
    status: 'completed' | 'processing' | 'failed';
    generatedDate: string;
    generatedBy: string;
    size: string;
    format: string;
    incidentsCount?: number;
    camerasCount?: number;
}
