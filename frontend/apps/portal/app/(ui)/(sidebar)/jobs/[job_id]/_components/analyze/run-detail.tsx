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
 * 선택 단계 상세. 실행 정보와 status_msg 코드 뷰.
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
        <dd className="tabular-nums">{formatWhen(run.requestedAt, { fallback: "기록 없음" })}</dd>
        <dt className="text-muted-foreground">완료 시각</dt>
        <dd className="tabular-nums">{formatWhen(run.completedAt, { fallback: "기록 없음" })}</dd>
        {run.models.length ? (
          <>
            <dt className="text-muted-foreground">사용 모델</dt>
            <dd className="space-y-0.5">
              {run.models.map((item, index) => (
                <p key={`${item.task}:${index}`} className="break-all">
                  <span className="font-medium">{item.models.join(", ")}</span>
                  <span className="text-muted-foreground"> · {item.task}</span>
                </p>
              ))}
            </dd>
          </>
        ) : null}
        {run.methods.length ? (
          <>
            <dt className="text-muted-foreground">처리 방식</dt>
            <dd className="space-y-0.5">
              {run.methods.map((item, index) => (
                <p key={`${item.task}:${index}`} className="break-all">
                  {item.label} <span className="font-medium">{item.value}</span>
                  <span className="text-muted-foreground"> · {item.task}</span>
                </p>
              ))}
            </dd>
          </>
        ) : null}
      </dl>

      {run.fallbacks.length ? (
        <div
          role="note"
          className="border-status-review-border bg-status-review-subtle/50 space-y-1 rounded-md border px-3 py-2 text-xs"
        >
          <p className="text-status-review flex items-center gap-1.5 font-medium">
            <TriangleAlert aria-hidden="true" className="size-3.5" />
            일부 처리에 대체 방식을 사용했습니다
          </p>
          <ul className="space-y-0.5">
            {run.fallbacks.map((item, index) => (
              <li key={`${item.task}:${index}`}>
                {item.task} · {item.reason ? fallbackLabel(item.reason) : "사유 기록 없음"}
                {item.reason && fallbackLabel(item.reason) !== item.reason ? (
                  <span className="text-muted-foreground"> ({item.reason})</span>
                ) : null}
              </li>
            ))}
          </ul>
        </div>
      ) : null}

      <StatusMessage value={run.statusMessage} />
    </section>
  );
}

/** JSON이면 들여쓰기하고, 평문·잘못된 JSON은 받은 문자열 그대로 표시한다. */
function StatusMessage({ value }: { value: string | null }) {
  let text = value ?? "";
  try {
    text = JSON.stringify(JSON.parse(text), null, 2);
  } catch {
    // 실패 메시지는 일반 텍스트일 수 있다.
  }
  return (
    <div className="space-y-2">
      <h4 className="text-xs font-medium">처리 기록 · status_msg</h4>
      {value ? (
        <JsonBlock label="처리 기록" value={text} className="max-h-none" />
      ) : (
        <p className="text-muted-foreground text-xs">처리 기록이 없습니다.</p>
      )}
    </div>
  );
}
