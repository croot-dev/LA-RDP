"use client";

import { Download } from "lucide-react";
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
import { cn } from "@/lib/utils";
import { ExtractionContent } from "./extraction/extraction-content";
import { SemanticContent } from "./semantic/semantic-content";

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

/** 산출물의 추출·의미분석 결과를 함께 보여주는 상세 모달. */
export function ArtifactDetailDialog({
  jobId,
  open,
  onOpenChange,
  runId,
  semanticRunId,
  inputName,
}: ArtifactDetailDialogProps) {
  const [view, setView] = useState<"extract" | "semantic">("extract");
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
              <span title="다운로드 연결 준비 중" className="shrink-0">
                <Button
                  type="button"
                  variant="link"
                  size="xs"
                  className="h-auto p-0 has-[>svg]:px-0"
                >
                  <Download />
                  원본 다운로드
                </Button>
              </span>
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
        <div className="grid min-h-0 flex-1">
          <section
            aria-label="추출 결과"
            className={cn("flex min-h-0 min-w-0 flex-col", view === "semantic" && "hidden")}
          >
            {open && runId ? (
              <ExtractionContent
                key={jobId + ":" + runId}
                jobId={jobId}
                runId={runId}
                inputName={inputName}
              />
            ) : (
              <p className="text-muted-foreground p-5 text-sm">
                아직 추출 단계에 도달하지 않아 볼 수 있는 결과가 없습니다.
              </p>
            )}
          </section>
          <section
            aria-label="의미분석 결과"
            className={cn("flex min-h-0 min-w-0 flex-col", view === "extract" && "hidden")}
          >
            {open && semanticRunId ? (
              <SemanticContent
                key={jobId + ":" + semanticRunId}
                jobId={jobId}
                runId={semanticRunId}
                enabled={view === "semantic"}
              />
            ) : (
              <p className="text-muted-foreground p-5 text-sm">
                아직 의미 분석 단계에 도달하지 않아 볼 수 있는 결과가 없습니다.
              </p>
            )}
          </section>
        </div>
      </DialogContent>
    </Dialog>
  );
}
