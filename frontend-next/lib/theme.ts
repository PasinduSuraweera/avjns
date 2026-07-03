// Maps backend Category + RiskLevel onto the SilentJustice visual system:
// a warm accent per legal area, and a 4-segment risk meter.

import type { Category, RiskLevel } from "./types";

export interface AreaTheme {
  accent: string;
  accentDeep: string;
  tint: string; // soft accent background
  area: string; // human label
}

const ROSE: AreaTheme = {
  accent: "#a85b6e",
  accentDeep: "#7c3e50",
  tint: "#f6eaee",
  area: "Women's Rights & Gender-Based",
};
const BLUE: AreaTheme = {
  accent: "#557a9c",
  accentDeep: "#38566f",
  tint: "#eaf1f6",
  area: "Personal & Family Law",
};
const GREEN: AreaTheme = {
  accent: "#5a8a64",
  accentDeep: "#3c6347",
  tint: "#eaf1ec",
  area: "Child Protection (Under 18)",
};

export function areaTheme(category: Category): AreaTheme {
  switch (category) {
    case "womens_rights":
      return ROSE;
    case "family_law":
      return BLUE;
    case "child_protection":
      return GREEN;
    default:
      return { ...ROSE, area: "Listening, not yet certain" };
  }
}

export interface RiskMeter {
  n: number; // 1..4 segments lit
  color: string;
  label: string;
}

export function riskMeter(level: RiskLevel): RiskMeter {
  switch (level) {
    case "low":
      return { n: 1, color: "#6e9171", label: "Low" };
    case "medium":
      return { n: 2, color: "#c08a3e", label: "Medium" };
    case "high":
      return { n: 3, color: "#bd6a45", label: "High" };
    case "critical":
      return { n: 4, color: "#ab4334", label: "Critical" };
    default:
      return { n: 1, color: "#6e9171", label: "Low" };
  }
}
