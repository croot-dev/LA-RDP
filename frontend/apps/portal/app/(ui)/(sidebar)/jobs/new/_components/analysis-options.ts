export const DEFAULT_CONFIDENCE_THRESHOLDS: [number, number] = [0.5, 0.85];

export const MODEL_OPTIONS = [
  {
    key: "temperature",
    label: "Temperature",
    description: "생성 결과의 다양성",
    min: 0,
    step: 0.1,
  },
  {
    key: "topP",
    label: "Top P",
    description: "후보 토큰의 누적 확률",
    min: 0.01,
    max: 1,
    step: 0.01,
  },
  { key: "topK", label: "Top K", description: "고려할 후보 토큰 수", min: 1, step: 1 },
  {
    key: "maxTokens",
    label: "최대 출력 토큰",
    description: "모델 호출당 출력 길이 상한",
    min: 1,
    step: 1,
  },
  { key: "seed", label: "Seed", description: "결과 비교를 위한 난수 초기값", min: 0, step: 1 },
] as const;

/** 화면에서만 유지하는 추가 옵션. 작업 생성 parameters에 포함하지 않는다. */
export interface AnalysisPreviewOptions {
  confidenceThresholds: [number, number];
  generateCandidates: boolean;
  analyzeRelations: boolean;
  model: Record<(typeof MODEL_OPTIONS)[number]["key"], string>;
}

export const DEFAULT_ANALYSIS_PREVIEW: AnalysisPreviewOptions = {
  confidenceThresholds: DEFAULT_CONFIDENCE_THRESHOLDS,
  generateCandidates: true,
  analyzeRelations: true,
  model: { temperature: "", topP: "", topK: "", maxTokens: "", seed: "" },
};
