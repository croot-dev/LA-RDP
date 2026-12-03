import type { AnalysisPreviewOptions } from "../../_lib/analysis-options";
import { ConfidenceLegend } from "../confidence-legend";
import { ConfirmationSummaryGroup, ConfirmationSummaryValues } from "./confirmation-summary";

/** 생성 확인에 표시하는 분석 옵션. 입력과 API 전송은 담당하지 않는다. */
export function AnalysisSummary({
  enrichment,
  governance,
  domainExpert,
  preview,
}: {
  enrichment: boolean;
  governance: boolean;
  domainExpert: boolean;
  preview: AnalysisPreviewOptions;
}) {
  return (
    <div className="@container">
      <ConfirmationSummaryGroup title="추출 신뢰점수">
        <ConfidenceLegend value={preview.confidenceThresholds} layout="summary" />
      </ConfirmationSummaryGroup>
      <ConfirmationSummaryGroup title="의미분석 설정">
        <ConfirmationSummaryValues
          items={[
            {
              label: "의미 보강",
              value: enrichment ? "사용" : "사용 안 함",
              enabled: enrichment,
            },
            {
              label: "도메인 지식",
              value: enrichment && domainExpert ? "활용" : "활용 안 함",
              enabled: enrichment && domainExpert,
            },
            {
              label: "거버넌스",
              value: enrichment && governance ? "적용" : "적용 안 함",
              enabled: enrichment && governance,
            },
          ]}
        />
      </ConfirmationSummaryGroup>
      <ConfirmationSummaryGroup title="추가 분석">
        <ConfirmationSummaryValues
          items={[
            {
              label: "거버넌스 후보 생성",
              value: preview.generateCandidates ? "사용" : "사용 안 함",
              enabled: preview.generateCandidates,
            },
            {
              label: "관계 분석 수행",
              value: preview.analyzeRelations ? "사용" : "사용 안 함",
              enabled: preview.analyzeRelations,
            },
          ]}
        />
      </ConfirmationSummaryGroup>
    </div>
  );
}
