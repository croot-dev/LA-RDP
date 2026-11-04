"use client";

import { useQuery } from "@tanstack/react-query";
import { ErrorRetry } from "@/components/ardp/error-retry";
import type { LineageRun } from "@/lib/api/lineage";
import { formatDuration, formatWhen } from "@/lib/format";
import { statusLabel } from "../../overview/pipeline-data";
import { analysisInfoQueryOptions } from "../data/queries";
import { Empty, Field } from "./shared";

/** Disclosure가 펼쳐졌을 때만 마운트되어 상세 정보를 조회한다. */
export function AnalysisInfo({ jobId, run }: { jobId: number; run: LineageRun | null }) {
  const query = useQuery(analysisInfoQueryOptions(jobId, run?.run_id ?? "", run?.attempt_seq ?? 0));
  if (!run) return <Empty>분석 실행 정보가 없습니다.</Empty>;
  const info = query.data;
  const endedAt = info?.endedAt ?? run.completed_at;
  const duration =
    info?.startedAt && endedAt ? (Date.parse(endedAt) - Date.parse(info.startedAt)) / 1000 : NaN;
  return (
    <div className="space-y-3">
      {query.isFetching && (
        <p role="status" className="text-muted-foreground text-xs">
          분석 정보를 불러오는 중입니다.
        </p>
      )}
      {query.isError && (
        <ErrorRetry
          variant="inline"
          message={query.error.message}
          onRetry={() => void query.refetch()}
        />
      )}
      <dl className="divide-y">
        <Field label="상태">{statusLabel(info?.status ?? run.status)}</Field>
        {info && (
          <Field label="분석 방식">
            {info.analysisType === "document"
              ? "문서 단위"
              : info.analysisType === "section"
                ? "구간 단위"
                : info.analysisType}
          </Field>
        )}
        {info?.models.map(({ label, value }) => (
          <Field key={label} label={label}>
            {value}
          </Field>
        ))}
        <Field label="요청">{formatWhen(run.requested_at)}</Field>
        {info?.startedAt && <Field label="시작">{formatWhen(info.startedAt)}</Field>}
        <Field label="종료">{formatWhen(endedAt)}</Field>
        {Number.isFinite(duration) && duration >= 0 && (
          <Field label="소요 시간">{formatDuration(duration)}</Field>
        )}
        {info?.options.map(({ label, enabled }) => (
          <Field key={label} label={label}>
            {enabled ? "사용" : "사용 안 함"}
          </Field>
        ))}
      </dl>
      {info?.error && (
        <p role="alert" className="text-destructive break-words text-xs">
          {info.error}
        </p>
      )}
      {Boolean(info?.warnings.length) && (
        <div className="rounded-md border p-3 text-xs">
          <p className="font-medium">분석 시 참고 사항</p>
          <ul className="text-muted-foreground mt-2 list-disc space-y-2 break-words pl-4">
            {info?.warnings.map((warning, index) => (
              <li key={index}>{warning}</li>
            ))}
          </ul>
        </div>
      )}
    </div>
  );
}
