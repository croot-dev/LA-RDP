"use client";

import { BookOpen, GitBranch, ListPlus, ShieldCheck, Sparkles } from "lucide-react";

import type { AnalysisPreviewOptions } from "../../_lib/analysis-options";
import { WizardFooter, WizardPanel, WizardSection } from "../wizard-section";
import { AnalysisToggle } from "./analysis-toggle";
import { ConfidenceThresholds } from "./confidence-thresholds";

/** 기존 세 가지 실행 플래그 외의 옵션은 화면 상태로만 제공한다. */
export function AnalysisStep({
  enrichment,
  governance,
  domainExpert,
  onEnrichmentChange,
  onGovernanceChange,
  onDomainExpertChange,
  preview,
  onPreviewChange,
  onBack,
  onNext,
}: {
  enrichment: boolean;
  governance: boolean;
  domainExpert: boolean;
  onEnrichmentChange: (enabled: boolean) => void;
  onGovernanceChange: (enabled: boolean) => void;
  onDomainExpertChange: (enabled: boolean) => void;
  preview: AnalysisPreviewOptions;
  onPreviewChange: (options: AnalysisPreviewOptions) => void;
  onBack: () => void;
  onNext: () => void;
}) {
  const updatePreview = (patch: Partial<AnalysisPreviewOptions>) =>
    onPreviewChange({ ...preview, ...patch });

  return (
    <form
      className="@container space-y-4"
      aria-label="분석 옵션 설정"
      onSubmit={(event) => {
        event.preventDefault();
        onNext();
      }}
    >
      <WizardPanel>
        <ConfidenceThresholds
          value={preview.confidenceThresholds}
          onChange={(confidenceThresholds) => updatePreview({ confidenceThresholds })}
        />
        <WizardSection title="의미분석 설정">
          <div className="@min-[48rem]:grid-cols-3 @min-[48rem]:divide-x @min-[48rem]:divide-y-0 -mx-3 grid divide-y">
            <AnalysisToggle
              id="job-enrichment"
              icon={Sparkles}
              label="의미 보강 사용"
              description="분석 모델을 통한 원문 의미 보강"
              checked={enrichment}
              onCheckedChange={onEnrichmentChange}
            />
            <AnalysisToggle
              id="job-domain-expert"
              icon={BookOpen}
              label="도메인 지식 활용"
              description="등록된 도메인 용어와 지식 참고"
              checked={domainExpert}
              onCheckedChange={onDomainExpertChange}
            />
            <AnalysisToggle
              id="job-governance"
              icon={ShieldCheck}
              label="거버넌스 적용"
              description="표준 용어와 거버넌스 정책 참고"
              checked={governance}
              onCheckedChange={onGovernanceChange}
            />
          </div>
        </WizardSection>
        <WizardSection title="추가 분석">
          <div className="@min-[48rem]:grid-cols-2 @min-[48rem]:divide-x @min-[48rem]:divide-y-0 -mx-3 grid divide-y">
            <AnalysisToggle
              id="job-generate-candidates"
              icon={ListPlus}
              label="거버넌스 후보 생성"
              description="신규 용어·표현·규칙을 검토 후보로 수집"
              checked={preview.generateCandidates}
              onCheckedChange={(generateCandidates) => updatePreview({ generateCandidates })}
            />
            <AnalysisToggle
              id="job-analyze-relations"
              icon={GitBranch}
              label="관계 분석 수행"
              description="문서 간 연관 관계 분석"
              checked={preview.analyzeRelations}
              onCheckedChange={(analyzeRelations) => updatePreview({ analyzeRelations })}
            />
          </div>
        </WizardSection>
      </WizardPanel>
      <WizardFooter onBack={onBack} />
    </form>
  );
}
