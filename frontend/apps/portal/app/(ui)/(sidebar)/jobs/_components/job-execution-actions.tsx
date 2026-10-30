"use client";

import { MoreVertical } from "lucide-react";
import { useRouter } from "next/navigation";
import { useRef } from "react";

import { useToast } from "@/components/ardp/toast-provider";
import { Button } from "@/components/ui/button";
import { Popover, PopoverContent, PopoverTrigger } from "@/components/ui/popover";
import { useConfirm } from "@/hooks/use-confirm";
import { messageOf } from "@/hooks/use-form-submit";
import type { JobState } from "@/lib/api/jobs";
import { canDeleteJob, canHoldJob, canRerunJob, getJobStartAction } from "@/lib/job-policy";
import { useDeleteJob, useJobExecutionAction } from "@/lib/queries/jobs";

type Props = {
  jobId: number;
  title: string;
  status: JobState;
  held: boolean;
};

type ExecutionAction = "start" | "hold" | "release" | "rerun";

/** 목록·상세가 공유하는 Job 작업 메뉴와 확인 절차. */
export function JobExecutionMenu({ jobId, title, status, held }: Props) {
  const mutation = useJobExecutionAction(jobId);
  const remove = useDeleteJob(jobId);
  const router = useRouter();
  const confirm = useConfirm();
  const { toast } = useToast();
  const acting = useRef(false);
  const busy = mutation.isPending || remove.isPending;
  const job = { status, held };
  const startAction = getJobStartAction(job);
  const canHold = canHoldJob(job);
  const canRerun = canRerunJob(job);
  const canDelete = canDeleteJob(job);

  async function runDelete() {
    if (busy || acting.current || !canDelete) return;
    acting.current = true;
    try {
      // 딸린 run 과 계보가 함께 사라진다. 되돌릴 수 없으므로 먼저 되묻는다.
      const approved = await confirm({
        title: "Job 삭제",
        description: `“${title}”을 삭제하시겠습니까? 실행 이력이 함께 사라지며 복구할 수 없습니다.`,
        confirmLabel: "삭제",
        tone: "destructive",
      });
      if (!approved) return;
      await remove.mutateAsync(jobId);
      toast({ type: "success", title: "Job을 삭제했습니다.", description: title });
      router.push("/jobs");
    } catch (cause) {
      toast({ type: "error", title: "Job 삭제에 실패했습니다.", description: messageOf(cause) });
    } finally {
      acting.current = false;
    }
  }

  async function execute(action: ExecutionAction) {
    if (busy || acting.current) return;
    if (action === "hold" && !canHold) return;
    if ((action === "start" || action === "release") && action !== startAction) return;
    if (action === "rerun" && !canRerun) return;

    acting.current = true;
    try {
      const approved = await confirm(
        action === "hold"
          ? {
              title: "작업 중지",
              description: `“${title}”의 작업을 중지하시겠습니까?`,
              confirmLabel: "중지",
            }
          : action === "rerun"
            ? {
                title: "작업 재실행",
                description: `“${title}”을 새 Job으로 재실행하시겠습니까?`,
                confirmLabel: "새 작업 생성",
              }
            : {
                title: "작업 실행",
                description:
                  action === "release"
                    ? `“${title}”의 중지된 작업을 이어서 실행하시겠습니까?`
                    : `“${title}”의 작업을 실행하시겠습니까?`,
                confirmLabel: "실행",
              },
      );
      if (!approved) return;

      const newJobId = await mutation.mutateAsync({ jobId, action });
      toast({
        type: "success",
        title:
          action === "hold"
            ? "작업 중지를 요청했습니다."
            : action === "rerun"
              ? "새 작업을 생성하고 시작했습니다."
              : "작업 실행을 요청했습니다.",
        description: action === "rerun" ? `${title} · 새 작업 #${newJobId}` : title,
      });
      if (action === "rerun") router.push("/jobs");
    } catch (cause) {
      toast({ type: "error", title: "작업에 실패했습니다.", description: messageOf(cause) });
    } finally {
      acting.current = false;
    }
  }

  return (
    <Popover>
      <PopoverTrigger asChild>
        <Button type="button" variant="ghost" size="icon-sm" aria-label={`${title} 작업 메뉴`}>
          <MoreVertical />
        </Button>
      </PopoverTrigger>
      <PopoverContent align="end" className="w-44 p-1">
        {startAction ? (
          <Button
            type="button"
            variant="ghost"
            className="w-full justify-start font-normal"
            disabled={busy}
            onClick={() => void execute(startAction)}
          >
            실행
          </Button>
        ) : null}
        {canHold ? (
          <Button
            type="button"
            variant="ghost"
            className="w-full justify-start font-normal"
            disabled={busy}
            onClick={() => void execute("hold")}
          >
            중지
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
            재실행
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
            {remove.isPending ? "삭제 중…" : "삭제"}
          </Button>
        ) : null}
      </PopoverContent>
    </Popover>
  );
}
