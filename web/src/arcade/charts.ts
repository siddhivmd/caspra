import {
  BarElement,
  CategoryScale,
  Chart as ChartJS,
  Filler,
  LinearScale,
  LineElement,
  PointElement,
  Tooltip,
} from "chart.js";

ChartJS.register(CategoryScale, LinearScale, PointElement, LineElement, BarElement, Filler, Tooltip);

/** Categorical slots in fixed order (validated for colour-vision deficiency). Never cycle them. */
export const SERIES = ["#257de0", "#f47230", "#00b894"] as const;

export const AXIS = {
  grid: "#eef0f2",
  tick: "#626a73",
  font: { size: 11 },
};

export const TOOLTIP = {
  backgroundColor: "#191c1f",
  padding: 10,
  cornerRadius: 8,
  titleFont: { size: 12, weight: "bold" as const },
  bodyFont: { size: 12 },
  boxPadding: 4,
};
