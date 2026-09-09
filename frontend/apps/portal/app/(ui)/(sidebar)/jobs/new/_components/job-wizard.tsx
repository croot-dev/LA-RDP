"use client";

import { useState } from "react";

import { StepProgress, type ArdpStep } from "@/components/ardp/step-progress";
import { cn } from "@/lib/utils";

import { DestinationStep } from "./destination-step";
import type { JobSourceSelection } from "./job-source-selection";
import { SourceStep } from "./source-step";

export function JobWizard() {
  const [step, setStep] = useState<"source" | "destination">("source");
  const [sourceSelection, setSourceSelection] = useState<JobSourceSelection | null>(null);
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
          onNext={(selection) => {
            setSourceSelection(selection);
            setStep("destination");
          }}
        />
      </div>
      <div className={cn(step !== "destination" && "hidden")}>
        {sourceSelection ? (
          <DestinationStep
            sourceSelection={sourceSelection}
            onBack={() => setStep("source")}
          />
        ) : null}
      </div>
    </>
  );
}
