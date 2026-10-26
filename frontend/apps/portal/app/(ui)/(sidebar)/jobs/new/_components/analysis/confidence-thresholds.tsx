"use client";

import { RotateCcw } from "lucide-react";
import type { CSSProperties } from "react";

import { Button } from "@/components/ui/button";
import { Slider } from "@/components/ui/slider";

import {
  CONFIDENCE_COLORS,
  DEFAULT_CONFIDENCE_THRESHOLDS,
  type ConfidenceThresholdValues,
} from "../../_lib/confidence";
import { ConfidenceLegend } from "../confidence-legend";
import { WizardSection } from "../wizard-section";

export function ConfidenceThresholds({
  value,
  onChange,
}: {
  value: ConfidenceThresholdValues;
  onChange: (value: ConfidenceThresholdValues) => void;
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
              "--confidence-gradient": `linear-gradient(to right, ${CONFIDENCE_COLORS.low} 0% ${yellow * 100}%, ${CONFIDENCE_COLORS.medium} ${yellow * 100}% ${green * 100}%, ${CONFIDENCE_COLORS.high} ${green * 100}% 100%)`,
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
