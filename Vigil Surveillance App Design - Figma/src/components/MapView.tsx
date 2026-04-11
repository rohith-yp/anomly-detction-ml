import { useEffect, useMemo, useState } from 'react';
import { Card, CardContent, CardHeader, CardTitle } from './ui/card';
import { Badge } from './ui/badge';
import { Button } from './ui/button';
import { ScrollArea } from './ui/scroll-area';
import { MapPin, Camera, AlertCircle, Eye, Navigation } from 'lucide-react';

type CameraState = {
  camera_id: string;
  status?: string;
  event?: string;
  confidence?: number;
};

type Incident = {
  id: string;
  type?: string;
  status?: string;
  camera_id?: string;
  camera?: string;
  timestamp?: string;
};

const API_URL = (import.meta as any).env.VITE_API_URL || '';

export function MapView() {
  const [selectedCamera, setSelectedCamera] = useState<string | null>(null);
  const [cameras, setCameras] = useState<CameraState[]>([]);
  const [incidents, setIncidents] = useState<Incident[]>([]);

  useEffect(() => {
    let mounted = true;
    const load = async () => {
      try {
        const [camRes, incRes] = await Promise.all([
          fetch(`${API_URL}/api/live-status`),
          fetch(`${API_URL}/api/incidents?limit=300`),
        ]);

        if (!mounted) return;

        if (camRes.ok) {
          const camData = await camRes.json();
          const camList = Array.isArray(camData) ? camData : camData?.cameras;
          const normalized = Array.isArray(camList) ? camList : [];
          setCameras(normalized);
          if (!selectedCamera && normalized.length > 0) {
            setSelectedCamera(normalized[0].camera_id);
          }
        }

        if (incRes.ok) {
          const incData = await incRes.json();
          setIncidents(Array.isArray(incData) ? incData : []);
        }
      } catch {
        if (mounted) {
          setCameras([]);
          setIncidents([]);
        }
      }
    };

    load();
    const interval = setInterval(load, 10000);
    return () => {
      mounted = false;
      clearInterval(interval);
    };
  }, [selectedCamera]);

  const selectedCameraData = useMemo(
    () => cameras.find((cam) => cam.camera_id === selectedCamera),
    [cameras, selectedCamera],
  );

  const cameraIncidents = useMemo(() => {
    if (!selectedCamera) return [];
    return incidents
      .filter((inc) => (inc.camera_id || inc.camera) === selectedCamera)
      .slice(0, 8);
  }, [incidents, selectedCamera]);

  return (
    <div className="space-y-6">
      <div>
        <h2 className="text-xl sm:text-2xl font-bold text-foreground mb-1">Map View</h2>
        <p className="text-sm sm:text-base text-muted-foreground">Live camera network and camera-linked incidents from backend data.</p>
      </div>

      <div className="grid grid-cols-1 lg:grid-cols-3 gap-4 sm:gap-6">
        <div className="lg:col-span-2">
          <Card className="bg-card/80 backdrop-blur border-border overflow-hidden">
            <CardHeader className="border-b border-border p-3 sm:p-6">
              <CardTitle className="flex items-center gap-2 text-card-foreground text-base sm:text-lg">
                <Navigation className="w-4 h-4 sm:w-5 sm:h-5 text-blue-600 dark:text-blue-300" />
                <span>Camera Network</span>
              </CardTitle>
            </CardHeader>
            <CardContent className="p-4">
              <div className="grid grid-cols-1 md:grid-cols-2 gap-3">
                {cameras.map((camera) => {
                  const hasIncident = incidents.some(
                    (inc) => (inc.camera_id || inc.camera) === camera.camera_id && !['resolved', 'dismissed'].includes((inc.status || '').toLowerCase()),
                  );

                  return (
                    <button
                      key={camera.camera_id}
                      onClick={() => setSelectedCamera(camera.camera_id)}
                      className={`text-left p-3 rounded-lg border transition ${selectedCamera === camera.camera_id ? 'border-cyan-500 bg-cyan-50/20' : 'border-border hover:bg-muted/50'}`}
                    >
                      <div className="flex items-center justify-between">
                        <div className="flex items-center gap-2">
                          {hasIncident ? <AlertCircle className="w-4 h-4 text-red-500" /> : <Camera className="w-4 h-4 text-blue-500" />}
                          <span className="font-medium text-foreground">{camera.camera_id}</span>
                        </div>
                        <Badge className={camera.status === 'online' ? 'bg-green-500/20 text-green-500 border-green-500/30' : 'bg-gray-500/20 text-gray-400 border-gray-500/30'}>
                          {camera.status || 'unknown'}
                        </Badge>
                      </div>
                      <p className="text-xs text-muted-foreground mt-2">Event: {camera.event || 'none'}</p>
                    </button>
                  );
                })}

                {cameras.length === 0 && (
                  <div className="text-sm text-muted-foreground">No live camera data available.</div>
                )}
              </div>
            </CardContent>
          </Card>
        </div>

        <div>
          <Card className="bg-card/80 backdrop-blur border-border h-[664px] flex flex-col">
            <CardHeader className="border-b border-border">
              <CardTitle className="flex items-center gap-2 text-card-foreground">
                <Eye className="w-5 h-5 text-blue-600 dark:text-blue-300" />
                Camera Details
              </CardTitle>
            </CardHeader>
            <CardContent className="flex-1 p-0">
              {selectedCameraData ? (
                <div className="p-4 space-y-4">
                  <div>
                    <p className="text-sm text-muted-foreground">Camera ID</p>
                    <p className="text-foreground font-semibold">{selectedCameraData.camera_id}</p>
                  </div>
                  <div>
                    <p className="text-sm text-muted-foreground">Status</p>
                    <p className="text-foreground">{selectedCameraData.status || 'unknown'}</p>
                  </div>
                  <div>
                    <p className="text-sm text-muted-foreground">Current Event</p>
                    <p className="text-foreground">{selectedCameraData.event || 'none'}</p>
                  </div>
                  <div>
                    <p className="text-sm text-muted-foreground">Confidence</p>
                    <p className="text-foreground">{((selectedCameraData.confidence || 0) * 100).toFixed(1)}%</p>
                  </div>
                  <div>
                    <p className="text-sm text-muted-foreground mb-2">Recent Incidents</p>
                    <ScrollArea className="h-[240px] pr-2">
                      <div className="space-y-2">
                        {cameraIncidents.map((inc) => (
                          <div key={inc.id} className="p-2 rounded border border-border">
                            <p className="text-sm text-foreground">{inc.type || 'incident'}</p>
                            <p className="text-xs text-muted-foreground">{inc.timestamp || '-'}</p>
                          </div>
                        ))}
                        {cameraIncidents.length === 0 && (
                          <p className="text-xs text-muted-foreground">No incidents for this camera.</p>
                        )}
                      </div>
                    </ScrollArea>
                  </div>
                  <div className="pt-4 border-t border-border space-y-2">
                    <Button variant="outline" className="w-full border-border text-foreground hover:bg-muted">
                      <MapPin className="w-4 h-4 mr-2" />
                      Focus Camera
                    </Button>
                  </div>
                </div>
              ) : (
                <div className="p-4 text-sm text-muted-foreground">Select a camera to view details.</div>
              )}
            </CardContent>
          </Card>
        </div>
      </div>
    </div>
  );
}