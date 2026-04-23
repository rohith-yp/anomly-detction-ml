import { useState, useEffect } from "react";
import { BrowserRouter, Routes, Route, Navigate } from "react-router-dom";
import { LoginScreen } from "./components/LoginScreen";
import { ModernSecurityLayout } from "./components/ModernSecurityLayout";
import { Toaster } from "./components/ui/sonner";
import { ThemeProvider } from "./components/ThemeProvider";
import { LandingPage } from "./components/landing/LandingPage";
import { VigilRealtimeProvider } from "./providers/VigilRealtimeProvider";
import { apiUrl } from "./utils/api";

type UserRole = "admin" | "officer" | "security" | null;
type PersistedSession = {
  authenticated?: boolean;
  role?: UserRole;
  userName?: string;
  userId?: string;
  bootId?: string;
};

function readPersistedSession(): PersistedSession | null {
  try {
    const raw = localStorage.getItem('vigil-session');
    if (!raw) {
      return null;
    }
    const parsed = JSON.parse(raw) as PersistedSession;
    return parsed && typeof parsed === 'object' ? parsed : null;
  } catch {
    return null;
  }
}

function clearPersistedAuth() {
  try {
    localStorage.removeItem('vigil-session');
    localStorage.removeItem('authToken');
    localStorage.removeItem('userRole');
    localStorage.removeItem('userName');
    localStorage.removeItem('userId');
  } catch {
    // localStorage may be unavailable.
  }
}

function SecurityApp() {
  const [currentRole, setCurrentRole] = useState<UserRole>(null);
  const [isAuthenticated, setIsAuthenticated] = useState(false);
  const [currentView, setCurrentView] = useState('live');
  const [userName, setUserName] = useState('');
  const [userId, setUserId] = useState('');
  const [sessionBootId, setSessionBootId] = useState('');
  const [authReady, setAuthReady] = useState(false);

  useEffect(() => {
    let cancelled = false;

    const bootstrapAuth = async () => {
      try {
        const response = await fetch(apiUrl('/api/health'));
        if (!response.ok) {
          throw new Error(`Health check failed with HTTP ${response.status}`);
        }

        const payload = await response.json();
        if (cancelled) {
          return;
        }

        const bootId = typeof payload?.boot_id === 'string' ? payload.boot_id : '';
        setSessionBootId(bootId);

        const token = localStorage.getItem('authToken');
        const persistedSession = readPersistedSession();
        const savedRole = (persistedSession?.role || localStorage.getItem('userRole')) as UserRole | null;
        const savedName = persistedSession?.userName || localStorage.getItem('userName');
        const savedUserId = persistedSession?.userId || localStorage.getItem('userId');
        const savedBootId = persistedSession?.bootId || '';

        if (
          token &&
          savedRole &&
          persistedSession?.authenticated === true &&
          savedBootId &&
          bootId &&
          savedBootId === bootId
        ) {
          setCurrentRole(savedRole);
          setUserName(savedName || 'Team Member');
          setUserId(savedUserId || '');
          setIsAuthenticated(true);
        } else {
          clearPersistedAuth();
        }
      } catch {
        if (!cancelled) {
          clearPersistedAuth();
        }
      } finally {
        if (!cancelled) {
          setAuthReady(true);
        }
      }
    };

    void bootstrapAuth();

    return () => {
      cancelled = true;
    };
  }, []);

  const persistSession = (role: UserRole, name: string, id: string, bootId: string) => {
    try {
      localStorage.setItem('vigil-session', JSON.stringify({ authenticated: true, role, userName: name, userId: id, bootId }));
    } catch {
      // localStorage may be unavailable in private mode.
    }
  };

  const clearSession = () => {
    clearPersistedAuth();
  };

  const handleLogin = (role: UserRole, signedInName?: string, signedInUserId?: string) => {
    const name = signedInName
      ? signedInName
      : role === 'admin'
      ? 'Admin User'
      : role === 'officer'
      ? 'Officer User'
      : 'Security User';

    setCurrentRole(role);
    setIsAuthenticated(true);
    setCurrentView('live');
    setUserName(name);
    setUserId(signedInUserId || '');
    persistSession(role, name, signedInUserId || '', sessionBootId);
  };

  const handleLogout = () => {
    setCurrentRole(null);
    setIsAuthenticated(false);
    setCurrentView('live');
    setUserName('');
    setUserId('');
    clearSession();
  };

  if (!authReady) {
    return (
      <>
        <div className="min-h-screen flex items-center justify-center bg-slate-950 text-slate-100">
          <div className="text-center">
            <h1 className="text-xl font-semibold">Starting VIGIL...</h1>
            <p className="mt-2 text-sm text-slate-400">Checking session state</p>
          </div>
        </div>
        <Toaster position="top-right" closeButton />
      </>
    );
  }

  if (!isAuthenticated || !currentRole) {
    return (
      <>
        <LoginScreen onLogin={handleLogin} />
        <Toaster position="top-right" closeButton />
      </>
    );
  }

  return (
    <>
      <VigilRealtimeProvider>
        <ModernSecurityLayout
          role={currentRole}
          onLogout={handleLogout}
          onNavigate={setCurrentView}
          currentView={currentView}
          userName={userName}
          userId={userId}
        />
      </VigilRealtimeProvider>
      <Toaster position="top-right" className="mt-16" closeButton />
    </>
  );
}

export default function App() {
  return (
    <ThemeProvider>
      <BrowserRouter>
        <Routes>
          <Route path="/" element={<LandingPage />} />
          <Route path="/landing" element={<LandingPage />} />
          <Route path="/app" element={<SecurityApp />} />
          {/* Fallback */}
          <Route path="*" element={<Navigate to="/app" replace />} />
        </Routes>
      </BrowserRouter>
    </ThemeProvider>
  );
}
