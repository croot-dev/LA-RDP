"use client";

import { DetailRow, JsonBlock } from "@/components/ardp/connection-detail";
import { formatWhen } from "@/lib/format";

import { statusLabel } from "../../overview/pipeline-data";
import type { RunView } from "./model";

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
        </div>
      </div>

      <div className="space-y-2">
        <dl className="@2xl/inspector:grid-cols-[100px_minmax(0,1fr)_100px_minmax(0,1fr)] @2xl/inspector:gap-x-6 grid grid-cols-[100px_minmax(0,1fr)] items-start gap-x-2 gap-y-2 text-xs leading-5">
          <DetailRow label="컴포넌트명" value={run.componentNm} />
          <DetailRow label="컴포넌트 버전" value={run.componentVersion ?? "—"} />
          <DetailRow label="모듈명" value={run.moduleNm} />
          <DetailRow label="상태" value={statusLabel(run.status)} />
          <DetailRow label="시도 순번" value={String(run.attemptSeq)} />
          <DetailRow label="재시도 횟수" value={String(Math.max(0, run.attemptSeq - 1))} />
          <DetailRow label="요청 시각" value={formatWhen(run.requestedAt)} />
          <DetailRow label="완료 시각" value={formatWhen(run.completedAt)} />
          <DetailRow label="입력" value={run.inputUri ?? "—"} copyable={Boolean(run.inputUri)} />
          <DetailRow label="출력" value={run.outputUri ?? "—"} copyable={Boolean(run.outputUri)} />
        </dl>
      </div>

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
      <h4 className="text-xs font-medium">
        Lineage 상세(<code>lineage_info</code>)
      </h4>
      {value && Object.keys(value).length ? (
        <JsonBlock
          label="처리 기록"
          value={JSON.stringify(value, null, 2)}
          className="max-h-none"
        />
      ) : (
        <p className="text-muted-foreground text-xs">처리 기록이 없습니다.</p>
      )}
    </div>
  );
}
