"use client";

import {
  Dialog,
  DialogContent,
  DialogDescription,
  DialogHeader,
  DialogTitle,
} from "@/components/ui/dialog";

import { JobErrorsPanel } from "./job-errors-panel";

export interface JobErrorsDialogProps {
  jobId: number;
  jobTitle: string;
  open: boolean;
  onOpenChange: (open: boolean) => void;
  initialStageId?: string;
  live?: boolean;
}

/** 닫힌 동안 패널을 마운트하지 않아 목록의 Job 수만큼 오류 요청이 발생하지 않는다. */
export function JobErrorsDialog({
  jobId,
  jobTitle,
  open,
  onOpenChange,
  initialStageId = "",
  live = false,
}: JobErrorsDialogProps) {
  return (
    <Dialog open={open} onOpenChange={onOpenChange}>
      <DialogContent className="flex max-h-[85dvh] w-[95vw] max-w-none flex-col sm:max-w-5xl">
        <DialogHeader>
          <DialogTitle>Job 오류 내역</DialogTitle>
          <DialogDescription>
            #{jobId} · {jobTitle}
          </DialogDescription>
        </DialogHeader>
        <div className="min-h-0 min-w-0 overflow-y-auto">
          {open ? (
            <JobErrorsPanel
              key={jobId + ":" + initialStageId}
              jobId={jobId}
              initialStageId={initialStageId}
              live={live}
            />
          ) : null}
        </div>
      </DialogContent>
    </Dialog>
  );
}
