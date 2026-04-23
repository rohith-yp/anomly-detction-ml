import { useEffect, useMemo, useState } from 'react';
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

type UserData = {
  id: number | string;
  name: string;
  email: string;
  role: string;
  status: string;
  lastLogin: string;
  phone: string;
  incidents: number;
};

export function UserManagement() {
  const [searchQuery, setSearchQuery] = useState('');
  const [roleFilter, setRoleFilter] = useState('all');
  const [isMobileView, setIsMobileView] = useState(false);
  const [users, setUsers] = useState<UserData[]>([]);
  const [newName, setNewName] = useState('');
  const [newEmail, setNewEmail] = useState('');
  const [newPhone, setNewPhone] = useState('');
  const [newRole, setNewRole] = useState('officer');
  const [newPassword, setNewPassword] = useState('');
  const [isAddOpen, setIsAddOpen] = useState(false);

  useEffect(() => {
    const checkMobile = () => {
      setIsMobileView(window.innerWidth < 768);
    };

    checkMobile();
    window.addEventListener('resize', checkMobile);
    return () => window.removeEventListener('resize', checkMobile);
  }, []);

  const fetchUsers = async () => {
    try {
      const res = await apiFetch('/api/users');
      if (!res.ok) {
        throw new Error('Failed to load users');
      }
      setUsers(await res.json());
    } catch {
      toast.error('Failed to load users');
    }
  };

  useEffect(() => {
    void fetchUsers();
  }, []);

  const handleAddUser = async () => {
    if (!newName || !newEmail || !newPassword) {
      toast.error('Please fill required fields');
      return;
    }

    try {
      const res = await apiFetch('/api/users', {
        method: 'POST',
        headers: buildAuthHeaders({ 'Content-Type': 'application/json' }),
        body: JSON.stringify({
          name: newName,
          email: newEmail,
          phone: newPhone,
          role: newRole,
          password: newPassword,
        }),
      });

      if (!res.ok) {
        const data = await res.json().catch(() => ({}));
        toast.error(typeof data?.error === 'string' ? data.error : 'Failed to add user');
        return;
      }

      toast.success('User added successfully.');
      setIsAddOpen(false);
      setNewName('');
      setNewEmail('');
      setNewPhone('');
      setNewPassword('');
      setNewRole('officer');
      await fetchUsers();
    } catch {
      toast.error('Network error');
    }
  };

  const filteredUsers = useMemo(
    () =>
      users.filter((user) => {
        if (roleFilter !== 'all' && user.role !== roleFilter) return false;
        if (!searchQuery) return true;

        const normalizedQuery = searchQuery.toLowerCase();
        return user.name.toLowerCase().includes(normalizedQuery)
          || user.email.toLowerCase().includes(normalizedQuery);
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
                  <span className="ml-1 hidden sm:inline">{user.role}</span>
                  <span className="ml-1 sm:hidden">{user.role.charAt(0)}</span>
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
                  {user.status}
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
                <SheetTitle>User Details</SheetTitle>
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
                    <Label className="text-xs text-muted-foreground">Role</Label>
                    <Badge className={`${getRoleBadgeStyle(user.role)} mt-1`}>
                      {getRoleIcon(user.role)}
                      <span className="ml-1">{user.role}</span>
                    </Badge>
                  </div>
                  <div>
                    <Label className="text-xs text-muted-foreground">Status</Label>
                    <Badge
                      className={`mt-1 ${
                        user.status === 'active'
                          ? 'bg-green-100 text-green-800 border-green-200 dark:bg-green-500/20 dark:text-green-400 dark:border-green-500/30'
                          : 'bg-gray-100 text-gray-800 border-gray-200 dark:bg-gray-500/20 dark:text-gray-400 dark:border-gray-500/30'
                      }`}
                    >
                      {user.status}
                    </Badge>
                  </div>
                </div>

                <div className="space-y-2">
                  <Label className="text-xs text-muted-foreground">Phone</Label>
                  <p className="text-sm">{user.phone}</p>
                </div>

                <div className="space-y-2">
                  <Label className="text-xs text-muted-foreground">Last Login</Label>
                  <p className="text-sm">{user.lastLogin}</p>
                </div>

                <div className="space-y-2">
                  <Label className="text-xs text-muted-foreground">Incidents Handled</Label>
                  <p className="text-sm font-semibold">{user.incidents}</p>
                </div>

                <div className="pt-4 text-sm text-muted-foreground">
                  User maintenance is limited to admin-created accounts in v1.
                </div>
              </div>
            </SheetContent>
          </Sheet>
        </div>

        <div className="mt-3 flex items-center justify-between border-t pt-3">
          <div className="text-xs text-muted-foreground">
            Last login: {user.lastLogin}
          </div>
          <span className="text-xs text-muted-foreground">
            Incidents: <span className="font-semibold">{user.incidents}</span>
          </span>
        </div>
      </CardContent>
    </Card>
  );

  return (
    <div className="space-y-4 md:space-y-6">
      <div className="flex flex-col gap-4">
        <div className="flex items-center justify-between">
          <div>
            <h2 className="text-xl font-bold text-foreground md:text-2xl">User Management</h2>
            <p className="text-xs text-muted-foreground md:text-sm">
              {filteredUsers.length} users | Manage system access
            </p>
          </div>
          <Dialog open={isAddOpen} onOpenChange={setIsAddOpen}>
            <DialogTrigger asChild>
              <Button size="sm" className="bg-blue-600 text-white hover:bg-blue-700">
                <Plus className="w-4 h-4" />
                <span className="ml-2 hidden sm:inline">Add User</span>
              </Button>
            </DialogTrigger>
            <DialogContent className="max-w-[95vw] rounded-lg border-border bg-card text-foreground">
              <DialogHeader>
                <DialogTitle className="text-lg">Add New User</DialogTitle>
                <DialogDescription className="text-sm text-muted-foreground">
                  Create a new user account with an explicit initial password.
                </DialogDescription>
              </DialogHeader>
              <div className="mt-4 space-y-3">
                <div className="space-y-1.5">
                  <Label className="text-sm text-foreground">Full Name</Label>
                  <Input
                    placeholder="Full name"
                    value={newName}
                    onChange={(event) => setNewName(event.target.value)}
                    className="h-9 border-border bg-background text-sm text-foreground"
                  />
                </div>
                <div className="space-y-1.5">
                  <Label className="text-sm text-foreground">Email</Label>
                  <Input
                    type="email"
                    placeholder="user@vigil.com"
                    value={newEmail}
                    onChange={(event) => setNewEmail(event.target.value)}
                    className="h-9 border-border bg-background text-sm text-foreground"
                  />
                </div>
                <div className="space-y-1.5">
                  <Label className="text-sm text-foreground">Phone</Label>
                  <Input
                    type="tel"
                    placeholder="Phone number"
                    value={newPhone}
                    onChange={(event) => setNewPhone(event.target.value)}
                    className="h-9 border-border bg-background text-sm text-foreground"
                  />
                </div>
                <div className="space-y-1.5">
                  <Label className="text-sm text-foreground">Role</Label>
                  <Select value={newRole} onValueChange={setNewRole}>
                    <SelectTrigger className="h-9 border-border bg-background text-sm text-foreground">
                      <SelectValue placeholder="Select role" />
                    </SelectTrigger>
                    <SelectContent className="border-border bg-card text-foreground">
                      <SelectItem value="admin">Admin</SelectItem>
                      <SelectItem value="officer">Officer</SelectItem>
                      <SelectItem value="security">Security</SelectItem>
                    </SelectContent>
                  </Select>
                </div>
                <div className="space-y-1.5">
                  <Label className="text-sm text-foreground">Initial Password</Label>
                  <Input
                    type="password"
                    placeholder="Set an initial password"
                    value={newPassword}
                    onChange={(event) => setNewPassword(event.target.value)}
                    className="h-9 border-border bg-background text-sm text-foreground"
                  />
                  <p className="text-xs text-muted-foreground">
                    Use a non-default password. Customer-style profiles require a strong password.
                  </p>
                </div>
                <Button onClick={handleAddUser} className="h-9 w-full bg-blue-600 text-white hover:bg-blue-700">
                  Create User
                </Button>
              </div>
            </DialogContent>
          </Dialog>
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
                  <div className="text-xs text-muted-foreground">Total Users</div>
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
                  <div className="text-lg font-semibold text-foreground">{users.filter((user) => user.status === 'active').length}</div>
                  <div className="text-xs text-muted-foreground">Active</div>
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
                  <div className="text-lg font-semibold text-foreground">{users.filter((user) => user.role === 'Officer').length}</div>
                  <div className="text-xs text-muted-foreground">Officers</div>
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
                  <div className="text-lg font-semibold text-foreground">{users.filter((user) => user.role === 'Security').length}</div>
                  <div className="text-xs text-muted-foreground">Security</div>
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
                placeholder="Search users..."
                value={searchQuery}
                onChange={(event) => setSearchQuery(event.target.value)}
                className="h-9 border-border bg-background pl-10 text-sm text-foreground placeholder:text-muted-foreground"
              />
            </div>
            <Select value={roleFilter} onValueChange={setRoleFilter}>
              <SelectTrigger className="h-9 border-border bg-background text-sm text-foreground">
                <SelectValue placeholder="All Roles" />
              </SelectTrigger>
              <SelectContent className="border-border bg-card text-foreground">
                <SelectItem value="all">All Roles</SelectItem>
                <SelectItem value="Admin">Admin</SelectItem>
                <SelectItem value="Officer">Officer</SelectItem>
                <SelectItem value="Security">Security</SelectItem>
              </SelectContent>
            </Select>
          </div>
        </CardContent>
      </Card>

      <Card className="border-border bg-card/80 backdrop-blur">
        <CardHeader className="p-4 pb-2">
          <CardTitle className="flex items-center gap-2 text-lg text-card-foreground">
            <Users className="h-5 w-5 text-blue-600 dark:text-blue-400" />
            User List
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
                    <TableHead className="py-3 text-xs text-muted-foreground">User</TableHead>
                    <TableHead className="py-3 text-xs text-muted-foreground">Role</TableHead>
                    <TableHead className="py-3 text-xs text-muted-foreground">Contact</TableHead>
                    <TableHead className="py-3 text-xs text-muted-foreground">Status</TableHead>
                    <TableHead className="py-3 text-xs text-muted-foreground">Last Login</TableHead>
                    <TableHead className="py-3 text-xs text-muted-foreground">Incidents</TableHead>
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
                          <span className="ml-1">{user.role}</span>
                        </Badge>
                      </TableCell>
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
                          {user.status}
                        </Badge>
                      </TableCell>
                      <TableCell className="py-3 text-xs text-muted-foreground">{user.lastLogin}</TableCell>
                      <TableCell className="py-3 text-sm font-medium text-foreground">{user.incidents}</TableCell>
                    </TableRow>
                  ))}
                </TableBody>
              </Table>
            </ScrollArea>
          )}
        </CardContent>
      </Card>
    </div>
  );
}
