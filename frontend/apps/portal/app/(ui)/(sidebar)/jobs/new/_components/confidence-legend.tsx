import { cn } from "@/lib/utils";

import { CONFIDENCE_COLORS, type ConfidenceThresholdValues } from "../_lib/confidence";

/** 분석 옵션과 생성 확인에서 공유하는 신뢰점수 범례. */
export function ConfidenceLegend({
  value: [yellow, green],
  layout = "inline",
}: {
  value: ConfidenceThresholdValues;
  layout?: "inline" | "summary";
}) {
  const ranges = [
    { label: "Red · 낮음", color: CONFIDENCE_COLORS.low, range: `${yellow.toFixed(2)} 미만` },
    {
      label: "Yellow · 보통",
      color: CONFIDENCE_COLORS.medium,
      range: `${yellow.toFixed(2)} 이상 · ${green.toFixed(2)} 미만`,
    },
    { label: "Green · 높음", color: CONFIDENCE_COLORS.high, range: `${green.toFixed(2)} 이상` },
  ];
  return (
    <dl
      className={cn(
        "grid gap-3",
        layout === "summary" ? "@min-[44rem]:grid-cols-3 @min-[44rem]:gap-x-6" : "sm:grid-cols-3",
      )}
    >
      {ranges.map(({ label, color, range }) => (
        <div
          key={label}
          className={cn(
            "flex flex-wrap items-center gap-x-2 gap-y-1 text-xs",
            layout === "summary" && "@min-[44rem]:block justify-between leading-5",
          )}
        >
          <dt className="flex items-center gap-2 font-medium">
            <span
              aria-hidden="true"
              className="size-2 shrink-0 rounded-full"
              style={{ backgroundColor: color }}
            />
            {label}
          </dt>
          <dd
            className={cn(
              "text-muted-foreground tabular-nums",
              layout === "summary" && "@min-[44rem]:mt-1",
            )}
          >
            {range}
          </dd>
        </div>
      ))}
    </dl>
  );
}
