"use client";

import { StatusBadge } from "@/components/ardp/status-badge";
import { TableCell, TableRow } from "@/components/ui/table";
import type { JobRow } from "@/lib/api/jobs";

import { JobProgress, useJobPresenter } from "./job-presenter";
import type { JobAction, JobPresentation } from "./job-ui";

/** {@link JobListRow} 의 props. */
export interface JobListRowProps {
  job: JobRow;
  /** 서버 응답에 없는 보조 표시 데이터. 미지정 시 해당 영역 미렌더링 */
  presentation?: JobPresentation;
  onAction: (action: JobAction) => void;
}

/**
 * 목록형 Job 행.
 *
 * @remarks
 * `<tbody>` 안에서만 사용 가능 — 최상위가 `<tr>` 이다. 확장형은 {@link JobCard} 가 담당하고
 * 조회·조작은 {@link useJobPresenter} 가 공유한다.
 *
 * 열 구성은 {@link JobList} 의 헤더와 짝이다. 한쪽만 늘리면 열이 어긋난다.
 */
export function JobListRow({ job, presentation, onAction }: JobListRowProps) {
  const {
    view,
    progress,
    title,
    identity,
    updated,
    runButton,
    menu,
    actions,
    hasActions,
    pipeline,
    detailError,
  } = useJobPresenter({ job, presentation, compact: true, onAction });

  return (
    <TableRow>
      <TableCell className="min-w-48 max-w-80 whitespace-normal py-4">
        <div className="space-y-1">
          {title}
          <div className="flex items-center gap-2">
            {identity}
            {hasActions ? actions : null}
          </div>
        </div>
      </TableCell>
      <TableCell>
        <div className="flex flex-wrap gap-1">
          {job.held ? (
            <StatusBadge tone="waiting">중지</StatusBadge>
          ) : (
            <StatusBadge tone={view.tone}>{view.label}</StatusBadge>
          )}
        </div>
      </TableCell>
      <TableCell className="min-w-40">
        <JobProgress percent={progress} status={job.status} held={job.held} compact />
      </TableCell>
      <TableCell>
        {pipeline}
        {detailError}
      </TableCell>
      <TableCell>{updated}</TableCell>
      <TableCell className="text-right">
        <div className="flex items-center justify-end gap-1">
          {runButton}
          {menu}
        </div>
      </TableCell>
    </TableRow>
  );
}
