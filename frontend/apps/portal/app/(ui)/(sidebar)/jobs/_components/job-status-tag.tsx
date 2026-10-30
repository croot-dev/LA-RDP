"use client";

import { useQueryClient } from "@tanstack/react-query";
import { useRouter } from "next/navigation";
import { useRef, useState } from "react";

import { StatusBadge } from "@/components/ardp/status-badge";
import { useToast } from "@/components/ardp/toast-provider";
import { Button } from "@/components/ui/button";
import { messageOf } from "@/hooks/use-form-submit";
import type { JobRow } from "@/lib/api/jobs";
import { candidatesQueryOptions } from "@/lib/queries/candidates";

import { jobBadge } from "./job-ui";

export function JobStatusTag({ job }: { job: JobRow }) {
  if (job.status === "STANDBY") return <JobReviewTag job={job} />;
  const view = jobBadge(job);
  return <StatusBadge tone={view.tone}>{view.label}</StatusBadge>;
}

/** 목록 전체를 추가 조회하지 않고, 선택한 Job의 검토 대상만 확인한다. */
function JobReviewTag({ job }: { job: JobRow }) {
  const client = useQueryClient();
  const router = useRouter();
  const { toast } = useToast();
  const opening = useRef(false);
  const [pending, setPending] = useState(false);

  async function openReview() {
    if (opening.current) return;
    const href = `/jobs/${job.job_id}`;
    // 두 검토가 함께 남아 있으면 선행 단계인 추출 검토부터 안내한다.
    if (job.stages.some((stage) => stage.id === "extract" && stage.status === "STANDBY")) {
      router.push(href);
      return;
    }
    opening.current = true;
    setPending(true);
    try {
      const candidates = await client.fetchQuery({
        ...candidatesQueryOptions({ job_id: job.job_id, status: "CANDIDATE", page: 1, size: 1 }),
        staleTime: 0,
        retry: false,
      });
      router.push(candidates.counts.CANDIDATE > 0 ? `${href}?tab=review` : href);
    } catch (cause) {
      toast({
        type: "error",
        title: "검토 대상을 확인하지 못했습니다.",
        description: messageOf(cause),
      });
    } finally {
      opening.current = false;
      setPending(false);
    }
  }

  return (
    <Button
      type="button"
      variant="ghost"
      size="xs"
      className="group h-auto rounded-full p-0"
      aria-label={`${job.title} 검토필요 항목 보기`}
      title={pending ? "검토 대상 확인 중…" : "검토필요 항목 보기"}
      aria-busy={pending}
      disabled={pending}
      onClick={() => void openReview()}
    >
      <StatusBadge tone="review" className="group-hover:underline group-hover:underline-offset-2">
        검토필요
      </StatusBadge>
    </Button>
  );
}
