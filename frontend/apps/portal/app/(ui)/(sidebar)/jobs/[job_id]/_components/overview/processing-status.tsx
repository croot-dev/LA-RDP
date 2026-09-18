"use client";
/* eslint-disable @typescript-eslint/no-explicit-any */

import { useQuery } from "@tanstack/react-query";

import { Button } from "@/components/ui/button";
import { Skeleton } from "@/components/ui/skeleton";
import type { JobState } from "@/lib/api/jobs";
import {
  jobConnectionsQueryOptions,
  jobDetailsQueryOptions,
  JOB_DETAILS_POLL_MS,
} from "@/lib/queries/jobs";

import { STATE_VIEW } from "../../../_components/job-ui";
import { ConnectionSummary } from "./connection-summary";
import { GovernanceSummary } from "./governance-summary";
import { JobSummary } from "./job-summary";
import { OutputBrowser } from "./output-browser";
import { StageProgress } from "./stage-progress";

export function JobProcessingStatus({
  jobId,
  job,
  onReview,
}: {
  jobId: number;
  job: any;
  onReview: () => void;
}) {
  const live = job.status === "RUNNING";
  const details = useQuery(jobDetailsQueryOptions(jobId, { enabled: true, live }));
  const connections = useQuery({
    ...jobConnectionsQueryOptions(jobId),
    refetchInterval: live ? JOB_DETAILS_POLL_MS : false,
  });
  const inactive = job.status === "FAILED" || job.status === "CANCELED";
  const stateLabel = (value: JobState) =>
    value === "DRAFT" && inactive ? "미수행" : (STATE_VIEW[value]?.label ?? value);
  return (
    <div className="space-y-3">
      <div className="grid gap-3 xl:grid-cols-[minmax(0,1fr)_300px]">
        <JobSummary job={job} statusLabel={stateLabel(job.status)} />
        <GovernanceSummary scenario={job.status} onReview={onReview} />
      </div>
      <ConnectionSummary
        job={job}
        sources={connections.data?.items ?? []}
        pending={connections.isPending}
        error={connections.isError ? connections.error.message : null}
        onRetry={() => void connections.refetch()}
      />
      {details.isError ? (
        <div role="alert" className="text-status-error rounded-xl border p-4 text-sm">
          {details.error.message}
          <Button variant="link" onClick={() => void details.refetch()}>
            다시 시도
          </Button>
        </div>
      ) : details.isPending ? (
        <Skeleton className="h-72 w-full" />
      ) : (
        <StageProgress stages={details.data.stages} scenario={job.status} stateLabel={stateLabel} />
      )}
      <OutputBrowser
        key={jobId}
        jobId={jobId}
        stages={details.data?.stages ?? []}
        scenario={job.status}
      />
    </div>
  );
}
