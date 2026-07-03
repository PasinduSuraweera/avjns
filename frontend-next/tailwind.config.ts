import type { Config } from "tailwindcss";

const config: Config = {
  content: [
    "./app/**/*.{ts,tsx}",
    "./components/**/*.{ts,tsx}",
    "./lib/**/*.{ts,tsx}",
  ],
  theme: {
    extend: {
      colors: {
        // warm paper canvas
        paper: "#f3eee5",
        paper2: "#faf6ee",
        paper3: "#fbf6ef",
        line: "#e9e0d2",
        ink: "#2c2722",
        ink2: "#3a342c",
        sub: "#6b6358",
        faint: "#9a9182",
        // dark insight panel
        night: "#1d1619",
        // category accents (default = women's rights rose)
        accent: "#a85b6e",
        accentDeep: "#7c3e50",
        // risk meter
        riskLow: "#6e9171",
        riskMed: "#c08a3e",
        riskHigh: "#bd6a45",
        riskCrit: "#ab4334",
      },
      fontFamily: {
        sans: ["var(--font-hanken)", "system-ui", "sans-serif"],
        serif: ["var(--font-newsreader)", "Georgia", "serif"],
      },
      keyframes: {
        breathe: {
          "0%,100%": { opacity: ".55", transform: "scale(.82)" },
          "50%": { opacity: "1", transform: "scale(1.08)" },
        },
        ringPulse: {
          "0%": { opacity: ".5", transform: "scale(.7)" },
          "70%,100%": { opacity: "0", transform: "scale(2.1)" },
        },
        floaty: {
          "0%,100%": { transform: "translateY(0)" },
          "50%": { transform: "translateY(-5px)" },
        },
        typing: {
          "0%,60%,100%": { transform: "translateY(0)", opacity: ".4" },
          "30%": { transform: "translateY(-4px)", opacity: "1" },
        },
        blink: {
          "0%,80%,100%": { opacity: ".25" },
          "40%": { opacity: "1" },
        },
        fadein: {
          "0%": { opacity: "0", transform: "translateY(2px)" },
          "100%": { opacity: "1", transform: "translateY(0)" },
        },
      },
      animation: {
        breathe: "breathe 3.2s ease-in-out infinite",
        ringPulse: "ringPulse 3.2s ease-out infinite",
        floaty: "floaty 6s ease-in-out infinite",
        typing: "typing 1.3s infinite",
        blink: "blink 1.4s infinite",
        fadein: "fadein .3s ease-out",
      },
    },
  },
  plugins: [],
};

export default config;
