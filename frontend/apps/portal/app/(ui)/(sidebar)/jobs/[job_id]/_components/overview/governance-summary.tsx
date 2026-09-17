"use client";

import { Badge } from "@/components/ui/badge";
import { Button } from "@/components/ui/button";
import { cn } from "@/lib/utils";

import { panel } from "./panel";
import type { Scenario } from "./processing-data";

/** {@link GovernanceSummary} 의 props. */
export interface GovernanceSummaryProps {
  scenario: Scenario;
  /** Review 탭으로 넘어가는 처리. 탭 상태를 쥔 곳이 상위라 위임 */
  onReview: () => void;
}

/**
 * Job 전체의 표준용어 검사 집계.
 *
 * @remarks
 * 단계가 아니라 Job 범위의 수치다. 산출물 목록 옆에 두면 단계 필터를 따라 바뀌는
 * 값으로 읽혀 Job 개요 옆에 세운다.
 *
 * 항목이 셋뿐이라 옆의 Job 개요보다 짧다. 같은 높이를 받아 세로로 펴고 남는 공간을
 * 목록이 먹게 해, 「Review 탭으로」가 카드 바닥에 붙는다.
 */
export function GovernanceSummary({ scenario, onReview }: GovernanceSummaryProps) {
  const draft = scenario === "DRAFT";
  const done = scenario === "DONE";

  return (
    <section className={cn(panel, "flex flex-col gap-3")} aria-label="Governance">
      <div className="flex items-baseline justify-between gap-2">
        <h2 className="text-sm font-semibold">Governance</h2>
        <Badge variant="outline" className="shrink-0 font-normal">
          {draft ? "검사 대기" : done ? "검사 종료" : "부분 집계"}
        </Badge>
      </div>
      <dl className="flex flex-1 flex-col justify-center gap-2 text-xs">
        {[
          ["검출", draft ? "—" : done ? "48건" : "24건"],
          ["자동 신규 등록", draft ? "—" : done ? "42건" : "18건"],
          ["검토 필요", draft ? "—" : "6건"],
        ].map(([label, value]) => (
          <div key={label} className="flex justify-between gap-2">
            <dt className="text-muted-foreground">{label}</dt>
            <dd
              className={cn(
                "font-semibold tabular-nums",
                label === "검토 필요" && !draft && "text-status-review",
              )}
            >
              {value}
            </dd>
          </div>
        ))}
      </dl>
      <div className="flex justify-end border-t pt-2">
        <Button type="button" variant="link" size="xs" onClick={onReview}>
          Review 탭으로 이동 →
        </Button>
      </div>
    </section>
  );
}
