/** @type {import('tailwindcss').Config} */
export default {
  content: ['./index.html', './src/**/*.{ts,tsx}'],
  theme: {
    extend: {
      colors: {
        navy: { DEFAULT: '#122744', text: '#b9cde7', muted: '#8eaccf' },
        brand: { DEFAULT: '#285cc5', dark: '#2654a9', light: '#62a3fa', deep: '#2862cc', teal: '#17a58e' },
        page: '#f3f6fb',
        ink: { DEFAULT: '#172b48', soft: '#243b59', muted: '#70819a', faint: '#8291a6' },
        line: { DEFAULT: '#e2eaf3', input: '#d6e0ed', row: '#eef1f6', table: '#e8edf5' },
        thead: '#f6f9fd',
        warn: { bg: '#fff7e8', border: '#f2d6a3', text: '#825614' },
        badge: { bg: '#fff1d9', text: '#99600b' },
        ok: { bg: '#e6f7ef', text: '#157b55' },
        ret: { bg: '#fff0dc', text: '#94600e' },
        err: { bg: '#fdecec', border: '#f1b7b7', text: '#9b2c2c' },
        info: { bg: '#eaf2ff', border: '#c3d7f7', text: '#1f4b9b' },
      },
      fontFamily: { sans: ['Inter', 'Segoe UI', 'Arial', 'sans-serif'] },
      borderRadius: { card: '13px' },
      boxShadow: { card: '0 2px 10px #18345c08' },
      screens: { md: '900px', sm: '550px' },
    },
  },
  plugins: [],
};
