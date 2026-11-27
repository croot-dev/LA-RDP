"use client";

import { useQuery } from "@tanstack/react-query";
import { BookOpen, GitBranch, ListPlus, ShieldCheck, Sparkles } from "lucide-react";

import { Checkbox } from "@/components/ui/checkbox";
import { Label } from "@/components/ui/label";
import { RadioGroup, RadioGroupItem } from "@/components/ui/radio-group";
import { gdGroupsQueryOptions } from "@/lib/queries/gd-groups";

import type { AnalysisPreviewOptions } from "../../_lib/analysis-options";
import { gdScopeComplete, type GdScope } from "../../_lib/gd-scope";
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
  const gdGroups = useQuery(gdGroupsQueryOptions("READY"));
  const readyGroups = (gdGroups.data ?? []).flatMap((group) =>
    group.gdb_job_id ? [{ id: group.gdb_job_id, name: group.name }] : [],
  );
  const selected = gdScope.kind === "some" ? gdScope.ids : [];
  const toggleGroup = (id: string, checked: boolean) =>
    onGdScopeChange({
      kind: "some",
      ids: checked ? [...selected, id] : selected.filter((value) => value !== id),
    });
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
        <WizardSection title="지식 그룹">
          <div className="space-y-3 py-2 text-sm">
            <RadioGroup
              value={gdScope.kind}
              onValueChange={(kind) =>
                onGdScopeChange(
                  kind === "some" ? { kind, ids: selected } : { kind: kind as "none" | "all" },
                )
              }
            >
              <Label className="font-normal">
                <RadioGroupItem value="none" />
                사용 안 함
              </Label>
              <Label className="font-normal">
                <RadioGroupItem value="all" />
                전체 사용 — 실행 시점의 사용 가능한 지식 그룹 전체
              </Label>
              <Label className="font-normal">
                <RadioGroupItem value="some" disabled={!readyGroups.length} />
                선택한 그룹만 사용
              </Label>
            </RadioGroup>
            {gdGroups.isError && (
              <p role="alert" className="text-destructive">
                지식 그룹 목록을 불러오지 못했습니다.
              </p>
            )}
            {gdScope.kind === "some" && (
              <div className="max-h-40 space-y-2 overflow-auto rounded-md border p-3">
                {readyGroups.map((group) => (
                  <Label key={group.id} className="font-normal">
                    <Checkbox
                      checked={selected.includes(group.id)}
                      onCheckedChange={(checked) => toggleGroup(group.id, checked === true)}
                    />
                    {group.name}
                  </Label>
                ))}
                {!selected.length && (
                  <p className="text-destructive text-xs">지식 그룹을 하나 이상 선택해 주세요.</p>
                )}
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
