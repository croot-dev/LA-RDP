"use client";

import { useQuery } from "@tanstack/react-query";
import { ArrowRight } from "lucide-react";
import Link from "next/link";
import { candidatesQueryOptions } from "@/lib/queries/candidates";
import { JOB_DETAILS_POLL_MS } from "@/lib/queries/jobs";
import { cn } from "@/lib/utils";

import { textAction } from "./panel";

/**
 * 이 Job에 연결된 검토필요 후보만 집계한다. 실패·미조회는 0건으로 대체하지 않는다.
 *
 * @remarks
 * 건수와 후보 보기 링크를 Fragment로 반환. 부모 flex 열에서 링크가 `mt-auto`로 하단 정렬.
 */
export function GovernanceSummary({ jobId, live }: { jobId: number; live: boolean }) {
  const query = useQuery({
    ...candidatesQueryOptions({ job_id: jobId, status: "CANDIDATE", page: 1, size: 1 }),
    staleTime: 30_000,
    refetchInterval: live ? JOB_DETAILS_POLL_MS : false,
    retry: false,
  });
  if (query.isPending)
    return (
      <span aria-label="검토필요 조회 중" className="text-muted-foreground text-3xl">
        —
      </span>
    );
  if (query.isError)
    return (
      <button
        type="button"
        onClick={() => void query.refetch()}
        className="text-destructive text-xs underline underline-offset-4"
        title={query.error.message}
      >
        조회 실패 · 다시 조회
      </button>
    );
  const count = query.data.counts.CANDIDATE;
  return (
    <>
      <span
        className={cn(
          "inline-flex items-baseline gap-1 font-semibold tabular-nums",
          count > 0 ? "text-status-review" : "text-muted-foreground",
        )}
      >
        <span className="text-4xl leading-none">{count.toLocaleString("ko-KR")}</span>
        <span className="text-base">건</span>
      </span>
      {count > 0 && (
        <Link
          href={`/jobs/${jobId}?tab=review`}
          aria-label={"작업 #" + jobId + " 검토필요 후보 " + count + "건 보기"}
          className={cn(textAction, "mt-auto")}
        >
          후보 보기
          <ArrowRight aria-hidden="true" className="size-3.5" />
        </Link>
      )}
    </>
  );
}
