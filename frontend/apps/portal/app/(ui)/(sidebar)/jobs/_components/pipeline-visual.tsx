import {
  Check,
  CircleAlert,
  CircleDashed,
  CircleHelp,
  CirclePause,
  LoaderCircle,
  Square,
} from "lucide-react";
import type { ReactNode } from "react";

import type { StageStatus } from "@/lib/api/jobs";
import { cn } from "@/lib/utils";

import type { JobTone } from "./job-ui";

export const PIPELINE_TONE: Record<JobTone, string> = {
  running: "bg-status-running-subtle text-status-running",
  success: "bg-status-success-subtle text-status-success",
  error: "bg-status-error-subtle text-status-error",
  waiting: "bg-muted text-muted-foreground",
  review: "bg-status-review-subtle text-status-review",
};

const ICON = {
  DRAFT: CircleDashed,
  RUNNING: LoaderCircle,
  STANDBY: CirclePause,
  DONE: Check,
  FAILED: CircleAlert,
  CANCELED: CircleDashed,
};

/** Job 및 개별 산출물이 공유하는 단계 표시. 상태 미제공은 대기와 구분한다. */
export function PipelineStageIcon({
  status,
  tone,
  compact = true,
  failed = 0,
  suspended = false,
}: {
  status?: StageStatus;
  tone: JobTone;
  compact?: boolean;
  failed?: number;
  suspended?: boolean;
}) {
  const Icon = suspended ? Square : status ? ICON[status] : CircleHelp;
  return (
    <span
      className={cn(
        "relative flex shrink-0 items-center justify-center rounded-full",
        PIPELINE_TONE[tone],
        compact ? "size-6" : "size-8",
      )}
    >
      <Icon
        aria-hidden="true"
        className={cn(
          compact ? "size-3.5" : "size-4",
          status === "RUNNING" && !suspended && "animate-spin motion-reduce:animate-none",
        )}
      />
      {compact && failed > 0 && status !== "FAILED" ? (
        <span
          aria-hidden="true"
          className="bg-status-error-solid ring-card absolute right-0 top-0 size-1.5 rounded-full ring-2"
        />
      ) : null}
    </span>
  );
}

/** 연결선만 렌더링한다. Queue 수치는 호출부에서 별도로 표시한다. */
export function PipelineLine({
  kind,
  compact = true,
  children,
}: {
  kind: string;
  compact?: boolean;
  children?: ReactNode;
}) {
  return (
    <span
      aria-hidden="true"
      className={cn(
        "absolute inset-x-0 overflow-hidden rounded-full",
        compact ? "h-px" : "h-1",
        kind === "blocked"
          ? "bg-status-error/40"
          : kind === "queued"
            ? "bg-status-running/40"
            : kind === "done"
              ? "bg-status-success/40"
              : "bg-border",
      )}
    >
      {children}
    </span>
  );
}
