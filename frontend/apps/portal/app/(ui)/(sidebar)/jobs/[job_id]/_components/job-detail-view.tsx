"use client";

import { useQuery } from "@tanstack/react-query";
import { Activity, ChartNoAxesCombined, ClipboardCheck, ScrollText } from "lucide-react";
import { usePathname, useRouter, useSearchParams } from "next/navigation";
import { useState } from "react";

import { PageHeader } from "@/components/ardp/page-header";
import { StatusBadge } from "@/components/ardp/status-badge";
import { Button } from "@/components/ui/button";
import { Skeleton } from "@/components/ui/skeleton";
import { Tabs, TabsContent, TabsList, TabsTrigger } from "@/components/ui/tabs";
import { getJobOverview } from "@/lib/api/jobs";

import { STATE_VIEW, STAGE_LABEL } from "../../_components/job-ui";
import { JobLogPanel } from "./job-logs";
import { JobStepOverview } from "./overview/overview";

import { JobProcessingStatus } from "./overview/processing-status";
import { JobResources } from "./resources/resources";

/**
 * 목록의 단계 식별자를 상세의 STEP 식별자로 옮기는 표.
 *
 * @remarks
 * 수집 단계만 이름이 갈린다. 상세가 mock 을 벗어나 실제 API 를 보게 되면 양쪽 모두
 * `ingest` 가 되므로 이 표는 사라진다.
 */
const STEP_ALIAS: Readonly<Record<string, string>> = { ingest: "collect" };

export function JobDetailView({ jobId }: { jobId: string }) {
  const [activeTab, setActiveTab] = useState("status");

  const router = useRouter();
  const pathname = usePathname();
  const searchParams = useSearchParams();

  // 선택된 STEP 의 출처는 URL 하나다. 화면에 따로 보관하면 주소와 갈려서 링크와
  // 새로고침이 다른 STEP 을 가리킨다.
  const requestedStep = searchParams.get("step");
  const selectedStep = (requestedStep && (STEP_ALIAS[requestedStep] ?? requestedStep)) || "collect";

  // STEP 은 탭에 가까워 히스토리에 쌓지 않는다. 뒤로가기는 목록으로 나간다.
  const selectStep = (id: string) => {
    const next = new URLSearchParams(searchParams);
    next.set("step", id);
    router.replace(`${pathname}?${next}`, { scroll: false });
  };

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
    return (
      <div
        role="alert"
        className="border-destructive/30 bg-destructive/5 text-destructive rounded-lg border p-6 text-sm"
      >
        {query.error.message}
        <Button variant="link" onClick={() => void query.refetch()}>
          다시 시도
        </Button>
      </div>
    );

  const job = query.data;
  const jobState = STATE_VIEW[job.status as keyof typeof STATE_VIEW];
  const steps = Object.entries(STAGE_LABEL).map(([id, label]) => ({
    id: id === "ingest" ? "collect" : id,
    label,
    status: jobState?.label ?? job.status,
  }));
  return (
    <div className="space-y-5">
      <PageHeader
        title="Job 상세"
        description={job.title}
        path={[{ label: "Job", href: "/jobs" }, { label: "Job 상세" }]}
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
            <TabsTrigger
              value="logs"
              className="text-muted-foreground after:bg-primary data-[state=active]:text-primary dark:data-[state=active]:text-primary h-12 flex-none gap-2 rounded-none border-0 px-4 group-data-[orientation=horizontal]/tabs:after:bottom-0"
            >
              <ScrollText className="size-4" />
              Logs
            </TabsTrigger>
          </TabsList>
        </div>
        <TabsContent value={activeTab} className="min-w-0 space-y-5">
          {activeTab === "status" ? (
            <JobProcessingStatus
              job={job}
              jobId={Number(jobId)}
              onReview={() => setActiveTab("review")}
            />
          ) : activeTab === "logs" ? (
            <JobLogPanel jobId={jobId} />
          ) : (
            <>
              <JobStepOverview
                steps={steps}
                jobId={jobId}
                selectedId={selectedStep}
                onSelect={selectStep}
              />
              <JobResources jobId={jobId} stepId={selectedStep} />
            </>
          )}
        </TabsContent>
      </Tabs>
    </div>
  );
}
