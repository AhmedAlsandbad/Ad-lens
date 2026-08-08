/** @type {import('tailwindcss').Config} */
export default {
  content: ["./index.html", "./src/**/*.{js,jsx}"],
  theme: {
    extend: {
      colors: {
        bg: "#0A0A0A",
        surface: "#111111",
        border: "#1A1A1A",
        green: { DEFAULT: "#00FF87", dark: "#00C96B" },
        text: { primary: "#F0FFF0", secondary: "#6B7280" },
        danger: "#FF4444",
        amber: "#FFB020",
      },
      fontFamily: {
        // IBM Plex throughout: the Arabic face carries Latin glyphs with
        // matching metrics, so a bilingual line does not visibly change size
        // mid-sentence. Serif is the display voice, mono carries every figure.
        display: ['"IBM Plex Serif"', "Georgia", "serif"],
        sans: ['"IBM Plex Sans Arabic"', "system-ui", "sans-serif"],
        mono: ['"IBM Plex Mono"', "ui-monospace", "monospace"],
      },
      keyframes: {
        "fade-in": {
          "0%": { opacity: "0", transform: "translateY(4px)" },
          "100%": { opacity: "1", transform: "translateY(0)" },
        },
        "slide-in": {
          "0%": { transform: "translateX(100%)" },
          "100%": { transform: "translateX(0)" },
        },
        shimmer: {
          "0%": { backgroundPosition: "-500px 0" },
          "100%": { backgroundPosition: "500px 0" },
        },
      },
      animation: {
        "fade-in": "fade-in 0.25s ease-out",
        "slide-in": "slide-in 0.22s ease-out",
        shimmer: "shimmer 1.6s linear infinite",
      },
    },
  },
  plugins: [],
};
