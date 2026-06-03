import { useCallback, useEffect, useMemo, useState } from 'react';
import { toast } from 'sonner';
import {
  Camera,
  Eye,
  Lock,
  MapPin,
  Pause,
  Pencil,
  Play,
  Plus,
  RefreshCw,
  Search,
  Settings,
  Trash2,
  UserCog,
  UserPlus,
} from 'lucide-react';

import { Card, CardContent, CardHeader, CardTitle } from './ui/card';
import { Button } from './ui/button';
import { Input } from './ui/input';
import { Badge } from './ui/badge';
import { ScrollArea } from './ui/scroll-area';
import { Label } from './ui/label';
import { Select, SelectContent, SelectItem, SelectTrigger, SelectValue } from './ui/select';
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
import { useI18n } from '../i18n/I18nProvider';
import { apiFetch, buildAuthHeaders } from '../utils/api';

type ManagerOption = {
  id: string;
  name: string;
  email: string;
  role: string;
};

function readCurrentRole(): 'admin' | 'officer' | 'security' | '' {
  try {
    const raw = (localStorage.getItem('userRole') || '').toLowerCase();
    if (raw === 'admin' || raw === 'officer' || raw === 'security') return raw;
  } catch {
    // ignore
  }
  return '';
}

function readCurrentUserId(): string {
  try {
    return localStorage.getItem('userId') || '';
  } catch {
    return '';
  }
}

