/** @type {import('tailwindcss').Config} */
export default {
  content: ["./index.html", "./src/**/*.{ts,tsx}"],
  theme: {
    extend: {
      colors: {
        /* Surfaces: graphite canvas → rail → card → raised control */
        base: "#0B0D0F",
        panel: "#101215",
        card: "#14171B",
        raised: "#1B1F24",
        edge: "#262B31",
        edgeStrong: "#3A4149",
        /* Brand + state */
        accent: "#FF0055",
        accentSoft: "#FF3D7F",
        neon: "#10B981",
        warn: "#F5A524",
        danger: "#FF7A90",
        /* Text tiers */
        ink: "#F2F3EE",
        muted: "#A6ABA2",
        dim: "#7C8179",
      },
      fontFamily: {
        sans: [
          "ui-sans-serif",
          "system-ui",
          "Segoe UI Variable Text",
          "Segoe UI",
          "Roboto",
          "Helvetica Neue",
          "Arial",
          "sans-serif",
        ],
        mono: ["ui-monospace", "SFMono-Regular", "Cascadia Mono", "Consolas", "monospace"],
      },
      boxShadow: {
        raise: "inset 0 1px 0 rgba(255,255,255,0.05), 0 10px 24px -14px rgba(2,6,16,0.9)",
        dock: "0 -12px 28px -18px rgba(2,6,16,0.95)",
        pop: "0 12px 28px -10px rgba(2,6,16,0.85), 0 2px 6px rgba(2,6,16,0.5)",
      },
      transitionTimingFunction: {
        out: "cubic-bezier(0.22, 1, 0.36, 1)",
      },
      keyframes: {
        shimmer: {
          "100%": { transform: "translateX(100%)" },
        },
        "fade-up": {
          "0%": { opacity: "0", transform: "translateY(4px)" },
          "100%": { opacity: "1", transform: "translateY(0)" },
        },
      },
      animation: {
        shimmer: "shimmer 1.6s infinite",
        "fade-up": "fade-up 180ms cubic-bezier(0.22, 1, 0.36, 1)",
      },
    },
  },
  plugins: [],
};