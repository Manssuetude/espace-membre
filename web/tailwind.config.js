import { uiTokens } from "./src/components/common/tailwindTokens.js";

/** @type {import('tailwindcss').Config} */
export default {
  content: [
    "./index.html",
    "./src/**/*.{js,ts,jsx,tsx}",
  ],
  theme: {
    extend: {
      borderRadius: uiTokens.borderRadius,
      minHeight: uiTokens.minHeight,
      minWidth: uiTokens.minWidth,
      spacing: uiTokens.spacing,
      fontFamily: {
        ...uiTokens.fontFamily,
        'inter': ['Inter', 'sans-serif'],
        'fraunces': ['Fraunces', 'serif'],
      },
      // Brand colours read the common tokens (src/components/common/tokens.css): same values
      // as before, changed in one place by the redesign.
      colors: {
        ...uiTokens.colors,
        'primary': 'rgb(var(--ui-primary) / <alpha-value>)',
        'secondary': 'rgb(var(--ui-secondary) / <alpha-value>)',
        'accent': 'rgb(var(--ui-accent) / <alpha-value>)',
        'warning': 'rgb(var(--ui-warning) / <alpha-value>)',
        'success': 'rgb(var(--ui-success) / <alpha-value>)',
        'award': {
          'ink': '#1C1917',
          'gold': '#C9A227',
          'gold-light': '#E7C766',
          'gold-text': '#8A6510',
          'cream': '#FBF3DC',
          'cream-light': '#FFFBEB',
        },
      },
      keyframes: {
        'award-flip': {
          '0%': { transform: 'rotateY(-90deg)', opacity: '0' },
          '100%': { transform: 'rotateY(0deg)', opacity: '1' },
        },
        'award-shine': {
          '0%': { transform: 'translateX(-150%) skewX(-20deg)' },
          '100%': { transform: 'translateX(250%) skewX(-20deg)' },
        },
        'award-confetti': {
          '0%': { transform: 'translate(0, 0) scale(1)', opacity: '1' },
          '100%': { transform: 'translate(var(--award-tx), var(--award-ty)) scale(0)', opacity: '0' },
        },
        'award-fade-up': {
          '0%': { opacity: '0', transform: 'translateY(8px)' },
          '100%': { opacity: '1', transform: 'translateY(0)' },
        },
        'award-pulse': {
          '0%, 100%': { transform: 'scale(1)' },
          '50%': { transform: 'scale(1.08)' },
        },
      },
      animation: {
        'award-flip': 'award-flip 0.6s ease-out both',
        'award-shine': 'award-shine 1s ease-in-out 0.5s both',
        'award-confetti': 'award-confetti 1.2s ease-out both',
        'award-fade-up': 'award-fade-up 0.4s ease-out both',
        'award-pulse': 'award-pulse 1.5s ease-in-out infinite',
        'award-spin-slow': 'spin 2s linear infinite',
      },
    },
  },
  plugins: [],
}

