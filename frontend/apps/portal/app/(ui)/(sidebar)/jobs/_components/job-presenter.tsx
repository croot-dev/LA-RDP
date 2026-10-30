"use client";

import { useQuery } from "@tanstack/react-query";
import { Clock3 } from "lucide-react";
import Link from "next/link";
import { useState, type ReactNode } from "react";

import { Button } from "@/components/ui/button";
import { useSince } from "@/hooks/use-since";
import type { JobRow } from "@/lib/api/jobs";
import { shouldPollJob } from "@/lib/job-policy";
import { jobDetailsQueryOptions, JOBS_POLL_MS } from "@/lib/queries/jobs";

import { JobCardActions } from "./job-card-actions";
import { JobExecutionMenu } from "./job-execution-actions";
import { JobPipeline } from "./job-pipeline";
import { JobScanSummary } from "./job-scan-summary";
import { JobStatusTag } from "./job-status-tag";
import { stageFailureSummary, focusDetail, type JobAction, type JobPresentation } from "./job-ui";

/** {@link useJobPresenter} 의 인자. */
export interface JobPresenterOptions {
  job: JobRow;
  presentation?: JobPresentation;
  /** 목록형 여부. 파이프라인·조치 영역의 밀도를 결정 */
  compact: boolean;
  onAction: (action: JobAction) => void;
}

/**
 * 목록형과 확장형이 공유하는 조회와 표시 조각.
 *
 * @remarks
 * 단계 조회와 파생값은 여기서 모으고 실행은 JobExecutionMenu에 맡긴다.
 * 각 보기는 반환된 조각을 배치하며 같은 Job의 조회 캐시를 공유한다.
 *
 * @param options - 대상 Job 과 보기 밀도
 * @returns 각 보기가 배치할 표시 조각과 상태값
 */
export function useJobPresenter({ job, presentation, compact, onAction }: JobPresenterOptions) {
  const live = shouldPollJob(job);
  // 목록형은 단계 popover 가 열린 동안만 상세 조회. 그 외엔 목록 응답의 단계 요약으로 표시
  const [inspecting, setInspecting] = useState(false);
  const query = useQuery({
    ...jobDetailsQueryOptions(job.job_id, {
      enabled: (!compact || inspecting) && job.stages.length > 0,
      live,
    }),
    refetchInterval: live ? JOBS_POLL_MS : false,
    staleTime: JOBS_POLL_MS,
  });
  const details = query.data;
  const since = useSince(job.progress?.at, live);
  const failureSummary = stageFailureSummary(job.stages, details);

  const title = (
    <Link href={`/jobs/${job.job_id}`} className="hover:text-primary break-words font-semibold">
      {job.title}
    </Link>
  );
  const identity = <span className="text-muted-foreground text-xs">#{job.job_id}</span>;
  const updated = (
    <span className="text-muted-foreground flex items-center gap-1.5 whitespace-nowrap text-xs">
      <Clock3 className="size-3.5" aria-hidden="true" />
      {since ? since : "업데이트 정보 없음"}
    </span>
  );
  const execution = (
    <JobExecutionMenu
      jobId={job.job_id}
      title={job.title}
      status={job.status}
      held={job.held}
      stages={job.stages}
      showPrimaryAction
    />
  );
  const actions = (
    <JobCardActions
      job={presentation ?? {}}
      failureSummary={failureSummary ?? (job.status === "FAILED" ? "Job 처리 실패" : null)}
      compact={compact}
      onAction={onAction}
    />
  );
  const hasActions = Boolean(
    job.status === "FAILED" ||
    failureSummary ||
    presentation?.issues?.error ||
    presentation?.issues?.failed_files ||
    presentation?.scan,
  );
  const pipeline = presentation?.scan ? (
    <JobScanSummary
      headline={presentation.scan}
      scan={compact ? undefined : presentation.scanDetails}
      pending={query.isLoading}
    />
  ) : (
    <JobPipeline
      stages={job.stages}
      status={job.status}
      held={job.held}
      fileCount={job.file_count}
      details={details}
      compact={compact}
      pending={query.isLoading}
      onInspect={setInspecting}
    />
  );
  // 상세가 아직 없고 단계가 있는 Job 만 오류로 본다. 단계가 없으면 조회 자체를 하지 않는다.
  const detailError: ReactNode =
    query.isError && !details && job.stages.length > 0 ? (
      <div className="text-status-error flex items-center gap-2 text-xs">
        <span>단계 정보를 불러오지 못했습니다.</span>
        <Button type="button" size="xs" variant="ghost" onClick={() => void query.refetch()}>
          다시 시도
        </Button>
      </div>
    ) : null;

  return {
    statusTag: <JobStatusTag job={job} />,
    details,
    focus: focusDetail(presentation?.currentStage, details),
    progress: job.progress?.percent,
    title,
    identity,
    updated,
    execution,
    actions,
    hasActions,
    pipeline,
    detailError,
  };
}
