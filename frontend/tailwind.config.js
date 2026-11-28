/** @type {import('tailwindcss').Config} */
export default {
  content: [
    "./index.html",
    "./src/**/*.{js,ts,jsx,tsx}",
  ],
  theme: {
    extend: {
      colors: {
        primary: {
          DEFAULT: '#4f46e5', // Indigo-600
          dark: '#3730a3', // Indigo-800
        },
        secondary: {
          DEFAULT: '#0ea5e9', // Light Blue 500
        },
        background: '#f3f4f6', // Gray-100
        surface: '#ffffff',
      }
    },
  },
  plugins: [],
}
