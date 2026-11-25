import { DEFAULT_CONFIDENCE_THRESHOLDS, type ConfidenceThresholdValues } from "./confidence";

/** 분석 옵션 단계의 추가 옵션. 전부 작업 생성 `parameters` 로 전송. */
export interface AnalysisPreviewOptions {
  confidenceThresholds: ConfidenceThresholdValues;
}

export const DEFAULT_ANALYSIS_PREVIEW: AnalysisPreviewOptions = {
  confidenceThresholds: DEFAULT_CONFIDENCE_THRESHOLDS,
};
