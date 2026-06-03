import { useCallback, useEffect, useMemo, useState } from 'react';
import { toast } from 'sonner';
import {
  Users,
  Plus,
  Search,
  Shield,
  Eye,
  Lock,
  Phone,
  ChevronRight,
  Pencil,
  Trash2,
} from 'lucide-react';

import { Card, CardContent, CardHeader, CardTitle } from './ui/card';
import { Button } from './ui/button';
import { Input } from './ui/input';
import { Badge } from './ui/badge';
import { Avatar, AvatarFallback } from './ui/avatar';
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
  Select,
  SelectContent,
  SelectItem,
  SelectTrigger,
  SelectValue,
} from './ui/select';
import {
  Dialog,
  DialogContent,
  DialogDescription,
  DialogHeader,
  DialogTitle,
  DialogTrigger,
} from './ui/dialog';
import { Label } from './ui/label';
import { Sheet, SheetContent, SheetHeader, SheetTitle, SheetTrigger } from './ui/sheet';
import { apiFetch, buildAuthHeaders } from '@/utils/api';
import { useI18n } from '../i18n/I18nProvider';

type UserData = {
  id: number | string;
  name: string;
  email: string;
  role: string;
  status: string;
  lastLogin: string;
  phone: string;
  incidents: number;
  manager_user_id?: string | null;
  manager_name?: string | null;
};

type ManagerOption = {
  id: string;
  name: string;
  email: string;
  role: string;
};

const ROLE_ORDER = ['Admin', 'Officer', 'Security'] as const;
const ROLE_VALUES = ['admin', 'officer', 'security'] as const;
const STATUS_VALUES = ['active', 'inactive', 'suspended'] as const;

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

