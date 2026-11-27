"use client";

import { BookOpen, GitBranch, ListPlus, ShieldCheck } from "lucide-react";

import { Switch } from "@/components/ui/switch";

import type { AnalysisPreviewOptions } from "../../_lib/analysis-options";
import { gdScopeComplete, type GdScope } from "../../_lib/gd-scope";
import { WizardFooter, WizardPanel, WizardSection } from "../wizard-section";
import { AnalysisToggle } from "./analysis-toggle";
import { ConfidenceThresholds } from "./confidence-thresholds";
import { GdGroupPicker } from "./gd-group-picker";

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
  gdScope,
  onGdScopeChange,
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
  gdScope: GdScope;
  onGdScopeChange: (scope: GdScope) => void;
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
        if (gdScopeComplete(gdScope)) onNext();
      }}
    >
      <WizardPanel>
        <ConfidenceThresholds
          value={preview.confidenceThresholds}
          onChange={(confidenceThresholds) => updatePreview({ confidenceThresholds })}
        />
        <WizardSection
          title="의미분석 설정"
          actionPlacement="title"
          action={
            <Switch
              aria-label="의미분석 설정"
              checked={enrichment}
              onCheckedChange={onEnrichmentChange}
            />
          }
        >
          <div className="divide-y overflow-hidden rounded-lg border">
            <AnalysisToggle
              id="job-domain-expert"
              compact
              icon={BookOpen}
              label="도메인 지식 활용"
              description="등록된 도메인 용어와 지식 참고"
              checked={domainExpert}
              disabled={!enrichment}
              onCheckedChange={onDomainExpertChange}
            />
            <AnalysisToggle
              id="job-governance"
              compact
              icon={ShieldCheck}
              label="거버넌스 적용"
              description="표준 용어와 거버넌스 정책 참고"
              checked={governance}
              disabled={!enrichment}
              onCheckedChange={onGovernanceChange}
            />
            {enrichment && governance && (
              <div className="bg-muted/15 px-4 py-3">
                <GdGroupPicker value={gdScope} onChange={onGdScopeChange} />
              </div>
            )}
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
      <WizardFooter onBack={onBack} submitDisabled={!gdScopeComplete(gdScope)} />
    </form>
  );
}
