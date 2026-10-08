"use client";

import { Badge } from "@/components/ui/badge";
import type { JobState } from "@/lib/api/jobs";
import { cn } from "@/lib/utils";

import { panel } from "./panel";

/** {@link GovernanceSummary} 의 props. */
export interface GovernanceSummaryProps {
  scenario: JobState;
}

/**
 * Job 전체의 표준용어 검사 집계.
 *
 * @remarks
 * 단계가 아니라 Job 범위의 수치다. 산출물 목록 옆에 두면 단계 필터를 따라 바뀌는
 * 값으로 읽혀 Job 개요 옆에 세운다.
 */
export function GovernanceSummary({ scenario }: GovernanceSummaryProps) {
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
        ].map(([label, value]) => (
          <div key={label} className="flex justify-between gap-2">
            <dt className="text-muted-foreground">{label}</dt>
            <dd className="font-semibold tabular-nums">{value}</dd>
          </div>
        ))}
      </dl>
    </section>
  );
}
