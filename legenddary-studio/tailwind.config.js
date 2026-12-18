/** @type {import('tailwindcss').Config} */
export default {
  content: ['./index.html', './src/**/*.{ts,tsx}'],
  theme: {
    extend: {
      fontFamily: {
        display: ['Fredoka', 'system-ui', 'sans-serif'],
        sans: ['Nunito', 'system-ui', 'sans-serif'],
      },
      colors: {
        ink: '#1B1740',
        cream: '#FFF8EE',
        paper: '#FFFDF8',
        violet: {
          DEFAULT: '#5B3DF5',
          dark: '#4527D6',
          soft: '#EEE9FF',
        },
        coral: '#FF6B4A',
        sunny: '#FFC83D',
        mint: '#19B8A6',
        sky: '#4CA9F5',
        bubble: '#FFE4EC',
        lilac: '#E9DFFF',
      },
      boxShadow: {
        pop: '0 4px 0 0 #1B1740',
        'pop-sm': '0 2px 0 0 #1B1740',
        card: '0 18px 45px -22px rgba(27, 23, 64, 0.35)',
        soft: '0 10px 30px -16px rgba(27, 23, 64, 0.28)',
      },
      keyframes: {
        float: {
          '0%, 100%': { transform: 'translateY(0)' },
          '50%': { transform: 'translateY(-10px)' },
        },
        wiggle: {
          '0%, 100%': { transform: 'rotate(-2deg)' },
          '50%': { transform: 'rotate(2deg)' },
        },
        'pop-in': {
          '0%': { opacity: '0', transform: 'translateY(10px) scale(0.98)' },
          '100%': { opacity: '1', transform: 'translateY(0) scale(1)' },
        },
        'bar-stripes': {
          '0%': { backgroundPosition: '0 0' },
          '100%': { backgroundPosition: '28px 0' },
        },
      },
      animation: {
        float: 'float 5s ease-in-out infinite',
        wiggle: 'wiggle 4s ease-in-out infinite',
        'pop-in': 'pop-in 0.35s ease-out both',
        'bar-stripes': 'bar-stripes 0.8s linear infinite',
      },
    },
  },
  plugins: [],
};
