"use client";

import { useState } from "react";
import { Button } from "@/components/ui/button";
import { ButtonGroup } from "@/components/ui/button-group";
import {
  Dialog,
  DialogContent,
  DialogDescription,
  DialogHeader,
  DialogTitle,
} from "@/components/ui/dialog";
import type { ArtifactView } from "./_components/block-selection";
import { StagePending } from "./_components/stage-pending";
import { ArtifactWorkspace } from "./artifact-workspace";

/** {@link ArtifactDetailDialog} 의 props. */
export interface ArtifactDetailDialogProps {
  jobId: number;
  open: boolean;
  onOpenChange: (open: boolean) => void;
  /** 추출 단계 run. 추출 단계에 도달하지 않았으면 `null` */
  runId: string | null;
  /** 의미 분석 단계 run. 의미 분석 단계에 도달하지 않았으면 `null` */
  semanticRunId: string | null;
  inputName: string;
}

/**
 * 산출물의 추출·의미분석 결과를 이어서 보여주는 상세 모달.
 *
 * @remarks
 * 추출 결과 보기는 원본과 추출 결과를, 의미분석 결과 보기는 원본을 접고 추출 결과와 의미분석 결과를 표시.
 * 의미분석 결과는 그 보기를 처음 고를 때 조회.
 */
export function ArtifactDetailDialog({
  jobId,
  open,
  onOpenChange,
  runId,
  semanticRunId,
  inputName,
}: ArtifactDetailDialogProps) {
  const [view, setView] = useState<ArtifactView>("extract");
  const [wasOpen, setWasOpen] = useState(open);
  if (wasOpen !== open) {
    setWasOpen(open);
    if (open) setView("extract");
  }
  return (
    <Dialog open={open} onOpenChange={onOpenChange}>
      <DialogContent
        onEscapeKeyDown={(event) => event.preventDefault()}
        onInteractOutside={(event) => event.preventDefault()}
        className="flex h-[92vh] w-[96vw] max-w-none flex-col gap-0 overflow-hidden p-0 sm:max-w-none"
      >
        <DialogHeader className="flex-row flex-wrap items-end gap-x-6 gap-y-3 border-b px-5 py-3 pr-12 text-left">
          <div className="min-w-0 flex-1 space-y-1">
            <DialogTitle className="text-muted-foreground text-xs font-normal">
              산출물 상세
            </DialogTitle>
            <div className="flex flex-wrap items-center gap-x-3 gap-y-1">
              <DialogDescription className="text-foreground min-w-0 break-all text-base font-semibold">
                {inputName}
              </DialogDescription>
            </div>
          </div>
          <ButtonGroup aria-label="산출물 보기 방식" className="shrink-0">
            {(
              [
                ["extract", "추출 결과"],
                ["semantic", "의미분석 결과"],
              ] as const
            ).map(([value, label]) => (
              <Button
                key={value}
                type="button"
                size="sm"
                variant={view === value ? "secondary" : "outline"}
                aria-pressed={view === value}
                onClick={() => setView(value)}
              >
                {label}
              </Button>
            ))}
          </ButtonGroup>
        </DialogHeader>
        <div className="flex min-h-0 flex-1 flex-col">
          {!open ? null : runId ? (
            <ArtifactWorkspace
              key={jobId + ":" + runId}
              jobId={jobId}
              runId={runId}
              semanticRunId={semanticRunId}
              inputName={inputName}
              view={view}
            />
          ) : (
            <StagePending stage={view === "extract" ? "추출" : "의미 분석"} />
          )}
        </div>
      </DialogContent>
    </Dialog>
  );
}
