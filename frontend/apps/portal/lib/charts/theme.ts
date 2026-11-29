/** Portal 전체 ECharts에서 공유하는 색상과 표현 설정. */
export const ECHARTS_THEME = {
  primary: "var(--primary)",
  foreground: "var(--foreground)",
  mutedForeground: "var(--muted-foreground)",
  destructive: "var(--destructive)",
  border: "var(--border)",
  card: "var(--card)",
  /** 계열 구분 색. 순서가 색각 이상 대비 구분 기준이라 재정렬 불가 (`globals.css` `--series-*`). */
  categorical: [
    "var(--series-1)",
    "var(--series-2)",
    "var(--series-3)",
    "var(--series-4)",
    "var(--series-5)",
    "var(--series-6)",
    "var(--series-7)",
    "var(--series-8)",
    "var(--series-9)",
    "var(--series-10)",
  ],
  /** 꼬리 · 기준 초과 표시 색. 실패(`destructive`)와 구분되는 주의 수준. */
  attention: "var(--status-attention)",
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
