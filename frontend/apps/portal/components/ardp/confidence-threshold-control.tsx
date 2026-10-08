"use client";

import { Button } from "@/components/ui/button";
import { Slider } from "@/components/ui/slider";
import { DEFAULT_CONFIDENCE_THRESHOLDS, type ConfidenceThresholds } from "@/lib/confidence";

export interface ConfidenceCounts {
  green: number;
  yellow: number;
  red: number;
  unknown: number;
}

export interface ConfidenceThresholdControlProps {
  value: ConfidenceThresholds;
  onChange: (value: ConfidenceThresholds) => void;
  counts: ConfidenceCounts;
  disabled?: boolean;
  updating?: boolean;
  description?: string;
}

/** 분류 경계와 집계를 함께 보여준다. 점수 자체나 서버 판정은 변경하지 않는다. */
export function ConfidenceThresholdControl({
  value,
  onChange,
  counts,
  disabled = false,
  updating = false,
  description,
}: ConfidenceThresholdControlProps) {
  return (
    <section
      aria-label="신뢰도 표시 기준"
      className="bg-muted/30 space-y-3 rounded-md border px-3 py-2 text-xs"
    >
      <div className="flex flex-wrap items-center gap-2">
        <h3 className="font-semibold">신뢰도 표시 기준</h3>
        <span className="text-muted-foreground">화면 설정 · 원본 판정과 별도</span>
        <Button
          type="button"
          size="xs"
          variant="ghost"
          className="ml-auto"
          disabled={disabled}
          onClick={() => onChange({ ...DEFAULT_CONFIDENCE_THRESHOLDS })}
        >
          초기화
        </Button>
      </div>
      <div className="flex flex-wrap items-center gap-x-6 gap-y-3">
        <div className="min-w-48 max-w-sm flex-1 space-y-2">
          <div className="flex justify-between tabular-nums">
            <span>주의 시작 {value.yellowMin.toFixed(2)}</span>
            <span>높음 시작 {value.greenMin.toFixed(2)}</span>
          </div>
          <Slider
            value={[value.yellowMin, value.greenMin]}
            min={0}
            max={1}
            step={0.01}
            minStepsBetweenThumbs={1}
            disabled={disabled}
            thumbLabels={["주의 분류 시작 임계값", "높음 분류 시작 임계값"]}
            onValueChange={([yellowMin, greenMin]) => onChange({ yellowMin, greenMin })}
          />
          <p className="text-muted-foreground">
            낮음 &lt; {value.yellowMin.toFixed(2)} · 주의 &lt; {value.greenMin.toFixed(2)} · 높음 ≥{" "}
            {value.greenMin.toFixed(2)}
          </p>
        </div>
        <dl className="flex flex-wrap gap-x-5 gap-y-1 tabular-nums" aria-busy={updating}>
          <div>
            <dt className="text-status-success">높음</dt>
            <dd className="font-semibold">{counts.green.toLocaleString()}개</dd>
          </div>
          <div>
            <dt className="text-status-review">주의</dt>
            <dd className="font-semibold">{counts.yellow.toLocaleString()}개</dd>
          </div>
          <div>
            <dt className="text-status-error">낮음</dt>
            <dd className="font-semibold">{counts.red.toLocaleString()}개</dd>
          </div>
          <div>
            <dt className="text-muted-foreground">점수 없음</dt>
            <dd className="font-semibold">{counts.unknown.toLocaleString()}개</dd>
          </div>
        </dl>
      </div>
      {description ? <p className="text-muted-foreground">{description}</p> : null}
    </section>
  );
}
