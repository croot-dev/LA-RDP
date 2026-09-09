import { StatusBadge } from "@/components/ardp/status-badge";

// 데이터 등급 → 상태 톤. 등급을 위험도로 읽어 restricted 가 가장 눈에 띄고
// public 이 가장 조용하다.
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
