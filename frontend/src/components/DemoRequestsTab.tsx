import { Card, CardHeader, CardContent } from './ui/card';
import { Tabs, TabsList, TabsTrigger, TabsContent } from './ui/tabs';
import { CalendarDays, Users, CheckCircle, Clock, PlusCircle, Trash2 } from 'lucide-react';
import { useState, useEffect, useCallback } from 'react';
import { Button } from './ui/button';
import { Input } from './ui/input';
import { Calendar } from './ui/calendar';
import {
  Dialog,
  DialogContent,
  DialogHeader,
  DialogTitle,
  DialogDescription,
  DialogFooter,
} from './ui/dialog';
import { toast } from 'sonner';
import { apiFetch, buildAuthHeaders } from '@/utils/api';
import { useI18n } from '../i18n/I18nProvider';

interface DemoRequest {
  id: string;
  fullName: string;
  email: string;
  phone: string;
  organization: string;
  role: string;
  cameras: string;
  message: string;
  status: 'pending' | 'scheduled' | 'completed' | string;
  created_at: string;
  created_at_human: string;
  updated_at?: string;
  scheduled_for?: string | null;
}

export function DemoRequestsTab() {
  const { t } = useI18n();
  const normalizeRequests = (payload: unknown): DemoRequest[] => {
    if (Array.isArray(payload)) return payload as DemoRequest[];
    return [];
  };

  const toFriendlyError = (message: string) => {
    if (message.toLowerCase().includes('disabled')) {
      return 'Demo requests are disabled on backend. Enable DEMO_FEATURES_ENABLED=1 and restart backend.';
    }
    return message;
  };

  const loadRequests = useCallback(async (silent = false) => {
    if (!silent) setLoading(true);
    setError(null);
    try {
      const res = await apiFetch('/api/demo-bookings');
      const data = await res.json().catch(() => null);

      if (!res.ok) {
        const message = data && typeof data.error === 'string'
          ? data.error
          : 'Failed to load demo requests';
        throw new Error(message);
      }

      setRequests(normalizeRequests(data));
      if (!Array.isArray(data)) {
        setError('Demo requests API returned an unexpected response.');
      }
    } catch (err: unknown) {
      const message = err instanceof Error ? err.message : 'Failed to load demo requests';
      setRequests([]);
      setError(toFriendlyError(message));
    } finally {
      if (!silent) setLoading(false);
    }
  }, []);

  const updateStatus = async (id: string, status: string, scheduled_for?: string) => {
    try {
      setLoading(true);
      setError(null);
      const res = await apiFetch(`/api/demo-bookings/${id}/status`, {
        method: 'PUT',
        headers: buildAuthHeaders({ 'Content-Type': 'application/json' }),
        body: JSON.stringify({ status, scheduled_for }),
      });
      if (!res.ok) throw new Error('Failed to update status');
      // Refresh bookings
      await loadRequests(true);
    } catch (e) {
      setError('Failed to update status');
      setLoading(false);
    }
  };

  const confirmDeleteRequest = async () => {
    if (!requestToDelete) return;
    try {
      setLoading(true);
      setError(null);
      const res = await apiFetch(`/api/demo-bookings/${requestToDelete.id}`, {
        method: 'DELETE',
      });
      if (!res.ok) throw new Error('Failed to delete request');
      await loadRequests(true);
    } catch (e) {
      setError('Failed to delete request');
      setLoading(false);
    } finally {
      setDeleteModalOpen(false);
      setRequestToDelete(null);
    }
  };

  const [tab, setTab] = useState('all');
  const [requests, setRequests] = useState<DemoRequest[]>([]);
  const [loading, setLoading] = useState(false);
  const [error, setError] = useState<string | null>(null);
  const [selectedDate, setSelectedDate] = useState<Date | undefined>(new Date());
  
  // Deletion Dialog State
  const [deleteModalOpen, setDeleteModalOpen] = useState(false);
  const [requestToDelete, setRequestToDelete] = useState<DemoRequest | null>(null);
  
  // Scheduling Dialog State
  const [schedulingRequest, setSchedulingRequest] = useState<DemoRequest | null>(null);
  const [scheduleModalOpen, setScheduleModalOpen] = useState(false);
    const [dateToSchedule, setDateToSchedule] = useState<Date | undefined>(new Date());
  
  // New Request Dialog State
  const [newRequestModalOpen, setNewRequestModalOpen] = useState(false);
  const [newRequestForm, setNewRequestForm] = useState({
    fullName: '',
    email: '',
    phone: '',
    organization: '',
    role: '',
    cameras: '',
    message: '',
  });
  const [isSubmittingRequest, setIsSubmittingRequest] = useState(false);

  const handleOpenScheduleModal = (req: DemoRequest) => {
    setSchedulingRequest(req);
    // Initialize to tomorrow or selected date in calendar
    const initDate = new Date();
    initDate.setDate(initDate.getDate() + 1);
    setDateToSchedule(initDate);
    setScheduleModalOpen(true);
  };


  const submitNewRequest = async () => {
    if (!newRequestForm.fullName || !newRequestForm.email || !newRequestForm.phone || !newRequestForm.organization) {
      toast.error(t('demos.requiredFields'));
      return;
    }

    setIsSubmittingRequest(true);
    try {
      const res = await apiFetch('/api/demo-bookings', {
        method: 'POST',
        headers: buildAuthHeaders({ 'Content-Type': 'application/json' }),
        body: JSON.stringify(newRequestForm),
      });

      if (!res.ok) {
        const data = await res.json().catch(() => ({}));
        throw new Error(data?.error || 'Failed to create request');
      }

      toast.success(t('demos.createdOk'));
      setNewRequestModalOpen(false);
      setNewRequestForm({
        fullName: '',
        email: '',
        phone: '',
        organization: '',
        role: '',
        cameras: '',
        message: '',
      });
      await loadRequests(true);
    } catch (err: unknown) {
      const message = err instanceof Error ? err.message : 'Failed to create request';
      toast.error(message);
    } finally {
      setIsSubmittingRequest(false);
    }
  };
  const confirmSchedule = () => {
    if (schedulingRequest && dateToSchedule) {
      updateStatus(schedulingRequest.id, 'scheduled', dateToSchedule.toISOString());
      setScheduleModalOpen(false);
      setSchedulingRequest(null);
    }
  };

  // Fetch real demo bookings from backend
  useEffect(() => {
    loadRequests();
    const interval = setInterval(() => {
      loadRequests(true);
    }, 10000); // Silent poll every 10 seconds
    return () => clearInterval(interval);
  }, [loadRequests]);

  const filtered = (status: string | 'all') => {
    return requests.filter((r) => {
      // Status match
      const statusMatch = status === 'all' ? r.status !== 'completed' : r.status === status;
      
      // Date match (use scheduled_for or fallback to created_at)
      if (!selectedDate) return statusMatch;
      
      const targetDateStr = r.scheduled_for || r.created_at;
      const targetDate = new Date(targetDateStr);
      const isSameDay = 
        targetDate.getDate() === selectedDate.getDate() &&
        targetDate.getMonth() === selectedDate.getMonth() &&
        targetDate.getFullYear() === selectedDate.getFullYear();
        
      return statusMatch && isSameDay;
    });
  };

  const todaysRequests = requests.filter(r => {
    if (r.status !== 'scheduled') return false;
    const targetDateStr = r.scheduled_for || r.created_at;
    const targetDate = new Date(targetDateStr);
    const today = new Date();
    return targetDate.getDate() === today.getDate() &&
      targetDate.getMonth() === today.getMonth() &&
      targetDate.getFullYear() === today.getFullYear();
  });

  const exportRequestsToCsv = () => {
    if (requests.length === 0) {
      toast.error(t('demos.noExport'));
      return;
    }

    const rows = [
      ['ID', 'Name', 'Email', 'Phone', 'Organization', 'Role', 'Cameras', 'Status', 'Created At', 'Scheduled For'],
      ...requests.map((request) => [
        request.id,
        request.fullName,
        request.email,
        request.phone,
        request.organization,
        request.role,
        request.cameras,
        request.status,
        request.created_at,
        request.scheduled_for || '',
      ]),
    ];

    const csv = rows
      .map((row) => row.map((cell) => `"${String(cell).replace(/"/g, '""')}"`).join(','))
      .join('\n');

    const blob = new Blob([csv], { type: 'text/csv;charset=utf-8' });
    const url = URL.createObjectURL(blob);
    const link = document.createElement('a');
    link.href = url;
    link.download = `demo-requests-${new Date().toISOString().slice(0, 10)}.csv`;
    document.body.appendChild(link);
    link.click();
    document.body.removeChild(link);
    URL.revokeObjectURL(url);
    toast.success(t('demos.exportOk'));
  };

  return (
    <Card className="bg-card/80 backdrop-blur border-border h-full flex flex-col">
      <CardHeader>
        <div className="flex items-center justify-between">
          <div className="flex items-center gap-2">
            <CalendarDays className="w-7 h-7 text-blue-600 dark:text-blue-400 relative" style={{ top: '-2px' }} />
            <h1 className="text-2xl font-bold tracking-tight">{t('demos.title')}</h1>
          </div>
          <div className="flex items-center gap-2">
            <Button size="sm" variant="outline" title={t('demos.newRequest')} onClick={() => setNewRequestModalOpen(true)}>
              <PlusCircle className="w-4 h-4 mr-1" /> {t('demos.newRequest')}
            </Button>
            <Button size="sm" variant="outline" title={t('demos.exportCsv')} onClick={exportRequestsToCsv}>
              <CheckCircle className="w-4 h-4 mr-1" /> {t('demos.exportCsv')}
            </Button>
            <Button size="sm" variant="outline" title={t('common.refresh')} onClick={() => loadRequests()}>
              <Clock className="w-4 h-4 mr-1" /> {t('common.refresh')}
            </Button>
          </div>
        </div>
      </CardHeader>
      <CardContent className="flex-1 overflow-hidden">
        {error && (
          <div className="mb-4 rounded-lg border border-amber-300 dark:border-amber-700 bg-amber-50 dark:bg-amber-950/30 px-3 py-2 flex items-center justify-between gap-3">
            <p className="text-xs text-amber-800 dark:text-amber-200">{error}</p>
            <Button size="sm" variant="outline" onClick={() => loadRequests()} className="h-7 px-2 text-xs">
              {t('common.retry')}
            </Button>
          </div>
        )}
        
        <div className="flex flex-col lg:flex-row gap-6 h-full">
          {/* Calendar Sidebar */}
          <div className="lg:w-[320px] shrink-0 border rounded-xl bg-card p-4 flex flex-col items-center shadow-sm">
             <h3 className="text-lg font-semibold w-full mb-2 text-left px-2">{t('demos.schedule')}</h3>
             <Calendar
               mode="single"
               selected={selectedDate}
               onSelect={setSelectedDate}
               className="rounded-md border-0"
             />
             
             {selectedDate && (
               <div className="mt-6 w-full px-2">
                 <div className="text-sm font-medium text-muted-foreground mb-3">
                   {t('demos.activityOn', { date: selectedDate.toLocaleDateString(undefined, { weekday: 'long', month: 'short', day: 'numeric'}) })}
                 </div>
                 <div className="flex flex-col gap-2">
                   <div className="flex justify-between items-center text-sm">
                     <span className="text-gray-500">{t('demos.scheduledLabel')}:</span>
                     <span className="font-semibold">{filtered('scheduled').length}</span>
                   </div>
                   <div className="flex justify-between items-center text-sm">
                     <span className="text-gray-500">{t('demos.pendingLabel')}:</span>
                     <span className="font-semibold">{filtered('pending').length}</span>
                   </div>
                   <div className="flex justify-between items-center text-sm">
                     <span className="text-gray-500">{t('demos.completedLabel')}:</span>
                     <span className="font-semibold">{filtered('completed').length}</span>
                   </div>
                 </div>
               </div>
             )}

             <div className="mt-6 w-full px-2 border-t pt-4">
               <div className="text-sm font-semibold mb-3 flex items-center gap-2 text-foreground">
                 <Clock className="w-4 h-4 text-blue-500" /> {t('demos.todaysOverview')}
               </div>
               {todaysRequests.length === 0 ? (
                 <div className="bg-green-500/10 text-green-600 border border-green-500/20 p-3 rounded-lg text-sm text-center flex flex-col items-center gap-2">
                   <div className="p-1.5 bg-green-500/20 rounded-full">
                     <CheckCircle className="w-4 h-4" />
                   </div>
                   <div className="font-semibold text-green-700 dark:text-green-400">{t('demos.allCaughtUp')}</div>
                 </div>
               ) : (
                 <div className="bg-blue-500/10 text-blue-600 border border-blue-500/20 p-3 rounded-lg text-sm text-center flex flex-col items-center gap-1">
                   <div className="font-bold text-lg text-blue-700 dark:text-blue-400">{todaysRequests.length}</div>
                   <div className="text-xs opacity-90 font-medium tracking-wide uppercase mt-1">{t('demos.demosScheduled')}</div>
                 </div>
               )}
             </div>
          </div>

          {/* Requests Content */}
          <div className="flex-1 flex flex-col min-w-0">
            <Tabs value={tab} onValueChange={setTab} className="h-full flex flex-col">
              <TabsList className="mb-4 self-start">
                <TabsTrigger value="all">{t('demos.allLabel')}</TabsTrigger>
                <TabsTrigger value="pending">{t('demos.pendingLabel')}</TabsTrigger>
                <TabsTrigger value="scheduled">{t('demos.scheduledLabel')}</TabsTrigger>
                <TabsTrigger value="completed">{t('demos.completedLabel')}</TabsTrigger>
              </TabsList>
              
              <div className="flex-1 overflow-y-auto pr-2 pb-10">
              {['all', 'pending', 'scheduled', 'completed'].map((status) => (
                <TabsContent key={status} value={status} className="m-0 h-full">
                  {loading ? (
                    <div className="flex items-center justify-center h-40 text-muted-foreground">
                       <Clock className="w-5 h-5 animate-spin mr-2" />
                       {t('demos.loadingSchedule')}
                    </div>
                  ) : error ? (
                    <div className="text-red-500 text-sm">{t('demos.fetchError')}</div>
                  ) : (
                    <div className="space-y-3">
                      {filtered(status).length === 0 && (
                        <div className="flex items-center justify-center h-64 border-2 border-dashed rounded-xl bg-muted/20">
                          <div className="text-center">
                            <CalendarDays className="w-12 h-12 text-muted-foreground/30 mx-auto mb-3" />
                            <p className="text-muted-foreground font-medium">{t('demos.noneScheduled')}</p>
                            {selectedDate && <p className="text-xs text-muted-foreground/70 mt-1">{t('demos.pickAnotherDay')}</p>}
                          </div>
                        </div>
                      )}
                      
                      {filtered(status).map((req) => (
                        <div key={req.id} className="group relative overflow-hidden flex items-center justify-between p-4 rounded-xl bg-card border border-border/80 shadow-sm dark:bg-[#0a0a0a] dark:border-[#0ea5e9]/40 transition-all duration-300 hover:-translate-y-1 hover:bg-blue-50/10 hover:shadow-[0_0_25px_rgba(6,182,212,0.35)] hover:border-cyan-400 dark:hover:bg-blue-950/20">
                          {/* Inner Shine Effect */}
                          <div className="absolute inset-0 bg-gradient-to-r from-transparent via-cyan-400/10 to-transparent -translate-x-[100%] group-hover:translate-x-[100%] transition-transform duration-[1500ms] ease-out pointer-events-none"></div>
                          
                          <div className="flex items-center gap-4 min-w-0 flex-1 relative z-10">
                            <div className="p-3 rounded-full bg-blue-50/50 dark:bg-blue-950/30 border border-blue-100 dark:border-blue-900/50 flex-shrink-0 shadow-sm">
                              <Users className="w-5 h-5 text-blue-600 dark:text-blue-400" />
                            </div>
                            <div className="min-w-0 flex-1">
                              <div className="font-semibold text-foreground truncate text-lg">{req.fullName}</div>
                              <div className="text-sm text-muted-foreground flex items-center gap-2 mt-1">
                                <span className="truncate flex items-center gap-1.5"><span className="w-1.5 h-1.5 rounded-full bg-blue-400 opacity-60 inline-block"></span>{req.organization}</span>
                                <span className="opacity-40">|</span>
                                <span className="font-mono text-xs tracking-tight">{req.email}</span>
                              </div>
                              <div className="grid grid-cols-2 md:grid-cols-4 gap-2 mt-3 p-3 bg-slate-100 dark:bg-zinc-800/80 rounded-lg text-xs border border-transparent dark:border-white/10">
                                <div>
                                  <div className="text-muted-foreground mb-1 uppercase tracking-wider text-[10px] font-bold">{t('demos.role')}</div>
                                  <div className="truncate">{req.role}</div>
                                </div>
                                <div>
                                  <div className="text-muted-foreground mb-1 uppercase tracking-wider text-[10px] font-bold">{t('demos.phone')}</div>
                                  <div className="truncate">{req.phone}</div>
                                </div>
                                <div>
                                  <div className="text-muted-foreground mb-1 uppercase tracking-wider text-[10px] font-bold">{t('demos.cameras')}</div>
                                  <div className="truncate">{req.cameras}</div>
                                </div>
                                <div>
                                  <div className="text-muted-foreground mb-1 uppercase tracking-wider text-[10px] font-bold">{t('demos.requestedOn')}</div>
                                  <div className="truncate">{req.created_at_human}</div>
                                </div>
                              </div>
                              {req.message && (
                                <div className="mt-3 text-sm text-foreground/80 bg-background/50 p-3 rounded italic border-l-2 border-blue-400">
                                  &quot;{req.message}&quot;
                                </div>
                              )}
                              {req.updated_at && (
                                <div className="text-xs text-blue-500 mt-2 font-medium flex items-center gap-1">
                                  {t('demos.lastUpdated')}: {req.updated_at}
                                  {req.scheduled_for && (
                                    <span className="text-green-500 ml-2 font-bold px-2 py-0.5 bg-green-500/10 rounded-sm">
                                      {new Date(req.scheduled_for).toLocaleDateString()}
                                    </span>
                                  )}
                                </div>
                              )}
                            </div>
                          </div>
                          
                          <div className="flex flex-col items-center justify-center gap-2 ml-4">
                            {req.status === 'pending' && <>
                              <div className="px-3 py-1 rounded-full bg-amber-500/10 text-amber-500 text-xs font-bold border border-amber-500/20 mb-2 flex items-center gap-1">
                                <Clock className="w-3 h-3" /> {t('demos.pendingLabel')}
                              </div>
                              <Button size="sm" className="w-32 bg-blue-600 text-white hover:bg-blue-700 shadow-md transition-all" onClick={() => handleOpenScheduleModal(req)}>{t('demos.approveSchedule')}</Button>
                            </>}
                            {req.status === 'scheduled' && <>
                              <div className="px-3 py-1 rounded-full bg-blue-500/10 text-blue-500 text-xs font-bold border border-blue-500/20 mb-2 flex items-center gap-1">
                                <CalendarDays className="w-3 h-3" /> {t('demos.scheduledLabel')}
                              </div>
                              <Button size="sm" className="w-32 bg-green-600 text-white hover:bg-green-700 shadow-md transition-all" onClick={() => updateStatus(req.id, 'completed')}>{t('demos.markCompleted')}</Button>
                            </>}
                            {req.status === 'completed' && <>
                              <div className="px-3 py-1 rounded-full bg-green-500/10 text-green-500 text-xs font-bold border border-green-500/20 mb-2 flex items-center gap-1">
                                <CheckCircle className="w-3 h-3" /> {t('demos.completedLabel')}
                              </div>
                            </>}
                            
                            <Button 
                              size="sm" 
                              variant="ghost" 
                              className="w-32 text-red-500 hover:text-red-700 dark:hover:text-red-400 hover:bg-red-500/10 font-semibold transition-all text-xs h-7 mt-1 opacity-70 hover:opacity-100" 
                              onClick={() => { setRequestToDelete(req); setDeleteModalOpen(true); }}
                            >
                              <Trash2 className="w-3 h-3 mr-1" /> {t('demos.dismiss')}
                            </Button>
                          </div>
                        </div>
                      ))}
                    </div>
                  )}
                </TabsContent>
              ))}
              </div>
            </Tabs>
          </div>
        </div>
      </CardContent>

      <Dialog open={scheduleModalOpen} onOpenChange={setScheduleModalOpen}>
        <DialogContent className="sm:max-w-[425px]">
          <DialogHeader>
            <DialogTitle>{t('demos.scheduleDemo')}</DialogTitle>
            <DialogDescription>
              {t('demos.scheduleDemoDesc', { name: schedulingRequest?.fullName ?? '' })}
            </DialogDescription>
          </DialogHeader>
          <div className="flex justify-center p-4">
            <Calendar
              mode="single"
              selected={dateToSchedule}
              onSelect={setDateToSchedule}
              className="rounded-md border shadow-sm mix-blend-normal"
            />
          </div>
          <DialogFooter>
            <Button variant="outline" onClick={() => setScheduleModalOpen(false)}>{t('common.cancel')}</Button>
            <Button
              type="submit"
              onClick={confirmSchedule}
              disabled={!dateToSchedule || loading}
              className="bg-blue-600 text-white hover:bg-blue-700"
            >
              {t('demos.confirmDate')}
            </Button>
          </DialogFooter>
        </DialogContent>
      </Dialog>

      {/* Dismissal Confirmation Dialog */}
      <Dialog open={deleteModalOpen} onOpenChange={setDeleteModalOpen}>
        <DialogContent className="sm:max-w-[425px]">
          <DialogHeader>
            <DialogTitle className="text-red-500 flex items-center gap-2">
              <Trash2 className="w-5 h-5" /> {t('demos.confirmDismissal')}
            </DialogTitle>
            <DialogDescription>
              {t('demos.dismissConfirmText', { name: requestToDelete?.fullName ?? '' })}
            </DialogDescription>
          </DialogHeader>
          <DialogFooter className="mt-4">
            <Button variant="outline" onClick={() => setDeleteModalOpen(false)}>{t('common.cancel')}</Button>
            <Button
              type="submit"
              onClick={confirmDeleteRequest}
              disabled={loading}
              className="bg-red-600 text-white hover:bg-red-700 border-0"
            >
              {t('demos.dismissRequest')}
            </Button>
          </DialogFooter>
        </DialogContent>
      </Dialog>
    
      {/* New Request Dialog */}
      <Dialog open={newRequestModalOpen} onOpenChange={setNewRequestModalOpen}>
        <DialogContent className="sm:max-w-[500px]">
          <DialogHeader>
            <DialogTitle>{t('demos.createTitle')}</DialogTitle>
            <DialogDescription>
              {t('demos.createDesc')}
            </DialogDescription>
          </DialogHeader>
          <div className="grid gap-4 py-4">
            <div className="grid gap-2">
              <label htmlFor="fullName" className="text-sm font-medium">{t('demos.fullNameReq')}</label>
              <Input
                id="fullName"
                placeholder="John Doe"
                value={newRequestForm.fullName}
                onChange={(e) => setNewRequestForm({ ...newRequestForm, fullName: e.target.value })}
              />
            </div>
            <div className="grid gap-2">
              <label htmlFor="email" className="text-sm font-medium">{t('demos.emailReq')}</label>
              <Input
                id="email"
                type="email"
                placeholder="john@example.com"
                value={newRequestForm.email}
                onChange={(e) => setNewRequestForm({ ...newRequestForm, email: e.target.value })}
              />
            </div>
            <div className="grid gap-2">
              <label htmlFor="phone" className="text-sm font-medium">{t('demos.phoneReq')}</label>
              <Input
                id="phone"
                placeholder="+1 (555) 000-0000"
                value={newRequestForm.phone}
                onChange={(e) => setNewRequestForm({ ...newRequestForm, phone: e.target.value })}
              />
            </div>
            <div className="grid gap-2">
              <label htmlFor="organization" className="text-sm font-medium">{t('demos.organizationReq')}</label>
              <Input
                id="organization"
                placeholder="Acme Corp"
                value={newRequestForm.organization}
                onChange={(e) => setNewRequestForm({ ...newRequestForm, organization: e.target.value })}
              />
            </div>
            <div className="grid gap-2">
              <label htmlFor="role" className="text-sm font-medium">{t('demos.role')}</label>
              <select
                id="role"
                value={newRequestForm.role}
                onChange={(e) => setNewRequestForm({ ...newRequestForm, role: e.target.value })}
                className="w-full px-3 py-2 rounded-md border bg-background"
              >
                <option value="">{t('demoModal.selectRole')}</option>
                <option value="security">🛡️ {t('demoModal.roleSecurity')}</option>
                <option value="it">💻 {t('demoModal.roleIt')}</option>
                <option value="operations">⚙️ {t('demoModal.roleOps')}</option>
                <option value="executive">👔 {t('demoModal.roleExec')}</option>
                <option value="other">🔧 {t('demoModal.roleOther')}</option>
              </select>
            </div>
            <div className="grid gap-2">
              <label htmlFor="cameras" className="text-sm font-medium">{t('demos.cameraRange')}</label>
              <select
                id="cameras"
                value={newRequestForm.cameras}
                onChange={(e) => setNewRequestForm({ ...newRequestForm, cameras: e.target.value })}
                className="w-full px-3 py-2 rounded-md border bg-background"
              >
                <option value="">{t('demoModal.selectCameras')}</option>
                <option value="1-10">📹 {t('demoModal.cameras1')}</option>
                <option value="11-50">📹 {t('demoModal.cameras11')}</option>
                <option value="51-200">📹 {t('demoModal.cameras51')}</option>
                <option value="200+">📹 {t('demoModal.cameras200')}</option>
              </select>
            </div>
            <div className="grid gap-2">
              <label htmlFor="message" className="text-sm font-medium">{t('demos.message')}</label>
              <textarea
                id="message"
                placeholder={t('demoModal.messagePlaceholder')}
                value={newRequestForm.message}
                onChange={(e) => setNewRequestForm({ ...newRequestForm, message: e.target.value })}
                maxLength={500}
                rows={4}
                className="w-full px-3 py-2 rounded-md border bg-background resize-none"
              />
              <div className="text-xs text-right text-muted-foreground">
                {newRequestForm.message.length} / 500
              </div>
            </div>
          </div>
          <DialogFooter>
            <Button variant="outline" onClick={() => setNewRequestModalOpen(false)}>{t('common.cancel')}</Button>
            <Button
              type="submit"
              onClick={submitNewRequest}
              disabled={isSubmittingRequest}
              className="bg-blue-600 text-white hover:bg-blue-700"
            >
              {isSubmittingRequest ? t('demos.creating') : t('demos.createRequest')}
            </Button>
          </DialogFooter>
        </DialogContent>
      </Dialog>

</Card>
  );
}
