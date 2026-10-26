"use client";

import {
  BookOpen,
  ChevronDown,
  GitBranch,
  ListPlus,
  ShieldCheck,
  Sparkles,
  type LucideIcon,
} from "lucide-react";
import { useState } from "react";

import { Button } from "@/components/ui/button";
import { Collapsible, CollapsibleContent, CollapsibleTrigger } from "@/components/ui/collapsible";
import { Input } from "@/components/ui/input";
import { Label } from "@/components/ui/label";
import { Switch } from "@/components/ui/switch";

import { MODEL_OPTIONS, type AnalysisPreviewOptions } from "./analysis-options";
import { ConfidenceThresholds } from "./confidence-thresholds";
import { WizardFooter, WizardPanel, WizardSection } from "./wizard-section";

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
  const [advancedOpen, setAdvancedOpen] = useState(false);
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
        <Collapsible open={advancedOpen} onOpenChange={setAdvancedOpen}>
          <WizardSection
            title="고급 모델 설정"
            action={
              <CollapsibleTrigger asChild>
                <Button
                  type="button"
                  variant="ghost"
                  size="sm"
                  aria-label="고급 모델 설정 펼치기 또는 접기"
                >
                  {advancedOpen ? "접기" : "펼치기"}
                  <ChevronDown
                    aria-hidden="true"
                    className={`size-4 transition-transform ${advancedOpen ? "rotate-180" : ""}`}
                  />
                </Button>
              </CollapsibleTrigger>
            }
          >
            {!advancedOpen && (
              <p className="text-muted-foreground text-xs">
                Temperature · Top P · Top K · 최대 출력 토큰 · Seed
              </p>
            )}
            <CollapsibleContent>
              <div className="@min-[48rem]:grid-cols-3 grid gap-5 sm:grid-cols-2">
                {MODEL_OPTIONS.map((option) => (
                  <div key={option.key} className="space-y-2">
                    <Label htmlFor={`job-model-${option.key}`}>{option.label}</Label>
                    <Input
                      id={`job-model-${option.key}`}
                      type="number"
                      min={option.min}
                      max={"max" in option ? option.max : undefined}
                      step={option.step}
                      placeholder="모델 기본값"
                      value={preview.model[option.key]}
                      onChange={(event) =>
                        updatePreview({
                          model: { ...preview.model, [option.key]: event.target.value },
                        })
                      }
                      aria-describedby={`job-model-${option.key}-description`}
                    />
                    <p
                      id={`job-model-${option.key}-description`}
                      className="text-muted-foreground text-xs"
                    >
                      {option.description}
                    </p>
                  </div>
                ))}
              </div>
            </CollapsibleContent>
          </WizardSection>
        </Collapsible>
      </WizardPanel>
      <WizardFooter onBack={onBack} />
    </form>
  );
}

/** 라벨·설명·여백을 함께 눌러 전환할 수 있는 옵션. 키보드 포커스는 Switch 하나만 갖는다. */
function AnalysisToggle({
  id,
  icon: Icon,
  label,
  description,
  checked,
  onCheckedChange,
}: {
  id: string;
  icon: LucideIcon;
  label: string;
  description: string;
  checked: boolean;
  onCheckedChange: (checked: boolean) => void;
}) {
  return (
    <Label
      htmlFor={id}
      className="hover:bg-accent/50 has-focus-visible:bg-accent/50 flex cursor-pointer items-start gap-3 rounded-md px-3 py-4 leading-normal transition-colors"
    >
      <Icon aria-hidden="true" className="text-primary mt-0.5 size-4 shrink-0" />
      <span className="min-w-0 flex-1 space-y-1">
        <span id={`${id}-label`} className="block text-sm font-medium">
          {label}
        </span>
        <span
          id={`${id}-description`}
          className="text-muted-foreground block text-xs font-normal leading-5"
        >
          {description}
        </span>
      </span>
      <Switch
        id={id}
        aria-labelledby={`${id}-label`}
        aria-describedby={`${id}-description`}
        checked={checked}
        onCheckedChange={onCheckedChange}
        className="mt-0.5"
      />
    </Label>
  );
}
