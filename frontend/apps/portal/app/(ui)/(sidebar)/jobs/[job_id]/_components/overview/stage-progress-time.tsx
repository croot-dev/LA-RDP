import type { JobPipelineStage } from "@/lib/api/jobs";
import { formatDuration, formatWhen } from "@/lib/format";

/**
 * 단계의 종료 시각 표기.
 *
 * @remarks
 * 열린 run(등록·요청·처리 중)이 있으면 `finished_at` 이 조회 시각이므로 종료로 미표기.
 */
function stageFinished(stage: JobPipelineStage): string {
  const { registered, requested, running } = stage.counts;
  if (registered + requested + running > 0) return "진행 중";
  if (stage.counts.standby > 0) return "검토필요";
  return formatWhen(stage.finished_at, { fallback: "-" });
}

export function StageProgressTime({ stage }: { stage: JobPipelineStage }) {
  return (
    <div className="flex items-center gap-x-4">
      <div className="w-30 shrink-0 text-base font-semibold">
        <span className="sr-only">경과 시간 </span>
        {stage.elapsed_seconds == null ? "-" : formatDuration(stage.elapsed_seconds)}
      </div>
      <dl className="text-muted-foreground grid grid-cols-[auto_max-content] items-baseline gap-x-1.5 gap-y-1 whitespace-nowrap">
        <dt className="font-medium">시작</dt>
        <dd>{formatWhen(stage.started_at, { fallback: "-" })}</dd>
        <dt className="font-medium">종료</dt>
        <dd>{stageFinished(stage)}</dd>
      </dl>
    </div>
  );
}
