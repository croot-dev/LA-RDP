"use client";

import { useQuery } from "@tanstack/react-query";
import dayjs from "dayjs";
import Link from "next/link";
import { usePathname, useRouter, useSearchParams } from "next/navigation";

import { PageHeader } from "@/components/ardp/page-header";
import { timingJobsQueryOptions } from "@/lib/queries/performance";

import { JobStageCompare, MAX_COMPARE_JOBS } from "./job-stage-compare";

/**
 * 선택한 작업들의 단계 처리시간 비교 페이지. 대상은 URL `compare_jobs`.
 *
 * @remarks
 * 작업 정보(이름 · 문서 수 · 옵션)는 목록과 같은 기간(`from` · `to`) 조회에서 찾음. 목록으로
 * 돌아가면 선택이 그대로 남음.
 */
export function JobCompare() {
  const params = useSearchParams();
  const router = useRouter();
  const pathname = usePathname();
  const today = new Intl.DateTimeFormat("en-CA", { timeZone: "Asia/Seoul" }).format(new Date());
  const from = params.get("from") ?? dayjs(today).subtract(6, "day").format("YYYY-MM-DD");
  const to = params.get("to") ?? today;
  const ids = (params.get("compare_jobs") ?? "")
    .split(",")
    .map(Number)
    .filter((id) => Number.isSafeInteger(id) && id > 0)
    .slice(0, MAX_COMPARE_JOBS);
  const listQuery = useQuery(timingJobsQueryOptions(from, to));
  const jobs = (listQuery.data?.jobs ?? []).filter((job) => ids.includes(job.job_id));
  const missing = listQuery.isSuccess ? ids.filter((id) => !jobs.some((j) => j.job_id === id)) : [];
  const withJobs = (next: number[] | null) => {
    const search = new URLSearchParams(params);
    if (next?.length) search.set("compare_jobs", next.join(","));
    else search.delete("compare_jobs");
    return search;
  };
  const listHref = `/manage/performance?${withJobs(ids)}`;
  const analysisHref = (jobId: number) => {
    const search = new URLSearchParams(params);
    search.set("job", String(jobId));
    return `/manage/performance/chart?${search}`;
  };

  return (
    <div className="min-w-0 max-w-full space-y-5">
      <PageHeader
        title="단계별 처리 시간"
        description="선택한 작업의 단계별 처리시간을 막대 또는 선 그래프로 확인합니다."
        path={[{ label: "Manage" }, { label: "Performance" }]}
      />
      <nav aria-label="분석 위치" className="flex items-center gap-2 text-sm">
        <Link className="text-muted-foreground hover:underline" href={listHref}>
          작업 목록
        </Link>
        <span aria-hidden="true">/</span>
        <span className="font-semibold">작업 {ids.length}개 선택</span>
      </nav>
      {listQuery.error && (
        <p role="alert" className="text-destructive text-sm">
          {listQuery.error.message}
        </p>
      )}
      {missing.length > 0 && (
        <p role="status" className="text-muted-foreground text-sm">
          {missing.map((id) => `#${id}`).join(", ")} 은 기간 밖이라 제외.
        </p>
      )}
      {listQuery.isPending ? (
        <p role="status" className="text-muted-foreground text-sm">
          작업 정보를 불러오는 중
        </p>
      ) : (
        <JobStageCompare
          jobs={jobs}
          href={analysisHref}
          onRemove={(id) =>
            router.replace(`${pathname}?${withJobs(ids.filter((item) => item !== id))}`, {
              scroll: false,
            })
          }
          onClear={() => router.push(`/manage/performance?${withJobs(null)}`)}
        />
      )}
    </div>
  );
}
