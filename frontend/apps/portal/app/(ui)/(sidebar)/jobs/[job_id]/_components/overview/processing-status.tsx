"use client";

import { Badge } from "@/components/ui/badge";

import { STATE_VIEW } from "../../../_components/job-ui";
import { ConnectionSummary } from "./connection-summary";
import { GovernanceSummary } from "./governance-summary";
import { JobSummary } from "./job-summary";
import { OutputBrowser } from "./output-browser";
import {
  jobDetail,
  jobTimestamps,
  processingStages,
  sourceCounts,
  type Scenario,
} from "./processing-data";
import { StageProgress } from "./stage-progress";

/** {@link JobProcessingStatus} 의 props. */
export interface JobProcessingStatusProps {
  scenario: Scenario;
  /** 미리 볼 상태를 바꾸는 처리. mock 을 벗어나면 이 선택기와 함께 사라진다 */
  onScenarioChange: (value: Scenario) => void;
  /** Review 탭으로 넘어가는 처리. 탭 상태를 쥔 곳이 상위라 위임 */
  onReview: () => void;
}

/** 처리 현황 탭. 섹션을 순서대로 세우고 mock 데이터를 나눠 준다. */
export function JobProcessingStatus({
  scenario,
  onScenarioChange,
  onReview,
}: JobProcessingStatusProps) {
  const job = jobDetail(scenario);
  const times = jobTimestamps(scenario);
  const stages = processingStages(scenario);

  // 중단된 Job 의 미착수 단계는 「대기」가 아니라 「미수행」 — 앞으로 돌 일이 없기 때문.
  const inactive = scenario === "FAILED" || scenario === "CANCELED";
  const stateLabel = (value: Scenario) =>
    value === "DRAFT" && inactive ? "미수행" : STATE_VIEW[value].label;

  return (
    <div className="space-y-3">
      <div className="flex flex-wrap items-center justify-between gap-2 text-xs">
        <Badge variant="outline">샘플 데이터</Badge>
        <label className="flex items-center gap-2">
          상태 미리보기
          <select
            aria-label="Job 상태 미리보기"
            className="bg-background rounded-md border px-2 py-1"
            value={scenario}
            onChange={(event) => onScenarioChange(event.target.value as Scenario)}
          >
            {Object.entries(STATE_VIEW).map(([id, view]) => (
              <option key={id} value={id}>
                {view.label}
              </option>
            ))}
          </select>
        </label>
      </div>
      {/*
        Job 범위의 둘을 나란히 — Governance 집계는 단계가 아니라 Job 전체 기준이라
        산출물 목록 옆에 두면 단계 필터를 따라 바뀌는 값으로 읽힌다.
      */}
      <div className="grid gap-3 xl:grid-cols-[minmax(0,1fr)_300px]">
        <JobSummary job={job} times={times} statusLabel={stateLabel(scenario)} />
        <GovernanceSummary scenario={scenario} onReview={onReview} />
      </div>
      {/* 개요(요약) → 설정 → 결과 순. 접혀 있어 실행 결과를 밀어내지 않는다. */}
      <ConnectionSummary counts={sourceCounts(scenario)} />
      <StageProgress stages={stages} scenario={scenario} stateLabel={stateLabel} />
      {/*
        상태를 바꾸면 산출물 목록의 필터·쪽 번호가 남아 빈 화면이 된다. 상태를 key 에
        넣어 새로 세우면 그 초기화를 상위가 손으로 되돌리지 않아도 된다.
      */}
      <OutputBrowser key={scenario} stages={stages} scenario={scenario} />
    </div>
  );
}
