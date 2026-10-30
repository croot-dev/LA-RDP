"use client";

import type { JobRow } from "@/lib/api/jobs";
import { cn } from "@/lib/utils";

const ACCENT: Record<JobRow["status"], string> = {
  DRAFT: "bg-status-waiting-solid",
  RUNNING: "bg-status-running-solid",
  STANDBY: "bg-status-review-solid",
  DONE: "bg-status-success-solid",
  FAILED: "bg-status-error-solid",
  CANCELED: "bg-status-waiting-solid",
};

/** {@link JobProgress} 의 props. */
export interface JobProgressProps {
  /** 미지정 시 `준비 중` 표기 */
  percent?: number;
  status: JobRow["status"];
  held?: boolean;
  compact?: boolean;
}

/**
 * 전체 진행률 표기. 수치와 막대로 구성.
 *
 * @remarks
 * `RUNNING` 인 동안에만 훑고 지나가는 표시를 얹는다. 멈춘 Job 에 움직임을 주면 아직
 * 도는 것으로 읽힌다.
 */
export function JobProgress({ percent, status, held = false, compact = false }: JobProgressProps) {
  if (percent === undefined) return <span className="text-muted-foreground text-xs">준비 중</span>;
  const progress = Math.max(0, Math.min(100, percent));
  const running = status === "RUNNING" && !held;
  return (
    <div className={cn("flex items-center", compact ? "gap-3" : "gap-5")}>
      <span
        className={cn(
          "shrink-0 font-normal tabular-nums",
          compact ? "w-10 text-sm" : "w-12 text-lg tracking-tight",
        )}
      >
        {percent}%
      </span>
      <div
        role="progressbar"
        aria-label="전체 진행률"
        aria-valuemin={0}
        aria-valuemax={100}
        aria-valuenow={progress}
        className="bg-muted relative h-2 min-w-16 flex-1 overflow-hidden rounded-sm"
      >
        {running && progress < 100 ? (
          <span
            aria-hidden="true"
            className="pointer-events-none absolute inset-y-0 right-0 overflow-hidden motion-reduce:hidden"
            style={{ left: `${progress}%` }}
          >
            <span className="bg-linear-to-r via-status-running/25 absolute inset-y-0 left-0 w-1/3 animate-[ardp-scan-sweep_3s_ease-in-out_infinite] from-transparent to-transparent" />
          </span>
        ) : null}
        <div
          className={cn(
            "relative h-full overflow-hidden rounded-sm",
            running && "transition-[width] duration-500 motion-reduce:transition-none",
            ACCENT[status],
          )}
          style={{ width: `${progress}%` }}
        >
          {running && progress > 0 && progress < 100 ? (
            <span
              aria-hidden="true"
              className="bg-linear-to-r pointer-events-none absolute inset-y-0 left-0 w-1/3 animate-[ardp-scan-sweep_2.4s_ease-in-out_infinite] from-transparent via-white/40 to-transparent motion-reduce:hidden"
            />
          ) : null}
        </div>
      </div>
    </div>
  );
}
