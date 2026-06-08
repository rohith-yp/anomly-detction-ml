const postcssRTLCSS = require('postcss-rtlcss');

// Order matters: Tailwind generates the utility CSS, then postcss-rtlcss adds
// direction-aware variants ([dir=ltr]/[dir=rtl]) so physical utilities (ml-,
// pl-, left-, text-left, …) mirror correctly under RTL without rewriting every
// component to logical utilities. <html dir> is always set by the I18nProvider,
// so the generated [dir=*] selectors always match. autoprefixer runs last.
module.exports = {
  plugins: [
    require('@tailwindcss/postcss'),
    postcssRTLCSS(),
    require('autoprefixer'),
  ],
};
