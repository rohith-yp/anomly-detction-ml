import { useState } from 'react';
import { DashboardLayout } from './DashboardLayout';
import { DashboardHome } from './DashboardHome';
import { IncidentCenter } from './IncidentCenter';
import { MapView } from './MapView';
import { AnalyticsView } from './AnalyticsView';
import { CameraManagement } from './CameraManagement';
// ...existing code...
import { UserManagement } from './UserManagement';
import { SystemHealthView } from './SystemHealthView';
import {
  LayoutDashboard,
  AlertCircle,
  Map,
  BarChart3,
  Camera,
  Bell,
  Users,
  Activity,
} from 'lucide-react';

interface AdminDashboardProps {
  onLogout: () => void;
}

export function AdminDashboard({ onLogout }: AdminDashboardProps) {
  const [activeView, setActiveView] = useState('dashboard');

  const navigationItems = [
    { id: 'dashboard', label: 'Live Control', icon: LayoutDashboard },
    { id: 'incidents', label: 'Incidents', icon: AlertCircle },
    { id: 'map', label: 'Map View', icon: Map },
    { id: 'analytics', label: 'Analytics', icon: BarChart3 },
    { id: 'cameras', label: 'Cameras', icon: Camera },
    { id: 'users', label: 'Users', icon: Users },
    { id: 'system-health', label: 'System Health', icon: Activity },
    { id: 'notifications', label: 'Notifications', icon: Bell },
  ];

  const renderContent = () => {
    switch (activeView) {
      case 'dashboard':
        return <DashboardHome role="admin" />;
      case 'incidents':
        return <IncidentCenter />;
      case 'map':
        return <MapView />;
      case 'analytics':
        return <AnalyticsView />;
      case 'cameras':
        return <CameraManagement />;
      case 'users':
        return <UserManagement />;
      case 'system-health':
        return <SystemHealthView />;
      // Notifications tab merged into incidents
      default:
        return <DashboardHome role="admin" />;
    }
  };

  return (
    <DashboardLayout
      role="Admin"
      navigationItems={navigationItems}
      activeView={activeView}
      onNavigate={setActiveView}
      onLogout={onLogout}
    >
      {renderContent()}
    </DashboardLayout>
  );
}