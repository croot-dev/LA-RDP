"use client";

import { useState } from "react";

import { StepProgress, type ArdpStep } from "@/components/ardp/step-progress";
import { useLeaveGuard } from "@/hooks/use-leave-guard";
import { cn } from "@/lib/utils";

import { DestinationStep } from "./destination-step";
import type { JobSourceSelection } from "./job-source-selection";
import { SourceStep } from "./source-step";

export function JobWizard() {
  const [step, setStep] = useState<"source" | "destination">("source");
  const [sourceSelection, setSourceSelection] = useState<JobSourceSelection | null>(null);
  /** 지킬 내용이 있는가. 등록을 마치면 해제되어 이동을 막지 않는다. */
  const [dirty, setDirty] = useState(false);

  useLeaveGuard(dirty, {
    description: "입력한 Job 정보와 선택한 파일이 저장되지 않습니다.",
  });

  /**
   * 단계 전환. 스크롤을 맨 위로 되돌린다.
   *
   * @remarks
   * 두 단계가 같은 라우트에서 `hidden` 으로만 갈리므로 라우터의 스크롤 처리가 미동작.
   * Source 단계에서 파일 표까지 내린 위치가 그대로 남아 다음 단계의 첫 입력이 화면 밖.
   */
  function go(next: "source" | "destination") {
    setStep(next);
    window.scrollTo({ top: 0 });
  }
  const steps: ArdpStep[] = [
    { id: "source", label: "Source 설정", state: step === "source" ? "current" : "completed" },
    {
      id: "destination",
      label: "Destination 설정",
      state: step === "destination" ? "current" : "waiting",
    },
  ];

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
            go("destination");
          }}
        />
      </div>
      <div className={cn(step !== "destination" && "hidden")}>
        {sourceSelection ? (
          <DestinationStep
            sourceSelection={sourceSelection}
            onBack={() => go("source")}
            // 등록이 끝나면 지킬 것이 없다. 목록으로 가는 길을 막지 않는다.
            onRegistered={() => setDirty(false)}
          />
        ) : null}
      </div>
    </>
  );
}
