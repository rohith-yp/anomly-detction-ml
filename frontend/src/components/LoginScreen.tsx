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
import { useI18n } from '../i18n/I18nProvider';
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
  const { t, locale, setLocale } = useI18n();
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
      toast.error(t('login.fillCredentials'));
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
        toast.success(t('login.loggedIn', { role: data.role || role }));
        onLogin(data.role || role, data.user || undefined, data.user_id || undefined);
      } else {
        toast.error(data.message || t('login.failed'));
      }
    } catch (error) {
      toast.error((error as Error).message || t('login.failed'));
    }
  };

  const handleSignup = async (role: UserRole) => {
    if (role === 'admin') return;
    if (!canSelfRegister) {
      toast.error(t('login.publicSignupDisabled'));
      setIsSignUpToggle(false);
      return;
    }
    const normalizedEmail = email.trim().toLowerCase();
    const normalizedPassword = password.trim();
    const normalizedConfirmPassword = signupConfirmPassword.trim();
    const normalizedName = signupName.trim();

    if (!normalizedEmail || !normalizedPassword || !normalizedConfirmPassword || !normalizedName) {
      toast.error(t('login.fillSignup'));
      return;
    }

    if (normalizedPassword.length < 6) {
      toast.error(t('login.passwordTooShort'));
      return;
    }

    if (normalizedPassword !== normalizedConfirmPassword) {
      toast.error(t('login.passwordsMismatch'));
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
          toast.success(t('login.accountCreated', { role: loginData.role || role }));
          onLogin(loginData.role || role, loginData.user || normalizedName, loginData.user_id || undefined);
          return;
        }

        toast.success(t('login.accountCreatedManual'));
        setIsSignUpToggle(false);
        setPassword('');
        setSignupConfirmPassword('');
      } else {
        toast.error(data.error || t('login.signupFailed'));
      }
    } catch (error) {
      toast.error(t('login.signupNetworkError'));
    }
  };

  return (
    <AnimatedBackgroundBeams mode={theme === 'dark' ? 'dark' : 'light'}>
      <div className="min-h-screen flex items-center justify-center p-4 relative">
        {/* Content Layer */}
        <div className="relative z-10 w-full max-w-md">
          {/* Theme + Language Toggle - Top trailing corner (works in LTR + RTL via dir-aware inline styles) */}
          <div
            className="fixed z-50 flex items-center gap-3"
            style={{
              top: 24,
              ...(locale === 'ar' ? { left: 32 } : { right: 32 }),
            }}
          >
            <button
              type="button"
              onClick={() => setLocale(locale === 'ar' ? 'en' : 'ar')}
              className="inline-flex items-center justify-center rounded-2xl border-2 border-primary/60 bg-white/80 px-4 text-base font-bold text-gray-900 shadow-lg transition-all duration-200 hover:border-primary hover:bg-primary/10 dark:bg-[#18181b]/80 dark:text-white"
              style={{
                height: 48,
                minWidth: 64,
                boxShadow: theme === 'dark'
                  ? '0 4px 24px 0 #06b6d455, 0 1.5px 8px 0 #23272f33'
                  : '0 4px 24px 0 #6366f155, 0 1.5px 8px 0 #c7d2fe33',
                borderRadius: 18,
              }}
              aria-label={t('common.language')}
              title={locale === 'ar' ? 'Switch to English' : 'التبديل إلى العربية'}
            >
              {locale === 'ar' ? 'EN' : 'العربية'}
            </button>
            <ThemeToggle />
          </div>

          {/* Logo and Header */}
          <div className="text-center mb-8">
            <div className="inline-flex items-center justify-center mb-4">
              <VigilLogo width={270} height={90} theme={theme} />
            </div>
            <p className="text-gray-600 dark:text-gray-400">{t('app.tagline')}</p>
          </div>

          <Card className="border-gray-200 dark:border-gray-800 bg-white/80 dark:bg-[#13182b]/80 backdrop-blur-xl shadow-2xl">
            <CardHeader>
              <CardTitle className="text-gray-900 dark:text-white text-2xl md:text-3xl font-bold text-center w-full">
                {isSignUpToggle ? t('common.signUp') : t('common.signIn')}
              </CardTitle>
              <CardDescription className="text-center w-full">
                {isSignUpToggle
                  ? t('login.signUpPrompt')
                  : !isDemoMode
                  ? t('login.modeSignIn', { mode: modeLabel })
                  : t('login.signInPrompt')}
              </CardDescription>
            </CardHeader>
            <CardContent>
              <Tabs defaultValue="officer" value={roleTab} onValueChange={handleTabChange} className="w-full">
                <TabsList className={`grid w-full ${isSignUpToggle ? 'grid-cols-2' : 'grid-cols-3'} bg-gray-100 dark:bg-[#0a0e1a]`}>
                  <TabsTrigger value="officer" className="data-[state=active]:bg-blue-500 dark:data-[state=active]:bg-cyan-500 data-[state=active]:text-white">
                    {t('role.officer')}
                  </TabsTrigger>
                  <TabsTrigger value="security" className="data-[state=active]:bg-blue-500 dark:data-[state=active]:bg-cyan-500 data-[state=active]:text-white">
                    {t('role.security')}
                  </TabsTrigger>
                  {!isSignUpToggle && (
                    <TabsTrigger value="admin" className="data-[state=active]:bg-blue-500 dark:data-[state=active]:bg-cyan-500 data-[state=active]:text-white">
                      {t('role.admin')}
                    </TabsTrigger>
                  )}
                </TabsList>

                <TabsContent value="admin" className="space-y-4">
                  {isSignUpToggle && roleTab === 'admin' ? (
                    <div className="text-center text-red-500 py-4 font-medium">
                      {t('login.adminSignupForbidden')}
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
                    {isSignUpToggle ? t('login.alreadyHaveAccount') : t('login.dontHaveAccount')}
                  </button>
                </div>
              ) : (
                <p className="mt-4 text-center text-sm text-gray-600 dark:text-gray-400">
                  {t('login.signUpDisabled', { mode: modeLabel })}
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
                {t('login.aboutVigil')}
              </button>
              <span className="mx-1">|</span>
              <button
                className="bg-transparent border-none p-0 m-0 underline hover:text-blue-600 dark:hover:text-cyan-400 cursor-pointer focus:outline-none"
                style={{ fontSize: '15px', fontWeight: 400, background: 'none' }}
                onClick={() => setModal('help')}
                type="button"
              >
                {t('login.help')}
              </button>
              <span className="mx-1">|</span>
              <button
                className="bg-transparent border-none p-0 m-0 underline hover:text-blue-600 dark:hover:text-cyan-400 cursor-pointer focus:outline-none"
                style={{ fontSize: '15px', fontWeight: 400, background: 'none' }}
                onClick={() => setModal('more')}
                type="button"
              >
                {t('login.more')}
              </button>
            </div>
            {modal && (
              <div className="fixed inset-0 z-50 flex items-center justify-center bg-black/40">
                <div className="bg-white dark:bg-[#18181b] rounded-xl shadow-2xl p-8 max-w-md w-full text-center border border-gray-200 dark:border-gray-800">
                  <h2 className="text-xl font-bold mb-4 text-blue-600 dark:text-cyan-400">
                    {modal === 'about' && t('login.aboutVigil')}
                    {modal === 'help' && t('login.help')}
                    {modal === 'more' && t('login.more')}
                  </h2>
                  <div className="text-gray-700 dark:text-gray-300 mb-6">
                    {modal === 'about' && t('login.aboutBody')}
                    {modal === 'help' && t('login.helpBody')}
                    {modal === 'more' && t('login.moreBody')}
                  </div>
                  <button
                    className="px-6 py-2 rounded bg-blue-500 hover:bg-blue-600 dark:bg-cyan-500 dark:hover:bg-cyan-600 text-white font-semibold"
                    onClick={() => setModal(null)}
                    type="button"
                  >
                    {t('common.close')}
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
  const { t } = useI18n();
  const localizedRole = role === 'admin'
    ? t('role.admin')
    : role === 'officer'
      ? t('role.officer')
      : t('role.security');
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
        <span>{isSignUp ? t('login.signUpAs', { role: localizedRole }) : t('login.signInAs', { role: localizedRole })}</span>
      </div>

      {isSignUp && (
        <div className="space-y-2">
          <Label htmlFor={`name-${role}`} className="text-gray-700 dark:text-gray-300">
            {t('common.fullName')}
          </Label>
          <Input
            id={`name-${role}`}
            type="text"
            placeholder={t('login.namePlaceholder')}
            value={name || ''}
            onChange={(e) => onNameChange?.(e.target.value)}
            className="bg-gray-50 dark:bg-[#0a0e1a] border-gray-300 dark:border-gray-700 text-gray-900 dark:text-white placeholder:text-gray-400 dark:placeholder:text-gray-500"
          />
        </div>
      )}

      <div className="space-y-2">
        <Label htmlFor={`email-${role}`} className="text-gray-700 dark:text-gray-300">
          {t('common.email')}
        </Label>
        <Input
          id={`email-${role}`}
          type="email"
          placeholder={t('login.emailPlaceholder')}
          value={email}
          onChange={(e) => onEmailChange(e.target.value)}
          className="bg-gray-50 dark:bg-[#0a0e1a] border-gray-300 dark:border-gray-700 text-gray-900 dark:text-white placeholder:text-gray-400 dark:placeholder:text-gray-500"
        />
      </div>

      <div className="space-y-2">
        <Label htmlFor={`password-${role}`} className="text-gray-700 dark:text-gray-300">
          {isSignUp ? t('login.createPassword') : t('common.password')}
        </Label>
        <Input
          id={`password-${role}`}
          type="password"
          placeholder={isSignUp ? t('login.createPasswordPlaceholder') : t('login.passwordPlaceholder')}
          value={password}
          onChange={(e) => onPasswordChange(e.target.value)}
          className="bg-gray-50 dark:bg-[#0a0e1a] border-gray-300 dark:border-gray-700 text-gray-900 dark:text-white placeholder:text-gray-400 dark:placeholder:text-gray-500"
        />
      </div>

      {isSignUp && (
        <div className="space-y-2">
          <Label htmlFor={`confirm-password-${role}`} className="text-gray-700 dark:text-gray-300">
            {t('common.confirmPassword')}
          </Label>
          <Input
            id={`confirm-password-${role}`}
            type="password"
            placeholder={t('login.confirmPasswordPlaceholder')}
            value={confirmPassword || ''}
            onChange={(e) => onConfirmPasswordChange?.(e.target.value)}
            className="bg-gray-50 dark:bg-[#0a0e1a] border-gray-300 dark:border-gray-700 text-gray-900 dark:text-white placeholder:text-gray-400 dark:placeholder:text-gray-500"
          />
        </div>
      )}

      {isSignUp && (
        <div className="space-y-2">
          <Label htmlFor={`phone-${role}`} className="text-gray-700 dark:text-gray-300">
            {t('common.phone')}
          </Label>
          <Input
            id={`phone-${role}`}
            type="tel"
            placeholder={t('login.phonePlaceholder')}
            value={phone || ''}
            onChange={(e) => onPhoneChange?.(e.target.value)}
            className="bg-gray-50 dark:bg-[#0a0e1a] border-gray-300 dark:border-gray-700 text-gray-900 dark:text-white placeholder:text-gray-400 dark:placeholder:text-gray-500"
          />
        </div>
      )}

      <Button type="submit" className="w-full bg-blue-500 hover:bg-blue-600 dark:bg-cyan-500 dark:hover:bg-cyan-600 text-white">
        {isSignUp ? t('common.signUp') : t('common.signIn')}
      </Button>
    </form>
  );
}
