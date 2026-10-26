import { Check } from "lucide-react";

import { cn } from "@/lib/utils";

type StepState = "completed" | "current" | "waiting" | "failed";

export interface ArdpStep {
  id: string;
  label: string;
  description?: string;
  state: StepState;
}

const stateStyles: Record<StepState, string> = {
  completed: "border-status-success bg-status-success-subtle text-status-success",
  current: "border-primary bg-primary text-primary-foreground ring-4 ring-primary/10",
  waiting: "border-status-waiting-border bg-card text-status-waiting",
  failed: "border-status-error bg-status-error-subtle text-status-error",
};

export function StepProgress({ steps }: { steps: ArdpStep[] }) {
  return (
    <ol
      className="grid w-full"
      style={{ gridTemplateColumns: `repeat(${steps.length}, minmax(0, 1fr))` }}
      aria-label="Job 처리 단계"
    >
      {steps.map((step, index) => (
        <li key={step.id} className="relative min-w-0">
          {index > 0 ? (
            <span
              className={cn(
                "absolute right-1/2 top-4 z-0 h-0.5 w-full",
                step.state === "waiting"
                  ? "bg-border"
                  : step.state === "failed"
                    ? "bg-status-error-solid"
                    : "bg-status-success-solid",
              )}
              aria-hidden="true"
            />
          ) : null}

          <div className="relative z-10 flex flex-col items-center gap-2 px-2 text-center">
            <span
              className={cn(
                "bg-card grid size-8 place-items-center rounded-full border",
                stateStyles[step.state],
              )}
            >
              {step.state === "completed" ? (
                <Check className="size-4" strokeWidth={2.5} />
              ) : (
                <span className="text-xs font-bold">{index + 1}</span>
              )}
            </span>
            <span className="text-foreground break-keep text-xs font-semibold">{step.label}</span>
            {step.description ? (
              <span className="text-muted-foreground line-clamp-1 text-[0.6875rem]">
                {step.description}
              </span>
            ) : null}
          </div>
        </li>
      ))}
    </ol>
  );
}
