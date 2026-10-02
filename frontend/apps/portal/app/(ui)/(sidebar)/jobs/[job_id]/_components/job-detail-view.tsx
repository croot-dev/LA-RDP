"use client";

import { useQuery } from "@tanstack/react-query";
import { Activity, ChartNoAxesCombined, ClipboardCheck, ScrollText } from "lucide-react";
import { useState } from "react";

import { ErrorRetry } from "@/components/ardp/error-retry";
import { PageHeader } from "@/components/ardp/page-header";
import { StatusBadge } from "@/components/ardp/status-badge";
import { Skeleton } from "@/components/ui/skeleton";
import { Tabs, TabsContent, TabsList, TabsTrigger } from "@/components/ui/tabs";
import { getJobOverview } from "@/lib/api/jobs";

import { STATE_VIEW } from "../../_components/job-ui";
import { JobLogPanel } from "./job-logs";
import { JobProcessingStatus } from "./overview/processing-status";
import { JobReview } from "./review/job-review";

export function JobDetailView({ jobId }: { jobId: string }) {
  const [activeTab, setActiveTab] = useState("status");

  const query = useQuery({
    queryKey: ["job-overview", jobId],
    queryFn: () => getJobOverview(jobId),
    refetchInterval: (query) => (query.state.data?.status === "RUNNING" ? 5000 : false),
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
          <StatusBadge tone={jobState?.tone ?? "waiting"} className="h-7 px-3 text-[13px]">
            {jobState?.label ?? job.status}
          </StatusBadge>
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
            <TabsTrigger
              value="review"
              className="text-muted-foreground after:bg-primary data-[state=active]:text-primary dark:data-[state=active]:text-primary h-12 flex-none gap-2 rounded-none border-0 px-4 group-data-[orientation=horizontal]/tabs:after:bottom-0"
            >
              <ClipboardCheck className="size-4" />
              Review
              <span aria-hidden="true" className="bg-destructive -ml-1 -mt-2 size-2 rounded-full" />
            </TabsTrigger>
            {/* <TabsTrigger
              value="logs"
              className="text-muted-foreground after:bg-primary data-[state=active]:text-primary dark:data-[state=active]:text-primary h-12 flex-none gap-2 rounded-none border-0 px-4 group-data-[orientation=horizontal]/tabs:after:bottom-0"
            >
              <ScrollText className="size-4" />
              Logs
            </TabsTrigger> */}
          </TabsList>
        </div>
        <TabsContent value={activeTab} className="min-w-0 space-y-5">
          {activeTab === "status" ? (
            <JobProcessingStatus
              job={job}
              jobId={Number(jobId)}
              onReview={() => setActiveTab("review")}
            />
          ) : activeTab === "review" ? (
            <JobReview jobId={jobId} />
          ) : activeTab === "logs" ? (
            <JobLogPanel jobId={jobId} />
          ) : null}
        </TabsContent>
      </Tabs>
    </div>
  );
}
