import { useI18n } from '../../i18n/I18nProvider';

interface FooterProps {
  theme: 'light' | 'dark';
  onBookDemo: () => void;
  onLogin: () => void;
}

export function Footer({ theme, onBookDemo, onLogin }: FooterProps) {
  const { t } = useI18n();
  const scrollToSection = (sectionId: string) => {
    const element = document.getElementById(sectionId);
    if (element) {
      element.scrollIntoView({ behavior: 'smooth' });
    }
  };

  const linkClass = theme === 'dark'
    ? 'text-[#cbd5e1] hover:text-[#06b6d4]'
    : 'text-gray-600 hover:text-[#06b6d4]';

  return (
    <footer
      className={`relative border-t px-4 py-16 sm:px-6 lg:px-8 ${
        theme === 'dark' ? 'bg-[#0a0a0a] border-[#06b6d4]/20' : 'bg-white border-[#06b6d4]/30'
      }`}
    >
      <div className="mx-auto max-w-7xl">
        <div className="mb-12 grid grid-cols-1 gap-12 md:grid-cols-2 lg:grid-cols-4">
          <div className="lg:col-span-1">
            <div className="mb-4 text-2xl font-bold text-transparent bg-gradient-to-r from-[#06b6d4] to-[#0ea5e9] bg-clip-text">
              VIGIL
            </div>
            <p className={`mb-6 ${theme === 'dark' ? 'text-gray-400' : 'text-gray-600'}`}>
              {t('landing.footer.tagline')}
            </p>
            <p className={`text-sm ${theme === 'dark' ? 'text-gray-500' : 'text-gray-500'}`}>
              {t('landing.footer.trust1')}
              <br />
              {t('landing.footer.trust2')}
              <br />
              {t('landing.footer.copyright')}
            </p>
          </div>

          <div>
            <h4 className={`mb-4 font-semibold ${theme === 'dark' ? 'text-white' : 'text-gray-900'}`}>{t('landing.footer.product')}</h4>
            <ul className="space-y-2">
              <li>
                <button onClick={() => scrollToSection('features')} className={`transition-colors ${linkClass}`}>
                  {t('landing.nav.features')}
                </button>
              </li>
              <li>
                <button onClick={() => scrollToSection('use-cases')} className={`transition-colors ${linkClass}`}>
                  {t('landing.nav.useCases')}
                </button>
              </li>
              <li>
                <button onClick={() => scrollToSection('technology')} className={`transition-colors ${linkClass}`}>
                  {t('landing.nav.technology')}
                </button>
              </li>
              <li>
                <button onClick={() => scrollToSection('team')} className={`transition-colors ${linkClass}`}>
                  {t('landing.footer.team')}
                </button>
              </li>
            </ul>
          </div>

          <div>
            <h4 className={`mb-4 font-semibold ${theme === 'dark' ? 'text-white' : 'text-gray-900'}`}>{t('landing.footer.docs')}</h4>
            <ul className="space-y-2">
              <li><a href="#" className={`transition-colors ${linkClass}`}>{t('landing.footer.docsSpecs')}</a></li>
              <li><a href="#" className={`transition-colors ${linkClass}`}>{t('landing.footer.docsApi')}</a></li>
              <li><a href="#" className={`transition-colors ${linkClass}`}>{t('landing.footer.docsDataset')}</a></li>
              <li><a href="#" className={`transition-colors ${linkClass}`}>{t('landing.footer.docsArchitecture')}</a></li>
            </ul>
          </div>

          <div>
            <h4 className={`mb-4 font-semibold ${theme === 'dark' ? 'text-white' : 'text-gray-900'}`}>{t('landing.footer.project')}</h4>
            <ul className="space-y-2">
              <li><a href="#" className={`transition-colors ${linkClass}`}>{t('landing.footer.about')}</a></li>
              <li>
                <button onClick={onBookDemo} className={`transition-colors ${linkClass}`}>
                  {t('landing.footer.requestDemo')}
                </button>
              </li>
              <li>
                <button onClick={onLogin} className={`transition-colors ${linkClass}`}>
                  {t('landing.footer.systemLogin')}
                </button>
              </li>
              <li><a href="#" className={`transition-colors ${linkClass}`}>{t('landing.footer.contact')}</a></li>
            </ul>
          </div>
        </div>

        <div className="flex flex-col items-center justify-between gap-4 border-t border-[#06b6d4]/20 pt-8 sm:flex-row">
          <p className={`text-sm ${theme === 'dark' ? 'text-[#94a3b8]' : 'text-gray-500'}`}>
            {t('landing.footer.bottomCopyright')}
          </p>
          <div className={`flex items-center gap-4 text-sm ${theme === 'dark' ? 'text-[#94a3b8]' : 'text-gray-500'}`}>
            <a href="#" className="transition-colors hover:text-[#06b6d4]">{t('landing.footer.privacy')}</a>
            <span>&bull;</span>
            <a href="#" className="transition-colors hover:text-[#06b6d4]">{t('landing.footer.terms')}</a>
            <span>&bull;</span>
            <a href="#" className="transition-colors hover:text-[#06b6d4]">{t('landing.footer.security')}</a>
          </div>
        </div>
      </div>
    </footer>
  );
}
