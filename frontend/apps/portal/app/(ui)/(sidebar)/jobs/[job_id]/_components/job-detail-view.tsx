"use client";

import { useQuery } from "@tanstack/react-query";
import { Activity, ChartNoAxesCombined, ClipboardCheck } from "lucide-react";
import { usePathname, useRouter, useSearchParams } from "next/navigation";
import { useState } from "react";

import { ErrorRetry } from "@/components/ardp/error-retry";
import { PageHeader } from "@/components/ardp/page-header";
import { StatusBadge } from "@/components/ardp/status-badge";
import { Skeleton } from "@/components/ui/skeleton";
import { Tabs, TabsContent, TabsList, TabsTrigger } from "@/components/ui/tabs";
import { useConfirm } from "@/hooks/use-confirm";
import { getJobOverview } from "@/lib/api/jobs";
import { isJobHeld, shouldPollJob } from "@/lib/job-policy";
import { JOB_DETAILS_POLL_MS } from "@/lib/queries/jobs";

import { JobExecutionMenu } from "../../_components/job-execution-actions";
import { STATE_VIEW } from "../../_components/job-ui";
import { AnalyzeView } from "./analyze/analyze-view";
import { JobProcessingStatus } from "./overview/processing-status";
import { CandidateReviewView } from "./review/candidate-review-view";
import type { CandidateReviewState } from "./review/review-model";

/** URL 의 `tab` 으로 열 수 있는 탭. Analyze 의 직접 링크(`?tab=analyze&doc=…`)가 쓴다 */
const TABS = ["status", "analyze", "review"] as const;

export function JobDetailView({ jobId }: { jobId: string }) {
  const router = useRouter();
  const pathname = usePathname();
  const params = useSearchParams();
  const requested = params.get("tab");
  const activeTab = TABS.find((tab) => tab === requested) ?? "status";
  const confirm = useConfirm();
  const [reviewState, setReviewState] = useState<CandidateReviewState>({
    busy: false,
    dirty: false,
  });

  // 탭을 URL 에 남겨 새로고침·링크 공유 시 같은 탭으로 복원. 다른 검색 파라미터는 보존
  const changeTab = async (tab: string) => {
    if (tab === activeTab || reviewState.busy) return;
    if (
      activeTab === "review" &&
      reviewState.dirty &&
      !(await confirm({
        title: "작성 중인 내용을 버리시겠습니까?",
        description:
          "저장하지 않은 제안 내용과 검토 의견은 사라집니다. 후보의 검토 상태는 변경되지 않습니다.",
        confirmLabel: "탭 이동",
      }))
    )
      return;
    const next = new URLSearchParams(params.toString());
    if (tab === "status") next.delete("tab");
    else next.set("tab", tab);
    const search = next.toString();
    router.replace(search ? `${pathname}?${search}` : pathname, { scroll: false });
  };

  const query = useQuery({
    queryKey: ["job-overview", jobId],
    queryFn: () => getJobOverview(jobId),
    refetchInterval: (query) =>
      query.state.data && shouldPollJob(query.state.data) ? JOB_DETAILS_POLL_MS : false,
  });

  if (query.isPending)
    return (
      <div className="space-y-5">
        <Skeleton className="h-24 w-full" />
        <Skeleton className="h-[520px] w-full" />
      </div>
    );
  if (!query.data)
    return (
      <ErrorRetry
        message={query.error?.message ?? "작업 정보를 불러오지 못했습니다."}
        onRetry={() => void query.refetch()}
      />
    );

  const job = query.data;
  // 개요 조회에서 검증한 URL의 Job 번호를 하위 컴포넌트에는 숫자로 전달한다.
  const numericJobId = Number(jobId);
  const jobState = STATE_VIEW[job.status as keyof typeof STATE_VIEW];
  return (
    <div className="space-y-5">
      <PageHeader
        title="작업 상세"
        description={`#${jobId}`}
        path={[{ label: "Project" }, { label: "작업 목록", href: "/jobs" }, { label: "작업 상세" }]}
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
              jobId={numericJobId}
              title={job.title}
              status={job.status}
              held={isJobHeld(job)}
            />
          </>
        }
      />
      {query.isError && (
        <ErrorRetry
          variant="inline"
          message={`작업 정보 갱신 실패: ${query.error.message}`}
          onRetry={() => void query.refetch()}
        />
      )}
      <Tabs
        value={activeTab}
        onValueChange={(tab) => void changeTab(tab)}
        className="min-w-0 gap-5"
      >
        <div className="overflow-x-auto border-b">
          <TabsList
            variant="line"
            className="w-max min-w-full justify-start gap-2 p-0 group-data-[orientation=horizontal]/tabs:h-12"
            aria-label="Job 상세 보기"
          >
            <TabsTrigger
              value="status"
              disabled={reviewState.busy}
              className="text-muted-foreground after:bg-primary data-[state=active]:text-primary dark:data-[state=active]:text-primary h-12 flex-none gap-2 rounded-none border-0 px-4 group-data-[orientation=horizontal]/tabs:after:bottom-0"
            >
              <Activity className="size-4" />
              작업 현황
            </TabsTrigger>
            <TabsTrigger
              value="analyze"
              disabled={reviewState.busy}
              className="text-muted-foreground after:bg-primary data-[state=active]:text-primary dark:data-[state=active]:text-primary h-12 flex-none gap-2 rounded-none border-0 px-4 group-data-[orientation=horizontal]/tabs:after:bottom-0"
            >
              <ChartNoAxesCombined className="size-4" />
              작업 분석
            </TabsTrigger>
            <TabsTrigger
              value="review"
              className="text-muted-foreground after:bg-primary data-[state=active]:text-primary dark:data-[state=active]:text-primary h-12 flex-none gap-2 rounded-none border-0 px-4 group-data-[orientation=horizontal]/tabs:after:bottom-0"
            >
              <ClipboardCheck className="size-4" />
              후보 검토
            </TabsTrigger>
          </TabsList>
        </div>
        <TabsContent value={activeTab} className="min-w-0 space-y-5">
          {activeTab === "status" ? (
            <JobProcessingStatus job={job} />
          ) : activeTab === "analyze" ? (
            <AnalyzeView jobId={numericJobId} />
          ) : activeTab === "review" ? (
            <CandidateReviewView
              key={numericJobId}
              jobId={numericJobId}
              live={shouldPollJob(job)}
              onReviewStateChange={setReviewState}
            />
          ) : null}
        </TabsContent>
      </Tabs>
    </div>
  );
}
