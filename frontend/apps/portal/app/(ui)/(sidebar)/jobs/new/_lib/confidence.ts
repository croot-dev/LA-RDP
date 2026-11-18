/** 신뢰점수 경계값 `[yellow_min, green_min]`. 낮은 쪽이 먼저. */
export type ConfidenceThresholdValues = [number, number];

export const DEFAULT_CONFIDENCE_THRESHOLDS: ConfidenceThresholdValues = [0.5, 0.85];

/** 슬라이더와 범례 모두 차트 색조에 맞춘 테마의 상태 면 색상을 사용한다. */
export const CONFIDENCE_COLORS = {
  low: "var(--status-error-solid)",
  medium: "var(--status-review-solid)",
  high: "var(--status-success-solid)",
} as const;
