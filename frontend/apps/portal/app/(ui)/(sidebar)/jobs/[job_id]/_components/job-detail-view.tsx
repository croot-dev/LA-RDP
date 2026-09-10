"use client";

import { useQuery } from "@tanstack/react-query";
import { Activity, ChartNoAxesCombined, ClipboardCheck, RotateCcw } from "lucide-react";
import { useSearchParams } from "next/navigation";
import { useState } from "react";

import { PageHeader } from "@/components/ardp/page-header";
import { Badge } from "@/components/ui/badge";
import { Skeleton } from "@/components/ui/skeleton";
import { Tabs, TabsList, TabsTrigger } from "@/components/ui/tabs";
import { getJobOverview } from "@/lib/api/job-detail";

import { JobResources } from "./job-resources";
import { JobStepOverview } from "./job-step-overview";

/**
 * 목록의 단계 식별자를 상세의 STEP 식별자로 옮기는 표.
 *
 * @remarks
 * 수집 단계만 이름이 갈린다. 상세가 mock 을 벗어나 실제 API 를 보게 되면 양쪽 모두
 * `ingest` 가 되므로 이 표는 사라진다.
 */
const STEP_ALIAS: Readonly<Record<string, string>> = { ingest: "collect" };

export function JobDetailView({ jobId }: { jobId: string }) {
  const requestedStep = useSearchParams().get("step");
  // 링크로 들어온 STEP 은 최초 선택만 정한다. 이후 선택은 화면이 갖는다.
  const [selectedStep, setSelectedStep] = useState(
    () => (requestedStep && (STEP_ALIAS[requestedStep] ?? requestedStep)) || "collect",
  );
  const query = useQuery({
    queryKey: ["job-overview", jobId],
    queryFn: () => getJobOverview(jobId),
  });

  if (query.isPending)
    return (
      <div className="space-y-5">
        <Skeleton className="h-24 w-full" />
        <Skeleton className="h-[520px] w-full" />
      </div>
    );
  if (query.isError)
    return (
      <div className="border-destructive/30 bg-destructive/5 text-destructive rounded-lg border p-6 text-sm">
        {query.error.message}
      </div>
    );

  const { job, steps, connections } = query.data;
  return (
    <div className="space-y-5">
      <PageHeader
        title={job.name}
        description={
          <span>
            {job.id} · Run #{job.run} · {job.startedAt}–{job.endedAt}
          </span>
        }
        path={[{ label: "Job", href: "/jobs" }, { label: job.name }]}
        actions={
          <>
            <Badge className="bg-status-success-subtle text-status-success hover:bg-status-success-subtle">
              {job.status}
            </Badge>
          </>
        }
      />
      <Tabs defaultValue="status">
        <TabsList className="bg-muted/50 h-11 w-fit rounded-lg border p-1">
          <TabsTrigger
            value="status"
            className="data-[state=active]:bg-background data-[state=active]:text-primary group h-8 gap-2 rounded-md px-4 data-[state=active]:shadow-sm"
          >
            <Activity className="size-4" />
            실행 현황
          </TabsTrigger>
          <TabsTrigger
            value="analyze"
            className="data-[state=active]:bg-background data-[state=active]:text-primary group h-8 gap-2 rounded-md px-4 data-[state=active]:shadow-sm"
          >
            <ChartNoAxesCombined className="size-4" />
            Analyze
          </TabsTrigger>
          <TabsTrigger
            value="review"
            className="data-[state=active]:bg-background data-[state=active]:text-primary group h-8 gap-2 rounded-md px-4 data-[state=active]:shadow-sm"
          >
            <ClipboardCheck className="size-4" />
            Review
            <span className="bg-background/80 text-muted-foreground group-data-[state=active]:bg-primary/10 group-data-[state=active]:text-primary ml-0.5 rounded-full px-1.5 py-0.5 text-[10px] font-semibold">
              {job.reviewCount}
            </span>
          </TabsTrigger>
        </TabsList>
      </Tabs>
      <JobStepOverview
        steps={steps}
        connections={connections}
        selectedId={selectedStep}
        onSelect={setSelectedStep}
      />
      <JobResources connections={connections} jobId={jobId} stepId={selectedStep} />
    </div>
  );
}
