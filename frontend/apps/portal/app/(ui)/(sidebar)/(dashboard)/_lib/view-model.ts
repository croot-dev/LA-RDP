/**
 * 조회 결과를 대시보드 컴포넌트의 props 모양으로 옮기는 순수 함수.
 *
 * @remarks
 * 화면 컴포넌트는 props 로만 값을 받고, 서버 응답의 모양을 아는 자리는 이 모듈 하나.
 * 서버가 값을 세지 못한 지표(`null`)는 0 으로 바꾸지 않고 {@link UNKNOWN} 으로 표기.
 * 0 은 세어 본 결과가 없다는 뜻이고 `null` 은 세지 못했다는 뜻.
 *
 * @packageDocumentation
 */

import {
  STAGE_LABEL,
  STATE_VIEW,
  stageBadge,
  stageFailureSummary,
} from "@/app/(ui)/(sidebar)/jobs/_components/job-ui";
import type {
  ComponentKpiCard,
  ComponentKpis,
  ComponentKpiValue,
  JobKpis,
  Queues,
} from "@/lib/api/dashboard";
import type { JobCounts, JobPipelineDetails, JobRow } from "@/lib/api/jobs";
import { formatBytes, formatDuration } from "@/lib/format";

import type { ActionItem } from "../_components/action-items";
import type { ComponentKpiItem } from "../_components/component-kpi";
import type {
  PipelineBottleneck,
  PipelineSnapshot,
  PipelineStage,
} from "../_components/pipeline-overview";
import type { DashboardSummary } from "../_components/summary-strip";
import type { OpsMetric, ThroughputDay } from "../_components/throughput-chart";

/** 서버가 세지 못한 값의 표기. */
export const UNKNOWN = "—";

const COMPONENT_VIEW: Readonly<Record<string, { name: string; caption: string }>> = {
  connector: { name: "Data Connector", caption: "ardp-connector" },
  extractor: { name: "Data Extractor", caption: "ardp-extractor" },
  dce: { name: "D.C.E", caption: "Domain Context engine" },
  packager: { name: "Data Packager", caption: "ardp-packager" },
};

/**
 * 카드에 올릴 지표와 그 순서.
 *
 * @remarks
 * 서버는 카드마다 더 많은 지표를 준다. 전부 올리면 카드 높이가 제각각이라 다섯 개 안팎만
 * 고른다. 여기 없는 컴포넌트가 오면 서버가 준 순서대로 전부 표시.
 */
const VISIBLE: Readonly<Record<string, readonly string[]>> = {
  connector: ["documents_collected", "collect_failed", "bytes_collected", "success_rate"],
  extractor: [
    "documents_extracted",
    "extract_failed",
    "files_produced",
    "bytes_produced",
    "avg_seconds",
  ],
  dce: ["documents_analyzed", "claims_per_document", "terms", "entities", "relation_pairs"],
  packager: [
    "packs_published",
    "publish_failed",
    "delivery_success_rate",
    "last_pack_bytes",
    "last_pack_documents",
  ],
};

const KPI_LABEL: Readonly<Record<string, string>> = {
  documents_collected: "수집 문서",
  collect_failed: "수집 실패",
  bytes_collected: "수집 용량",
  success_rate: "성공률",
  documents_extracted: "추출 문서",
  extract_failed: "추출 실패",
  files_produced: "산출 파일",
  bytes_produced: "산출 용량",
  avg_seconds: "평균 처리 시간",
  documents_analyzed: "분석 문서",
  claims: "Claim",
  claims_per_document: "문서당 Claim",
  terms: "용어",
  entities: "개체",
  fields: "필드",
  relation_pairs: "관계 후보 쌍",
  relation_pairs_judged: "관계 판정",
  packs_sealed: "봉인",
  packs_published: "발행",
  publish_failed: "발행 실패",
  delivery_success_rate: "전달 성공률",
  last_pack_bytes: "최근 팩",
  last_pack_documents: "최근 팩 문서",
};

