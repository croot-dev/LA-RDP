import { StatusBadge } from "@/components/ardp/status-badge";

// 데이터 등급 → 상태 톤. 등급은 «위험도»로 읽는다 —
// restricted 가 가장 눈에 띄고 public 이 가장 조용해야 한다.
const TONE = {
  restricted: "error",
  confidential: "review",
  internal: "running",
  public: "success",
} as const;

export type Classification = keyof typeof TONE;

export function ClassificationBadge({ value }: { value: string }) {
  const tone = TONE[value as Classification] ?? "waiting";
  return <StatusBadge tone={tone}>{value}</StatusBadge>;
}
