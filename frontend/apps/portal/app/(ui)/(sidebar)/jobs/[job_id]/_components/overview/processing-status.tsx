"use client";

import { useQuery } from "@tanstack/react-query";
import { useState } from "react";

import { ErrorRetry } from "@/components/ardp/error-retry";
import { Skeleton } from "@/components/ui/skeleton";
import type { JobState, JobOverview } from "@/lib/api/jobs";
import { isJobHeld, shouldPollJob } from "@/lib/job-policy";
import { jobDetailsQueryOptions } from "@/lib/queries/jobs";

import { JobErrorsDialog } from "../../../_components/job-errors-dialog";
import { STATE_VIEW } from "../../../_components/job-ui";
import { JobSummary } from "./job-summary";
import { OutputBrowser } from "./output-browser";
import { StageProgress } from "./stage-progress";
import { useStageExecution } from "./use-stage-execution";

export function JobProcessingStatus({ job }: { job: JobOverview }) {
  const jobId = job.job_id;
  const live = shouldPollJob(job);
  const [errorStage, setErrorStage] = useState<string | null>(null);
  const details = useQuery(jobDetailsQueryOptions(jobId, { enabled: true, live }));
  const execution = useStageExecution(job, details.data?.stages ?? []);
  const inactive = job.status === "FAILED" || job.status === "CANCELED";
  const stateLabel = (value: JobState) =>
    value === "DRAFT" && inactive ? "미수행" : (STATE_VIEW[value]?.label ?? value);
  return (
    <div className="space-y-3">
      <JobSummary
        key={jobId}
        job={job}
        statusLabel={stateLabel(job.status)}
        stages={details.isError ? undefined : details.data?.stages}
      />
      {details.isError ? (
        <ErrorRetry message={details.error.message} onRetry={() => void details.refetch()} />
      ) : details.isPending ? (
        <Skeleton className="h-72 w-full" />
      ) : (
        <StageProgress
          stages={details.data.stages}
          job={job}
          stateLabel={stateLabel}
          onErrors={setErrorStage}
          onExecute={(stageId, action) => void execution.execute(stageId, action)}
          busy={execution.busy}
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
      <OutputBrowser jobId={jobId} scenario={job.status} held={isJobHeld(job)} />
    </div>
  );
}
