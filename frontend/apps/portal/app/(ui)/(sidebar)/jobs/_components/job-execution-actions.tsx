"use client";

import { MoreVertical } from "lucide-react";
import type { ReactNode } from "react";

import { useToast } from "@/components/ardp/toast-provider";
import { Button } from "@/components/ui/button";
import { Popover, PopoverContent, PopoverTrigger } from "@/components/ui/popover";
import { useConfirm } from "@/hooks/use-confirm";
import { messageOf } from "@/hooks/use-form-submit";
import type { JobState } from "@/lib/api/jobs";
import { canHoldJob, canReleaseJob, canRerunJob } from "@/lib/job-policy";
import { useJobExecutionAction } from "@/lib/queries/jobs";

type Props = {
  jobId: number;
  title: string;
  status: JobState;
  held: boolean;
  /** 목록의 삭제처럼 Job 공통 조작 이외의 메뉴 항목. */
  children?: ReactNode;
};

/** 목록·상세가 공유하는 Job 작업 메뉴와 확인 절차. */
export function JobExecutionMenu({ jobId, title, status, held, children }: Props) {
  const mutation = useJobExecutionAction();
  const confirm = useConfirm();
  const { toast } = useToast();
  const busy = mutation.isPending;
  const job = { status, held };
  const canHold = canHoldJob(job);
  const canRelease = canReleaseJob(job);
  const canRerun = canRerunJob(job);

  async function execute(action: "hold" | "release" | "rerun") {
    if (busy) return;
    if (action === "hold" && !canHold) return;
    if (action === "release" && !canRelease) return;
    if (action === "rerun" && !canRerun) return;

    const approved = await confirm(
      action === "hold"
        ? {
            title: "작업 중지",
            description: `“${title}”의 작업을 중지하시겠습니까?`,
            confirmLabel: "중지",
          }
        : action === "release"
          ? {
              title: "작업 재개",
              description: `“${title}”의 작업을 재개하시겠습니까?`,
              confirmLabel: "재개",
            }
          : {
              title: "Job 재시작",
              description: `“${title}”을 새 Job으로 재시작하시겠습니까?`,
              confirmLabel: "새 Job 생성",
            },
    );
    if (!approved) return;

    try {
      const newJobId = await mutation.mutateAsync({ jobId, action });
      toast({
        type: "success",
        title:
          action === "hold"
            ? "작업 중지를 요청했습니다."
            : action === "release"
              ? "작업 재개를 요청했습니다."
              : "새 Job을 생성하고 시작했습니다.",
        description: action === "rerun" ? `${title} · 새 Job #${newJobId}` : title,
      });
    } catch (cause) {
      toast({ type: "error", title: "Job 작업에 실패했습니다.", description: messageOf(cause) });
    }
  }

  if (!canHold && !canRelease && !canRerun && !children) return null;

  return (
    <Popover>
      <PopoverTrigger asChild>
        <Button type="button" variant="ghost" size="icon-sm" aria-label={`${title} 작업 메뉴`}>
          <MoreVertical />
        </Button>
      </PopoverTrigger>
      <PopoverContent align="end" className="w-44 p-1">
        {canRelease ? (
          <Button
            type="button"
            variant="ghost"
            className="w-full justify-start font-normal"
            disabled={busy}
            onClick={() => void execute("release")}
          >
            작업 재개
          </Button>
        ) : canHold ? (
          <Button
            type="button"
            variant="ghost"
            className="w-full justify-start font-normal"
            disabled={busy}
            onClick={() => void execute("hold")}
          >
            작업 중지
          </Button>
        ) : null}
        {canRerun ? (
          <Button
            type="button"
            variant="ghost"
            className="w-full justify-start font-normal"
            disabled={busy}
            onClick={() => void execute("rerun")}
          >
            Job 재시작
          </Button>
        ) : null}
        {children}
      </PopoverContent>
    </Popover>
  );
}