const decimal = (value: number, digits: number) =>
  value.toLocaleString("ko-KR", { maximumFractionDigits: digits });

/** 단위에 맞춘 지표 표기. 모르는 단위는 수만 표기. */
export function formatKpi(kpi: Pick<ComponentKpiValue, "value" | "unit">): string {
  if (kpi.value === null || kpi.value === undefined) return UNKNOWN;
  switch (kpi.unit) {
    case "bytes":
      return formatBytes(kpi.value);
    case "percent":
      return `${decimal(kpi.value, 1)}%`;
    case "seconds":
      return formatDuration(kpi.value);
    case "ratio":
      return decimal(kpi.value, 2);
    default:
      return decimal(kpi.value, 0);
  }
}

function toKpiItem(card: ComponentKpiCard): ComponentKpiItem {
  const view = COMPONENT_VIEW[card.component];
  const wanted = VISIBLE[card.component];
  const kpis = wanted
    ? wanted.flatMap((key) => card.kpis.filter((kpi) => kpi.key === key))
    : card.kpis;
  return {
    name: view?.name ?? card.component,
    caption: view?.caption ?? card.component_nms.join(" · "),
    health: "ok",
    metrics: kpis.map((kpi) => ({ label: KPI_LABEL[kpi.key] ?? kpi.key, value: formatKpi(kpi) })),
  };
}

/**
 * 컴포넌트 KPI 카드.
 *
 * @param kpis - 조회 결과. 조회 실패 시 `null`
 * @returns 조회 실패 시 네 카드 모두 `unreachable`. 0 으로 채운 카드는 정상과 구분 불가
 */
export function toComponentKpis(kpis: ComponentKpis | null): ComponentKpiItem[] {
  if (kpis) return kpis.components.map(toKpiItem);
  return Object.values(COMPONENT_VIEW).map((view) => ({
    ...view,
    health: "unreachable",
    metrics: [],
  }));
}

const share = (part: number, whole: number) => (whole > 0 ? (part * 100) / whole : 0);

/**
 * 대기가 가장 많은 단계.
 *
 * @remarks
 * 큐는 모듈 단위라 `package` 칸이 봉인 · 발행 두 줄로 온다. 화면 칸 기준으로 합산.
 *
 * @returns 대기가 없으면 `null`
 */
export function toBottleneck(queues: Queues | undefined): PipelineBottleneck | null {
  const waiting = new Map<string, number>();
  for (const row of queues?.queues ?? [])
    waiting.set(row.stage_id, (waiting.get(row.stage_id) ?? 0) + row.counts.waiting);
  const [stage, count] = [...waiting].sort((a, b) => b[1] - a[1])[0] ?? [];
  return stage && count ? { stage: STAGE_LABEL[stage] ?? stage, waiting: count } : null;
}

/**
 * 상단 요약.
 *
 * @remarks
 * 실패율 · 완료율의 분모는 닫힌 Job(`done + failed`). 도는 중인 Job 을 넣으면 Job 을
 * 시작할 때마다 완료율이 떨어진다.
 */
export function toSummary(
  counts: JobCounts,
  queues: Queues | undefined,
  retryRate: number | null | undefined,
): DashboardSummary {
  const closed = counts.done + counts.failed;
  return {
    runningJobs: counts.running,
    totalJobs: counts.total,
    failedJobs: counts.failed,
    failureRate: share(counts.failed, closed),
    completionRate: share(counts.done, closed),
    retryRate: retryRate ?? null,
    bottleneck: toBottleneck(queues),
  };
}

function toStage(job: JobRow, stage: JobPipelineDetails["stages"][number]): PipelineStage {
  const { counts } = stage;
  const summary = job.stages.find((item) => item.id === stage.id) ?? {
    id: stage.id,
    status: stage.status,
    failed: counts.failed,
  };
  const badge = stageBadge(summary, job.status, stage);
  return {
    label: STAGE_LABEL[stage.id] ?? stage.id,
    tone: badge.tone,
    badge: badge.label,
    done: counts.completed,
    total:
      counts.registered +
      counts.requested +
      counts.standby +
      counts.running +
      counts.completed +
      counts.failed +
      counts.aborted,
    waiting: counts.registered + counts.requested + counts.standby,
  };
}