export function UserManagement() {
  const { t } = useI18n();
  const currentRole = readCurrentRole();
  const currentUserId = readCurrentUserId();
  const isAdmin = currentRole === 'admin';
  const isOfficer = currentRole === 'officer';

  const [searchQuery, setSearchQuery] = useState('');
  const [roleFilter, setRoleFilter] = useState('all');
  const [isMobileView, setIsMobileView] = useState(false);
  const [users, setUsers] = useState<UserData[]>([]);
  const [managerOptions, setManagerOptions] = useState<ManagerOption[]>([]);

  const emptyForm = useMemo(
    () => ({
      name: '',
      email: '',
      phone: '',
      role: isOfficer ? 'security' : 'officer',
      password: '',
      manager_user_id: '',
    }),
    [isOfficer],
  );

  const [createForm, setCreateForm] = useState(emptyForm);
  const [isAddOpen, setIsAddOpen] = useState(false);
  const [editUser, setEditUser] = useState<UserData | null>(null);
  const [editForm, setEditForm] = useState({
    name: '',
    email: '',
    phone: '',
    role: 'officer',
    status: 'active',
    manager_user_id: '',
    password: '',
  });
  const [confirmDelete, setConfirmDelete] = useState<UserData | null>(null);

  useEffect(() => {
    const checkMobile = () => setIsMobileView(window.innerWidth < 768);
    checkMobile();
    window.addEventListener('resize', checkMobile);
    return () => window.removeEventListener('resize', checkMobile);
  }, []);

  const fetchUsers = useCallback(async () => {
    try {
      const res = await apiFetch('/api/users');
      if (!res.ok) {
        throw new Error('Failed to load users');
      }
      setUsers(await res.json());
    } catch {
      toast.error(t('users.loadFailed'));
    }
  }, [t]);

  const fetchManagers = useCallback(async () => {
    if (!isAdmin) {
      setManagerOptions([]);
      return;
    }
    try {
      const res = await apiFetch('/api/users/managers');
      if (!res.ok) return;
      const payload = await res.json();
      if (Array.isArray(payload)) {
        setManagerOptions(payload);
      }
    } catch {
      // non-fatal
    }
  }, [isAdmin]);

  useEffect(() => {
    void fetchUsers();
    void fetchManagers();
  }, [isAdmin, fetchUsers, fetchManagers]);

  const resetCreateForm = () => setCreateForm(emptyForm);

  const handleAddUser = async () => {
    if (!createForm.name || !createForm.email || !createForm.password) {
      toast.error(t('users.fillRequired'));
      return;
    }

    try {
      const body: Record<string, unknown> = {
        name: createForm.name,
        email: createForm.email,
        phone: createForm.phone,
        role: createForm.role,
        password: createForm.password,
      };
      if (isAdmin && createForm.role === 'security' && createForm.manager_user_id) {
        body.manager_user_id = createForm.manager_user_id;
      }

      const res = await apiFetch('/api/users', {
        method: 'POST',
        headers: buildAuthHeaders({ 'Content-Type': 'application/json' }),
        body: JSON.stringify(body),
      });

      if (!res.ok) {
        const data = await res.json().catch(() => ({}));
        toast.error(typeof data?.error === 'string' ? data.error : t('users.addFailed'));
        return;
      }

      toast.success(t('users.added'));
      setIsAddOpen(false);
      resetCreateForm();
      await fetchUsers();
    } catch {
      toast.error(t('common.networkError'));
    }
  };

  const openEdit = (user: UserData) => {
    setEditUser(user);
    setEditForm({
      name: user.name || '',
      email: user.email || '',
      phone: user.phone || '',
      role: (user.role || 'officer').toLowerCase(),
      status: (user.status || 'active').toLowerCase(),
      manager_user_id: user.manager_user_id || '',
      password: '',
    });
  };

  const handleSaveEdit = async () => {
    if (!editUser) return;
    if (!editForm.name || !editForm.email) {
      toast.error(t('users.fillRequired'));
      return;
    }
    const body: Record<string, unknown> = {
      name: editForm.name,
      email: editForm.email,
      phone: editForm.phone,
    };
    if (isAdmin) {
      body.role = editForm.role;
      body.status = editForm.status;
      body.manager_user_id =
        editForm.role === 'security' ? editForm.manager_user_id || null : null;
    }
    if (editForm.password) {
      body.password = editForm.password;
    }
    try {
      const res = await apiFetch(`/api/users/${editUser.id}`, {
        method: 'PATCH',
        headers: buildAuthHeaders({ 'Content-Type': 'application/json' }),
        body: JSON.stringify(body),
      });
      if (!res.ok) {
        const data = await res.json().catch(() => ({}));
        toast.error(typeof data?.error === 'string' ? data.error : t('users.updateFailed'));
        return;
      }
      toast.success(t('users.updated'));
      setEditUser(null);
      await fetchUsers();
    } catch {
      toast.error(t('common.networkError'));
    }
  };

  const handleDelete = async () => {
    if (!confirmDelete) return;
    try {
      const res = await apiFetch(`/api/users/${confirmDelete.id}`, {
        method: 'DELETE',
        headers: buildAuthHeaders(),
      });
      if (!res.ok) {
        const data = await res.json().catch(() => ({}));
        toast.error(typeof data?.error === 'string' ? data.error : t('users.deleteFailed'));
        return;
      }
      toast.success(t('users.deleted'));
      setConfirmDelete(null);
      await fetchUsers();
    } catch {
      toast.error(t('common.networkError'));
    }
  };

  const canEdit = (user: UserData) => {
    if (isAdmin) return true;
    if (isOfficer) {
      return (
        String(user.role).toLowerCase() === 'security' &&
        user.manager_user_id === currentUserId
      );
    }
    return false;
  };

  const canDelete = (user: UserData) => {
    if (String(user.id) === currentUserId) return false;
    return canEdit(user);
  };

  const filteredUsers = useMemo(
    () =>
      users.filter((user) => {
        if (roleFilter !== 'all' && user.role !== roleFilter) return false;
        if (!searchQuery) return true;

        const normalizedQuery = searchQuery.toLowerCase();
        return (
          user.name.toLowerCase().includes(normalizedQuery) ||
          user.email.toLowerCase().includes(normalizedQuery)
        );
      }),
    [roleFilter, searchQuery, users],
  );

  const getRoleIcon = (role: string) => {
    switch (role) {
      case 'Admin':
        return <Shield className="w-4 h-4" />;
      case 'Officer':
        return <Eye className="w-4 h-4" />;
      case 'Security':
        return <Lock className="w-4 h-4" />;
      default:
        return <Users className="w-4 h-4" />;
    }
  };

  const getRoleBadgeStyle = (role: string) => {
    switch (role) {
      case 'Admin':
        return 'bg-blue-100 text-blue-800 border-blue-200 dark:bg-blue-500/20 dark:text-blue-400 dark:border-blue-500/30';
      case 'Officer':
        return 'bg-amber-100 text-amber-800 border-amber-200 dark:bg-amber-500/20 dark:text-amber-400 dark:border-amber-500/30';
      case 'Security':
        return 'bg-purple-100 text-purple-800 border-purple-200 dark:bg-purple-500/20 dark:text-purple-400 dark:border-purple-500/30';
      default:
        return 'bg-gray-100 text-gray-800 border-gray-200 dark:bg-gray-500/20 dark:text-gray-400 dark:border-gray-500/30';
    }
  };

  const localizedRole = (role: string) => {
    switch ((role || '').toLowerCase()) {
      case 'admin':
        return t('role.admin');
      case 'officer':
        return t('role.officer');
      case 'security':
        return t('role.security');
      default:
        return role;
    }
  };

  const getInitials = (name: string) =>
    name
      .split(' ')
      .map((segment) => segment[0])
      .join('')
      .toUpperCase();

  const MobileUserCard = ({ user }: { user: UserData }) => (
    <Card className="mb-3 transition-colors hover:bg-muted/50">
      <CardContent className="p-4">
        <div className="flex items-center justify-between">
          <div className="flex min-w-0 flex-1 items-center gap-3">
            <Avatar className="h-12 w-12 shrink-0 bg-gradient-to-br from-blue-500 to-blue-600">
              <AvatarFallback className="bg-transparent text-sm text-white">
                {getInitials(user.name)}
              </AvatarFallback>
            </Avatar>
            <div className="min-w-0 flex-1">
              <div className="mb-1 flex items-center gap-2">
                <p className="truncate text-sm font-semibold">{user.name}</p>
                <Badge className={`${getRoleBadgeStyle(user.role)} px-2 py-0.5 text-xs`}>
                  {getRoleIcon(user.role)}
                  <span className="ml-1 hidden sm:inline">{localizedRole(user.role)}</span>
                  <span className="ml-1 sm:hidden">{localizedRole(user.role).charAt(0)}</span>
                </Badge>
              </div>
              <p className="truncate text-xs text-muted-foreground">{user.email}</p>
              <div className="mt-2 flex items-center gap-3 text-xs">
                <span className="flex items-center gap-1 truncate text-muted-foreground">
                  <Phone className="h-3 w-3" />
                  {user.phone.replace(/\D/g, '').slice(-10)}
                </span>
                <Badge
                  className={
                    user.status === 'active'
                      ? 'bg-green-100 text-green-800 border-green-200 dark:bg-green-500/20 dark:text-green-400 dark:border-green-500/30 px-2 py-0 text-xs'
                      : 'bg-gray-100 text-gray-800 border-gray-200 dark:bg-gray-500/20 dark:text-gray-400 dark:border-gray-500/30 px-2 py-0 text-xs'
                  }
                >
                  {t(`users.status.${user.status}`) || user.status}
                </Badge>
              </div>
            </div>
          </div>
          <Sheet>
            <SheetTrigger asChild>
              <Button variant="ghost" size="icon" className="ml-2">
                <ChevronRight className="h-4 w-4" />
              </Button>
            </SheetTrigger>
            <SheetContent side="bottom" className="h-[80vh]">
              <SheetHeader>
                <SheetTitle>{t('users.detailsTitle')}</SheetTitle>
              </SheetHeader>
              <div className="mt-6 space-y-4">
                <div className="flex items-center gap-4">
                  <Avatar className="h-16 w-16 bg-gradient-to-br from-blue-500 to-blue-600">
                    <AvatarFallback className="bg-transparent text-lg text-white">
                      {getInitials(user.name)}
                    </AvatarFallback>
                  </Avatar>
                  <div>
                    <h3 className="text-lg font-semibold">{user.name}</h3>
                    <p className="text-sm text-muted-foreground">{user.email}</p>
                  </div>
                </div>

                <div className="grid grid-cols-2 gap-4">
                  <div>
                    <Label className="text-xs text-muted-foreground">{t('users.role')}</Label>
                    <Badge className={`${getRoleBadgeStyle(user.role)} mt-1`}>
                      {getRoleIcon(user.role)}
                      <span className="ml-1">{localizedRole(user.role)}</span>
                    </Badge>
                  </div>
                  <div>
                    <Label className="text-xs text-muted-foreground">{t('users.status.label')}</Label>
                    <Badge
                      className={`mt-1 ${
                        user.status === 'active'
                          ? 'bg-green-100 text-green-800 border-green-200 dark:bg-green-500/20 dark:text-green-400 dark:border-green-500/30'
                          : 'bg-gray-100 text-gray-800 border-gray-200 dark:bg-gray-500/20 dark:text-gray-400 dark:border-gray-500/30'
                      }`}
                    >
                      {t(`users.status.${user.status}`) || user.status}
                    </Badge>
                  </div>
                </div>

                <div className="space-y-2">
                  <Label className="text-xs text-muted-foreground">{t('common.phone')}</Label>
                  <p className="text-sm">{user.phone}</p>
                </div>

                {user.manager_name && (
                  <div className="space-y-2">
                    <Label className="text-xs text-muted-foreground">{t('users.manager')}</Label>
                    <p className="text-sm">{user.manager_name}</p>
                  </div>
                )}

                <div className="space-y-2">
                  <Label className="text-xs text-muted-foreground">{t('users.lastLogin')}</Label>
                  <p className="text-sm">{user.lastLogin}</p>
                </div>

                <div className="space-y-2">
                  <Label className="text-xs text-muted-foreground">{t('users.incidentsHandled')}</Label>
                  <p className="text-sm font-semibold">{user.incidents}</p>
                </div>

                {(canEdit(user) || canDelete(user)) && (
                  <div className="flex gap-2 pt-2">
                    {canEdit(user) && (
                      <Button
                        variant="outline"
                        className="flex-1"
                        onClick={() => openEdit(user)}
                      >
                        <Pencil className="mr-2 h-4 w-4" />
                        {t('common.edit')}
                      </Button>
                    )}
                    {canDelete(user) && (
                      <Button
                        variant="destructive"
                        className="flex-1"
                        onClick={() => setConfirmDelete(user)}
                      >
                        <Trash2 className="mr-2 h-4 w-4" />
                        {t('common.delete')}
                      </Button>
                    )}
                  </div>
                )}
              </div>
            </SheetContent>
          </Sheet>
        </div>

        <div className="mt-3 flex items-center justify-between border-t pt-3">
          <div className="text-xs text-muted-foreground">
            {t('users.lastLogin')}: {user.lastLogin}
          </div>
          <span className="text-xs text-muted-foreground">
            {t('users.incidents')}: <span className="font-semibold">{user.incidents}</span>
          </span>
        </div>
      </CardContent>
    </Card>
  );

  const eligibleManagersForCreate = useMemo(
    () => managerOptions.filter((m) => String(m.role).toLowerCase() === 'officer' || String(m.role).toLowerCase() === 'admin'),
    [managerOptions],
  );

  const canCreateUsers = isAdmin || isOfficer;

  return (
    <div className="space-y-4 md:space-y-6">
      <div className="flex flex-col gap-4">
        <div className="flex items-center justify-between">
          <div>
            <h2 className="text-xl font-bold text-foreground md:text-2xl">{t('users.title')}</h2>
            <p className="text-xs text-muted-foreground md:text-sm">
              {t('users.subtitle', { count: filteredUsers.length })}
            </p>
          </div>
          {canCreateUsers && (
            <Dialog
              open={isAddOpen}
              onOpenChange={(open) => {
                setIsAddOpen(open);
                if (!open) resetCreateForm();
              }}
            >
              <DialogTrigger asChild>
                <Button size="sm" className="bg-blue-600 text-white hover:bg-blue-700">
                  <Plus className="w-4 h-4" />
                  <span className="ml-2 hidden sm:inline">{t('users.addUser')}</span>
                </Button>
              </DialogTrigger>
              <DialogContent className="max-w-[95vw] rounded-lg border-border bg-card text-foreground">
                <DialogHeader>
                  <DialogTitle className="text-lg">{t('users.addNewUser')}</DialogTitle>
                  <DialogDescription className="text-sm text-muted-foreground">
                    {isOfficer ? t('users.addOfficerHint') : t('users.addAdminHint')}
                  </DialogDescription>
                </DialogHeader>
                <div className="mt-4 space-y-3">
                  <div className="space-y-1.5">
                    <Label className="text-sm text-foreground">{t('common.fullName')}</Label>
                    <Input
                      placeholder={t('common.fullName')}
                      value={createForm.name}
                      onChange={(event) => setCreateForm((f) => ({ ...f, name: event.target.value }))}
                      className="h-9 border-border bg-background text-sm text-foreground"
                    />
                  </div>
                  <div className="space-y-1.5">
                    <Label className="text-sm text-foreground">{t('common.email')}</Label>
                    <Input
                      type="email"
                      placeholder="user@vigil.com"
                      value={createForm.email}
                      onChange={(event) => setCreateForm((f) => ({ ...f, email: event.target.value }))}
                      className="h-9 border-border bg-background text-sm text-foreground"
                    />
                  </div>
                  <div className="space-y-1.5">
                    <Label className="text-sm text-foreground">{t('common.phone')}</Label>
                    <Input
                      type="tel"
                      placeholder={t('common.phone')}
                      value={createForm.phone}
                      onChange={(event) => setCreateForm((f) => ({ ...f, phone: event.target.value }))}
                      className="h-9 border-border bg-background text-sm text-foreground"
                    />
                  </div>
                  <div className="space-y-1.5">
                    <Label className="text-sm text-foreground">{t('users.role')}</Label>
                    <Select
                      value={createForm.role}
                      onValueChange={(value) => setCreateForm((f) => ({ ...f, role: value, manager_user_id: value === 'security' ? f.manager_user_id : '' }))}
                      disabled={!isAdmin}
                    >
                      <SelectTrigger className="h-9 border-border bg-background text-sm text-foreground">
                        <SelectValue placeholder={t('users.selectRole')} />
                      </SelectTrigger>
                      <SelectContent className="border-border bg-card text-foreground">
                        {(isAdmin ? ROLE_VALUES : (['security'] as const)).map((value) => (
                          <SelectItem key={value} value={value}>
                            {localizedRole(value)}
                          </SelectItem>
                        ))}
                      </SelectContent>
                    </Select>
                  </div>
                  {isAdmin && createForm.role === 'security' && (
                    <div className="space-y-1.5">
                      <Label className="text-sm text-foreground">{t('users.manager')}</Label>
                      <Select
                        value={createForm.manager_user_id || 'none'}
                        onValueChange={(value) =>
                          setCreateForm((f) => ({ ...f, manager_user_id: value === 'none' ? '' : value }))
                        }
                      >
                        <SelectTrigger className="h-9 border-border bg-background text-sm text-foreground">
                          <SelectValue placeholder={t('users.selectManager')} />
                        </SelectTrigger>
                        <SelectContent className="border-border bg-card text-foreground">
                          <SelectItem value="none">{t('users.noManager')}</SelectItem>
                          {eligibleManagersForCreate.map((manager) => (
                            <SelectItem key={manager.id} value={manager.id}>
                              {manager.name} · {localizedRole(manager.role)}
                            </SelectItem>
                          ))}
                        </SelectContent>
                      </Select>
                    </div>
                  )}
                  <div className="space-y-1.5">
                    <Label className="text-sm text-foreground">{t('users.initialPassword')}</Label>
                    <Input
                      type="password"
                      placeholder={t('users.initialPassword')}
                      value={createForm.password}
                      onChange={(event) => setCreateForm((f) => ({ ...f, password: event.target.value }))}
                      className="h-9 border-border bg-background text-sm text-foreground"
                    />
                    <p className="text-xs text-muted-foreground">
                      {t('users.passwordHint')}
                    </p>
                  </div>
                  <Button
                    onClick={handleAddUser}
                    className="h-9 w-full bg-blue-600 text-white hover:bg-blue-700"
                  >
                    {t('users.createUser')}
                  </Button>
                </div>
              </DialogContent>
            </Dialog>
          )}
        </div>
      </div>

      <div className="-mx-4 overflow-x-auto px-4 pb-2 md:mx-0 md:px-0">
        <div className="flex min-w-max gap-3 md:grid md:min-w-0 md:grid-cols-4">
          <Card className="min-w-[150px] md:min-w-0">
            <CardContent className="p-3">
              <div className="flex items-center gap-2">
                <div className="flex h-8 w-8 shrink-0 items-center justify-center rounded-lg bg-blue-500/20">
                  <Users className="h-4 w-4 text-blue-600 dark:text-blue-400" />
                </div>
                <div>
                  <div className="text-lg font-semibold text-foreground">{users.length}</div>
                  <div className="text-xs text-muted-foreground">{t('users.statTotal')}</div>
                </div>
              </div>
            </CardContent>
          </Card>

          <Card className="min-w-[150px] md:min-w-0">
            <CardContent className="p-3">
              <div className="flex items-center gap-2">
                <div className="flex h-8 w-8 shrink-0 items-center justify-center rounded-lg bg-green-500/20">
                  <Shield className="h-4 w-4 text-green-600 dark:text-green-400" />
                </div>
                <div>
                  <div className="text-lg font-semibold text-foreground">
                    {users.filter((user) => user.status === 'active').length}
                  </div>
                  <div className="text-xs text-muted-foreground">{t('users.statActive')}</div>
                </div>
              </div>
            </CardContent>
          </Card>

          <Card className="min-w-[150px] md:min-w-0">
            <CardContent className="p-3">
              <div className="flex items-center gap-2">
                <div className="flex h-8 w-8 shrink-0 items-center justify-center rounded-lg bg-amber-500/20">
                  <Eye className="h-4 w-4 text-amber-600 dark:text-amber-400" />
                </div>
                <div>
                  <div className="text-lg font-semibold text-foreground">
                    {users.filter((user) => user.role === 'Officer').length}
                  </div>
                  <div className="text-xs text-muted-foreground">{t('users.statOfficers')}</div>
                </div>
              </div>
            </CardContent>
          </Card>

          <Card className="min-w-[150px] md:min-w-0">
            <CardContent className="p-3">
              <div className="flex items-center gap-2">
                <div className="flex h-8 w-8 shrink-0 items-center justify-center rounded-lg bg-purple-500/20">
                  <Lock className="h-4 w-4 text-purple-600 dark:text-purple-400" />
                </div>
                <div>
                  <div className="text-lg font-semibold text-foreground">
                    {users.filter((user) => user.role === 'Security').length}
                  </div>
                  <div className="text-xs text-muted-foreground">{t('users.statSecurity')}</div>
                </div>
              </div>
            </CardContent>
          </Card>
        </div>
      </div>

      <Card className="border-border bg-card/80 backdrop-blur">
        <CardContent className="p-3">
          <div className="flex flex-col gap-3">
            <div className="relative">
              <Search className="absolute left-3 top-1/2 h-4 w-4 -translate-y-1/2 text-muted-foreground" />
              <Input
                placeholder={t('users.searchPlaceholder')}
                value={searchQuery}
                onChange={(event) => setSearchQuery(event.target.value)}
                className="h-9 border-border bg-background pl-10 text-sm text-foreground placeholder:text-muted-foreground"
              />
            </div>
            <Select value={roleFilter} onValueChange={setRoleFilter}>
              <SelectTrigger className="h-9 border-border bg-background text-sm text-foreground">
                <SelectValue placeholder={t('users.allRoles')} />
              </SelectTrigger>
              <SelectContent className="border-border bg-card text-foreground">
                <SelectItem value="all">{t('users.allRoles')}</SelectItem>
                {ROLE_ORDER.map((value) => (
                  <SelectItem key={value} value={value}>
                    {localizedRole(value)}
                  </SelectItem>
                ))}
              </SelectContent>
            </Select>
          </div>
        </CardContent>
      </Card>

      <Card className="border-border bg-card/80 backdrop-blur">
        <CardHeader className="p-4 pb-2">
          <CardTitle className="flex items-center gap-2 text-lg text-card-foreground">
            <Users className="h-5 w-5 text-blue-600 dark:text-blue-400" />
            {t('users.listTitle')}
            <Badge variant="outline" className="ml-2">
              {filteredUsers.length}
            </Badge>
          </CardTitle>
        </CardHeader>
        <CardContent className="p-0">
          {isMobileView ? (
            <ScrollArea className="h-[calc(100vh-350px)] p-4 md:h-[500px]">
              <div className="space-y-2">
                {filteredUsers.map((user) => (
                  <MobileUserCard key={user.id} user={user} />
                ))}
              </div>
            </ScrollArea>
          ) : (
            <ScrollArea className="h-[500px]">
              <Table className="border-collapse">
                <TableHeader className="sticky top-0 z-10 bg-card">
                  <TableRow className="border-border hover:bg-transparent">
                    <TableHead className="py-3 text-xs text-muted-foreground">{t('users.colUser')}</TableHead>
                    <TableHead className="py-3 text-xs text-muted-foreground">{t('users.role')}</TableHead>
                    {isAdmin && (
                      <TableHead className="py-3 text-xs text-muted-foreground">{t('users.manager')}</TableHead>
                    )}
                    <TableHead className="py-3 text-xs text-muted-foreground">{t('users.colContact')}</TableHead>
                    <TableHead className="py-3 text-xs text-muted-foreground">{t('users.status.label')}</TableHead>
                    <TableHead className="py-3 text-xs text-muted-foreground">{t('users.lastLogin')}</TableHead>
                    <TableHead className="py-3 text-xs text-muted-foreground">{t('users.incidents')}</TableHead>
                    <TableHead className="py-3 text-xs text-muted-foreground text-right">{t('users.colActions')}</TableHead>
                  </TableRow>
                </TableHeader>
                <TableBody>
                  {filteredUsers.map((user) => (
                    <TableRow key={user.id} className="border-border hover:bg-muted/50">
                      <TableCell className="py-3">
                        <div className="flex items-center gap-3">
                          <Avatar className="h-9 w-9 bg-gradient-to-br from-blue-500 to-blue-600">
                            <AvatarFallback className="bg-transparent text-sm text-white">
                              {getInitials(user.name)}
                            </AvatarFallback>
                          </Avatar>
                          <div>
                            <p className="text-sm font-medium text-foreground">{user.name}</p>
                            <p className="max-w-[180px] truncate text-xs text-muted-foreground">{user.email}</p>
                          </div>
                        </div>
                      </TableCell>
                      <TableCell className="py-3">
                        <Badge className={`${getRoleBadgeStyle(user.role)} text-xs`}>
                          {getRoleIcon(user.role)}
                          <span className="ml-1">{localizedRole(user.role)}</span>
                        </Badge>
                      </TableCell>
                      {isAdmin && (
                        <TableCell className="py-3 text-xs text-muted-foreground">
                          {user.manager_name || '—'}
                        </TableCell>
                      )}
                      <TableCell className="py-3 text-xs text-muted-foreground">
                        <div className="flex items-center gap-2">
                          <Phone className="h-3 w-3" />
                          <span className="max-w-[120px] truncate">{user.phone}</span>
                        </div>
                      </TableCell>
                      <TableCell className="py-3">
                        <Badge
                          className={
                            user.status === 'active'
                              ? 'bg-green-100 text-green-800 border-green-200 dark:bg-green-500/20 dark:text-green-400 dark:border-green-500/30 text-xs'
                              : 'bg-gray-100 text-gray-800 border-gray-200 dark:bg-gray-500/20 dark:text-gray-400 dark:border-gray-500/30 text-xs'
                          }
                        >
                          {t(`users.status.${user.status}`) || user.status}
                        </Badge>
                      </TableCell>
                      <TableCell className="py-3 text-xs text-muted-foreground">{user.lastLogin}</TableCell>
                      <TableCell className="py-3 text-sm font-medium text-foreground">{user.incidents}</TableCell>
                      <TableCell className="py-3 text-right">
                        <div className="flex items-center justify-end gap-1">
                          {canEdit(user) && (
                            <Button
                              size="icon"
                              variant="ghost"
                              className="h-8 w-8 text-blue-600 hover:text-blue-700 dark:text-blue-400 dark:hover:text-blue-300"
                              onClick={() => openEdit(user)}
                              title={t('common.edit')}
                            >
                              <Pencil className="h-4 w-4" />
                            </Button>
                          )}
                          {canDelete(user) && (
                            <Button
                              size="icon"
                              variant="ghost"
                              className="h-8 w-8 text-red-500 hover:text-red-600"
                              onClick={() => setConfirmDelete(user)}
                              title={t('common.delete')}
                            >
                              <Trash2 className="h-4 w-4" />
                            </Button>
                          )}
                        </div>
                      </TableCell>
                    </TableRow>
                  ))}
                </TableBody>
              </Table>
            </ScrollArea>
          )}
        </CardContent>
      </Card>

      <Dialog open={Boolean(editUser)} onOpenChange={(open) => !open && setEditUser(null)}>
        <DialogContent className="max-w-[95vw] rounded-lg border-border bg-card text-foreground">
          <DialogHeader>
            <DialogTitle className="text-lg">{t('users.editUser')}</DialogTitle>
            <DialogDescription className="text-sm text-muted-foreground">
              {t('users.editUserHint')}
            </DialogDescription>
          </DialogHeader>
          <div className="mt-4 space-y-3">
            <div className="space-y-1.5">
              <Label className="text-sm text-foreground">{t('common.fullName')}</Label>
              <Input
                value={editForm.name}
                onChange={(event) => setEditForm((f) => ({ ...f, name: event.target.value }))}
                className="h-9 border-border bg-background text-sm text-foreground"
              />
            </div>
            <div className="space-y-1.5">
              <Label className="text-sm text-foreground">{t('common.email')}</Label>
              <Input
                type="email"
                value={editForm.email}
                onChange={(event) => setEditForm((f) => ({ ...f, email: event.target.value }))}
                className="h-9 border-border bg-background text-sm text-foreground"
              />
            </div>
            <div className="space-y-1.5">
              <Label className="text-sm text-foreground">{t('common.phone')}</Label>
              <Input
                value={editForm.phone}
                onChange={(event) => setEditForm((f) => ({ ...f, phone: event.target.value }))}
                className="h-9 border-border bg-background text-sm text-foreground"
              />
            </div>
            {isAdmin && (
              <>
                <div className="space-y-1.5">
                  <Label className="text-sm text-foreground">{t('users.role')}</Label>
                  <Select
                    value={editForm.role}
                    onValueChange={(value) =>
                      setEditForm((f) => ({
                        ...f,
                        role: value,
                        manager_user_id: value === 'security' ? f.manager_user_id : '',
                      }))
                    }
                  >
                    <SelectTrigger className="h-9 border-border bg-background text-sm text-foreground">
                      <SelectValue />
                    </SelectTrigger>
                    <SelectContent className="border-border bg-card text-foreground">
                      {ROLE_VALUES.map((value) => (
                        <SelectItem key={value} value={value}>
                          {localizedRole(value)}
                        </SelectItem>
                      ))}
                    </SelectContent>
                  </Select>
                </div>
                <div className="space-y-1.5">
                  <Label className="text-sm text-foreground">{t('users.status.label')}</Label>
                  <Select
                    value={editForm.status}
                    onValueChange={(value) => setEditForm((f) => ({ ...f, status: value }))}
                  >
                    <SelectTrigger className="h-9 border-border bg-background text-sm text-foreground">
                      <SelectValue />
                    </SelectTrigger>
                    <SelectContent className="border-border bg-card text-foreground">
                      {STATUS_VALUES.map((value) => (
                        <SelectItem key={value} value={value}>
                          {t(`users.status.${value}`) || value}
                        </SelectItem>
                      ))}
                    </SelectContent>
                  </Select>
                </div>
                {editForm.role === 'security' && (
                  <div className="space-y-1.5">
                    <Label className="text-sm text-foreground">{t('users.manager')}</Label>
                    <Select
                      value={editForm.manager_user_id || 'none'}
                      onValueChange={(value) =>
                        setEditForm((f) => ({ ...f, manager_user_id: value === 'none' ? '' : value }))
                      }
                    >
                      <SelectTrigger className="h-9 border-border bg-background text-sm text-foreground">
                        <SelectValue placeholder={t('users.selectManager')} />
                      </SelectTrigger>
                      <SelectContent className="border-border bg-card text-foreground">
                        <SelectItem value="none">{t('users.noManager')}</SelectItem>
                        {eligibleManagersForCreate.map((manager) => (
                          <SelectItem key={manager.id} value={manager.id}>
                            {manager.name} · {localizedRole(manager.role)}
                          </SelectItem>
                        ))}
                      </SelectContent>
                    </Select>
                  </div>
                )}
              </>
            )}
            <div className="space-y-1.5">
              <Label className="text-sm text-foreground">{t('users.newPassword')}</Label>
              <Input
                type="password"
                placeholder={t('users.newPasswordHint')}
                value={editForm.password}
                onChange={(event) => setEditForm((f) => ({ ...f, password: event.target.value }))}
                className="h-9 border-border bg-background text-sm text-foreground"
              />
            </div>
            <Button
              onClick={handleSaveEdit}
              className="h-9 w-full bg-blue-600 text-white hover:bg-blue-700"
            >
              {t('common.save')}
            </Button>
          </div>
        </DialogContent>
      </Dialog>

      <Dialog open={Boolean(confirmDelete)} onOpenChange={(open) => !open && setConfirmDelete(null)}>
        <DialogContent className="max-w-[95vw] rounded-lg border-border bg-card text-foreground">
          <DialogHeader>
            <DialogTitle className="text-lg">{t('users.deleteUser')}</DialogTitle>
            <DialogDescription className="text-sm text-muted-foreground">
              {t('users.deleteConfirm', { name: confirmDelete?.name || '' })}
            </DialogDescription>
          </DialogHeader>
          <div className="mt-4 flex gap-2">
            <Button variant="outline" className="flex-1" onClick={() => setConfirmDelete(null)}>
              {t('common.cancel')}
            </Button>
            <Button variant="destructive" className="flex-1" onClick={handleDelete}>
              {t('common.delete')}
            </Button>
          </div>
        </DialogContent>
      </Dialog>
    </div>
  );
}
