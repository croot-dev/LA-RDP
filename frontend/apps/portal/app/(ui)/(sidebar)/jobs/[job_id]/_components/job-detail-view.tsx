"use client";

import { useQuery } from "@tanstack/react-query";
import { Activity, ChartNoAxesCombined } from "lucide-react";
import { useState } from "react";

import { ErrorRetry } from "@/components/ardp/error-retry";
import { PageHeader } from "@/components/ardp/page-header";
import { StatusBadge } from "@/components/ardp/status-badge";
import { Skeleton } from "@/components/ui/skeleton";
import { Tabs, TabsContent, TabsList, TabsTrigger } from "@/components/ui/tabs";
import { getJobOverview } from "@/lib/api/jobs";
import { isJobHeld, shouldPollJob } from "@/lib/job-policy";
import { JOB_DETAILS_POLL_MS } from "@/lib/queries/jobs";

import { JobExecutionMenu } from "../../_components/job-execution-actions";
import { STATE_VIEW } from "../../_components/job-ui";
import { JobLogPanel } from "./job-logs";
import { JobProcessingStatus } from "./overview/processing-status";

export function JobDetailView({ jobId }: { jobId: string }) {
  const [activeTab, setActiveTab] = useState("status");

  const query = useQuery({
    queryKey: ["job-overview", jobId],
    queryFn: () => getJobOverview(jobId),
    refetchInterval: (query) =>
      query.state.data && shouldPollJob(query.state.data)
        ? JOB_DETAILS_POLL_MS
        : false,
  });

  if (query.isPending)
    return (
      <div className="space-y-5">
        <Skeleton className="h-24 w-full" />
        <Skeleton className="h-[520px] w-full" />
      </div>
    );
  if (query.isError)
    return <ErrorRetry message={query.error.message} onRetry={() => void query.refetch()} />;

  const job = query.data;
  const jobState = STATE_VIEW[job.status as keyof typeof STATE_VIEW];
  return (
    <div className="space-y-5">
      <PageHeader
        title="Job 상세"
        description={job.title}
        path={[{ label: "Job" }, { label: "Job 목록", href: "/jobs" }, { label: "Job 상세" }]}
        actions={
          <>
            {isJobHeld(job) ? (
              <StatusBadge tone="waiting">중지</StatusBadge>
            ) : (
              <StatusBadge tone={jobState?.tone ?? "waiting"} className="h-7 px-3 text-[13px]">
                {jobState?.label ?? job.status}
              </StatusBadge>
            )}
            <JobExecutionMenu
              jobId={Number(jobId)}
              title={job.title}
              status={job.status}
              held={isJobHeld(job)}
            />
          </>
        }
      />
      <Tabs value={activeTab} onValueChange={setActiveTab} className="min-w-0 gap-5">
        <div className="overflow-x-auto border-b">
          <TabsList
            variant="line"
            className="w-max min-w-full justify-start gap-2 p-0 group-data-[orientation=horizontal]/tabs:h-12"
            aria-label="Job 상세 보기"
          >
            <TabsTrigger
              value="status"
              className="text-muted-foreground after:bg-primary data-[state=active]:text-primary dark:data-[state=active]:text-primary h-12 flex-none gap-2 rounded-none border-0 px-4 group-data-[orientation=horizontal]/tabs:after:bottom-0"
            >
              <Activity className="size-4" />
              처리 현황
            </TabsTrigger>
            <TabsTrigger
              value="analyze"
              className="text-muted-foreground after:bg-primary data-[state=active]:text-primary dark:data-[state=active]:text-primary h-12 flex-none gap-2 rounded-none border-0 px-4 group-data-[orientation=horizontal]/tabs:after:bottom-0"
            >
              <ChartNoAxesCombined className="size-4" />
              Analyze
            </TabsTrigger>
          </TabsList>
        </div>
        <TabsContent value={activeTab} className="min-w-0 space-y-5">
          {activeTab === "status" ? (
            <JobProcessingStatus job={job} jobId={Number(jobId)} />
          ) : activeTab === "logs" ? (
            <JobLogPanel jobId={jobId} />
          ) : null}
        </TabsContent>
      </Tabs>
    </div>
  );
}
