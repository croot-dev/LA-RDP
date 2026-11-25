"use client";

import { BookOpen, ShieldCheck, Sparkles } from "lucide-react";

import type { AnalysisPreviewOptions } from "../../_lib/analysis-options";
import { WizardFooter, WizardPanel, WizardSection } from "../wizard-section";
import { AnalysisToggle } from "./analysis-toggle";
import { ConfidenceThresholds } from "./confidence-thresholds";

/** 의미 보강이 활성화된 경우에만 하위 지식 옵션을 변경한다. */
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
          <div className="space-y-3">
            <AnalysisToggle
              id="job-enrichment"
              icon={Sparkles}
              label="의미 보강"
              description="분석 모델로 원문의 의미를 보강합니다."
              checked={enrichment}
              onCheckedChange={onEnrichmentChange}
            />
            <fieldset disabled={!enrichment} className="ml-5 space-y-3 border-l pl-5">
              <legend className="sr-only">의미 보강 하위 옵션</legend>
              <div className="@min-[40rem]:grid-cols-2 grid gap-3">
                <AnalysisToggle
                  id="job-domain-expert"
                  icon={BookOpen}
                  label="도메인 지식"
                  description="등록된 도메인 용어와 지식을 참고합니다."
                  checked={enrichment && domainExpert}
                  disabled={!enrichment}
                  onCheckedChange={onDomainExpertChange}
                />
                <AnalysisToggle
                  id="job-governance"
                  icon={ShieldCheck}
                  label="거버넌스"
                  description="표준 용어와 거버넌스 정책을 적용합니다."
                  checked={enrichment && governance}
                  disabled={!enrichment}
                  onCheckedChange={onGovernanceChange}
                />
              </div>
            </fieldset>
          </div>
        </WizardSection>
      </WizardPanel>
      <WizardFooter onBack={onBack} />
    </form>
  );
}
