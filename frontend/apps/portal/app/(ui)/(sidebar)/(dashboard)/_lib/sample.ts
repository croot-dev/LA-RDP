/**
 * 대시보드 예시 값. API 연동 전 화면 확인용.
 *
 * @remarks
 * 화면은 props 로만 값을 받음. 연동 시 이 모듈 대신 조회 결과를 같은 모양으로 전달.
 *
 * @packageDocumentation
 */

import type { Dayjs } from "dayjs";

import type { ActionItem } from "../_components/action-items";
import type { ComponentKpiItem } from "../_components/component-kpi";
import type { GovernanceSnapshot } from "../_components/governance-overview";
import type { PipelineBottleneck, PipelineSnapshot } from "../_components/pipeline-overview";
import type { DashboardSummary } from "../_components/summary-strip";
import type { OpsMetric, ThroughputDay } from "../_components/throughput-chart";

const BOTTLENECK: PipelineBottleneck = { stage: "추출", waiting: 19 };

export const SUMMARY: DashboardSummary = {
  runningJobs: 0,
  totalJobs: 10,
  failedJobs: 0,
  failureRate: 0,
  completionRate: 100,
  retryRate: 0,
  bottleneck: BOTTLENECK,
};

export const COMPONENT_KPIS: readonly ComponentKpiItem[] = [
  {
    name: "Data Connector",
    caption: "ardp-connector",
    health: "ok",
    metrics: [
      { label: "커넥션 상태", value: "ok 7 · unverified 2" },
      { label: "관리 파일", value: "4,482" },
      { label: "용량", value: "1443.4 MB" },
      { label: "수집 실패", value: "0" },
    ],
  },
  {
    name: "Data Extractor",
    caption: "ardp-extractor",
    health: "ok",
    metrics: [
      { label: "처리 쪽수", value: "10,697" },
      { label: "텍스트 커버리지", value: "100%" },
      { label: "표", value: "5,234" },
      { label: "검수 대기", value: "4,493" },
      { label: "기계 블록 F1", value: "검수 전" },
    ],
  },
  {
    name: "D.C.E",
    caption: "Domain Context engine",
    health: "ok",
    metrics: [
      { label: "문서당 Claim", value: "10.97" },
      { label: "Term Link", value: "55.9%" },
      { label: "검증 Fact", value: "20,264" },
      { label: "승격률", value: "49.1%" },
      { label: "개체", value: "11,231" },
    ],
  },
  {
    name: "Data Packager",
    caption: "ardp-packager",
    health: "ok",
    metrics: [
      { label: "발행", value: "10" },
      { label: "차단", value: "0" },
      { label: "품질 통과율", value: "100%" },
      { label: "전달 성공률", value: "100%" },
      { label: "최근 팩", value: "2774.7 MB" },
    ],
  },
];

/** 최근 7일 처리 건수. 오래된 날부터, 마지막이 오늘. */
const THROUGHPUT_COUNTS = [
  { done: 1, failed: 0 },
  { done: 2, failed: 1 },
  { done: 0, failed: 0 },
  { done: 3, failed: 0 },
  { done: 1, failed: 1 },
  { done: 2, failed: 0 },
  { done: 1, failed: 0 },
];

/**
 * `today` 로 끝나는 최근 7일 처리 추이.
 *
 * @param today - 마지막 날
 */
export function sampleThroughput(today: Dayjs): ThroughputDay[] {
  return THROUGHPUT_COUNTS.map((count, index) => ({
    date: today.subtract(THROUGHPUT_COUNTS.length - 1 - index, "day").format("YYYY-MM-DD"),
    ...count,
  }));
}

const healthy = COMPONENT_KPIS.filter((item) => item.health === "ok").length;

export const OPS_METRICS: readonly OpsMetric[] = [
  { label: "처리 쪽수", value: "10,697" },
  { label: "검증 Fact", value: "20,264" },
  { label: "컴포넌트", value: `${healthy}/${COMPONENT_KPIS.length} 정상` },
];

export const PIPELINE: PipelineSnapshot = {
  job: { id: 10, title: "xcal test", tone: "success", statusLabel: "완료" },
  bottleneck: BOTTLENECK,
  stages: [
    { label: "원본데이터", tone: "success", badge: "4155건", done: 4155, total: 4155, waiting: 0 },
    { label: "수집", tone: "success", badge: "완료", done: 4155, total: 4155, waiting: 0 },
    { label: "추출", tone: "error", badge: "실패 1", done: 4135, total: 4155, waiting: 19 },
    {
      label: "의미분석",
      tone: "running",
      badge: "처리 4135",
      done: 4135,
      total: 4155,
      waiting: 20,
    },
    { label: "관계분석", tone: "success", badge: "완료", done: 1, total: 1, waiting: 0 },
    { label: "패키지", tone: "success", badge: "완료", done: 2, total: 2, waiting: 0 },
  ],
};

export const GOVERNANCE: GovernanceSnapshot = {
  candidatesPending: 742,
  openConflicts: 4458,
  pendingChanges: 9,
  policyVersion: "gov-2026-10-19.3",
};

export const ACTION_ITEMS: readonly ActionItem[] = [
  {
    id: "job-10",
    category: "Job",
    target: "#10 xcal test",
    content: "추출 실패 1건",
    tone: "error",
    statusLabel: "실패",
    occurredAt: "2026-10-19T23:07:00+09:00",
    href: "/jobs/10",
  },
  {
    id: "job-7",
    category: "Job",
    target: "#7 test 20261019",
    content: "추출 실패 1건",
    tone: "error",
    statusLabel: "실패",
    occurredAt: "2026-10-19T08:26:00+09:00",
    href: "/jobs/7",
  },
  {
    id: "job-5",
    category: "Job",
    target: "#5 chois",
    content: "추출 실패 6건",
    tone: "error",
    statusLabel: "실패",
    occurredAt: "2026-10-19T07:36:00+09:00",
    href: "/jobs/5",
  },
  {
    id: "knowledge-conflicts",
    category: "Knowledge",
    target: "충돌 검토",
    content: "4458건의 값 충돌 — 평균/최신값 자동 채택 금지",
    tone: "review",
    statusLabel: "검토 필요",
    occurredAt: null,
  },
  {
    id: "governance-candidates",
    category: "Governance",
    target: "후보 개념",
    content: "742건 승인 대기",
    tone: "review",
    statusLabel: "후보",
    occurredAt: null,
    href: "/governance/candidates",
  },
  {
    id: "extraction-review",
    category: "Extraction",
    target: "검수 대기",
    content: "4493개 문서 — 표 · 텍스트 없는 쪽 우선",
    tone: "waiting",
    statusLabel: "미검수",
    occurredAt: null,
  },
];
