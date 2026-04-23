import { useEffect, useState } from 'react';
import { Button } from './ui/button';
import { Input } from './ui/input';
import { Label } from './ui/label';
import { Card, CardContent, CardDescription, CardHeader, CardTitle } from './ui/card';
import { Tabs, TabsContent, TabsList, TabsTrigger } from './ui/tabs';
import { Shield, Eye, Lock } from 'lucide-react';
import { toast } from 'sonner';
import { VigilLogo } from './VigilLogo';
import { ThemeToggle } from './ThemeToggle';
import { useTheme } from './ThemeProvider';
import { AnimatedBackgroundBeams } from './AnimatedBackgroundBeams';
import { apiUrl } from '@/utils/api';

type UserRole = 'admin' | 'officer' | 'security';

interface LoginScreenProps {
  onLogin: (role: UserRole, userName?: string, userId?: string) => void;
}

interface LoginRuntimeConfig {
  runtimeMode: 'demo_local' | 'customer_local' | 'pi_lite';
  selfRegisterEnabled: boolean;
}

export function LoginScreen({ onLogin }: LoginScreenProps) {
  const [roleTab, setRoleTab] = useState<UserRole>('officer');
  const [email, setEmail] = useState('');
  const [password, setPassword] = useState('');
  const { theme } = useTheme();
  const [modal, setModal] = useState<null | 'about' | 'help' | 'more'>(null);
  
  const [isSignUpToggle, setIsSignUpToggle] = useState(false);
  const [signupName, setSignupName] = useState('');
  const [signupPhone, setSignupPhone] = useState('');
  const [signupConfirmPassword, setSignupConfirmPassword] = useState('');
  const [runtimeConfig, setRuntimeConfig] = useState<LoginRuntimeConfig>({
    runtimeMode: 'customer_local',
    selfRegisterEnabled: false,
  });

  useEffect(() => {
    let cancelled = false;

    const loadRuntimeConfig = async () => {
      try {
        const response = await fetch(apiUrl('/api/health'));
        if (!response.ok) {
          return;
        }
        const payload = await response.json();
        if (cancelled) {
          return;
        }

        const rawRuntimeMode = payload?.runtime_mode;
        const runtimeMode: LoginRuntimeConfig['runtimeMode'] =
          rawRuntimeMode === 'demo_local' || rawRuntimeMode === 'pi_lite'
            ? rawRuntimeMode
            : 'customer_local';
        const selfRegisterEnabled = Boolean(payload?.auth?.self_register_enabled);
        setRuntimeConfig({
          runtimeMode,
          selfRegisterEnabled,
        });
        if (!selfRegisterEnabled) {
          setIsSignUpToggle(false);
        }
      } catch {
        // Keep conservative defaults when runtime config cannot be fetched.
      }
    };

    void loadRuntimeConfig();

    return () => {
      cancelled = true;
    };
  }, []);

  const canSelfRegister = runtimeConfig.selfRegisterEnabled;
  const isDemoMode = runtimeConfig.runtimeMode === 'demo_local';
  const modeLabel = runtimeConfig.runtimeMode;

  const handleTabChange = (role: string) => {
    const nextRole = role as UserRole;
    setRoleTab(nextRole);
    setPassword('');
    setSignupConfirmPassword('');
  };

  const handleLogin = async (role: UserRole) => {
    if (!email || !password) {
      toast.error('Please enter email and password');
      return;
    }
    try {
      const response = await fetch(apiUrl('/auth/login'), {
        method: 'POST',
        headers: { 'Content-Type': 'application/json' },
        body: JSON.stringify({ email, password, role })
      });
      const data = await response.json();
      if (response.ok && data.token) {
        localStorage.setItem('authToken', data.token);
        localStorage.setItem('userRole', data.role || role);
        if (data.user) {
          localStorage.setItem('userName', data.user);
        }
        if (data.user_id) {
          localStorage.setItem('userId', data.user_id);
        }
        toast.success(`Logged in as ${data.role || role}`);
        onLogin(data.role || role, data.user || undefined, data.user_id || undefined);
      } else {
        toast.error(data.message || 'Login failed');
      }
    } catch (error) {
      toast.error((error as Error).message || 'Login failed');
    }
  };

  const handleSignup = async (role: UserRole) => {
    if (role === 'admin') return;
    if (!canSelfRegister) {
      toast.error('Public sign up is disabled in this runtime mode.');
      setIsSignUpToggle(false);
      return;
    }
    const normalizedEmail = email.trim().toLowerCase();
    const normalizedPassword = password.trim();
    const normalizedConfirmPassword = signupConfirmPassword.trim();
    const normalizedName = signupName.trim();

    if (!normalizedEmail || !normalizedPassword || !normalizedConfirmPassword || !normalizedName) {
      toast.error('Please enter name, email and password');
      return;
    }

    if (normalizedPassword.length < 6) {
      toast.error('Password must be at least 6 characters');
      return;
    }

    if (normalizedPassword !== normalizedConfirmPassword) {
      toast.error('Passwords do not match');
      return;
    }

    try {
      const response = await fetch(apiUrl('/auth/register'), {
        method: 'POST',
        headers: { 'Content-Type': 'application/json' },
        body: JSON.stringify({ email: normalizedEmail, password: normalizedPassword, role, name: normalizedName, phone: signupPhone.trim() })
      });
      const data = await response.json();
      if (response.ok) {
        const loginResponse = await fetch(apiUrl('/auth/login'), {
          method: 'POST',
          headers: { 'Content-Type': 'application/json' },
          body: JSON.stringify({ email: normalizedEmail, password: normalizedPassword, role })
        });
        const loginData = await loginResponse.json();
        if (loginResponse.ok && loginData.token) {
          localStorage.setItem('authToken', loginData.token);
          localStorage.setItem('userRole', loginData.role || role);
          if (loginData.user) {
            localStorage.setItem('userName', loginData.user);
          }
          if (loginData.user_id) {
            localStorage.setItem('userId', loginData.user_id);
          }
          toast.success(`Account created and signed in as ${loginData.role || role}`);
          onLogin(loginData.role || role, loginData.user || normalizedName, loginData.user_id || undefined);
          return;
        }

        toast.success('Account created successfully. Please sign in.');
        setIsSignUpToggle(false);
        setPassword('');
        setSignupConfirmPassword('');
      } else {
        toast.error(data.error || 'Signup failed');
      }
    } catch (error) {
      toast.error('Network error during signup');
    }
  };

  return (
    <AnimatedBackgroundBeams mode={theme === 'dark' ? 'dark' : 'light'}>
      <div className="min-h-screen flex items-center justify-center p-4 relative">
        {/* Content Layer */}
        <div className="relative z-10 w-full max-w-md">
          {/* Theme Toggle - Top Right */}
          <div className="fixed top-6 right-6 z-20">
            <ThemeToggle />
            </div>

          {/* Logo and Header */}
          <div className="text-center mb-8">
            <div className="inline-flex items-center justify-center mb-4">
              <VigilLogo width={270} height={90} theme={theme} />
            </div>
            <p className="text-gray-600 dark:text-gray-400">AI-Powered Surveillance System</p>
          </div>

          <Card className="border-gray-200 dark:border-gray-800 bg-white/80 dark:bg-[#13182b]/80 backdrop-blur-xl shadow-2xl">
            <CardHeader>
              <CardTitle className="text-gray-900 dark:text-white text-2xl md:text-3xl font-bold text-center w-full">{isSignUpToggle ? 'Sign Up' : 'Sign In'}</CardTitle>
              <CardDescription className="text-center w-full">
                {isSignUpToggle
                  ? 'Create a new account'
                  : !isDemoMode
                  ? `${modeLabel}: sign in with an existing account.`
                  : 'Choose your role and sign in to continue'}
              </CardDescription>
            </CardHeader>
            <CardContent>
              <Tabs defaultValue="officer" value={roleTab} onValueChange={handleTabChange} className="w-full">
                <TabsList className={`grid w-full ${isSignUpToggle ? 'grid-cols-2' : 'grid-cols-3'} bg-gray-100 dark:bg-[#0a0e1a]`}>
                  <TabsTrigger value="officer" className="data-[state=active]:bg-blue-500 dark:data-[state=active]:bg-cyan-500 data-[state=active]:text-white">
                    Officer
                  </TabsTrigger>
                  <TabsTrigger value="security" className="data-[state=active]:bg-blue-500 dark:data-[state=active]:bg-cyan-500 data-[state=active]:text-white">
                    Security
                  </TabsTrigger>
                  {!isSignUpToggle && (
                    <TabsTrigger value="admin" className="data-[state=active]:bg-blue-500 dark:data-[state=active]:bg-cyan-500 data-[state=active]:text-white">
                      Admin
                    </TabsTrigger>
                  )}
                </TabsList>

                <TabsContent value="admin" className="space-y-4">
                  {isSignUpToggle && roleTab === 'admin' ? (
                    <div className="text-center text-red-500 py-4 font-medium">
                      Admin accounts cannot be created via public sign up. Please contact an existing administrator.
                    </div>
                  ) : (
                    <LoginForm
                      role="admin"
                      isSignUp={isSignUpToggle}
                      name={signupName}
                      phone={signupPhone}
                      onNameChange={setSignupName}
                      onPhoneChange={setSignupPhone}
                      confirmPassword={signupConfirmPassword}
                      onConfirmPasswordChange={setSignupConfirmPassword}
                      icon={<Shield className="w-5 h-5" />}
                      email={email}
                      password={password}
                      onEmailChange={setEmail}
                      onPasswordChange={setPassword}
                      onSubmit={() => isSignUpToggle ? handleSignup('admin') : handleLogin('admin')}
                    />
                  )}
                </TabsContent>
                <TabsContent value="officer" className="space-y-4">
                  <LoginForm
                    role="officer"
                    isSignUp={isSignUpToggle}
                    name={signupName}
                    phone={signupPhone}
                    onNameChange={setSignupName}
                    onPhoneChange={setSignupPhone}
                    confirmPassword={signupConfirmPassword}
                    onConfirmPasswordChange={setSignupConfirmPassword}
                    icon={<Eye className="w-5 h-5" />}
                    email={email}
                    password={password}
                    onEmailChange={setEmail}
                    onPasswordChange={setPassword}
                    onSubmit={() => isSignUpToggle ? handleSignup('officer') : handleLogin('officer')}
                  />
                </TabsContent>
                <TabsContent value="security" className="space-y-4">
                  <LoginForm
                    role="security"
                    isSignUp={isSignUpToggle}
                    name={signupName}
                    phone={signupPhone}
                    onNameChange={setSignupName}
                    onPhoneChange={setSignupPhone}
                    confirmPassword={signupConfirmPassword}
                    onConfirmPasswordChange={setSignupConfirmPassword}
                    icon={<Lock className="w-5 h-5" />}
                    email={email}
                    password={password}
                    onEmailChange={setEmail}
                    onPasswordChange={setPassword}
                    onSubmit={() => isSignUpToggle ? handleSignup('security') : handleLogin('security')}
                  />
                </TabsContent>
              </Tabs>
              {canSelfRegister ? (
                <div className="mt-4 text-center">
                  <button
                    type="button"
                    className="text-sm border-none bg-transparent hover:underline text-blue-500 dark:text-cyan-400 focus:outline-none cursor-pointer p-0"
                    onClick={() => {
                      const newToggleState = !isSignUpToggle;
                      setIsSignUpToggle(newToggleState);
                      setSignupConfirmPassword('');
                      if (newToggleState && roleTab === 'admin') {
                        handleTabChange('officer');
                      }
                    }}
                  >
                    {isSignUpToggle ? 'Already have an account? Sign In' : "Don't have an account? Sign Up"}
                  </button>
                </div>
              ) : (
                <p className="mt-4 text-center text-sm text-gray-600 dark:text-gray-400">
                  Public sign up is disabled in {modeLabel} mode.
                </p>
              )}
            </CardContent>
          </Card>

        {/* About, Help, More Section (Facebook-style small links) */}
        <div className="mt-8 w-full max-w-md mx-auto text-center z-10">
            <div className="flex flex-row justify-center gap-4 text-sm text-gray-500 dark:text-gray-400">
              <button
                className="bg-transparent border-none p-0 m-0 underline hover:text-blue-600 dark:hover:text-cyan-400 cursor-pointer focus:outline-none"
                style={{ fontSize: '15px', fontWeight: 400, background: 'none' }}
                onClick={() => setModal('about')}
                type="button"
              >
                About Vigil
              </button>
              <span className="mx-1">|</span>
              <button
                className="bg-transparent border-none p-0 m-0 underline hover:text-blue-600 dark:hover:text-cyan-400 cursor-pointer focus:outline-none"
                style={{ fontSize: '15px', fontWeight: 400, background: 'none' }}
                onClick={() => setModal('help')}
                type="button"
              >
                Help
              </button>
              <span className="mx-1">|</span>
              <button
                className="bg-transparent border-none p-0 m-0 underline hover:text-blue-600 dark:hover:text-cyan-400 cursor-pointer focus:outline-none"
                style={{ fontSize: '15px', fontWeight: 400, background: 'none' }}
                onClick={() => setModal('more')}
                type="button"
              >
                More
              </button>
            </div>
            {modal && (
              <div className="fixed inset-0 z-50 flex items-center justify-center bg-black/40">
                <div className="bg-white dark:bg-[#18181b] rounded-xl shadow-2xl p-8 max-w-md w-full text-center border border-gray-200 dark:border-gray-800">
                  <h2 className="text-xl font-bold mb-4 text-blue-600 dark:text-cyan-400">
                    {modal === 'about' && 'About Vigil'}
                    {modal === 'help' && 'Help'}
                    {modal === 'more' && 'More'}
                  </h2>
                  <div className="text-gray-700 dark:text-gray-300 mb-6">
                    {modal === 'about' && (
                      <>
                        Vigil is an AI-powered surveillance platform for real-time incident detection and security analytics.<br />
                        Built for modern security teams, Vigil leverages advanced models to detect violence, crashes, and people in live video feeds.
                      </>
                    )}
                    {modal === 'help' && (
                      <>
                        Need assistance? Contact our support team at <a href="mailto:support@vigil.com" className="underline text-blue-500 dark:text-cyan-400">support@vigil.com</a>.<br />
                        For documentation and FAQs, visit the Help Center from the main dashboard after login.
                      </>
                    )}
                    {modal === 'more' && (
                      <>
                        Read our <a href="#" className="underline text-blue-500 dark:text-cyan-400">Privacy Policy</a> and <a href="#" className="underline text-blue-500 dark:text-cyan-400">Terms of Service</a>.<br />
                        Vigil is committed to protecting your data and privacy.
                      </>
                    )}
                  </div>
                  <button
                    className="px-6 py-2 rounded bg-blue-500 hover:bg-blue-600 dark:bg-cyan-500 dark:hover:bg-cyan-600 text-white font-semibold"
                    onClick={() => setModal(null)}
                    type="button"
                  >
                    Close
                  </button>
                </div>
              </div>
            )}
        </div>
      </div>
    </div>
  </AnimatedBackgroundBeams>
  );
}

