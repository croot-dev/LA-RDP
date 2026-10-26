"use client";

import { RotateCcw } from "lucide-react";
import type { CSSProperties } from "react";

import { Button } from "@/components/ui/button";
import { Slider } from "@/components/ui/slider";
import { cn } from "@/lib/utils";

import { DEFAULT_CONFIDENCE_THRESHOLDS } from "./analysis-options";
import { WizardSection } from "./wizard-section";

export function ConfidenceThresholds({
  value,
  onChange,
}: {
  value: [number, number];
  onChange: (value: [number, number]) => void;
}) {
  const [yellow, green] = value;
  return (
    <WizardSection
      title="추출 신뢰점수"
      description="두 경계값을 움직여 신뢰점수의 색상 구간을 설정합니다."
      action={
        <Button
          type="button"
          variant="ghost"
          size="sm"
          aria-label="추출 신뢰점수 기본값으로 복원"
          onClick={() => onChange([...DEFAULT_CONFIDENCE_THRESHOLDS])}
        >
          <RotateCcw aria-hidden="true" className="size-3.5" />
          기본값
        </Button>
      }
    >
      <div className="space-y-4">
        <div
          className="px-2"
          style={
            {
              "--confidence-gradient": `linear-gradient(to right, var(--color-red-500) 0% ${yellow * 100}%, var(--color-amber-400) ${yellow * 100}% ${green * 100}%, var(--color-green-500) ${green * 100}% 100%)`,
            } as CSSProperties
          }
        >
          <Slider
            value={value}
            onValueChange={(next) => onChange([next[0]!, next[1]!])}
            min={0}
            max={1}
            step={0.01}
            minStepsBetweenThumbs={1}
            thumbLabels={["Yellow 시작 신뢰점수", "Green 시작 신뢰점수"]}
            className="h-7 [&_[data-slot=slider-range]]:bg-transparent [&_[data-slot=slider-track]]:h-2.5 [&_[data-slot=slider-track]]:[background:var(--confidence-gradient)]"
          />
          <div
            aria-hidden="true"
            className="text-muted-foreground mt-1 flex justify-between text-[11px] tabular-nums"
          >
            <span>0.00</span>
            <span>1.00</span>
          </div>
        </div>
        <ConfidenceLegend value={value} />
      </div>
    </WizardSection>
  );
}

export function ConfidenceLegend({
  value: [yellow, green],
  layout = "inline",
}: {
  value: [number, number];
  layout?: "inline" | "summary";
}) {
  const ranges = [
    { label: "Red · 낮음", color: "bg-red-500", range: `${yellow.toFixed(2)} 미만` },
    {
      label: "Yellow · 보통",
      color: "bg-amber-400",
      range: `${yellow.toFixed(2)} 이상 · ${green.toFixed(2)} 미만`,
    },
    { label: "Green · 높음", color: "bg-green-500", range: `${green.toFixed(2)} 이상` },
  ];
  return (
    <dl
      className={cn(
        "grid gap-3",
        layout === "summary" ? "@min-[44rem]:grid-cols-3 @min-[44rem]:gap-x-6" : "sm:grid-cols-3",
      )}
    >
      {ranges.map(({ label, color, range }) => (
        <div
          key={label}
          className={cn(
            "flex flex-wrap items-center gap-x-2 gap-y-1 text-xs",
            layout === "summary" && "@min-[44rem]:block justify-between leading-5",
          )}
        >
          <dt className="flex items-center gap-2 font-medium">
            <span aria-hidden="true" className={`size-2 shrink-0 rounded-full ${color}`} />
            {label}
          </dt>
          <dd
            className={cn(
              "text-muted-foreground tabular-nums",
              layout === "summary" && "@min-[44rem]:mt-1",
            )}
          >
            {range}
          </dd>
        </div>
      ))}
    </dl>
  );
}
