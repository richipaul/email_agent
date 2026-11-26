/** @type {import('tailwindcss').Config} */
module.exports = {
  darkMode: ["class"],
  content: [
    "./app/**/*.{js,ts,jsx,tsx,mdx}",
    "./pages/**/*.{js,ts,jsx,tsx,mdx}",
    "./components/**/*.{js,ts,jsx,tsx,mdx}",
  ],
  theme: {
    extend: {
      colors: {
        background: "#080C14",
        foreground: "#F8FAFC",
        card: "rgba(15, 23, 42, 0.75)",
        "card-hover": "rgba(30, 41, 59, 0.85)",
        border: "rgba(255, 255, 255, 0.08)",
        "border-focus": "rgba(59, 130, 246, 0.5)",
        primary: {
          DEFAULT: "#3B82F6",
          hover: "#2563EB",
          light: "#60A5FA"
        },
        cyan: {
          accent: "#06B6D4",
          light: "#22D3EE"
        },
        accent: {
          purple: "#8B5CF6",
          emerald: "#10B981",
          rose: "#F43F5E",
          amber: "#F59E0B"
        }
      },
      backdropBlur: {
        xs: "2px",
      },
      boxShadow: {
        glass: "0 8px 32px 0 rgba(0, 0, 0, 0.37)",
        "glass-glow": "0 0 25px -5px rgba(59, 130, 246, 0.25)",
      }
    },
  },
  plugins: [],
}
