"use client";

import { LoaderCircle, MoreVertical, Play } from "lucide-react";
import { useState } from "react";

import { ErrorRetry } from "@/components/ardp/error-retry";
import { Button } from "@/components/ui/button";
import { Popover, PopoverContent, PopoverTrigger } from "@/components/ui/popover";
import { cn } from "@/lib/utils";

import { holdScopeLabel } from "./job-ui";
import {
  useJobExecutionControls,
  type JobExecutionTarget,
  type JobMenuRequest,
} from "./use-job-execution-controls";

const MENU_ACTIONS = [
  ["start", "실행"],
  ["release", "재개"],
  ["continue", "계속 진행"],
  ["hold", "중지"],
  ["rerun", "재실행"],
  ["delete", "삭제"],
] as const;

/** 목록은 빠른 실행을 함께 표시한다. 보류 범위별 재개는 같은 팝오버에서 처리한다. */
export function JobExecutionMenu({
  showPrimaryAction = false,
  ...target
}: JobExecutionTarget & { showPrimaryAction?: boolean }) {
  const [open, setOpen] = useState(false);
  const controls = useJobExecutionControls(target, open);
  const primaryLabel = controls.primaryAction === "release" ? "재개" : "실행";

  const menuItems = MENU_ACTIONS.flatMap<{ label: string; request: JobMenuRequest }>(
    ([action, label]) => {
      if (!controls.available[action]) return [];
      if (action === "release")
        return controls.resumeScopes.map((stageId) => ({
          label: stageId === "all" ? "작업 재개" : `${holdScopeLabel(stageId)} 재개`,
          request: { action, stageId },
        }));
      return [{ label, request: { action } }];
    },
  );

  return (
    <>
      {showPrimaryAction && controls.primaryAction && (
        <Button
          type="button"
          variant="ghost"
          size="icon-sm"
          className="text-primary"
          aria-label={`${target.title} ${primaryLabel}`}
          title={controls.busy ? "처리 중…" : primaryLabel}
          disabled={controls.busy || controls.scopePending}
          aria-busy={controls.busy}
          onClick={() => {
            if (controls.busy) return;
            if (controls.primaryAction === "release") {
              if (controls.canResumeDirectly)
                void controls.execute({ action: "release", stageId: controls.resumeScopes[0]! });
              else setOpen(true);
            } else void controls.execute({ action: "start" }, false);
          }}
        >
          {controls.busy ? <LoaderCircle className="animate-spin" /> : <Play />}
        </Button>
      )}
      <Popover open={open} onOpenChange={setOpen}>
        <PopoverTrigger asChild>
          <Button
            type="button"
            variant="ghost"
            size="icon-sm"
            aria-label={`${target.title} 작업 메뉴`}
          >
            <MoreVertical />
          </Button>
        </PopoverTrigger>
        <PopoverContent align="end" className="w-44 p-1">
          {controls.scopeError && (
            <ErrorRetry
              variant="inline"
              message="보류 범위 조회 실패"
              onRetry={controls.retryScope}
            />
          )}
          {controls.scopePending && !controls.scopeError && (
            <p className="text-muted-foreground px-3 py-2 text-xs">보류 범위 확인 중…</p>
          )}
          {menuItems.map(({ request, label }) => (
            <Button
              key={request.action === "release" ? `release:${request.stageId}` : request.action}
              type="button"
              variant="ghost"
              className={cn(
                "w-full justify-start font-normal",
                request.action === "delete" && "text-status-error",
              )}
              disabled={controls.busy || (controls.scopePending && request.action !== "continue")}
              onClick={() => {
                void controls.execute(request).then((succeeded) => {
                  if (succeeded && (request.action === "continue" || request.action === "release"))
                    setOpen(false);
                });
              }}
            >
              {request.action === "delete" && controls.deleting ? "삭제 중…" : label}
            </Button>
          ))}
        </PopoverContent>
      </Popover>
    </>
  );
}