/**
 * 최근 Job 의 Pipeline 현황.
 *
 * @param job - 목록의 첫 행. Job 이 없으면 `undefined`
 * @param details - 그 Job 의 단계 상세. 도착 전이면 단계 없이 Job 만 표시
 * @returns Job 이 없으면 `null`
 */
export function toPipeline(
  job: JobRow | undefined,
  details: JobPipelineDetails | undefined,
): PipelineSnapshot | null {
  if (!job) return null;
  const stages = (details?.stages ?? []).map((stage) => toStage(job, stage));
  const busiest = [...stages].sort((a, b) => b.waiting - a.waiting)[0];
  const state = STATE_VIEW[job.status];
  return {
    job: { id: job.job_id, title: job.title, tone: state.tone, statusLabel: state.label },
    bottleneck: busiest?.waiting ? { stage: busiest.label, waiting: busiest.waiting } : null,
    stages: [
      {
        label: "원본데이터",
        tone: "success",
        badge: `${job.file_count.toLocaleString("ko-KR")}건`,
        done: job.file_count,
        total: job.file_count,
        waiting: 0,
      },
      ...stages,
    ],
  };
}

/** 일별 처리 추이. 조회 전이면 빈 배열. */
export function toThroughput(kpis: JobKpis | undefined): ThroughputDay[] {
  return (kpis?.days ?? []).map((day) => ({ date: day.date, done: day.done, failed: day.failed }));
}

const total = (kpis: ComponentKpis, key: "completed" | "failed") =>
  kpis.components.reduce((sum, card) => sum + card[key], 0);

/** 차트 아래 운영 지표. 전 컴포넌트의 run 합계. */
export function toOpsMetrics(kpis: ComponentKpis | null | undefined): OpsMetric[] {
  if (!kpis)
    return ["처리 완료 run", "실패 run", "처리 중 run"].map((label) => ({ label, value: UNKNOWN }));
  const running = kpis.components.reduce((sum, card) => sum + card.running, 0);
  return [
    { label: "처리 완료 run", value: decimal(total(kpis, "completed"), 0) },
    { label: "실패 run", value: decimal(total(kpis, "failed"), 0) },
    { label: "처리 중 run", value: decimal(running, 0) },
  ];
}

/**
 * 사용자 검토 항목. 실패가 있는 Job · 검토 대기 Job · 검토 대기 후보.
 *
 * @param jobs - 최근 Job 목록. 이 목록 밖의 오래된 Job 은 대상 아님
 */
export function toActionItems(jobs: readonly JobRow[], candidatesPending: number | null) {
  const items: ActionItem[] = [];
  for (const job of jobs) {
    const target = `#${job.job_id} ${job.title}`;
    const href = `/jobs/${job.job_id}`;
    const failures = stageFailureSummary(job.stages);
    if (job.status === "FAILED" || failures)
      items.push({
        id: `job-failed-${job.job_id}`,
        category: "Job",
        target,
        content: failures ? `${failures} 실패` : "Job 이 실패로 닫힘",
        tone: "error",
        statusLabel: "실패",
        occurredAt: job.progress.at,
        href,
      });
    if (job.status === "STANDBY")
      items.push({
        id: `job-review-${job.job_id}`,
        category: "Job",
        target,
        content: "검토 후 승인해야 다음 단계 진행",
        tone: "review",
        statusLabel: STATE_VIEW.STANDBY.label,
        occurredAt: job.progress.at,
        href,
      });
  }
  if (candidatesPending)
    items.push({
      id: "governance-candidates",
      category: "Governance",
      target: "후보 개념",
      content: `${candidatesPending.toLocaleString("ko-KR")}건 승인 대기`,
      tone: "review",
      statusLabel: "후보",
      occurredAt: null,
      href: "/governance/candidates",
    });
  return items;
}
