/** Portal 전체 ECharts에서 공유하는 색상과 표현 설정. */
export const ECHARTS_THEME = {
  primary: "var(--primary)",
  foreground: "var(--foreground)",
  mutedForeground: "var(--muted-foreground)",
  destructive: "var(--destructive)",
  border: "var(--border)",
  card: "var(--card)",
  categorical: ["#4c78a8", "#6f86c9", "#a06ab4", "#4d9b75", "#b38b4d"],
  sankey: {
    source: "#3f8fb8",
    input: "#7f8da3",
    scan: "#526fbd",
    success: "#3f9a7c",
    failed: "#c95a66",
    excluded: "#c58b32",
    review: "#8e62ad",
    fallback: "#7f8da3",
    linkOpacity: 0.3,
  },
} as const;

export type SankeyColors = {
  source: string;
  input: string;
  scan: string;
  success: string;
  failed: string;
  excluded: string;
  review: string;
  fallback: string;
  linkOpacity: number;
};
