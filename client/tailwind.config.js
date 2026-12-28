/** @type {import('tailwindcss').Config} */
export default {
  content: ['./index.html', './src/**/*.{js,jsx}'],
  theme: {
    extend: {
      fontFamily: { sans: ['"Schibsted Grotesk Variable"', 'ui-sans-serif', 'system-ui', 'sans-serif'] },
      colors: {
        chalk: { DEFAULT: '#F1F4F2', 2: '#E6EBE8', 3: '#D5DDD9' },
        ink: { DEFAULT: '#13222B', 2: '#3D4E58', 3: '#6A7A84' },
        span: { DEFAULT: '#0F7A82', dark: '#0A5A60', soft: '#D3EBEC' },
        sound: { DEFAULT: '#2E8B57', soft: '#D9EFE2' },
        load: { DEFAULT: '#D9A21B', soft: '#F8EBC8' },
        fault: { DEFAULT: '#C23B2A', soft: '#F6D9D4' },
      },
      letterSpacing: { tightest: '-0.035em' },
    },
  },
  plugins: [],
};
