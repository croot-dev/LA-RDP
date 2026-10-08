/** 화면에서 조절하는 confidence 경계. 서버 검증 임계값과는 별도 설정이다. */
export interface ConfidenceThresholds {
  yellowMin: number;
  greenMin: number;
}

export type ConfidenceStatus = "green" | "yellow" | "red";

export const DEFAULT_CONFIDENCE_THRESHOLDS: ConfidenceThresholds = {
  yellowMin: 0.5,
  greenMin: 0.85,
};

export function isConfidence(value: unknown): value is number {
  return typeof value === "number" && Number.isFinite(value) && value >= 0 && value <= 1;
}

export function classifyConfidence(
  value: number | null,
  thresholds: ConfidenceThresholds,
): ConfidenceStatus | null {
  if (!isConfidence(value)) return null;
  return value >= thresholds.greenMin ? "green" : value >= thresholds.yellowMin ? "yellow" : "red";
}