interface LoginFormProps {
  role: string;
  icon: React.ReactNode;
  email: string;
  password: string;
  confirmPassword?: string;
  isSignUp?: boolean;
  name?: string;
  phone?: string;
  onNameChange?: (value: string) => void;
  onPhoneChange?: (value: string) => void;
  onConfirmPasswordChange?: (value: string) => void;
  onEmailChange: (value: string) => void;
  onPasswordChange: (value: string) => void;
  onSubmit: () => void;
}

function LoginForm({ role, icon, email, password, confirmPassword, isSignUp, name, phone, onNameChange, onPhoneChange, onConfirmPasswordChange, onEmailChange, onPasswordChange, onSubmit }: LoginFormProps) {
  return (
    <form
      onSubmit={(e) => {
        e.preventDefault();
        onSubmit();
      }}
      className="space-y-4"
    >
      <div className="flex items-center gap-2 text-blue-500 dark:text-cyan-400 mb-4">
        {icon}
        <span className="capitalize">{isSignUp ? `Sign up as ${role}` : `Sign in as ${role}`}</span>
      </div>

      {isSignUp && (
        <div className="space-y-2">
          <Label htmlFor={`name-${role}`} className="text-gray-700 dark:text-gray-300">
            Full Name
          </Label>
          <Input
            id={`name-${role}`}
            type="text"
            placeholder="John Doe"
            value={name || ''}
            onChange={(e) => onNameChange?.(e.target.value)}
            className="bg-gray-50 dark:bg-[#0a0e1a] border-gray-300 dark:border-gray-700 text-gray-900 dark:text-white placeholder:text-gray-400 dark:placeholder:text-gray-500"
          />
        </div>
      )}

      <div className="space-y-2">
        <Label htmlFor={`email-${role}`} className="text-gray-700 dark:text-gray-300">
          Email
        </Label>
        <Input
          id={`email-${role}`}
          type="email"
          placeholder="Enter your email"
          value={email}
          onChange={(e) => onEmailChange(e.target.value)}
          className="bg-gray-50 dark:bg-[#0a0e1a] border-gray-300 dark:border-gray-700 text-gray-900 dark:text-white placeholder:text-gray-400 dark:placeholder:text-gray-500"
        />
      </div>

      <div className="space-y-2">
        <Label htmlFor={`password-${role}`} className="text-gray-700 dark:text-gray-300">
          {isSignUp ? 'Create Password' : 'Password'}
        </Label>
        <Input
          id={`password-${role}`}
          type="password"
          placeholder={isSignUp ? 'Create a password (min 6 characters)' : 'Enter your password'}
          value={password}
          onChange={(e) => onPasswordChange(e.target.value)}
          className="bg-gray-50 dark:bg-[#0a0e1a] border-gray-300 dark:border-gray-700 text-gray-900 dark:text-white placeholder:text-gray-400 dark:placeholder:text-gray-500"
        />
      </div>

      {isSignUp && (
        <div className="space-y-2">
          <Label htmlFor={`confirm-password-${role}`} className="text-gray-700 dark:text-gray-300">
            Confirm Password
          </Label>
          <Input
            id={`confirm-password-${role}`}
            type="password"
            placeholder="Re-enter your password"
            value={confirmPassword || ''}
            onChange={(e) => onConfirmPasswordChange?.(e.target.value)}
            className="bg-gray-50 dark:bg-[#0a0e1a] border-gray-300 dark:border-gray-700 text-gray-900 dark:text-white placeholder:text-gray-400 dark:placeholder:text-gray-500"
          />
        </div>
      )}

      {isSignUp && (
        <div className="space-y-2">
          <Label htmlFor={`phone-${role}`} className="text-gray-700 dark:text-gray-300">
            Phone
          </Label>
          <Input
            id={`phone-${role}`}
            type="tel"
            placeholder="Phone number"
            value={phone || ''}
            onChange={(e) => onPhoneChange?.(e.target.value)}
            className="bg-gray-50 dark:bg-[#0a0e1a] border-gray-300 dark:border-gray-700 text-gray-900 dark:text-white placeholder:text-gray-400 dark:placeholder:text-gray-500"
          />
        </div>
      )}

      <Button type="submit" className="w-full bg-blue-500 hover:bg-blue-600 dark:bg-cyan-500 dark:hover:bg-cyan-600 text-white">
        {isSignUp ? 'Sign Up' : 'Sign In'}
      </Button>
    </form>
  );
}
