"use client";

import { TriangleAlert } from "lucide-react";

import { JsonBlock } from "@/components/ardp/connection-detail";
import { formatWhen } from "@/lib/format";

import { statusLabel } from "../overview/pipeline-data";
import { fallbackLabel, type RunView } from "./model";

/** {@link RunDetail} 의 props. */
export interface RunDetailProps {
  run: RunView;
}

/**
 * 선택 단계 상세. 실행 정보와 lineage_info 코드 뷰.
 *
 * @remarks
 * `requested_at` 은 요청 시각이라 처리 시작 시각으로 표시하지 않음.
 */
export function RunDetail({ run }: RunDetailProps) {
  return (
    <section className="space-y-3" aria-label={`${run.label} 상세`}>
      <div className="flex flex-wrap items-start justify-between gap-2">
        <div className="min-w-0 space-y-0.5">
          <h3 className="text-sm font-semibold">
            {run.label}
            {run.detail ? (
              <span className="text-muted-foreground font-normal"> · {run.detail}</span>
            ) : null}
          </h3>
          <p className="text-muted-foreground text-xs">
            {run.componentNm}
            {run.componentVersion ? ` ${run.componentVersion}` : ""} · {statusLabel(run.status)}
          </p>
        </div>
      </div>

      <dl className="grid grid-cols-[72px_minmax(0,1fr)] gap-x-3 gap-y-1.5 text-xs leading-5 xl:grid-cols-[72px_minmax(0,1fr)_72px_minmax(0,1fr)]">
        <dt className="text-muted-foreground">요청 시각</dt>
        <dd className="tabular-nums">{formatWhen(run.requestedAt)}</dd>
        <dt className="text-muted-foreground">완료 시각</dt>
        <dd className="tabular-nums">{formatWhen(run.completedAt)}</dd>
      </dl>

      <LineageInfo value={run.lineageInfo} />
    </section>
  );
}

/**
 * API에서 파싱한 lineage_info 객체의 JSON 뷰.
 *
 * @remarks
 * `steps` 는 작업 목록에서 따로 표시하므로 제외.
 */
function LineageInfo({ value }: { value: RunView["lineageInfo"] }) {
  const rest = value
    ? Object.fromEntries(Object.entries(value).filter(([key]) => key !== "steps"))
    : null;
  return (
    <div className="space-y-2">
      <h4 className="text-xs font-medium">Lineage 상세</h4>
      {rest && Object.keys(rest).length ? (
        <JsonBlock label="처리 기록" value={JSON.stringify(rest, null, 2)} className="max-h-none" />
      ) : (
        <p className="text-muted-foreground text-xs">처리 기록이 없습니다.</p>
      )}
    </div>
  );
}
