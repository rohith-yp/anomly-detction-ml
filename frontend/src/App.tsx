import { useState, useEffect, lazy, Suspense } from "react";
import { BrowserRouter, Routes, Route, Navigate } from "react-router-dom";
import { LoginScreen } from "./components/LoginScreen";
import { Toaster } from "./components/ui/sonner";
import { ThemeProvider } from "./components/ThemeProvider";
import { VigilRealtimeProvider } from "./providers/VigilRealtimeProvider";
import { I18nProvider } from "./i18n/I18nProvider";
import { AppErrorBoundary } from "./components/AppErrorBoundary";
import { apiUrl, SESSION_EXPIRED_EVENT } from "./utils/api";
import { toast } from "sonner";

// LandingPage is only rendered on the public marketing route. Lazy-loading
// it keeps the SecurityApp bundle leaner — the auth flow doesn't need any
// of the marketing components on first paint.
const LandingPage = lazy(() =>
  import("./components/landing/LandingPage").then((mod) => ({ default: mod.LandingPage })),
);

// The operator shell (and its heavy view tree: charts, hls.js, pdf/export libs)
// is the bulk of the bundle. Lazy-load it so the login screen and first paint
// stay small; it only loads once a user is authenticated.
const ModernSecurityLayout = lazy(() =>
  import("./components/ModernSecurityLayout").then((mod) => ({ default: mod.ModernSecurityLayout })),
);

function RouteFallback() {
  return (
    <div className="min-h-screen flex items-center justify-center bg-slate-950 text-slate-100">
      <div className="text-center">
        <h1 className="text-xl font-semibold">Loading…</h1>
      </div>
    </div>
  );
}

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
          savedRole === 'admin' &&
          persistedSession?.authenticated === true &&
          savedBootId &&
          bootId &&
          savedBootId === bootId
        ) {
          setCurrentRole('admin');
          setUserName(savedName || 'Admin User');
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

  // Centralised token-expired handling: when any API call returns 401 with a
  // token present, apiFetch dispatches SESSION_EXPIRED_EVENT and we hard-log
  // the user out here with a clear toast. Saves every component from having
  // to detect token expiry individually.
  useEffect(() => {
    if (!isAuthenticated) return;
    const onSessionExpired = () => {
      toast.error('Session expired — please sign in again.');
      handleLogout();
    };
    window.addEventListener(SESSION_EXPIRED_EVENT, onSessionExpired);
    return () => window.removeEventListener(SESSION_EXPIRED_EVENT, onSessionExpired);
    // handleLogout is stable enough for this purpose — only state setters
    // and a localStorage clear; intentionally omitted from deps.
    // eslint-disable-next-line react-hooks/exhaustive-deps
  }, [isAuthenticated]);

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
        <Suspense fallback={<RouteFallback />}>
          <ModernSecurityLayout
            role={currentRole}
            onLogout={handleLogout}
            onNavigate={setCurrentView}
            currentView={currentView}
            userName={userName}
            userId={userId}
          />
        </Suspense>
      </VigilRealtimeProvider>
      <Toaster position="top-right" className="mt-16" closeButton />
    </>
  );
}

export default function App() {
  return (
    <AppErrorBoundary>
      <ThemeProvider>
        <I18nProvider>
          <BrowserRouter>
            <Suspense fallback={<RouteFallback />}>
              <Routes>
                <Route path="/" element={<LandingPage />} />
                <Route path="/landing" element={<LandingPage />} />
                <Route path="/app" element={<SecurityApp />} />
                {/* Fallback */}
                <Route path="*" element={<Navigate to="/app" replace />} />
              </Routes>
            </Suspense>
          </BrowserRouter>
        </I18nProvider>
      </ThemeProvider>
    </AppErrorBoundary>
  );
}
