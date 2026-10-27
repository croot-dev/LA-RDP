import { DEFAULT_CONFIDENCE_THRESHOLDS, type ConfidenceThresholdValues } from "./confidence";

/** 화면에서만 유지하는 추가 옵션. 작업 생성 parameters에 포함하지 않는다. */
export interface AnalysisPreviewOptions {
  confidenceThresholds: ConfidenceThresholdValues;
  generateCandidates: boolean;
  analyzeRelations: boolean;
}

export const DEFAULT_ANALYSIS_PREVIEW: AnalysisPreviewOptions = {
  confidenceThresholds: DEFAULT_CONFIDENCE_THRESHOLDS,
  generateCandidates: true,
  analyzeRelations: true,
};
