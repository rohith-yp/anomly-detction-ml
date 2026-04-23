interface FooterProps {
  theme: 'light' | 'dark';
  onBookDemo: () => void;
  onLogin: () => void;
}

export function Footer({ theme, onBookDemo, onLogin }: FooterProps) {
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
              AI-powered surveillance for safer, smarter operations.
            </p>
            <p className={`text-sm ${theme === 'dark' ? 'text-gray-500' : 'text-gray-500'}`}>
              Enterprise-grade AI surveillance
              <br />
              Trusted by businesses worldwide
              <br />
              (c) 2025 VIGIL. All rights reserved.
            </p>
          </div>

          <div>
            <h4 className={`mb-4 font-semibold ${theme === 'dark' ? 'text-white' : 'text-gray-900'}`}>Product</h4>
            <ul className="space-y-2">
              <li>
                <button onClick={() => scrollToSection('features')} className={`transition-colors ${linkClass}`}>
                  Features
                </button>
              </li>
              <li>
                <button onClick={() => scrollToSection('use-cases')} className={`transition-colors ${linkClass}`}>
                  Use Cases
                </button>
              </li>
              <li>
                <button onClick={() => scrollToSection('technology')} className={`transition-colors ${linkClass}`}>
                  Technology
                </button>
              </li>
              <li>
                <button onClick={() => scrollToSection('team')} className={`transition-colors ${linkClass}`}>
                  Team
                </button>
              </li>
            </ul>
          </div>

          <div>
            <h4 className={`mb-4 font-semibold ${theme === 'dark' ? 'text-white' : 'text-gray-900'}`}>Documentation</h4>
            <ul className="space-y-2">
              <li><a href="#" className={`transition-colors ${linkClass}`}>Technical Specs</a></li>
              <li><a href="#" className={`transition-colors ${linkClass}`}>API Reference</a></li>
              <li><a href="#" className={`transition-colors ${linkClass}`}>Dataset Info</a></li>
              <li><a href="#" className={`transition-colors ${linkClass}`}>Model Architecture</a></li>
            </ul>
          </div>

          <div>
            <h4 className={`mb-4 font-semibold ${theme === 'dark' ? 'text-white' : 'text-gray-900'}`}>Project</h4>
            <ul className="space-y-2">
              <li><a href="#" className={`transition-colors ${linkClass}`}>About</a></li>
              <li>
                <button onClick={onBookDemo} className={`transition-colors ${linkClass}`}>
                  Request Demo
                </button>
              </li>
              <li>
                <button onClick={onLogin} className={`transition-colors ${linkClass}`}>
                  System Login
                </button>
              </li>
              <li><a href="#" className={`transition-colors ${linkClass}`}>Contact</a></li>
            </ul>
          </div>
        </div>

        <div className="flex flex-col items-center justify-between gap-4 border-t border-[#06b6d4]/20 pt-8 sm:flex-row">
          <p className={`text-sm ${theme === 'dark' ? 'text-[#94a3b8]' : 'text-gray-500'}`}>
            (c) 2025 VIGIL Systems. All rights reserved.
          </p>
          <div className={`flex items-center gap-4 text-sm ${theme === 'dark' ? 'text-[#94a3b8]' : 'text-gray-500'}`}>
            <a href="#" className="transition-colors hover:text-[#06b6d4]">Privacy Policy</a>
            <span>&bull;</span>
            <a href="#" className="transition-colors hover:text-[#06b6d4]">Terms of Service</a>
            <span>&bull;</span>
            <a href="#" className="transition-colors hover:text-[#06b6d4]">Security</a>
          </div>
        </div>
      </div>
    </footer>
  );
}
