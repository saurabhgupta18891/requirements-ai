import type { Config } from 'tailwindcss'

export default {
  content: ['./index.html', './src/**/*.{ts,tsx}'],
  theme: {
    extend: {
      colors: {
        base: '#F7F8FA',
        surface: '#ECEEF2',
        border: '#DDE1E9',
        muted: '#9099A8',
        ink: '#1A1F2E',
        cobalt: {
          DEFAULT: '#1B4FD8',
          hover: '#1640B0',
          light: '#E8EFFE',
          dark: '#0F3A9E',
        },
        approved: '#15803D',
        rejected: '#DC2626',
        pending: '#B45309',
        existing: '#6B21A8',
      },
      fontFamily: {
        sans: ['IBM Plex Sans', 'system-ui', 'sans-serif'],
        display: ['Sora', 'system-ui', 'sans-serif'],
        mono: ['IBM Plex Mono', 'monospace'],
      },
    },
  },
  plugins: [],
} satisfies Config
