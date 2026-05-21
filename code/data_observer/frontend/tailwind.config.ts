import type { Config } from "tailwindcss";

export default {
  content: ["./index.html", "./src/**/*.{ts,tsx}"],
  theme: {
    extend: {
      colors: {
        brand: {
          bg: "#f6f5ef",
          panel: "#fffdf8",
          accent: "#0a6d6d",
          accentSoft: "#d6eceb",
          ink: "#1d2b2b",
          warm: "#db7c2f",
        },
      },
      boxShadow: {
        panel: "0 14px 40px rgba(24, 43, 43, 0.12)",
      },
      fontFamily: {
        sans: ["Poppins", "Segoe UI", "Arial", "sans-serif"],
      },
    },
  },
  plugins: [],
} satisfies Config;
