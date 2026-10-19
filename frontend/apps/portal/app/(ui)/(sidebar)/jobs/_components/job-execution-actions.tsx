"use client";

import { MoreVertical } from "lucide-react";
import { useRouter } from "next/navigation";

import { useToast } from "@/components/ardp/toast-provider";
import { Button } from "@/components/ui/button";
import { Popover, PopoverContent, PopoverTrigger } from "@/components/ui/popover";
import { useConfirm } from "@/hooks/use-confirm";
import { messageOf } from "@/hooks/use-form-submit";
import type { JobState } from "@/lib/api/jobs";
import { canDeleteJob, canHoldJob, canReleaseJob, canRerunJob } from "@/lib/job-policy";
import { useDeleteJob, useJobExecutionAction } from "@/lib/queries/jobs";

type Props = {
  jobId: number;
  title: string;
  status: JobState;
  held: boolean;
};

/** 목록·상세가 공유하는 Job 작업 메뉴와 확인 절차. */
export function JobExecutionMenu({ jobId, title, status, held }: Props) {
  const mutation = useJobExecutionAction();
  const remove = useDeleteJob();
  const router = useRouter();
  const confirm = useConfirm();
  const { toast } = useToast();
  const busy = mutation.isPending || remove.isPending;
  const job = { status, held };
  const canHold = canHoldJob(job);
  const canRelease = canReleaseJob(job);
  const canRerun = canRerunJob(job);
  const canDelete = canDeleteJob(job);

  async function runDelete() {
    if (busy || !canDelete) return;
    // 딸린 run 과 계보가 함께 사라진다. 되돌릴 수 없으므로 먼저 되묻는다.
    const approved = await confirm({
      title: "Job 삭제",
      description: `“${title}” 을 삭제하시겠습니까? 실행 이력이 함께 사라지며 복구할 수 없습니다.`,
      confirmLabel: "삭제",
      tone: "destructive",
    });
    if (!approved) return;
    try {
      await remove.mutateAsync(jobId);
      toast({ type: "success", title: "Job을 삭제했습니다.", description: title });
      router.push("/jobs");
    } catch (cause) {
      toast({ type: "error", title: "Job 삭제에 실패했습니다.", description: messageOf(cause) });
    }
  }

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
      if (action === "rerun") router.push("/jobs");
    } catch (cause) {
      toast({ type: "error", title: "Job 작업에 실패했습니다.", description: messageOf(cause) });
    }
  }

  if (!canHold && !canRelease && !canRerun && !canDelete) return null;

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
        {canDelete ? (
          <Button
            type="button"
            variant="ghost"
            className="text-status-error w-full justify-start font-normal"
            disabled={busy}
            onClick={() => void runDelete()}
          >
            {remove.isPending ? "삭제 중…" : "Delete"}
          </Button>
        ) : null}
      </PopoverContent>
    </Popover>
  );
}
