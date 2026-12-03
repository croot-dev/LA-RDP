"use client";

import { RotateCcw } from "lucide-react";
import { useState, type CSSProperties } from "react";

import { Button } from "@/components/ui/button";
import { Input } from "@/components/ui/input";
import { Slider } from "@/components/ui/slider";

import {
  CONFIDENCE_COLORS,
  DEFAULT_CONFIDENCE_THRESHOLDS,
  type ConfidenceThresholdValues,
} from "../../_lib/confidence";
import { WizardSection } from "../wizard-section";

function BoundaryInput({
  label,
  value,
  min,
  max,
  onChange,
}: {
  label: string;
  value: number;
  min: number;
  max: number;
  onChange: (value: number) => void;
}) {
  const [draft, setDraft] = useState<string | null>(null);
  const number = draft === null || draft.trim() === "" ? NaN : Number(draft);
  const invalid = draft !== null && (!Number.isFinite(number) || number < min || number > max);
  return (
    <label className="block space-y-2">
      <span className="text-muted-foreground text-xs">{label}</span>
      <Input
        type="text"
        inputMode="decimal"
        className="h-10 font-mono text-base tabular-nums"
        value={draft ?? value.toFixed(2)}
        aria-invalid={invalid}
        onChange={(event) => setDraft(event.target.value)}
        onBlur={() => {
          if (draft !== null && Number.isFinite(number))
            onChange(Math.round(Math.min(max, Math.max(min, number)) * 100) / 100);
          setDraft(null);
        }}
        onKeyDown={(event) => {
          if (event.key === "Enter") {
            event.preventDefault();
            event.currentTarget.blur();
          }
          if (event.key === "Escape") {
            event.preventDefault();
            setDraft(null);
          }
        }}
      />
      <span className={invalid ? "text-destructive text-xs" : "text-muted-foreground text-xs"}>
        {min.toFixed(2)} ~ {max.toFixed(2)}
      </span>
    </label>
  );
}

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
      description="추출 결과를 낮음·보통·높음으로 구분할 기준을 설정합니다."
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
            thumbLabels={["보통 시작 신뢰점수", "높음 시작 신뢰점수"]}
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
        <div className="grid gap-3 sm:grid-cols-3">
          <div
            className="space-y-3 rounded-lg border border-t-4 p-4"
            style={{ borderTopColor: CONFIDENCE_COLORS.low }}
          >
            <h3 className="text-sm font-semibold">낮음</h3>
            <p className="font-mono text-lg tabular-nums">0.00 ~ {yellow.toFixed(2)}</p>
            <p className="text-muted-foreground text-xs">
              {yellow.toFixed(2)} 미만 · 보통 시작값에 따라 자동 적용
            </p>
          </div>
          <div
            className="space-y-3 rounded-lg border border-t-4 p-4"
            style={{ borderTopColor: CONFIDENCE_COLORS.medium }}
          >
            <h3 className="text-sm font-semibold">보통</h3>
            <BoundaryInput
              label="시작 점수"
              value={yellow}
              min={0}
              max={Math.round((green - 0.01) * 100) / 100}
              onChange={(next) => onChange([next, green])}
            />
            <p className="text-muted-foreground text-xs">
              {yellow.toFixed(2)} 이상 ~ {green.toFixed(2)} 미만
            </p>
          </div>
          <div
            className="space-y-3 rounded-lg border border-t-4 p-4"
            style={{ borderTopColor: CONFIDENCE_COLORS.high }}
          >
            <h3 className="text-sm font-semibold">높음</h3>
            <BoundaryInput
              label="시작 점수"
              value={green}
              min={Math.round((yellow + 0.01) * 100) / 100}
              max={1}
              onChange={(next) => onChange([yellow, next])}
            />
            <p className="text-muted-foreground text-xs">{green.toFixed(2)} 이상 ~ 1.00</p>
          </div>
        </div>
      </div>
    </WizardSection>
  );
}
