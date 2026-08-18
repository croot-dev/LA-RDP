export const ardpLayout = {
  canvasReference: 1600,
  sidebarWidth: 220,
  headerHeight: 76,
  contentMaxWidth: 1282,
  contentGutter: 40,
  detailPanelWidth: 432,
} as const;

export const ardpTypography = {
  pageTitle: "text-[1.6875rem] leading-9 font-semibold tracking-[-0.02em]",
  sectionTitle: "text-lg leading-7 font-semibold tracking-[-0.01em]",
  cardTitle: "text-sm leading-5 font-semibold",
  body: "text-[0.8125rem] leading-5",
  meta: "text-xs leading-4 text-muted-foreground",
  dataLabel: "text-[0.6875rem] leading-4 font-semibold tracking-[0.04em] text-muted-foreground",
  mono: "font-mono text-xs leading-5",
} as const;

export const runStatus = {
  waiting: { label: "대기", tone: "waiting" },
  running: { label: "진행 중", tone: "running" },
  completed: { label: "완료", tone: "success" },
  review: { label: "검토 필요", tone: "review" },
  failed: { label: "실패", tone: "error" },
  paused: { label: "보류", tone: "waiting" },
  cancelled: { label: "취소", tone: "waiting" },
} as const;

export type RunStatus = keyof typeof runStatus;

export const chartPalette = [
  "var(--chart-1)",
  "var(--chart-2)",
  "var(--chart-3)",
  "var(--chart-4)",
  "var(--chart-5)",
] as const;
