import type { JobState } from "@/lib/api/jobs";

import { STATE_VIEW } from "../../jobs/_components/job-ui";

/** 요약해 보여 주는 작업 옵션. 원인 후보가 되는 조건이라 목록 · 비교에서 바로 확인. */
export const JOB_OPTIONS: Readonly<Record<string, string>> = {
  enrichment: "의미 보강",
  domain_expert: "도메인 지식",
  governance: "거버넌스",
};

/** 처리 시간과 무관한 작업 파라미터. 비교 조건에서 제외. */
export const IGNORED_PARAMETERS: ReadonlySet<string> = new Set([
  "analyze_relations",
  "generate_candidates",
  "thresholds",
]);

export function jobStateView(status: string) {
  return STATE_VIEW[status as JobState] ?? { label: status, tone: "waiting" as const };
}

/** 켜진 작업 옵션의 한 줄 표기. 하나도 없으면 `—`. */
export function optionText(parameters: Record<string, unknown> | undefined): string {
  return (
    Object.entries(JOB_OPTIONS)
      .filter(([key]) => parameters?.[key] === true)
      .map(([, label]) => label)
      .join(" · ") || "—"
  );
}
