/** @type {import('tailwindcss').Config} */
export default {
  content: [
    "./index.html",
    "./src/**/*.{js,ts,jsx,tsx}",
  ],
  theme: {
    extend: {
      colors: {
        brand: {
          50: '#f0f5ff',
          100: '#e5edff',
          500: '#6366f1',
          600: '#4f46e5',
          700: '#4338ca',
        },
        obs: {
          dark: '#0f172a',
          sidebar: '#1e293b',
          border: '#e2e8f0',
          hover: '#f8fafc',
          active: '#e2e8f0',
          metricGreen: '#10b981',
          metricYellow: '#f59e0b',
          metricRed: '#ef4444',
          metricBlue: '#3b82f6',
        }
      },
      fontFamily: {
        sans: ['Inter', 'system-ui', '-apple-system', 'sans-serif'],
        mono: ['JetBrains Mono', 'Menlo', 'monospace'],
      }
    },
  },
  plugins: [],
}