export function CameraManagement() {
  const { cameraStatuses, offlineMode, refreshStatus } = useLiveStatus();
  const { t } = useI18n();
  const currentRole = readCurrentRole();
  const currentUserId = readCurrentUserId();
  const isAdmin = currentRole === 'admin';
  const isOfficer = currentRole === 'officer';

  const [searchQuery, setSearchQuery] = useState('');
  const [newCameraId, setNewCameraId] = useState('');
  const [newCameraName, setNewCameraName] = useState('');
  const [newCameraLocation, setNewCameraLocation] = useState('');
  const [newCameraOwner, setNewCameraOwner] = useState<string>('');
  const [isCreateOpen, setIsCreateOpen] = useState(false);
  const [viewCamera, setViewCamera] = useState<{ cameraId: string; location: string; videoUrl: string } | null>(null);
  const [selectedSourceCamera, setSelectedSourceCamera] = useState<{
    id: string;
    location: string;
    sourceId: string;
    sourceKind: string;
    sourceState: string;
  } | null>(null);
  const [accessCameraId, setAccessCameraId] = useState<string | null>(null);
  const [accessGrants, setAccessGrants] = useState<Array<{
    id: string;
    user_id: string;
    camera_id: string;
    scope: string;
  }>>([]);
  const [accessLoading, setAccessLoading] = useState(false);
  const [accessUsers, setAccessUsers] = useState<Array<{
    id: string;
    name: string;
    email: string;
    role: string;
  }>>([]);
  const [grantUserId, setGrantUserId] = useState('');
  const [grantScope, setGrantScope] = useState<'view' | 'operate'>('view');
  const [granting, setGranting] = useState(false);

  const [editCamera, setEditCamera] = useState<{
    id: string;
    name: string;
    location: string;
    detectionProfile: string;
    ownerUserId: string;
  } | null>(null);
  const [confirmDeleteCamera, setConfirmDeleteCamera] = useState<string | null>(null);
  const [reassignCamera, setReassignCamera] = useState<{ id: string; ownerUserId: string } | null>(null);
  const [officers, setOfficers] = useState<ManagerOption[]>([]);

  useEffect(() => {
    if (!isAdmin) {
      setOfficers([]);
      return;
    }
    const load = async () => {
      try {
        const res = await apiFetch('/api/users/managers');
        if (!res.ok) return;
        const payload = await res.json();
        if (Array.isArray(payload)) {
          setOfficers(payload.filter((u: ManagerOption) => String(u.role).toLowerCase() === 'officer'));
        }
      } catch {
        // ignore
      }
    };
    void load();
  }, [isAdmin]);

  const cameras = useMemo(
    () =>
      Array.from(cameraStatuses.values())
        .sort((left, right) => left.id.localeCompare(right.id))
        .map((camera) => ({
          id: camera.id,
          name: camera.name || camera.id,
          location: camera.location || t('cameras.unknownLocation'),
          status: camera.status || 'offline',
          sourceId: camera.active_source_id || (camera as any).source_id || '',
          sourceKind: (camera as any).source_kind || 'none',
          sourceState: (camera as any).source_state || 'idle',
          incidents: camera.event && camera.event !== 'none' ? 1 : 0,
          videoUrl: camera.stream_url || (camera as any).video || '',
          detectionProfile: (camera as any).detection_profile || 'all',
          ownerUserId: (camera as any).owner_user_id || '',
        })),
    [cameraStatuses, t],
  );

  const officerById = useMemo(() => {
    const map = new Map<string, ManagerOption>();
    for (const officer of officers) map.set(officer.id, officer);
    return map;
  }, [officers]);

  const canManageCamera = (camera: { ownerUserId: string }) => {
    if (isAdmin) return true;
    if (isOfficer) return camera.ownerUserId === currentUserId;
    return false;
  };

  const loadAccessGrants = useCallback(async (cameraId: string) => {
    setAccessLoading(true);
    try {
      const [grantsResponse, usersResponse] = await Promise.all([
        apiFetch(`/api/cameras/${cameraId}/access`),
        apiFetch('/api/users'),
      ]);
      if (grantsResponse.ok) {
        const grants = await grantsResponse.json();
        setAccessGrants(Array.isArray(grants) ? grants : []);
      } else {
        setAccessGrants([]);
      }
      if (usersResponse.ok) {
        const users = await usersResponse.json();
        if (Array.isArray(users)) {
          setAccessUsers(
            users
              .filter((user: any) => {
                const role = String(user.role || '').toLowerCase();
                return role === 'officer' || role === 'security';
              })
              .map((user: any) => ({
                id: String(user.id),
                name: String(user.name || user.email || user.id),
                email: String(user.email || ''),
                role: String(user.role || ''),
              })),
          );
        } else {
          setAccessUsers([]);
        }
      } else {
        setAccessUsers([]);
      }
    } catch {
      setAccessGrants([]);
      setAccessUsers([]);
      toast.error(t('cameras.accessLoadFailed'));
    } finally {
      setAccessLoading(false);
    }
  }, [t]);

  useEffect(() => {
    if (accessCameraId) {
      setGrantUserId('');
      setGrantScope('view');
      void loadAccessGrants(accessCameraId);
    }
  }, [accessCameraId, loadAccessGrants]);

  const grantedUserIds = useMemo(
    () => new Set(accessGrants.map((grant) => grant.user_id)),
    [accessGrants],
  );
  const grantableUsers = useMemo(
    () => accessUsers.filter((user) => !grantedUserIds.has(user.id)),
    [accessUsers, grantedUserIds],
  );

  const handleGrantAccess = async () => {
    if (!accessCameraId || !grantUserId) {
      toast.error(t('access.pickUser'));
      return;
    }
    setGranting(true);
    try {
      const response = await apiFetch(`/api/cameras/${accessCameraId}/access`, {
        method: 'POST',
        headers: buildAuthHeaders({ 'Content-Type': 'application/json' }),
        body: JSON.stringify({ user_id: grantUserId, scope: grantScope }),
      });
      if (!response.ok) {
        const data = await response.json().catch(() => ({}));
        throw new Error((data as any)?.message || `HTTP ${response.status}`);
      }
      toast.success(t('cameras.accessGranted'));
      await loadAccessGrants(accessCameraId);
      setGrantUserId('');
    } catch (err) {
      toast.error(err instanceof Error ? err.message : t('cameras.accessGrantFailed'));
    } finally {
      setGranting(false);
    }
  };

  const handleRevokeAccess = async (userId: string) => {
    if (!accessCameraId) return;
    try {
      const response = await apiFetch(
        `/api/cameras/${accessCameraId}/access/${userId}`,
        {
          method: 'DELETE',
          headers: buildAuthHeaders(),
        },
      );
      if (!response.ok) {
        const data = await response.json().catch(() => ({}));
        throw new Error((data as any)?.message || `HTTP ${response.status}`);
      }
      toast.success(t('cameras.accessRevoked'));
      await loadAccessGrants(accessCameraId);
    } catch (err) {
      toast.error(err instanceof Error ? err.message : t('cameras.accessRevokeFailed'));
    }
  };

  const handleDetectionProfileChange = async (cameraId: string, profile: string) => {
    const response = await apiFetch(`/api/cameras/${cameraId}`, {
      method: 'PATCH',
      headers: buildAuthHeaders({ 'Content-Type': 'application/json' }),
      body: JSON.stringify({ detection_profile: profile }),
    });
    if (!response.ok) {
      toast.error(t('cameras.detectionUpdateFailed'));
      return;
    }
    await refreshStatus();
    toast.success(t('cameras.detectionUpdated', { profile, id: cameraId }));
  };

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
      toast.error(t('cameras.noSource'));
      return;
    }
    const response = await apiFetch(`/api/sources/${sourceId}/${action}`, {
      method: 'POST',
      headers: buildAuthHeaders({ 'Content-Type': 'application/json' }),
      body: JSON.stringify({}),
    });
    if (!response.ok) {
      toast.error(t('cameras.sourceActionFailed', { action }));
      return;
    }
    await refreshStatus();
    toast.success(t('cameras.sourceActionRequested', { action }));
  };

  const handleDetectSource = async (sourceId: string) => {
    if (!sourceId) {
      toast.error(t('cameras.noRecordedSource'));
      return;
    }

    const response = await apiFetch(`/api/sources/${sourceId}/detect`, {
      method: 'POST',
      headers: buildAuthHeaders({ 'Content-Type': 'application/json' }),
      body: JSON.stringify({ persist_incident: true }),
    });

    if (!response.ok) {
      toast.error(t('cameras.detectFailed'));
      return;
    }

    const payload = await response.json();
    await refreshStatus();
    const incidentCount = Array.isArray(payload?.incidents) ? payload.incidents.length : 0;
    toast.success(
      incidentCount > 0
        ? t('cameras.detectCompletedWith', { count: incidentCount })
        : t('cameras.detectCompletedEmpty'),
    );
  };

  const handleCreateCamera = async () => {
    if (!newCameraId.trim()) {
      toast.error(t('cameras.idRequired'));
      return;
    }
    const body: Record<string, unknown> = {
      id: newCameraId.trim(),
      name: newCameraName.trim() || newCameraId.trim(),
      location: newCameraLocation.trim() || `Camera ${newCameraId.trim()}`,
      enabled: true,
    };
    if (isAdmin && newCameraOwner) {
      body.owner_user_id = newCameraOwner;
    }
    const response = await apiFetch('/api/cameras', {
      method: 'POST',
      headers: buildAuthHeaders({ 'Content-Type': 'application/json' }),
      body: JSON.stringify(body),
    });
    if (!response.ok) {
      toast.error(t('cameras.addFailed'));
      return;
    }
    if (isAdmin && newCameraOwner) {
      // PATCH owner (creation API doesn't accept owner_user_id, so set it after).
      await apiFetch(`/api/cameras/${newCameraId.trim()}`, {
        method: 'PATCH',
        headers: buildAuthHeaders({ 'Content-Type': 'application/json' }),
        body: JSON.stringify({ owner_user_id: newCameraOwner }),
      });
    }
    setNewCameraId('');
    setNewCameraName('');
    setNewCameraLocation('');
    setNewCameraOwner('');
    setIsCreateOpen(false);
    await refreshStatus();
    toast.success(t('cameras.added', { id: newCameraId.trim() }));
  };

  const handleSaveEdit = async () => {
    if (!editCamera) return;
    const body: Record<string, unknown> = {
      name: editCamera.name,
      location: editCamera.location,
      detection_profile: editCamera.detectionProfile,
    };
    if (isAdmin) {
      body.owner_user_id = editCamera.ownerUserId || '';
    }
    const response = await apiFetch(`/api/cameras/${editCamera.id}`, {
      method: 'PATCH',
      headers: buildAuthHeaders({ 'Content-Type': 'application/json' }),
      body: JSON.stringify(body),
    });
    if (!response.ok) {
      const data = await response.json().catch(() => ({}));
      toast.error(typeof (data as any)?.error === 'string' ? (data as any).error : t('cameras.updateFailed'));
      return;
    }
    setEditCamera(null);
    await refreshStatus();
    toast.success(t('cameras.updated'));
  };

  const handleDeleteCamera = async () => {
    if (!confirmDeleteCamera) return;
    const response = await apiFetch(`/api/cameras/${confirmDeleteCamera}`, {
      method: 'DELETE',
      headers: buildAuthHeaders(),
    });
    if (!response.ok) {
      const data = await response.json().catch(() => ({}));
      toast.error(typeof (data as any)?.error === 'string' ? (data as any).error : t('cameras.deleteFailed'));
      return;
    }
    setConfirmDeleteCamera(null);
    await refreshStatus();
    toast.success(t('cameras.deleted'));
  };

  const handleReassignSave = async () => {
    if (!reassignCamera) return;
    const response = await apiFetch(`/api/cameras/${reassignCamera.id}`, {
      method: 'PATCH',
      headers: buildAuthHeaders({ 'Content-Type': 'application/json' }),
      body: JSON.stringify({ owner_user_id: reassignCamera.ownerUserId || '' }),
    });
    if (!response.ok) {
      toast.error(t('cameras.reassignFailed'));
      return;
    }
    setReassignCamera(null);
    await refreshStatus();
    toast.success(t('cameras.reassigned'));
  };

  return (
    <div className="space-y-6">
      <div className="flex flex-col gap-4 md:flex-row md:items-center md:justify-between">
        <div className="flex items-center gap-3">
          <Camera className="w-8 h-8 text-blue-600 dark:text-blue-400" />
          <div>
            <h2 className="text-2xl font-bold text-foreground">{t('cameras.title')}</h2>
            <p className="text-sm text-muted-foreground">{t('cameras.subtitle')}</p>
          </div>
        </div>

        {isAdmin && (
          <Dialog open={isCreateOpen} onOpenChange={setIsCreateOpen}>
            <DialogTrigger asChild>
              <Button className="bg-blue-600 hover:bg-blue-700 text-gray-900 dark:text-white">
                <Plus className="w-4 h-4 mr-2" />
                {t('cameras.addCamera')}
              </Button>
            </DialogTrigger>
            <DialogContent className="bg-card border-border text-foreground">
              <DialogHeader>
                <DialogTitle>{t('cameras.addNewCamera')}</DialogTitle>
                <DialogDescription className="text-muted-foreground">
                  {t('cameras.addHint')}
                </DialogDescription>
              </DialogHeader>
              <div className="space-y-4 mt-4">
                <div className="space-y-2">
                  <Label className="text-sm text-foreground">{t('cameras.cameraId')}</Label>
                  <Input value={newCameraId} onChange={(event) => setNewCameraId(event.target.value)} placeholder="CAM-701" />
                </div>
                <div className="space-y-2">
                  <Label className="text-sm text-foreground">{t('cameras.cameraName')}</Label>
                  <Input value={newCameraName} onChange={(event) => setNewCameraName(event.target.value)} placeholder={t('cameras.cameraNamePlaceholder')} />
                </div>
                <div className="space-y-2">
                  <Label className="text-sm text-foreground">{t('cameras.location')}</Label>
                  <Input value={newCameraLocation} onChange={(event) => setNewCameraLocation(event.target.value)} placeholder={t('cameras.locationPlaceholder')} />
                </div>
                <div className="space-y-2">
                  <Label className="text-sm text-foreground">{t('cameras.owner')}</Label>
                  <Select
                    value={newCameraOwner || 'none'}
                    onValueChange={(value) => setNewCameraOwner(value === 'none' ? '' : value)}
                  >
                    <SelectTrigger className="h-9">
                      <SelectValue placeholder={t('cameras.selectOwner')} />
                    </SelectTrigger>
                    <SelectContent>
                      <SelectItem value="none">{t('cameras.unassigned')}</SelectItem>
                      {officers.map((officer) => (
                        <SelectItem key={officer.id} value={officer.id}>
                          {officer.name}
                        </SelectItem>
                      ))}
                    </SelectContent>
                  </Select>
                </div>
                <Button className="w-full bg-blue-600 hover:bg-blue-700 text-gray-900 dark:text-white" onClick={handleCreateCamera}>
                  {t('cameras.addCamera')}
                </Button>
              </div>
            </DialogContent>
          </Dialog>
        )}
      </div>

      <div className="grid grid-cols-1 md:grid-cols-3 gap-4">
        <Card className="bg-gradient-to-br from-green-500/20 to-green-600/20 border-green-500/30">
          <CardContent className="p-4">
            <div className="text-2xl text-foreground">
              {cameras.filter((camera) => camera.status === 'online').length}
            </div>
            <div className="text-sm text-muted-foreground">{t('cameras.statOnline')}</div>
          </CardContent>
        </Card>
        <Card className="bg-gradient-to-br from-amber-500/20 to-amber-600/20 border-amber-500/30">
          <CardContent className="p-4">
            <div className="text-2xl text-foreground">
              {cameras.filter((camera) => camera.status === 'degraded').length}
            </div>
            <div className="text-sm text-muted-foreground">{t('cameras.statDegraded')}</div>
          </CardContent>
        </Card>
        <Card className="bg-gradient-to-br from-blue-500/20 to-blue-600/20 border-blue-500/30">
          <CardContent className="p-4">
            <div className="text-2xl text-foreground">{cameras.length}</div>
            <div className="text-sm text-muted-foreground">{t('cameras.statTracked')}</div>
          </CardContent>
        </Card>
      </div>

      <Card className="bg-card/80 backdrop-blur border-border">
        <CardContent className="p-4">
          <div className="relative">
            <Search className="absolute left-3 top-1/2 -translate-y-1/2 w-4 h-4 text-muted-foreground" />
            <Input
              placeholder={t('cameras.searchPlaceholder')}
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
            {t('cameras.listTitle')} ({filteredCameras.length})
          </CardTitle>
        </CardHeader>
        <CardContent className="p-0">
          <ScrollArea className="h-[600px]">
            <Table>
              <TableHeader>
                <TableRow className="border-border hover:bg-transparent">
                  <TableHead className="text-muted-foreground">{t('cameras.colCamera')}</TableHead>
                  <TableHead className="text-muted-foreground">{t('cameras.colLocation')}</TableHead>
                  <TableHead className="text-muted-foreground">{t('cameras.colSource')}</TableHead>
                  <TableHead className="text-muted-foreground">{t('cameras.colDetection')}</TableHead>
                  {isAdmin && (
                    <TableHead className="text-muted-foreground">{t('cameras.owner')}</TableHead>
                  )}
                  <TableHead className="text-muted-foreground">{t('cameras.colStatus')}</TableHead>
                  <TableHead className="text-muted-foreground">{t('cameras.colIncidents')}</TableHead>
                  <TableHead className="text-muted-foreground">{t('cameras.colActions')}</TableHead>
                </TableRow>
              </TableHeader>
              <TableBody>
                {filteredCameras.map((camera) => {
                  const manageable = canManageCamera(camera);
                  return (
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
                        <Select
                          value={camera.detectionProfile}
                          onValueChange={(value) => void handleDetectionProfileChange(camera.id, value)}
                          disabled={!manageable}
                        >
                          <SelectTrigger className="h-8 w-[110px] text-xs">
                            <SelectValue />
                          </SelectTrigger>
                          <SelectContent>
                            <SelectItem value="all">{t('cameras.profileAll')}</SelectItem>
                            <SelectItem value="violence">{t('demo.violence')}</SelectItem>
                            <SelectItem value="crash">{t('demo.crash')}</SelectItem>
                            <SelectItem value="fire">{t('demo.fire')}</SelectItem>
                          </SelectContent>
                        </Select>
                      </TableCell>
                      {isAdmin && (
                        <TableCell className="text-xs text-muted-foreground">
                          {camera.ownerUserId
                            ? officerById.get(camera.ownerUserId)?.name || camera.ownerUserId
                            : t('cameras.unassigned')}
                        </TableCell>
                      )}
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
                          {t(`cameras.status.${camera.status}`) || camera.status}
                        </Badge>
                      </TableCell>
                      <TableCell className="text-foreground">{camera.incidents}</TableCell>
                      <TableCell>
                        <div className="flex items-center gap-2">
                          {manageable && camera.status === 'online' ? (
                            camera.sourceKind === 'upload_mp4' ? (
                              <Button
                                size="icon"
                                variant="ghost"
                                className="w-8 h-8 text-cyan-600 hover:text-cyan-700 dark:text-cyan-400 dark:hover:text-cyan-300"
                                onClick={() => handleDetectSource(camera.sourceId)}
                                title={t('cameras.runDetection')}
                              >
                                <Search className="w-4 h-4" />
                              </Button>
                            ) : (
                              <Button
                                size="icon"
                                variant="ghost"
                                className="w-8 h-8 text-amber-500 hover:text-amber-400"
                                onClick={() => handleSourceAction(camera.sourceId, 'stop')}
                                title={t('cameras.stopSource')}
                              >
                                <Pause className="w-4 h-4" />
                              </Button>
                            )
                          ) : manageable ? (
                            camera.sourceKind === 'upload_mp4' ? (
                              <Button
                                size="icon"
                                variant="ghost"
                                className="w-8 h-8 text-cyan-600 hover:text-cyan-700 dark:text-cyan-400 dark:hover:text-cyan-300"
                                onClick={() => handleDetectSource(camera.sourceId)}
                                title={t('cameras.runDetection')}
                              >
                                <Search className="w-4 h-4" />
                              </Button>
                            ) : (
                              <Button
                                size="icon"
                                variant="ghost"
                                className="w-8 h-8 text-green-600 hover:text-green-700 dark:text-green-400 dark:hover:text-green-300"
                                onClick={() => handleSourceAction(camera.sourceId, 'start')}
                                title={t('cameras.startSource')}
                              >
                                <Play className="w-4 h-4" />
                              </Button>
                            )
                          ) : null}
                          {manageable && camera.sourceKind !== 'upload_mp4' && (
                            <Button
                              size="icon"
                              variant="ghost"
                              className="w-8 h-8 text-muted-foreground hover:text-foreground"
                              onClick={() => handleSourceAction(camera.sourceId, 'restart')}
                              title={t('cameras.restartSource')}
                            >
                              <RefreshCw className="w-4 h-4" />
                            </Button>
                          )}
                          {manageable && (
                            <Button
                              size="icon"
                              variant="ghost"
                              className="w-8 h-8 text-blue-600 hover:text-blue-700 dark:text-blue-400 dark:hover:text-blue-300"
                              onClick={() =>
                                setEditCamera({
                                  id: camera.id,
                                  name: camera.name,
                                  location: camera.location,
                                  detectionProfile: camera.detectionProfile,
                                  ownerUserId: camera.ownerUserId,
                                })
                              }
                              title={t('common.edit')}
                            >
                              <Pencil className="w-4 h-4" />
                            </Button>
                          )}
                          <Button
                            size="icon"
                            variant="ghost"
                            className="w-8 h-8 text-muted-foreground hover:text-foreground"
                            onClick={() =>
                              setSelectedSourceCamera({
                                id: camera.id,
                                location: camera.location,
                                sourceId: camera.sourceId,
                                sourceKind: camera.sourceKind,
                                sourceState: camera.sourceState,
                              })
                            }
                            title={t('cameras.sourceDetails')}
                          >
                            <Settings className="w-4 h-4" />
                          </Button>
                          {isAdmin && (
                            <Button
                              size="icon"
                              variant="ghost"
                              className="w-8 h-8 text-indigo-600 hover:text-indigo-700 dark:text-indigo-400 dark:hover:text-indigo-300"
                              onClick={() => setReassignCamera({ id: camera.id, ownerUserId: camera.ownerUserId })}
                              title={t('cameras.reassign')}
                            >
                              <UserCog className="w-4 h-4" />
                            </Button>
                          )}
                          {isAdmin && (
                            <Button
                              size="icon"
                              variant="ghost"
                              className="w-8 h-8 text-purple-600 hover:text-purple-700 dark:text-purple-400 dark:hover:text-purple-300"
                              onClick={() => setAccessCameraId(camera.id)}
                              title={t('access.title')}
                            >
                              <Lock className="w-4 h-4" />
                            </Button>
                          )}
                          <Button
                            size="icon"
                            variant="ghost"
                            className="w-8 h-8 text-blue-600 hover:text-blue-700 dark:text-blue-400 dark:hover:text-blue-300"
                            onClick={() =>
                              setViewCamera({
                                cameraId: camera.id,
                                location: camera.location,
                                videoUrl: camera.videoUrl,
                              })
                            }
                            title={t('cameras.viewLive')}
                          >
                            <Eye className="w-4 h-4" />
                          </Button>
                          {isAdmin && (
                            <Button
                              size="icon"
                              variant="ghost"
                              className="w-8 h-8 text-red-500 hover:text-red-600"
                              onClick={() => setConfirmDeleteCamera(camera.id)}
                              title={t('common.delete')}
                            >
                              <Trash2 className="w-4 h-4" />
                            </Button>
                          )}
                        </div>
                      </TableCell>
                    </TableRow>
                  );
                })}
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
            <DialogTitle>{t('cameras.sourceDetails')}</DialogTitle>
            <DialogDescription className="text-muted-foreground">
              {t('cameras.sourceDetailsFor', { id: selectedSourceCamera?.id || '' })}
            </DialogDescription>
          </DialogHeader>
          <div className="space-y-3 text-sm">
            <div>
              <div className="text-xs text-muted-foreground">{t('cameras.colCamera')}</div>
              <div className="text-foreground">{selectedSourceCamera?.id}</div>
            </div>
            <div>
              <div className="text-xs text-muted-foreground">{t('cameras.colLocation')}</div>
              <div className="text-foreground">{selectedSourceCamera?.location}</div>
            </div>
            <div>
              <div className="text-xs text-muted-foreground">{t('cameras.sourceId')}</div>
              <div className="text-foreground">{selectedSourceCamera?.sourceId || t('cameras.noActiveSource')}</div>
            </div>
            <div>
              <div className="text-xs text-muted-foreground">{t('cameras.sourceKind')}</div>
              <div className="text-foreground">{selectedSourceCamera?.sourceKind || 'none'}</div>
            </div>
            <div>
              <div className="text-xs text-muted-foreground">{t('cameras.sourceState')}</div>
              <div className="text-foreground">{selectedSourceCamera?.sourceState || 'idle'}</div>
            </div>
          </div>
        </DialogContent>
      </Dialog>

      <Dialog open={Boolean(editCamera)} onOpenChange={(open) => !open && setEditCamera(null)}>
        <DialogContent className="bg-card border-border text-foreground">
          <DialogHeader>
            <DialogTitle>{t('cameras.editCamera')}</DialogTitle>
            <DialogDescription className="text-muted-foreground">
              {t('cameras.editHint')}
            </DialogDescription>
          </DialogHeader>
          <div className="space-y-3 mt-2">
            <div className="space-y-1.5">
              <Label className="text-sm">{t('cameras.cameraName')}</Label>
              <Input
                value={editCamera?.name || ''}
                onChange={(event) =>
                  setEditCamera((current) => (current ? { ...current, name: event.target.value } : current))
                }
              />
            </div>
            <div className="space-y-1.5">
              <Label className="text-sm">{t('cameras.location')}</Label>
              <Input
                value={editCamera?.location || ''}
                onChange={(event) =>
                  setEditCamera((current) => (current ? { ...current, location: event.target.value } : current))
                }
              />
            </div>
            <div className="space-y-1.5">
              <Label className="text-sm">{t('cameras.colDetection')}</Label>
              <Select
                value={editCamera?.detectionProfile || 'all'}
                onValueChange={(value) =>
                  setEditCamera((current) => (current ? { ...current, detectionProfile: value } : current))
                }
              >
                <SelectTrigger className="h-9">
                  <SelectValue />
                </SelectTrigger>
                <SelectContent>
                  <SelectItem value="all">{t('cameras.profileAll')}</SelectItem>
                  <SelectItem value="violence">{t('demo.violence')}</SelectItem>
                  <SelectItem value="crash">{t('demo.crash')}</SelectItem>
                  <SelectItem value="fire">{t('demo.fire')}</SelectItem>
                </SelectContent>
              </Select>
            </div>
            {isAdmin && (
              <div className="space-y-1.5">
                <Label className="text-sm">{t('cameras.owner')}</Label>
                <Select
                  value={editCamera?.ownerUserId || 'none'}
                  onValueChange={(value) =>
                    setEditCamera((current) =>
                      current ? { ...current, ownerUserId: value === 'none' ? '' : value } : current,
                    )
                  }
                >
                  <SelectTrigger className="h-9">
                    <SelectValue placeholder={t('cameras.selectOwner')} />
                  </SelectTrigger>
                  <SelectContent>
                    <SelectItem value="none">{t('cameras.unassigned')}</SelectItem>
                    {officers.map((officer) => (
                      <SelectItem key={officer.id} value={officer.id}>
                        {officer.name}
                      </SelectItem>
                    ))}
                  </SelectContent>
                </Select>
              </div>
            )}
            <Button className="w-full bg-blue-600 hover:bg-blue-700" onClick={handleSaveEdit}>
              {t('common.save')}
            </Button>
          </div>
        </DialogContent>
      </Dialog>

      <Dialog open={Boolean(reassignCamera)} onOpenChange={(open) => !open && setReassignCamera(null)}>
        <DialogContent className="bg-card border-border text-foreground">
          <DialogHeader>
            <DialogTitle>{t('cameras.reassign')}</DialogTitle>
            <DialogDescription className="text-muted-foreground">
              {t('cameras.reassignHint', { id: reassignCamera?.id || '' })}
            </DialogDescription>
          </DialogHeader>
          <div className="space-y-3 mt-2">
            <Select
              value={reassignCamera?.ownerUserId || 'none'}
              onValueChange={(value) =>
                setReassignCamera((current) =>
                  current ? { ...current, ownerUserId: value === 'none' ? '' : value } : current,
                )
              }
            >
              <SelectTrigger className="h-9">
                <SelectValue placeholder={t('cameras.selectOwner')} />
              </SelectTrigger>
              <SelectContent>
                <SelectItem value="none">{t('cameras.unassigned')}</SelectItem>
                {officers.map((officer) => (
                  <SelectItem key={officer.id} value={officer.id}>
                    {officer.name}
                  </SelectItem>
                ))}
              </SelectContent>
            </Select>
            <Button className="w-full bg-blue-600 hover:bg-blue-700" onClick={handleReassignSave}>
              {t('common.save')}
            </Button>
          </div>
        </DialogContent>
      </Dialog>

      <Dialog open={Boolean(confirmDeleteCamera)} onOpenChange={(open) => !open && setConfirmDeleteCamera(null)}>
        <DialogContent className="bg-card border-border text-foreground">
          <DialogHeader>
            <DialogTitle>{t('cameras.deleteCamera')}</DialogTitle>
            <DialogDescription className="text-muted-foreground">
              {t('cameras.deleteConfirm', { id: confirmDeleteCamera || '' })}
            </DialogDescription>
          </DialogHeader>
          <div className="flex gap-2 mt-2">
            <Button variant="outline" className="flex-1" onClick={() => setConfirmDeleteCamera(null)}>
              {t('common.cancel')}
            </Button>
            <Button variant="destructive" className="flex-1" onClick={handleDeleteCamera}>
              {t('common.delete')}
            </Button>
          </div>
        </DialogContent>
      </Dialog>

      <Dialog open={Boolean(accessCameraId)} onOpenChange={(open) => !open && setAccessCameraId(null)}>
        <DialogContent className="max-w-lg bg-card border-border text-foreground">
          <DialogHeader>
            <DialogTitle className="flex items-center gap-2">
              <Lock className="h-4 w-4 text-purple-500" />
              {t('access.title')} — {accessCameraId}
            </DialogTitle>
            <DialogDescription className="text-muted-foreground">
              {t('access.description')}
            </DialogDescription>
          </DialogHeader>

          <div className="space-y-4">
            <div className="space-y-2">
              <div className="text-xs uppercase tracking-wide text-muted-foreground">{t('access.currentGrants')}</div>
              {accessLoading ? (
                <div className="rounded border border-border bg-background/50 p-3 text-sm text-muted-foreground">
                  {t('access.loading')}
                </div>
              ) : accessGrants.length === 0 ? (
                <div className="rounded border border-dashed border-border bg-background/50 p-3 text-sm text-muted-foreground">
                  {t('access.empty')}
                </div>
              ) : (
                <div className="space-y-2">
                  {accessGrants.map((grant) => {
                    const user = accessUsers.find((candidate) => candidate.id === grant.user_id);
                    return (
                      <div
                        key={grant.id}
                        className="flex items-center justify-between rounded border border-border bg-background/60 px-3 py-2 text-sm"
                      >
                        <div className="min-w-0">
                          <div className="truncate font-medium text-foreground">
                            {user?.name || grant.user_id}
                          </div>
                          <div className="truncate text-xs text-muted-foreground">
                            {user?.email || grant.user_id} · {grant.scope}
                          </div>
                        </div>
                        <Button
                          size="icon"
                          variant="ghost"
                          className="h-8 w-8 text-red-500 hover:text-red-600"
                          onClick={() => void handleRevokeAccess(grant.user_id)}
                          title={t('access.revoke')}
                        >
                          <Trash2 className="h-4 w-4" />
                        </Button>
                      </div>
                    );
                  })}
                </div>
              )}
            </div>

            <div className="space-y-2">
              <div className="text-xs uppercase tracking-wide text-muted-foreground">{t('access.grantAccess')}</div>
              <div className="grid grid-cols-1 gap-2 sm:grid-cols-[1fr_auto_auto]">
                <Select value={grantUserId} onValueChange={setGrantUserId}>
                  <SelectTrigger className="h-9">
                    <SelectValue placeholder={
                      grantableUsers.length === 0 ? t('access.noEligibleUsers') : t('access.pickUser')
                    } />
                  </SelectTrigger>
                  <SelectContent>
                    {grantableUsers.map((user) => (
                      <SelectItem key={user.id} value={user.id}>
                        {user.name} · {user.role}
                      </SelectItem>
                    ))}
                  </SelectContent>
                </Select>
                <Select value={grantScope} onValueChange={(value) => setGrantScope(value as 'view' | 'operate')}>
                  <SelectTrigger className="h-9 w-[120px]">
                    <SelectValue />
                  </SelectTrigger>
                  <SelectContent>
                    <SelectItem value="view">{t('access.scopeView')}</SelectItem>
                    <SelectItem value="operate">{t('access.scopeOperate')}</SelectItem>
                  </SelectContent>
                </Select>
                <Button
                  onClick={() => void handleGrantAccess()}
                  disabled={!grantUserId || granting || grantableUsers.length === 0}
                  className="bg-blue-600 hover:bg-blue-700"
                >
                  <UserPlus className="mr-2 h-4 w-4" />
                  {t('access.grant')}
                </Button>
              </div>
              {grantableUsers.length === 0 && accessUsers.length === 0 && (
                <p className="text-xs text-muted-foreground">{t('access.noUsers')}</p>
              )}
            </div>
          </div>
        </DialogContent>
      </Dialog>
    </div>
  );
}
