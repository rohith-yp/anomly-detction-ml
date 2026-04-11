import { useState } from "react";
import { LoginScreen } from "./components/LoginScreen";
import { ModernSecurityLayout } from "./components/ModernSecurityLayout";
import { Toaster } from "./components/ui/sonner";
import { ThemeProvider } from "./components/ThemeProvider";

type UserRole = "admin" | "officer" | "security-authority" | null;

export default function App() {
  const [currentRole, setCurrentRole] = useState<UserRole>(null);
  const [isAuthenticated, setIsAuthenticated] = useState(false);
  const [currentView, setCurrentView] = useState('live');
  const [userName, setUserName] = useState('');

  const handleLogin = (role: UserRole, signedInName?: string) => {
    // Map old role names to new ones
    if (role === 'security') {
      setCurrentRole('security-authority');
    } else {
      setCurrentRole(role);
    }
    setIsAuthenticated(true);
    setCurrentView('live');
    
    // Set user name from the authenticated account when available.
    if (signedInName) setUserName(signedInName);
    else if (role === 'admin') setUserName('Admin User');
    else if (role === 'officer') setUserName('Officer User');
    else setUserName('Security User');
  };

  const handleLogout = () => {
    setCurrentRole(null);
    setIsAuthenticated(false);
    setCurrentView('live');
    setUserName('');
  };

  return (
    <ThemeProvider>
      {!isAuthenticated || !currentRole ? (
        <>
          <LoginScreen onLogin={handleLogin} />
          <Toaster />
        </>
      ) : (
        <>
          <ModernSecurityLayout
            role={currentRole}
            onLogout={handleLogout}
            onNavigate={setCurrentView}
            currentView={currentView}
            userName={userName}
          />
          <Toaster />
        </>
      )}
    </ThemeProvider>
  );
}
