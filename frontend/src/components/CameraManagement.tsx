import { useMemo, useState } from 'react';
import { toast } from 'sonner';
import {
  Camera,
  Eye,
  MapPin,
  Pause,
  Play,
  Plus,
  RefreshCw,
  Search,
  Settings,
} from 'lucide-react';

import { Card, CardContent, CardHeader, CardTitle } from './ui/card';
import { Button } from './ui/button';
import { Input } from './ui/input';
import { Badge } from './ui/badge';
import { ScrollArea } from './ui/scroll-area';
import {
  Table,
  TableBody,
  TableCell,
  TableHead,
  TableHeader,
  TableRow,
} from './ui/table';
import {
  Dialog,
  DialogContent,
  DialogDescription,
  DialogHeader,
  DialogTitle,
  DialogTrigger,
} from './ui/dialog';
import { VideoModal } from './VideoModal';
import { useLiveStatus } from '../hooks/useLiveStatus';
import { apiFetch, buildAuthHeaders } from '../utils/api';

export function CameraManagement() {
  const { cameraStatuses, offlineMode, refreshStatus } = useLiveStatus();

  const [searchQuery, setSearchQuery] = useState('');
  const [newCameraId, setNewCameraId] = useState('');
  const [newCameraName, setNewCameraName] = useState('');
  const [newCameraLocation, setNewCameraLocation] = useState('');
  const [viewCamera, setViewCamera] = useState<{ cameraId: string; location: string; videoUrl: string } | null>(null);
  const [selectedSourceCamera, setSelectedSourceCamera] = useState<{
    id: string;
    location: string;
    sourceId: string;
    sourceKind: string;
    sourceState: string;
  } | null>(null);

  const cameras = useMemo(() => Array.from(cameraStatuses.values())
    .sort((left, right) => left.id.localeCompare(right.id))
    .map((camera) => ({
      id: camera.id,
      name: camera.name || camera.id,
      location: camera.location || 'Unknown',
      status: camera.status || 'offline',
      sourceId: camera.active_source_id || camera.source_id || '',
      sourceKind: camera.source_kind || 'none',
      sourceState: camera.source_state || 'idle',
      incidents: camera.event && camera.event !== 'none' ? 1 : 0,
      videoUrl: camera.stream_url || camera.video || '',
    })), [cameraStatuses]);

  const filteredCameras = cameras.filter((camera) => {
    const query = searchQuery.trim().toLowerCase();
    if (!query) return true;
    return [
      camera.id,
      camera.name,
      camera.location,
      camera.sourceKind,
      camera.sourceState,
    ].some((value) => value.toLowerCase().includes(query));
  });

  const handleSourceAction = async (sourceId: string, action: 'start' | 'stop' | 'restart') => {
    if (!sourceId) {
      toast.error('This camera does not have an active source yet');
      return;
    }
    const response = await apiFetch(`/api/sources/${sourceId}/${action}`, {
      method: 'POST',
      headers: buildAuthHeaders({ 'Content-Type': 'application/json' }),
      body: JSON.stringify({}),
    });
    if (!response.ok) {
      toast.error(`Failed to ${action} source`);
      return;
    }
    await refreshStatus();
    toast.success(`Source ${action} requested`);
  };

  const handleDetectSource = async (sourceId: string) => {
    if (!sourceId) {
      toast.error('This camera does not have a recorded source yet');
      return;
    }

    const response = await apiFetch(`/api/sources/${sourceId}/detect`, {
      method: 'POST',
      headers: buildAuthHeaders({ 'Content-Type': 'application/json' }),
      body: JSON.stringify({ persist_incident: true }),
    });

    if (!response.ok) {
      toast.error('Failed to run recorded detection');
      return;
    }

    const payload = await response.json();
    await refreshStatus();
    const incidentCount = Array.isArray(payload?.incidents) ? payload.incidents.length : 0;
    toast.success(
      incidentCount > 0
        ? `Detection completed with ${incidentCount} incident${incidentCount === 1 ? '' : 's'}`
        : 'Detection completed with no incident threshold match',
    );
  };

  const handleCreateCamera = async () => {
    if (!newCameraId.trim()) {
      toast.error('Camera ID is required');
      return;
    }
    const response = await apiFetch('/api/cameras', {
      method: 'POST',
      headers: buildAuthHeaders({ 'Content-Type': 'application/json' }),
      body: JSON.stringify({
        id: newCameraId.trim(),
        name: newCameraName.trim() || newCameraId.trim(),
        location: newCameraLocation.trim() || `Camera ${newCameraId.trim()}`,
        enabled: true,
      }),
    });
    if (!response.ok) {
      toast.error('Failed to add camera');
      return;
    }
    setNewCameraId('');
    setNewCameraName('');
    setNewCameraLocation('');
    await refreshStatus();
    toast.success(`Added camera ${newCameraId.trim()}`);
  };

  return (
    <div className="space-y-6">
      <div className="flex flex-col gap-4 md:flex-row md:items-center md:justify-between">
        <div className="flex items-center gap-3">
          <Camera className="w-8 h-8 text-blue-600 dark:text-blue-400" />
          <div>
            <h2 className="text-2xl font-bold text-foreground">Camera Management</h2>
            <p className="text-sm text-muted-foreground">Bundled repo videos are the primary demo feeds. Live sources remain available as optional customer demos.</p>
          </div>
        </div>

        <Dialog>
          <DialogTrigger asChild>
            <Button className="bg-blue-600 hover:bg-blue-700 text-gray-900 dark:text-white">
              <Plus className="w-4 h-4 mr-2" />
              Add Camera
            </Button>
          </DialogTrigger>
          <DialogContent className="bg-card border-border text-foreground">
            <DialogHeader>
              <DialogTitle>Add New Camera</DialogTitle>
              <DialogDescription className="text-muted-foreground">
                Create a camera record and seed its primary source entry.
              </DialogDescription>
            </DialogHeader>
            <div className="space-y-4 mt-4">
              <div className="space-y-2">
                <label className="text-sm text-foreground">Camera ID</label>
                <Input value={newCameraId} onChange={(event) => setNewCameraId(event.target.value)} placeholder="CAM-701" />
              </div>
              <div className="space-y-2">
                <label className="text-sm text-foreground">Camera Name</label>
                <Input value={newCameraName} onChange={(event) => setNewCameraName(event.target.value)} placeholder="North Lobby" />
              </div>
              <div className="space-y-2">
                <label className="text-sm text-foreground">Location</label>
                <Input value={newCameraLocation} onChange={(event) => setNewCameraLocation(event.target.value)} placeholder="HQ - North Lobby" />
              </div>
              <Button className="w-full bg-blue-600 hover:bg-blue-700 text-gray-900 dark:text-white" onClick={handleCreateCamera}>
                Add Camera
              </Button>
            </div>
          </DialogContent>
        </Dialog>
      </div>

      <div className="grid grid-cols-1 md:grid-cols-3 gap-4">
        <Card className="bg-gradient-to-br from-green-500/20 to-green-600/20 border-green-500/30">
          <CardContent className="p-4">
            <div className="text-2xl text-foreground">{cameras.filter((camera) => camera.status === 'online').length}</div>
            <div className="text-sm text-muted-foreground">Online Cameras</div>
          </CardContent>
        </Card>
        <Card className="bg-gradient-to-br from-amber-500/20 to-amber-600/20 border-amber-500/30">
          <CardContent className="p-4">
            <div className="text-2xl text-foreground">{cameras.filter((camera) => camera.status === 'degraded').length}</div>
            <div className="text-sm text-muted-foreground">Degraded Cameras</div>
          </CardContent>
        </Card>
        <Card className="bg-gradient-to-br from-blue-500/20 to-blue-600/20 border-blue-500/30">
          <CardContent className="p-4">
            <div className="text-2xl text-foreground">{cameras.length}</div>
            <div className="text-sm text-muted-foreground">Tracked Cameras</div>
          </CardContent>
        </Card>
      </div>

      <Card className="bg-card/80 backdrop-blur border-border">
        <CardContent className="p-4">
          <div className="relative">
            <Search className="absolute left-3 top-1/2 -translate-y-1/2 w-4 h-4 text-muted-foreground" />
            <Input
              placeholder="Search cameras, source kinds, or locations..."
              value={searchQuery}
              onChange={(event) => setSearchQuery(event.target.value)}
              className="pl-10"
            />
          </div>
        </CardContent>
      </Card>

      <Card className="bg-card/80 backdrop-blur border-border">
        <CardHeader>
          <CardTitle className="flex items-center gap-2 text-card-foreground">
            <Camera className="w-5 h-5 text-blue-600 dark:text-blue-400" />
            Camera List ({filteredCameras.length})
          </CardTitle>
        </CardHeader>
        <CardContent className="p-0">
          <ScrollArea className="h-[600px]">
            <Table>
              <TableHeader>
                <TableRow className="border-border hover:bg-transparent">
                  <TableHead className="text-muted-foreground">Camera</TableHead>
                  <TableHead className="text-muted-foreground">Location</TableHead>
                  <TableHead className="text-muted-foreground">Source</TableHead>
                  <TableHead className="text-muted-foreground">Status</TableHead>
                  <TableHead className="text-muted-foreground">Incidents</TableHead>
                  <TableHead className="text-muted-foreground">Actions</TableHead>
                </TableRow>
              </TableHeader>
              <TableBody>
                {filteredCameras.map((camera) => (
                  <TableRow key={camera.id} className="border-border hover:bg-muted/50">
                    <TableCell className="text-foreground">
                      <div className="font-medium">{camera.id}</div>
                      <div className="text-xs text-muted-foreground">{camera.name}</div>
                    </TableCell>
                    <TableCell className="text-muted-foreground">
                      <div className="flex items-center gap-2">
                        <MapPin className="w-3 h-3" />
                        {camera.location}
                      </div>
                    </TableCell>
                    <TableCell>
                      <div className="space-y-1">
                        <Badge variant="outline" className="border-border text-foreground">
                          {camera.sourceKind}
                        </Badge>
                        <div className="text-xs text-muted-foreground">{camera.sourceState}</div>
                      </div>
                    </TableCell>
                    <TableCell>
                      <Badge
                        className={
                          camera.status === 'online'
                            ? 'bg-green-100 text-green-800 border-green-200 dark:bg-green-500/20 dark:text-green-400 dark:border-green-500/30'
                            : camera.status === 'degraded'
                              ? 'bg-amber-100 text-amber-800 border-amber-200 dark:bg-amber-500/20 dark:text-amber-400 dark:border-amber-500/30'
                              : 'bg-red-100 text-red-800 border-red-200 dark:bg-red-500/20 dark:text-red-400 dark:border-red-500/30'
                        }
                      >
                        {camera.status}
                      </Badge>
                    </TableCell>
                    <TableCell className="text-foreground">{camera.incidents}</TableCell>
                    <TableCell>
                      <div className="flex items-center gap-2">
                        {camera.status === 'online' ? (
                          camera.sourceKind === 'upload_mp4' ? (
                            <Button
                              size="icon"
                              variant="ghost"
                              className="w-8 h-8 text-cyan-600 hover:text-cyan-700 dark:text-cyan-400 dark:hover:text-cyan-300"
                              onClick={() => handleDetectSource(camera.sourceId)}
                              title="Run recorded detection"
                            >
                              <Search className="w-4 h-4" />
                            </Button>
                          ) : (
                            <Button
                              size="icon"
                              variant="ghost"
                              className="w-8 h-8 text-amber-500 hover:text-amber-400"
                              onClick={() => handleSourceAction(camera.sourceId, 'stop')}
                              title="Stop source"
                            >
                              <Pause className="w-4 h-4" />
                            </Button>
                          )
                        ) : (
                          camera.sourceKind === 'upload_mp4' ? (
                            <Button
                              size="icon"
                              variant="ghost"
                              className="w-8 h-8 text-cyan-600 hover:text-cyan-700 dark:text-cyan-400 dark:hover:text-cyan-300"
                              onClick={() => handleDetectSource(camera.sourceId)}
                              title="Run recorded detection"
                            >
                              <Search className="w-4 h-4" />
                            </Button>
                          ) : (
                            <Button
                              size="icon"
                              variant="ghost"
                              className="w-8 h-8 text-green-600 hover:text-green-700 dark:text-green-400 dark:hover:text-green-300"
                              onClick={() => handleSourceAction(camera.sourceId, 'start')}
                              title="Start source"
                            >
                              <Play className="w-4 h-4" />
                            </Button>
                          )
                        )}
                        {camera.sourceKind !== 'upload_mp4' && (
                          <Button
                            size="icon"
                            variant="ghost"
                            className="w-8 h-8 text-muted-foreground hover:text-foreground"
                            onClick={() => handleSourceAction(camera.sourceId, 'restart')}
                            title="Restart source"
                          >
                            <RefreshCw className="w-4 h-4" />
                          </Button>
                        )}
                        <Button
                          size="icon"
                          variant="ghost"
                          className="w-8 h-8 text-muted-foreground hover:text-foreground"
                          onClick={() => setSelectedSourceCamera({
                            id: camera.id,
                            location: camera.location,
                            sourceId: camera.sourceId,
                            sourceKind: camera.sourceKind,
                            sourceState: camera.sourceState,
                          })}
                          title="Source details"
                        >
                          <Settings className="w-4 h-4" />
                        </Button>
                        <Button
                          size="icon"
                          variant="ghost"
                          className="w-8 h-8 text-blue-600 hover:text-blue-700 dark:text-blue-400 dark:hover:text-blue-300"
                          onClick={() => setViewCamera({ cameraId: camera.id, location: camera.location, videoUrl: camera.videoUrl })}
                          title="View live feed"
                        >
                          <Eye className="w-4 h-4" />
                        </Button>
                      </div>
                    </TableCell>
                  </TableRow>
                ))}
              </TableBody>
            </Table>
          </ScrollArea>
        </CardContent>
      </Card>

      {viewCamera && (
        <VideoModal
          isOpen={Boolean(viewCamera)}
          onClose={() => setViewCamera(null)}
          videoUrl={viewCamera.videoUrl}
          cameraId={viewCamera.cameraId}
          location={viewCamera.location}
          timestamp={new Date().toISOString()}
          offlineMode={offlineMode}
        />
      )}

      <Dialog open={Boolean(selectedSourceCamera)} onOpenChange={(open) => !open && setSelectedSourceCamera(null)}>
        <DialogContent className="bg-card border-border text-foreground">
          <DialogHeader>
            <DialogTitle>Source Details</DialogTitle>
            <DialogDescription className="text-muted-foreground">
              Live source information for {selectedSourceCamera?.id}.
            </DialogDescription>
          </DialogHeader>
          <div className="space-y-3 text-sm">
            <div>
              <div className="text-xs text-muted-foreground">Camera</div>
              <div className="text-foreground">{selectedSourceCamera?.id}</div>
            </div>
            <div>
              <div className="text-xs text-muted-foreground">Location</div>
              <div className="text-foreground">{selectedSourceCamera?.location}</div>
            </div>
            <div>
              <div className="text-xs text-muted-foreground">Source ID</div>
              <div className="text-foreground">{selectedSourceCamera?.sourceId || 'No active source'}</div>
            </div>
            <div>
              <div className="text-xs text-muted-foreground">Source Kind</div>
              <div className="text-foreground">{selectedSourceCamera?.sourceKind || 'none'}</div>
            </div>
            <div>
              <div className="text-xs text-muted-foreground">Source State</div>
              <div className="text-foreground">{selectedSourceCamera?.sourceState || 'idle'}</div>
            </div>
          </div>
        </DialogContent>
      </Dialog>
    </div>
  );
}
