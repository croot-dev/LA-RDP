"use client";
/* eslint-disable @typescript-eslint/no-explicit-any */

import { useQuery } from "@tanstack/react-query";
import { useState } from "react";

import { ErrorRetry } from "@/components/ardp/error-retry";
import { Skeleton } from "@/components/ui/skeleton";
import type { JobState } from "@/lib/api/jobs";
import { isJobHeld, shouldPollJob } from "@/lib/job-policy";
import {
  jobConnectionsQueryOptions,
  jobDetailsQueryOptions,
  JOB_DETAILS_POLL_MS,
} from "@/lib/queries/jobs";

import { JobErrorsDialog } from "../../../_components/job-errors-dialog";
import { STATE_VIEW } from "../../../_components/job-ui";
import { ConnectionSummary } from "./connection-summary";
import { GovernanceSummary } from "./governance-summary";
import { JobSummary } from "./job-summary";
import { OutputBrowser } from "./output-browser";
import { StageProgress } from "./stage-progress";

export function JobProcessingStatus({ jobId, job }: { jobId: number; job: any }) {
  const live = shouldPollJob(job);
  const [errorStage, setErrorStage] = useState<string | null>(null);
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
        <GovernanceSummary scenario={job.status} />
      </div>
      <ConnectionSummary
        job={job}
        sources={connections.data?.items ?? []}
        pending={connections.isPending}
        error={connections.isError ? connections.error.message : null}
        onRetry={() => void connections.refetch()}
      />
      {details.isError ? (
        <ErrorRetry message={details.error.message} onRetry={() => void details.refetch()} />
      ) : details.isPending ? (
        <Skeleton className="h-72 w-full" />
      ) : (
        <StageProgress
          stages={details.data.stages}
          scenario={job.status}
          held={isJobHeld(job)}
          stateLabel={stateLabel}
          onErrors={setErrorStage}
        />
      )}
      <JobErrorsDialog
        jobId={jobId}
        jobTitle={job.title}
        open={errorStage !== null}
        onOpenChange={(open) => {
          if (!open) setErrorStage(null);
        }}
        initialStageId={errorStage ?? ""}
        live={live}
      />
      <OutputBrowser
        key={jobId}
        jobId={jobId}
        scenario={job.status}
        held={isJobHeld(job)}
      />
    </div>
  );
}
