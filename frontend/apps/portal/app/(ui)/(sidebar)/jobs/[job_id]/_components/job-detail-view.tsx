"use client";

import { useQuery } from "@tanstack/react-query";
import { Activity, ChartNoAxesCombined, ClipboardCheck } from "lucide-react";
import { usePathname, useRouter, useSearchParams } from "next/navigation";
import { useState } from "react";

import { BrandLoading } from "@/components/ardp/brand-loading";
import { ErrorRetry } from "@/components/ardp/error-retry";
import { PageHeader } from "@/components/ardp/page-header";
import { StatusBadge } from "@/components/ardp/status-badge";
import { Tabs, TabsContent, TabsList, TabsTrigger } from "@/components/ui/tabs";
import { useConfirm } from "@/hooks/use-confirm";
import { isJobHeld, shouldPollJob } from "@/lib/job-policy";
import {
  jobOverviewQueryOptions,
  jobDetailsQueryOptions,
  JOB_DETAILS_POLL_MS,
} from "@/lib/queries/jobs";

import { JobExecutionMenu } from "../../_components/job-execution-actions";
import { jobBadge } from "../../_components/job-ui";
import { AnalyzeView } from "./analyze/analyze-view";
import { hasSemanticResults, analysisRevision } from "./analyze/data/job-availability";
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
  const query = useQuery({
    ...jobOverviewQueryOptions(Number(jobId)),
    refetchInterval: (query) =>
      query.state.data && shouldPollJob(query.state.data) ? JOB_DETAILS_POLL_MS : false,
  });
  const details = useQuery(
    jobDetailsQueryOptions(Number(jobId), {
      enabled: Boolean(query.data),
      live: Boolean(query.data && shouldPollJob(query.data)),
    }),
  );
  const analysisAvailable = hasSemanticResults(details.data);
  const activeTab =
    (requested === "analyze" && !analysisAvailable
      ? "status"
      : TABS.find((tab) => tab === requested)) ?? "status";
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

  if (
    query.isPending ||
    (query.data && (requested === "analyze" || requested === "review") && details.isPending)
  )
    return <BrandLoading variant="page" delayed description="작업 정보를 불러오고 있습니다." />;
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
  const held = isJobHeld(job);
  const badge = jobBadge(job);
  const analysisActive = activeTab === "analyze";
  return (
    <div className={analysisActive ? "space-y-3" : "space-y-5"}>
      <PageHeader
        title="작업 상세"
        description={`#${jobId}`}
        compact={analysisActive}
        path={[{ label: "Project" }, { label: "작업 목록", href: "/jobs" }, { label: "작업 상세" }]}
        actions={
          <>
            <StatusBadge
              tone={badge.tone}
              className={held && job.status === "RUNNING" ? undefined : "h-7 px-3 text-[13px]"}
            >
              {badge.label}
            </StatusBadge>
            {held && job.status === "STANDBY" && <StatusBadge tone="waiting">보류</StatusBadge>}
            <JobExecutionMenu
              jobId={numericJobId}
              title={job.title}
              status={job.status}
              held={held}
              holds={job.holds}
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
        className={analysisActive ? "min-w-0 gap-3" : "min-w-0 gap-5"}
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
            {analysisAvailable && (
              <>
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
              </>
            )}
          </TabsList>
        </div>
        <TabsContent value={activeTab} className="min-w-0 space-y-5">
          {activeTab === "status" ? (
            <JobProcessingStatus job={job} />
          ) : activeTab === "analyze" ? (
            <AnalyzeView
              key={numericJobId}
              jobId={numericJobId}
              revision={analysisRevision(details.data)}
            />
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
