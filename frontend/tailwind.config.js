/** @type {import('tailwindcss').Config} */
export default {
  content: [
    './index.html',
    './src/**/*.{js,ts,jsx,tsx}',
  ],
  theme: {
    extend: {
      colors: {
        // NeuronOS dark terminal palette
        'n-bg':       '#0a0a0f',
        'n-surface':  '#12121a',
        'n-border':   '#1e1e2e',
        'n-text':     '#cdd6f4',
        'n-muted':    '#585b70',
        'n-green':    '#a6e3a1',
        'n-cyan':     '#89dceb',
        'n-blue':     '#89b4fa',
        'n-purple':   '#cba6f7',
        'n-yellow':   '#f9e2af',
        'n-red':      '#f38ba8',
        'n-accent':   '#00ff9d',
      },
      fontFamily: {
        mono: ['"JetBrains Mono"', '"Fira Code"', 'Consolas', 'monospace'],
      },
      animation: {
        'pulse-slow': 'pulse 3s cubic-bezier(0.4, 0, 0.6, 1) infinite',
        'blink': 'blink 1s step-end infinite',
      },
      keyframes: {
        blink: {
          '0%, 100%': { opacity: '1' },
          '50%': { opacity: '0' },
        },
      },
    },
  },
  plugins: [],
}
