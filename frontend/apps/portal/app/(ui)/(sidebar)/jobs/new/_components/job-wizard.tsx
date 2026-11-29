"use client";

import { useState } from "react";

import { StepProgress, type ArdpStep } from "@/components/ardp/step-progress";
import { useLeaveGuard } from "@/hooks/use-leave-guard";
import type { ConnectionRow } from "@/lib/api/connections";
import { cn } from "@/lib/utils";

import { DEFAULT_ANALYSIS_PREVIEW } from "../_lib/analysis-options";
import type { GdScope } from "../_lib/gd-scope";
import type { JobSourceSelection } from "../_lib/job-source-selection";
import { AnalysisStep } from "./analysis/analysis-step";
import { JobConfirmStep } from "./confirm/job-confirm-step";
import { DestinationStep } from "./destination/destination-step";
import { SourceStep } from "./source/source-step";

const WIZARD_STEPS = [
  { id: "source", label: "Source 설정" },
  { id: "analysis", label: "분석 옵션" },
  { id: "destination", label: "Destination 설정" },
  { id: "confirm", label: "생성 확인" },
] as const;
type WizardStep = (typeof WIZARD_STEPS)[number]["id"];

export function JobWizard() {
  const [step, setStep] = useState<WizardStep>("source");
  const [destination, setDestination] = useState<ConnectionRow | null>(null);
  const [sourceSelection, setSourceSelection] = useState<JobSourceSelection | null>(null);
  const [enrichment, setEnrichment] = useState(true);
  const [governance, setGovernance] = useState(true);
  const [domainExpert, setDomainExpert] = useState(true);
  const [analysisPreview, setAnalysisPreview] = useState(DEFAULT_ANALYSIS_PREVIEW);
  const [gdScope, setGdScope] = useState<GdScope>({ kind: "all" });
  const changeGovernance = (enabled: boolean) => {
    setGovernance(enabled);
    setGdScope({ kind: enabled ? "all" : "none" });
  };
  const changeEnrichment = (enabled: boolean) => {
    setEnrichment(enabled);
    if (!enabled) {
      setDomainExpert(false);
      changeGovernance(false);
    }
  };
  /** 지킬 내용이 있는가. 등록을 마치면 해제되어 이동을 막지 않는다. */
  const [dirty, setDirty] = useState(false);

  useLeaveGuard(dirty, {
    description: "입력한 Job 정보와 선택한 파일이 저장되지 않습니다.",
  });

  /**
   * 단계 전환. 스크롤을 맨 위로 되돌린다.
   *
   * @remarks
   * 입력 단계는 값을 유지하기 위해 `hidden` 으로 전환하므로 스크롤을 직접 초기화한다.
   * Source 단계에서 파일 표까지 내린 위치가 그대로 남아 다음 단계의 첫 입력이 화면 밖.
   */
  function go(next: WizardStep) {
    setStep(next);
    window.scrollTo({ top: 0 });
  }
  const currentIndex = WIZARD_STEPS.findIndex((item) => item.id === step);
  const steps: ArdpStep[] = WIZARD_STEPS.map((item, index) => ({
    ...item,
    state: index === currentIndex ? "current" : index < currentIndex ? "completed" : "waiting",
  }));

  return (
    <>
      <div className="mx-auto mb-6 w-full max-w-3xl px-4 py-2">
        <StepProgress steps={steps} />
      </div>
      <div className={cn(step !== "source" && "hidden")}>
        <SourceStep
          onDirty={setDirty}
          onNext={(selection) => {
            setSourceSelection(selection);
            go("analysis");
          }}
        />
      </div>
      <div className={cn(step !== "analysis" && "hidden")}>
        {sourceSelection ? (
          <AnalysisStep
            enrichment={enrichment}
            governance={governance}
            domainExpert={domainExpert}
            onEnrichmentChange={changeEnrichment}
            onGovernanceChange={changeGovernance}
            onDomainExpertChange={setDomainExpert}
            preview={analysisPreview}
            onPreviewChange={setAnalysisPreview}
            gdScope={gdScope}
            onGdScopeChange={setGdScope}
            onBack={() => go("source")}
            onNext={() => go("destination")}
          />
        ) : null}
      </div>
      <div className={cn(step !== "destination" && "hidden")}>
        {sourceSelection ? (
          <DestinationStep
            destination={destination}
            onChange={setDestination}
            onBack={() => go("analysis")}
            onNext={() => go("confirm")}
          />
        ) : null}
      </div>
      {step === "confirm" && sourceSelection && destination ? (
        <JobConfirmStep
          source={sourceSelection}
          destination={destination}
          enrichment={enrichment}
          governance={governance}
          domainExpert={domainExpert}
          analysisPreview={analysisPreview}
          gdScope={gdScope}
          onBack={() => go("destination")}
          onEditSource={() => go("source")}
          onEditAnalysis={() => go("analysis")}
          onRegistered={() => setDirty(false)}
        />
      ) : null}
    </>
  );
}
