import { Button } from "@/components/ui/button";
import type { JobPipelineStage } from "@/lib/api/jobs";
import { cn } from "@/lib/utils";
import { STAGE_LABEL } from "../../../_components/job-ui";
import { format } from "./panel";

/** 대상·완료 줄과 대기·처리 중·실패 줄 사이 간격. */
const countGroup = "flex flex-col gap-y-1.5";
/** 항목 사이 간격. 셀 너비와 무관하게 내용 너비로 묶고, 부족하면 항목 단위로 줄을 바꾼다. */
const countRow = "flex flex-wrap items-baseline gap-x-4 gap-y-1";
/** 항목 안의 이름·숫자 간격. */
const countItem = "inline-flex items-baseline gap-x-1.5 whitespace-nowrap";

export function StageProgressCounts({
  stage,
  onErrors,
}: {
  stage: JobPipelineStage;
  onErrors: (stageId: string) => void;
}) {
  const known = stage.counts.total !== null;
  return (
    <div className={countGroup}>
      <dl className={countRow}>
        {(
          [
            ["대상", stage.counts.total],
            ["완료", stage.counts.completed],
          ] as const
        ).map(([label, count]) => (
          <div key={label} className={countItem}>
            <dt>{label}</dt>
            <dd className="text-base font-semibold">
              {!known || count === null ? "-" : format(count)}
            </dd>
          </div>
        ))}
      </dl>
      <dl className={countRow}>
        {(
          [
            ["waiting", "대기", stage.counts.registered + stage.counts.requested],
            ["running", "처리 중", stage.counts.running],
            ["failed", "실패", stage.counts.failed],
          ] as const
        ).map(([key, label, count]) => (
          <div
            key={key}
            className={cn(
              countItem,
              (!known || count === 0) && "text-muted-foreground",
              known && key === "failed" && count > 0 && "text-status-error font-semibold",
              known && key === "running" && count > 0 && "text-status-running font-semibold",
            )}
          >
            {known && key === "failed" && count > 0 ? (
              <>
                <dt className="sr-only">{label}</dt>
                <dd>
                  <Button
                    type="button"
                    variant="link"
                    size="xs"
                    className={cn(
                      countItem,
                      "text-status-error h-auto p-0 font-semibold tabular-nums",
                    )}
                    aria-label={`${STAGE_LABEL[stage.id] ?? stage.id} 오류 내역 ${count}건 보기`}
                    aria-haspopup="dialog"
                    onClick={() => onErrors(stage.id)}
                  >
                    <span>{label}</span>
                    <span>{format(count)}</span>
                  </Button>
                </dd>
              </>
            ) : (
              <>
                <dt className="whitespace-nowrap">{label}</dt>
                <dd>{!known ? "-" : format(count)}</dd>
              </>
            )}
          </div>
        ))}
      </dl>
      {stage.counts.standby > 0 && (
        <p className="text-status-review text-xs">검토필요 {format(stage.counts.standby)}건</p>
      )}
    </div>
  );
}
