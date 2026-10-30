"use client";

import { useQuery } from "@tanstack/react-query";
import { useRouter } from "next/navigation";
import { useRef, useState } from "react";

import type { ConfirmOptions } from "@/components/ardp/confirm-dialog";
import { useToast } from "@/components/ardp/toast-provider";
import { useConfirm } from "@/hooks/use-confirm";
import { messageOf } from "@/hooks/use-form-submit";
import type { JobStageSummary } from "@/lib/api/jobs";
import {
  canContinueJob,
  canDeleteJob,
  canHoldJob,
  canReleaseJob,
  canRerunJob,
  canStartJob,
  getJobStartAction,
  isJobHeld,
  type JobSnapshot,
} from "@/lib/job-policy";
import { jobOverviewQueryOptions, useJobExecutionAction } from "@/lib/queries/jobs";
import { holdScopeLabel } from "./job-ui";

export type JobExecutionTarget = JobSnapshot & {
  jobId: number;
  title: string;
  stages?: readonly JobStageSummary[];
};
type Action = "start" | "hold" | "rerun" | "delete" | "continue";
export type JobMenuRequest = { action: Action } | { action: "release"; stageId: string };

function confirmation(action: Exclude<Action, "continue">, title: string): ConfirmOptions {
  switch (action) {
    case "start":
      return {
        title: "작업 실행",
        description: `“${title}”의 작업을 실행하시겠습니까?`,
        confirmLabel: "실행",
      };
    case "hold":
      return {
        title: "작업 보류",
        description: `“${title}”의 추가 작업 실행을 보류하시겠습니까? 이미 처리 중인 작업은 완료될 수 있습니다.`,
        confirmLabel: "보류",
      };
    case "rerun":
      return {
        title: "작업 재실행",
        description: `“${title}”을 새 Job으로 재실행하시겠습니까?`,
        confirmLabel: "새 작업 생성",
      };
    case "delete":
      return {
        title: "Job 삭제",
        description: `“${title}”을 삭제하시겠습니까? 실행 이력이 함께 사라지며 복구할 수 없습니다.`,
        confirmLabel: "삭제",
        tone: "destructive",
      };
  }
}

const SUCCESS = {
  start: "작업 실행을 요청했습니다.",
  hold: "작업 실행을 보류했습니다.",
  rerun: "새 작업을 생성하고 시작했습니다.",
  delete: "Job을 삭제했습니다.",
};

/** 빠른 실행과 메뉴가 동일한 정책·진행 상태·중복 요청 방지를 공유한다. */
export function useJobExecutionControls(target: JobExecutionTarget, menuOpen: boolean) {
  const { jobId, title, stages } = target;
  const needsScope = isJobHeld(target) && target.holds == null;
  const overview = useQuery(jobOverviewQueryOptions(jobId, menuOpen && needsScope));
  const job = needsScope && overview.data ? overview.data : target;
  const scopePending =
    menuOpen && needsScope && (overview.isFetching || overview.isError || !overview.data);
  const scopeUnavailable =
    needsScope && (overview.isFetching || overview.isError || !overview.data);
  const available = {
    start: canStartJob(job),
    release: canReleaseJob(job),
    continue: canContinueJob(job, stages),
    hold: canHoldJob(job),
    rerun: canRerunJob(job),
    delete: canDeleteJob(job),
  };
  const resumeScopes =
    available.release && !scopeUnavailable
      ? [...new Set((job.holds ?? []).map((hold) => hold.stage_id ?? "all"))]
      : [];
  const mutation = useJobExecutionAction(jobId);
  const confirm = useConfirm();
  const { toast } = useToast();
  const router = useRouter();
  const acting = useRef(false);
  const [working, setWorking] = useState(false);
  const busy = working || mutation.isPending;

  async function execute(request: JobMenuRequest, ask = true) {
    const { action } = request;
    if (acting.current || busy || !available[action] || (scopePending && action !== "continue"))
      return false;
    if (action === "release" && (scopeUnavailable || !resumeScopes.includes(request.stageId)))
      return false;
    acting.current = true;
    setWorking(true);
    try {
      // 재개·계속 진행은 선택한 범위에 바로 적용한다.
      if (
        action !== "continue" &&
        action !== "release" &&
        ask &&
        !(await confirm(confirmation(action, title)))
      )
        return false;
      const result = await mutation.mutateAsync(request);
      toast({
        type: "success",
        title:
          action === "release"
            ? `${holdScopeLabel(request.stageId)} 보류를 해제했습니다.`
            : action === "continue"
              ? `대기 항목 ${result ?? 0}건의 계속 진행을 요청했습니다.`
              : SUCCESS[action],
        description: action === "rerun" ? `${title} · 새 작업 #${result}` : title,
      });
      if (action === "rerun" || action === "delete") router.push("/jobs");
      return true;
    } catch (cause) {
      toast({ type: "error", title: "작업에 실패했습니다.", description: messageOf(cause) });
      return false;
    } finally {
      acting.current = false;
      setWorking(false);
    }
  }

  return {
    available,
    primaryAction: getJobStartAction(job),
    resumeScopes,
    canResumeDirectly: !needsScope && resumeScopes.length === 1,
    busy,
    deleting: mutation.isPending && mutation.variables?.action === "delete",
    scopePending,
    scopeError: menuOpen && needsScope && overview.isError,
    retryScope: () => void overview.refetch(),
    execute,
  };
}
