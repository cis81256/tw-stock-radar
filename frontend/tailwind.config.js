/** @type {import('tailwindcss').Config} */
export default {
  content: ['./index.html', './src/**/*.{js,ts,jsx,tsx}'],
  theme: {
    extend: {
      colors: {
        canvas: '#090d16',
        surface: '#111827',
        surfaceElevated: '#182235',
        borderSubtle: '#1f2937',
      },
      fontFamily: {
        sans: [
          '-apple-system',
          'BlinkMacSystemFont',
          '"SF Pro Text"',
          '"PingFang TC"',
          '"Noto Sans TC"',
          'system-ui',
          'sans-serif',
        ],
      },
    },
  },
  plugins: [],
};
