import {
  createContext,
  useCallback,
  useContext,
  useEffect,
  useMemo,
  useState,
  type ReactNode,
} from 'react';

import {
  format,
  messages,
  RTL_LOCALES,
  SUPPORTED_LOCALES,
  type Locale,
} from './messages';

const STORAGE_KEY = 'vigil-locale';

type I18nContextValue = {
  locale: Locale;
  isRtl: boolean;
  setLocale: (next: Locale) => void;
  t: (key: string, values?: Record<string, string | number>) => string;
  available: Locale[];
};

const I18nContext = createContext<I18nContextValue | null>(null);

function detectInitialLocale(): Locale {
  try {
    const stored = window.localStorage.getItem(STORAGE_KEY);
    if (stored && SUPPORTED_LOCALES.includes(stored as Locale)) {
      return stored as Locale;
    }
    const navigatorLocale = (navigator.language || '').slice(0, 2).toLowerCase() as Locale;
    if (SUPPORTED_LOCALES.includes(navigatorLocale)) {
      return navigatorLocale;
    }
  } catch {
    // localStorage / navigator may be unavailable.
  }
  return 'en';
}

function applyDocumentDirection(locale: Locale): void {
  if (typeof document === 'undefined') return;
  const isRtl = RTL_LOCALES.includes(locale);
  document.documentElement.lang = locale;
  document.documentElement.dir = isRtl ? 'rtl' : 'ltr';
}

export function I18nProvider({ children }: { children: ReactNode }) {
  const [locale, setLocaleState] = useState<Locale>(() => detectInitialLocale());

  useEffect(() => {
    applyDocumentDirection(locale);
    try {
      window.localStorage.setItem(STORAGE_KEY, locale);
    } catch {
      // ignore
    }
  }, [locale]);

  const setLocale = useCallback((next: Locale) => {
    if (!SUPPORTED_LOCALES.includes(next)) return;
    setLocaleState(next);
  }, []);

  const t = useCallback(
    (key: string, values?: Record<string, string | number>) => {
      const dictionary = messages[locale] || messages.en;
      const fallback = messages.en[key] ?? key;
      const template = dictionary[key] ?? fallback;
      return format(template, values);
    },
    [locale],
  );

  const value = useMemo<I18nContextValue>(
    () => ({
      locale,
      isRtl: RTL_LOCALES.includes(locale),
      setLocale,
      t,
      available: SUPPORTED_LOCALES,
    }),
    [locale, setLocale, t],
  );

  return <I18nContext.Provider value={value}>{children}</I18nContext.Provider>;
}

// English-only fallback so a component that uses t() never hard-crashes when
// rendered outside an I18nProvider (e.g. in unit tests or isolated previews).
const FALLBACK_I18N: I18nContextValue = {
  locale: 'en',
  isRtl: false,
  setLocale: () => {},
  t: (key, values) => format(messages.en[key] ?? key, values),
  available: SUPPORTED_LOCALES,
};

export function useI18n(): I18nContextValue {
  return useContext(I18nContext) ?? FALLBACK_I18N;
}
